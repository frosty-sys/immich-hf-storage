package com.hfnas.immich.core

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import java.security.MessageDigest
import java.time.Instant
import java.time.ZoneOffset

object PoolConstants {
    const val SENTINEL_FILENAME = ".immich-library-check"
    const val SENTINEL_CONTENT = "HF-NAS-IMMICH-SENTINEL-V1\n"
    const val VAULT_REMOTE_PATH = ".hfnas/vault.enc"
    const val SNAPSHOT_REMOTE_PATH = ".hfnas/index/snapshot.json.gz.enc"
    const val DELTAS_REMOTE_PREFIX = ".hfnas/index/deltas/"
    const val COMPACTION_THRESHOLD = 25
    const val DEFAULT_MAX_BYTES = 95_000_000_000L
}

@Serializable
data class ShardConfig(
    @SerialName("shard_id") val shardId: String,
    val label: String,
    val backend: String = "hf_bucket", // "hf_bucket" | "hf_dataset"
    val region: String = "us",
    @SerialName("repo_id") val repoId: String,
    @SerialName("hf_token") val hfToken: String = "",
    @SerialName("s3_access_key") val s3AccessKey: String = "",
    @SerialName("s3_secret_key") val s3SecretKey: String = "",
    @SerialName("s3_endpoint") val s3Endpoint: String = "https://s3.hf.co",
    @SerialName("max_bytes") val maxBytes: Long = PoolConstants.DEFAULT_MAX_BYTES,
    @SerialName("used_bytes") val usedBytes: Long = 0L,
    @SerialName("warn_threshold_pct") val warnThresholdPct: Int = 85,
    val priority: Int = 1,
    @SerialName("read_only") val readOnly: Boolean = false,
    @SerialName("is_metadata_mirror") val isMetadataMirror: Boolean = false
) {
    fun usagePct(): Double = if (maxBytes > 0) (usedBytes.toDouble() / maxBytes.toDouble()) * 100.0 else 100.0
}

@Serializable
data class VaultSettings(
    @SerialName("auto_backup_wifi_only") val autoBackupWifiOnly: Boolean = true,
    @SerialName("auto_backup_charging_only") val autoBackupChargingOnly: Boolean = false,
    @SerialName("backup_folders") val backupFolders: List<String> = listOf("DCIM/Camera", "Pictures"),
    @SerialName("rate_limit_concurrency") val rateLimitConcurrency: Int = 4,
    @SerialName("cache_max_gb") val cacheMaxGb: Int = 10
)

@Serializable
data class VaultPayload(
    @SerialName("schema_version") val schemaVersion: Int = 1,
    @SerialName("pool_id") val poolId: String = "",
    @SerialName("pool_name") val poolName: String = "HF-NAS Pool",
    val revision: Int = 1,
    @SerialName("updated_at") val updatedAt: Long = System.currentTimeMillis() / 1000L,
    @SerialName("updated_by") val updatedBy: String = "android",
    @SerialName("cse_enabled") val cseEnabled: Boolean = false,
    @SerialName("cse_key_b64") val cseKeyB64: String = "",
    val settings: VaultSettings = VaultSettings(),
    val shards: List<ShardConfig> = emptyList()
)

@Serializable
data class IndexEntry(
    val op: String = "upsert", // "upsert" | "update" | "delete"
    val id: String,
    val sha256: String,
    @SerialName("virtual_path") val virtualPath: String,
    @SerialName("shard_id") val shardId: String,
    @SerialName("physical_path") val physicalPath: String,
    @SerialName("size_bytes") val sizeBytes: Long,
    val mtime: Long,
    @SerialName("exif_taken_at") val exifTakenAt: Long? = null,
    @SerialName("mime_type") val mimeType: String = "application/octet-stream",
    val width: Int? = null,
    val height: Int? = null,
    @SerialName("is_encrypted") val isEncrypted: Boolean = false,
    @SerialName("device_id") val deviceId: String = "android",
    @SerialName("updated_at") val updatedAt: Long = System.currentTimeMillis() / 1000L
)

@Serializable
data class SnapshotPayload(
    @SerialName("schema_version") val schemaVersion: Int = 1,
    val revision: Int = 1,
    @SerialName("compacted_at") val compactedAt: Long = 0L,
    val entries: List<IndexEntry> = emptyList()
)

enum class QuotaLevel { OK, WARN_80, CRITICAL_90, FULL }

data class QuotaWarning(
    val shardId: String,
    val level: QuotaLevel,
    val usedPct: Double,
    val message: String
)

class InsufficientPoolCapacityException(message: String) : RuntimeException(message)

class ShardAllocator(private val shards: List<ShardConfig>) {
    fun allocate(incomingBytes: Long): ShardConfig {
        require(incomingBytes >= 0) { "incomingBytes cannot be negative" }
        val candidates = shards
            .filter { !it.readOnly }
            .sortedWith(compareBy({ it.priority }, { it.shardId }))
        return candidates.firstOrNull { it.usedBytes + incomingBytes < it.maxBytes }
            ?: throw InsufficientPoolCapacityException(
                "No writable shard can accept $incomingBytes bytes across ${shards.size} shard(s)"
            )
    }

    fun mirrorShards(): List<ShardConfig> {
        val explicit = shards.filter { it.isMetadataMirror }
            .sortedWith(compareBy({ it.priority }, { it.shardId }))
        if (explicit.isNotEmpty()) return explicit
        return shards.sortedWith(compareBy({ it.priority }, { it.shardId })).take(2)
    }

    fun checkQuotas(): List<QuotaWarning> {
        return shards.sortedWith(compareBy({ it.priority }, { it.shardId })).mapNotNull { s ->
            val pct = s.usagePct()
            when {
                s.usedBytes >= s.maxBytes -> QuotaWarning(s.shardId, QuotaLevel.FULL, pct, "${s.label} reached 100% cap")
                pct >= 90.0 -> QuotaWarning(s.shardId, QuotaLevel.CRITICAL_90, pct, "${s.label} above 90%")
                pct >= 80.0 || pct >= s.warnThresholdPct.toDouble() ->
                    QuotaWarning(s.shardId, QuotaLevel.WARN_80, pct, "${s.label} above 80%")
                else -> null
            }
        }
    }

    fun totalUsedBytes(): Long = shards.sumOf { it.usedBytes }
    fun totalMaxBytes(): Long = shards.sumOf { it.maxBytes }
}

object PoolPaths {
    private val UNSAFE_CHARS = Regex("[^a-zA-Z0-9_-]+")
    private val MULTI_UNDERSCORE = Regex("_+")
    private val SAFE_EXT = Regex("[^a-z0-9]+")

    fun sha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return buildString(digest.size * 2) {
            for (b in digest) append("%02x".format(b.toInt() and 0xFF))
        }
    }

    fun sanitizeFilename(originalName: String): Pair<String, String> {
        val base = originalName.replace('\\', '/').substringAfterLast('/').replace("..", "")
        val dotIdx = base.lastIndexOf('.')
        val stemRaw = if (dotIdx >= 0) base.substring(0, dotIdx) else base
        val extRaw = if (dotIdx >= 0) base.substring(dotIdx + 1) else "bin"
        val stem = UNSAFE_CHARS.replace(stemRaw, "_")
            .let { MULTI_UNDERSCORE.replace(it, "_") }
            .trim('_')
            .take(64)
            .ifEmpty { "media" }
        val ext = SAFE_EXT.replace(extRaw.lowercase(), "").take(10).ifEmpty { "bin" }
        return stem to ext
    }

    private fun resolveYearMonth(exifTakenAt: Long?, mtime: Long): Pair<String, String> {
        val ts = if (exifTakenAt != null && exifTakenAt in 0L..4_102_444_800L) exifTakenAt else mtime.coerceAtLeast(0L)
        val dt = Instant.ofEpochSecond(ts).atZone(ZoneOffset.UTC)
        val year = if (dt.year in 1970..2100) dt.year else 1970
        val month = if (dt.year in 1970..2100) dt.monthValue else 1
        return "%04d".format(year) to "%02d".format(month)
    }

    fun buildVirtualPath(sha256Hex: String, originalName: String, exifTakenAt: Long?, mtime: Long): String {
        val sha16 = sha256Hex.lowercase().take(16)
        val (stem, ext) = sanitizeFilename(originalName)
        val (year, month) = resolveYearMonth(exifTakenAt, mtime)
        return "/$year/$month/${sha16}_${stem}.$ext"
    }

    fun buildPhysicalPath(
        sha256Hex: String,
        originalName: String,
        exifTakenAt: Long?,
        mtime: Long,
        encrypted: Boolean = false
    ): String {
        val sha16 = sha256Hex.lowercase().take(16)
        val bucket = sha16.take(2)
        val (_, ext) = sanitizeFilename(originalName)
        val (year, month) = resolveYearMonth(exifTakenAt, mtime)
        val suffix = if (encrypted) ".$ext.enc" else ".$ext"
        return "blobs/$year/$month/$bucket/$sha16$suffix"
    }

    fun normalizeVirtualPath(path: String): String {
        if (path.isBlank()) return "/"
        val parts = mutableListOf<String>()
        for (part in path.replace('\\', '/').split('/')) {
            if (part.isEmpty() || part == ".") continue
            if (part == "..") throw IllegalArgumentException("Path traversal rejected: $path")
            parts.add(part)
        }
        return "/" + parts.joinToString("/")
    }
}
