package com.hfnas.immich.storage

import android.util.Base64
import com.hfnas.immich.core.IndexEntry
import com.hfnas.immich.core.PoolConstants
import com.hfnas.immich.core.ShardAllocator
import com.hfnas.immich.core.ShardConfig
import com.hfnas.immich.core.SnapshotPayload
import com.hfnas.immich.core.VaultPayload
import com.hfnas.immich.crypto.VaultCrypto
import com.hfnas.immich.crypto.VaultCryptoException
import com.hfnas.immich.data.LocalIndexDb
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Request

data class DiscoveryResult(
    val username: String,
    val vault: VaultPayload,
    val rebuiltFiles: Int,
    val elapsedMs: Long
)

object AutoDiscoveryBootstrapper {

    private const val HUB = "https://huggingface.co"
    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }
    private val blobRegex = Regex("""^blobs/(\d{4})/(\d{2})/([0-9a-f]{2})/([0-9a-f]{16})\.([a-z0-9]+)(\.enc)?$""")

    suspend fun discoverAndRestore(
        hfToken: String,
        masterPassphrase: String,
        indexDb: LocalIndexDb,
        onProgress: (String) -> Unit = {}
    ): DiscoveryResult = withContext(Dispatchers.IO) {
        val startMs = System.currentTimeMillis()
        val req = Request.Builder()
            .url("$HUB/api/whoami-v2")
            .header("Authorization", "Bearer $hfToken")
            .get().build()

        val namespaces = mutableListOf<String>()
        val username = StorageHttp.client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw UpstreamUnavailableException("whoami-v2 failed HTTP ${resp.code}")
            val obj = json.parseToJsonElement(resp.body?.string().orEmpty()).jsonObject
            val name = obj["name"]?.jsonPrimitive?.content.orEmpty()
            namespaces.add(name)
            obj["orgs"]?.jsonArray?.forEach { org ->
                org.jsonObject["name"]?.jsonPrimitive?.content?.let { namespaces.add(it) }
            }
            name
        }
        onProgress("Found @$username")

        val candidates = mutableListOf<Pair<String, String>>()
        for (ns in namespaces) {
            StorageHttp.client.newCall(
                Request.Builder().url("$HUB/api/buckets/$ns").header("Authorization", "Bearer $hfToken").get().build()
            ).execute().use { r ->
                if (r.isSuccessful) {
                    runCatching {
                        json.parseToJsonElement(r.body?.string().orEmpty()).jsonArray.forEach { b ->
                            val bo = b.jsonObject
                            val id = bo["id"]?.jsonPrimitive?.content ?: "$ns/${bo["name"]?.jsonPrimitive?.content.orEmpty()}"
                            if (id.contains('/')) candidates.add("hf_bucket" to id)
                        }
                    }
                }
            }
            StorageHttp.client.newCall(
                Request.Builder().url("$HUB/api/datasets?author=$ns&limit=100").header("Authorization", "Bearer $hfToken").get().build()
            ).execute().use { r ->
                if (r.isSuccessful) {
                    runCatching {
                        json.parseToJsonElement(r.body?.string().orEmpty()).jsonArray.forEach { d ->
                            val id = d.jsonObject["id"]?.jsonPrimitive?.content.orEmpty()
                            if (id.contains('/')) candidates.add("hf_dataset" to id)
                        }
                    }
                }
            }
        }

        val foundVaults = coroutineScope {
            candidates.map { (backend, repoId) ->
                async {
                    try {
                        val tmp = ShardConfig("probe", "probe", backend, repoId = repoId, hfToken = hfToken)
                        val blob = StorageHttp.driverFor(tmp).getBytes(PoolConstants.VAULT_REMOTE_PATH)
                        val plain = VaultCrypto.decryptVaultBytes(blob, masterPassphrase)
                        json.decodeFromString(VaultPayload.serializer(), plain.decodeToString())
                    } catch (_: Exception) {
                        null
                    }
                }
            }.awaitAll().filterNotNull()
        }

        if (foundVaults.isEmpty()) {
            throw VaultCryptoException("No matching .hfnas/vault.enc found for @$username")
        }
        val best = foundVaults.maxWith(compareBy({ it.revision }, { it.updatedAt }))
        val totalGb = best.shards.sumOf { it.maxBytes } / 1_000_000_000L
        onProgress("Unlocked ${best.shards.size} shards (${totalGb} GB)")

        val rebuilt = rebuildIndexFromMirrors(best, indexDb)
        val elapsed = System.currentTimeMillis() - startMs
        onProgress("Rebuilt $rebuilt files in ${"%.1f".format(elapsed / 1000.0)}s")
        DiscoveryResult(username, best, rebuilt, elapsed)
    }

    suspend fun rebuildIndexFromMirrors(vault: VaultPayload, indexDb: LocalIndexDb): Int = withContext(Dispatchers.IO) {
        if (vault.cseKeyB64.isBlank()) return@withContext 0
        val dataKey = Base64.decode(vault.cseKeyB64, Base64.DEFAULT)
        var bestSnap: SnapshotPayload? = null
        var bestDriver: StorageDriver? = null
        for (mirror in ShardAllocator(vault.shards).mirrorShards()) {
            val drv = StorageHttp.driverFor(mirror)
            try {
                val enc = drv.getBytes(PoolConstants.SNAPSHOT_REMOTE_PATH)
                val raw = VaultCrypto.decryptSnapshotBytes(enc, dataKey)
                val snap = json.decodeFromString(SnapshotPayload.serializer(), raw.decodeToString())
                if (bestSnap == null || snap.revision > bestSnap!!.revision) {
                    bestSnap = snap
                    bestDriver = drv
                }
            } catch (_: Exception) {
            }
        }
        var count = 0
        if (bestSnap != null) count = indexDb.replaceFromSnapshot(bestSnap!!)
        if (bestDriver != null) {
            val (objs, _) = runCatching { bestDriver!!.listPrefix(PoolConstants.DELTAS_REMOTE_PREFIX, "/") }
                .getOrDefault(emptyList<RemoteObject>() to emptyList())
            for (o in objs.sortedBy { it.key }) {
                if (!o.key.endsWith(".jsonl.enc")) continue
                runCatching {
                    val dec = VaultCrypto.decryptIndexEnvelope(bestDriver!!.getBytes(o.key), dataKey).decodeToString()
                    dec.lineSequence().filter { it.isNotBlank() }.forEach { line ->
                        indexDb.applyEntry(json.decodeFromString(IndexEntry.serializer(), line))
                        count++
                    }
                }
            }
        }
        count
    }

    suspend fun mirrorVault(vault: VaultPayload, passphrase: String) = withContext(Dispatchers.IO) {
        val bumped = vault.copy(revision = vault.revision + 1, updatedAt = System.currentTimeMillis() / 1000L)
        val raw = json.encodeToString(VaultPayload.serializer(), bumped).encodeToByteArray()
        val enc = VaultCrypto.encryptVaultBytes(raw, passphrase)
        val sentinel = PoolConstants.SENTINEL_CONTENT.encodeToByteArray()
        for (mirror in ShardAllocator(bumped.shards).mirrorShards()) {
            val drv = StorageHttp.driverFor(mirror)
            drv.putBytes(PoolConstants.VAULT_REMOTE_PATH, enc)
            drv.putBytes(PoolConstants.SENTINEL_FILENAME, sentinel, "text/plain")
        }
    }

    suspend fun compactIndex(vault: VaultPayload, indexDb: LocalIndexDb): Boolean = withContext(Dispatchers.IO) {
        if (vault.cseKeyB64.isBlank()) return@withContext false
        val snap = indexDb.buildSnapshot()
        val dataKey = Base64.decode(vault.cseKeyB64, Base64.DEFAULT)
        val enc = VaultCrypto.encryptSnapshotBytes(json.encodeToString(SnapshotPayload.serializer(), snap).encodeToByteArray(), dataKey)
        for (mirror in ShardAllocator(vault.shards).mirrorShards()) {
            StorageHttp.driverFor(mirror).putBytes(PoolConstants.SNAPSHOT_REMOTE_PATH, enc)
        }
        true
    }

    suspend fun deepRebuildFromBlobs(vault: VaultPayload, indexDb: LocalIndexDb): Int = withContext(Dispatchers.IO) {
        var rebuilt = 0
        val now = System.currentTimeMillis() / 1000L
        for (shard in vault.shards) {
            val drv = StorageHttp.driverFor(shard)
            val stack = ArrayDeque<String>()
            stack.add("blobs/")
            while (stack.isNotEmpty()) {
                val prefix = stack.removeLast()
                val (objs, prefs) = runCatching { drv.listPrefix(prefix, "/") }
                    .getOrDefault(emptyList<RemoteObject>() to emptyList())
                stack.addAll(prefs)
                for (o in objs) {
                    val m = blobRegex.matchEntire(o.key) ?: continue
                    val (year, month, _, sha16, ext, enc) = m.destructured
                    indexDb.applyEntry(
                        IndexEntry(
                            op = "upsert",
                            id = sha16,
                            sha256 = sha16,
                            virtualPath = "/$year/$month/${sha16}_recovered.$ext",
                            shardId = shard.shardId,
                            physicalPath = o.key,
                            sizeBytes = o.size,
                            mtime = now,
                            mimeType = if (ext == "jpg" || ext == "jpeg") "image/jpeg" else "application/octet-stream",
                            isEncrypted = enc.isNotEmpty(),
                            deviceId = "android-deep-rebuild",
                            updatedAt = now
                        )
                    )
                    rebuilt++
                }
            }
        }
        compactIndex(vault, indexDb)
        rebuilt
    }
}
