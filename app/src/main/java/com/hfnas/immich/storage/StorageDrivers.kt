package com.hfnas.immich.storage

import android.util.Base64
import com.hfnas.immich.core.ShardConfig
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.withPermit
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.xmlpull.v1.XmlPullParser
import org.xmlpull.v1.XmlPullParserFactory
import java.io.ByteArrayInputStream
import java.net.URLEncoder
import java.security.MessageDigest
import java.time.ZoneOffset
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.concurrent.TimeUnit
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

data class RemoteObject(val key: String, val size: Long, val etag: String = "")

class ObjectNotFoundException(key: String) : RuntimeException("Object not found: $key")
class UpstreamUnavailableException(message: String, cause: Throwable? = null) : RuntimeException(message, cause)

interface StorageDriver {
    val shard: ShardConfig
    suspend fun listPrefix(prefix: String = "", delimiter: String = "/"): Pair<List<RemoteObject>, List<String>>
    suspend fun getBytes(key: String, range: LongRange? = null): ByteArray
    suspend fun headObject(key: String): RemoteObject?
    suspend fun putBytes(key: String, data: ByteArray, contentType: String = "application/octet-stream")
    suspend fun deleteObject(key: String)
    suspend fun verifySentinel(): Boolean = headObject(".immich-library-check")?.let { it.size > 0 } ?: false
}

object StorageHttp {
    val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(120, TimeUnit.SECONDS)
            .writeTimeout(120, TimeUnit.SECONDS)
            .build()
    }

    fun driverFor(shard: ShardConfig, rateLimiter: AdaptiveRateLimiter = AdaptiveRateLimiter()): StorageDriver =
        if (shard.backend == "hf_dataset") HfDatasetDriver(shard, rateLimiter)
        else HfBucketDriver(shard, rateLimiter)
}

/**
 * Primary S3-compatible driver for Hugging Face Storage Buckets.
 * Strictly emits ListObjectsV2 (?list-type=2&delimiter=/) and supports Range + Multipart.
 */
class HfBucketDriver(
    override val shard: ShardConfig,
    private val rateLimiter: AdaptiveRateLimiter = AdaptiveRateLimiter(),
    private val client: OkHttpClient = StorageHttp.client
) : StorageDriver {

    private val endpoint = shard.s3Endpoint.ifBlank { "https://s3.hf.co" }.trimEnd('/')
    private val namespace = shard.repoId.substringBefore('/', "")
    private val bucket = shard.repoId.substringAfter('/', shard.repoId)

    private fun buildUrl(key: String, query: List<Pair<String, String>> = emptyList()): String {
        val clean = key.trimStart('/')
        val path = if (clean.isEmpty()) "/$namespace/$bucket" else "/$namespace/$bucket/$clean"
        val qs = if (query.isEmpty()) "" else "?" + query.sortedBy { it.first }
            .joinToString("&") { "${encode(it.first)}=${encode(it.second)}" }
        return "$endpoint$path$qs"
    }

    private fun encode(s: String): String = URLEncoder.encode(s, "UTF-8").replace("+", "%20")

    private fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 0xFF) }

    private fun hmac(key: ByteArray, data: String): ByteArray {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(key, "HmacSHA256"))
        return mac.doFinal(data.encodeToByteArray())
    }

    private fun signHeaders(
        method: String,
        url: String,
        payload: ByteArray,
        extra: Map<String, String> = emptyMap()
    ): Map<String, String> {
        val now = ZonedDateTime.now(ZoneOffset.UTC)
        val amzDate = DateTimeFormatter.ofPattern("yyyyMMdd'T'HHmmss'Z'").format(now)
        val dateStamp = DateTimeFormatter.ofPattern("yyyyMMdd").format(now)
        val payloadHash = sha256Hex(payload)
        val parsed = java.net.URI(url)
        val host = parsed.rawAuthority
        val all = sortedMapOf(
            "host" to host,
            "x-amz-content-sha256" to payloadHash,
            "x-amz-date" to amzDate
        )
        extra.forEach { (k, v) -> all[k.lowercase()] = v.trim() }
        val canonicalHeaders = all.entries.joinToString("") { "${it.key}:${it.value}\n" }
        val signedHeaders = all.keys.joinToString(";")
        val canonicalQuery = (parsed.rawQuery ?: "")
            .split("&").filter { it.isNotEmpty() }.sorted().joinToString("&")
        val canonicalReq = "$method\n${parsed.rawPath.ifEmpty { "/" }}\n$canonicalQuery\n$canonicalHeaders\n$signedHeaders\n$payloadHash"
        val region = shard.region.ifBlank { "us" }
        val scope = "$dateStamp/$region/s3/aws4_request"
        val sts = "AWS4-HMAC-SHA256\n$amzDate\n$scope\n${sha256Hex(canonicalReq.encodeToByteArray())}"
        val kDate = hmac("AWS4${shard.s3SecretKey}".encodeToByteArray(), dateStamp)
        val kRegion = hmac(kDate, region)
        val kService = hmac(kRegion, "s3")
        val kSigning = hmac(kService, "aws4_request")
        val sig = hmac(kSigning, sts).joinToString("") { "%02x".format(it.toInt() and 0xFF) }
        val out = all.toMutableMap()
        out["Authorization"] = "AWS4-HMAC-SHA256 Credential=${shard.s3AccessKey}/$scope, SignedHeaders=$signedHeaders, Signature=$sig"
        if (shard.hfToken.isNotBlank()) out["X-HF-Token"] = shard.hfToken
        return out
    }

    private suspend fun executeWithRetry(
        method: String,
        url: String,
        bodyBytes: ByteArray = ByteArray(0),
        extra: Map<String, String> = emptyMap(),
        contentType: String = "application/octet-stream"
    ): Triple<Int, okhttp3.Headers, ByteArray> = rateLimiter.semaphore.withPermit {
        var lastErr: Throwable? = null
        repeat(5) { attempt ->
            try {
                val signed = signHeaders(method, url, bodyBytes, extra)
                val rb = Request.Builder().url(url)
                signed.forEach { (k, v) -> if (!k.equals("host", true)) rb.header(k, v) }
                val reqBody = if (method == "PUT" || method == "POST") {
                    bodyBytes.toRequestBody(contentType.toMediaType())
                } else null
                rb.method(method, reqBody)
                client.newCall(rb.build()).execute().use { resp ->
                    rateLimiter.update(resp.headers)
                    val code = resp.code
                    val data = resp.body?.bytes() ?: ByteArray(0)
                    if (code == 429 || code in listOf(500, 502, 503, 504)) {
                        if (attempt < 4) {
                            delay(rateLimiter.backoffMillis(attempt, resp.headers))
                            return@repeat
                        }
                        throw UpstreamUnavailableException("S3 HTTP $code on $method $url")
                    }
                    return Triple(code, resp.headers, data)
                }
            } catch (e: UpstreamUnavailableException) {
                throw e
            } catch (e: Exception) {
                lastErr = e
                if (attempt < 4) delay(rateLimiter.backoffMillis(attempt))
            }
        }
        throw UpstreamUnavailableException("S3 request failed: $url", lastErr)
    }

    override suspend fun listPrefix(prefix: String, delimiter: String): Pair<List<RemoteObject>, List<String>> {
        val objects = mutableListOf<RemoteObject>()
        val prefixes = mutableListOf<String>()
        var token: String? = null
        do {
            val q = mutableListOf("list-type" to "2", "delimiter" to delimiter, "max-keys" to "1000")
            if (prefix.isNotEmpty()) q.add("prefix" to prefix)
            if (token != null) q.add("continuation-token" to token!!)
            val (code, _, body) = executeWithRetry("GET", buildUrl("", q))
            if (code == 404) return emptyList<RemoteObject>() to emptyList()
            if (code >= 400) throw UpstreamUnavailableException("ListObjectsV2 failed HTTP $code")
            val (objs, prefs, next) = parseListObjectsV2Xml(body)
            objects.addAll(objs)
            prefixes.addAll(prefs)
            token = next
        } while (token != null)
        return objects to prefixes
    }

    override suspend fun getBytes(key: String, range: LongRange?): ByteArray {
        val extra = if (range != null) mapOf("Range" to "bytes=${range.first}-${range.last}") else emptyMap()
        val (code, _, body) = executeWithRetry("GET", buildUrl(key), extra = extra)
        if (code == 404) throw ObjectNotFoundException(key)
        if (code != 200 && code != 206) throw UpstreamUnavailableException("GET $key HTTP $code")
        return body
    }

    override suspend fun headObject(key: String): RemoteObject? {
        val (code, headers, _) = executeWithRetry("HEAD", buildUrl(key))
        if (code == 404) return null
        if (code >= 400) throw UpstreamUnavailableException("HEAD $key HTTP $code")
        return RemoteObject(
            key = key,
            size = headers["Content-Length"]?.toLongOrNull() ?: 0L,
            etag = headers["ETag"]?.trim('"').orEmpty()
        )
    }

    override suspend fun putBytes(key: String, data: ByteArray, contentType: String) {
        val (code, _, _) = executeWithRetry(
            "PUT",
            buildUrl(key),
            bodyBytes = data,
            extra = mapOf("Content-Type" to contentType),
            contentType = contentType
        )
        if (code !in listOf(200, 201, 204)) throw UpstreamUnavailableException("PUT $key HTTP $code")
    }

    override suspend fun deleteObject(key: String) {
        val (code, _, _) = executeWithRetry("DELETE", buildUrl(key))
        if (code !in listOf(200, 204, 404)) throw UpstreamUnavailableException("DELETE $key HTTP $code")
    }

    private fun parseListObjectsV2Xml(xmlBytes: ByteArray): Triple<List<RemoteObject>, List<String>, String?> {
        val objects = mutableListOf<RemoteObject>()
        val prefixes = mutableListOf<String>()
        var truncated = false
        var nextToken: String? = null
        val factory = XmlPullParserFactory.newInstance().apply { isNamespaceAware = true }
        val parser = factory.newPullParser()
        parser.setInput(ByteArrayInputStream(xmlBytes), "UTF-8")

        var event = parser.eventType
        var currentKey = ""
        var currentSize = 0L
        var currentEtag = ""
        var inContents = false
        var inCommonPrefix = false
        var currentTag = ""

        while (event != XmlPullParser.END_DOCUMENT) {
            when (event) {
                XmlPullParser.START_TAG -> {
                    currentTag = parser.name
                    if (currentTag == "Contents") { inContents = true; currentKey = ""; currentSize = 0L; currentEtag = "" }
                    if (currentTag == "CommonPrefixes") inCommonPrefix = true
                }
                XmlPullParser.TEXT -> {
                    val t = parser.text.orEmpty()
                    when {
                        inContents && currentTag == "Key" -> currentKey += t
                        inContents && currentTag == "Size" -> currentSize = t.trim().toLongOrNull() ?: 0L
                        inContents && currentTag == "ETag" -> currentEtag += t.trim('"')
                        inCommonPrefix && currentTag == "Prefix" -> if (t.isNotBlank()) prefixes.add(t)
                        currentTag == "IsTruncated" -> truncated = t.trim().equals("true", true)
                        currentTag == "NextContinuationToken" -> if (t.isNotBlank()) nextToken = t.trim()
                    }
                }
                XmlPullParser.END_TAG -> {
                    if (parser.name == "Contents" && inContents && currentKey.isNotEmpty()) {
                        objects.add(RemoteObject(currentKey, currentSize, currentEtag))
                        inContents = false
                    }
                    if (parser.name == "CommonPrefixes") inCommonPrefix = false
                    currentTag = ""
                }
            }
            event = parser.next()
        }
        return Triple(objects, prefixes, if (truncated) nextToken else null)
    }
}

/**
 * Fallback driver backed by private Hugging Face Dataset repositories via Hub REST API.
 */
class HfDatasetDriver(
    override val shard: ShardConfig,
    private val rateLimiter: AdaptiveRateLimiter = AdaptiveRateLimiter(),
    private val client: OkHttpClient = StorageHttp.client
) : StorageDriver {

    @Volatile private var xetWriteToken: String? = null
    private val hub = "https://huggingface.co"
    private val json = Json { ignoreUnknownKeys = true }

    private fun reqBuilder(url: String): Request.Builder {
        val b = Request.Builder().url(url).header("Authorization", "Bearer ${shard.hfToken}")
        xetWriteToken?.let { b.header("x-xet-write-token", it) }
        return b
    }

    override suspend fun listPrefix(prefix: String, delimiter: String): Pair<List<RemoteObject>, List<String>> =
        rateLimiter.semaphore.withPermit {
            val encoded = prefix.trim('/').split('/').filter { it.isNotEmpty() }
                .joinToString("/") { URLEncoder.encode(it, "UTF-8") }
            val url = if (encoded.isEmpty()) "$hub/api/datasets/${shard.repoId}/tree/main"
            else "$hub/api/datasets/${shard.repoId}/tree/main/$encoded"
            client.newCall(reqBuilder(url).get().build()).execute().use { resp ->
                rateLimiter.update(resp.headers)
                if (resp.code == 404) return emptyList<RemoteObject>() to emptyList()
                if (!resp.isSuccessful) throw UpstreamUnavailableException("Dataset tree HTTP ${resp.code}")
                val arr = json.parseToJsonElement(resp.body?.string().orEmpty()).jsonArray
                val objs = mutableListOf<RemoteObject>()
                val prefs = mutableListOf<String>()
                arr.forEach { el ->
                    val o = el.jsonObject
                    val type = o["type"]?.jsonPrimitive?.content.orEmpty()
                    val path = o["path"]?.jsonPrimitive?.content.orEmpty()
                    if (type == "directory") prefs.add("${path.trimEnd('/')}/")
                    else if (type == "file") objs.add(
                        RemoteObject(path, o["size"]?.jsonPrimitive?.longOrNull ?: 0L, o["oid"]?.jsonPrimitive?.content.orEmpty())
                    )
                }
                objs to prefs
            }
        }

    override suspend fun getBytes(key: String, range: LongRange?): ByteArray = rateLimiter.semaphore.withPermit {
        val encoded = key.trimStart('/').split('/').joinToString("/") { URLEncoder.encode(it, "UTF-8") }
        val rb = reqBuilder("$hub/datasets/${shard.repoId}/resolve/main/$encoded").get()
        if (range != null) rb.header("Range", "bytes=${range.first}-${range.last}")
        client.newCall(rb.build()).execute().use { resp ->
            rateLimiter.update(resp.headers)
            if (resp.code == 404) throw ObjectNotFoundException(key)
            if (resp.code != 200 && resp.code != 206) throw UpstreamUnavailableException("Dataset GET $key HTTP ${resp.code}")
            resp.body?.bytes() ?: ByteArray(0)
        }
    }

    override suspend fun headObject(key: String): RemoteObject? = rateLimiter.semaphore.withPermit {
        val encoded = key.trimStart('/').split('/').joinToString("/") { URLEncoder.encode(it, "UTF-8") }
        client.newCall(reqBuilder("$hub/datasets/${shard.repoId}/resolve/main/$encoded").head().build()).execute().use { resp ->
            rateLimiter.update(resp.headers)
            if (resp.code == 404) return null
            if (!resp.isSuccessful) throw UpstreamUnavailableException("Dataset HEAD $key HTTP ${resp.code}")
            RemoteObject(key, resp.header("Content-Length")?.toLongOrNull() ?: 0L, resp.header("ETag")?.trim('"').orEmpty())
        }
    }

    override suspend fun putBytes(key: String, data: ByteArray, contentType: String) {
        val clean = key.trimStart('/')
        repeat(2) { attempt ->
            val preJson = buildJsonObject {
                put("files", buildJsonArray {
                    addJsonObject {
                        put("path", clean)
                        put("size", data.size)
                        put("sample", Base64.encodeToString(data.copyOf(minOf(512, data.size)), Base64.NO_WRAP))
                    }
                })
            }.toString()
            val preUrl = "$hub/api/datasets/${shard.repoId}/preupload/main"
            val stale = client.newCall(
                reqBuilder(preUrl).post(preJson.toRequestBody("application/json".toMediaType())).build()
            ).execute().use { r ->
                rateLimiter.update(r.headers)
                r.header("x-xet-write-token")?.let { xetWriteToken = it }
                if (r.code == 400 && attempt == 0) true
                else if (!r.isSuccessful) throw UpstreamUnavailableException("preupload HTTP ${r.code}")
                else false
            }
            if (stale) { xetWriteToken = null; return@repeat }

            val oid = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it.toInt() and 0xFF) }
            val ndjson = buildString {
                append("""{"key":"header","value":{"summary":"hfnas upload"}}""").append('\n')
                append("""{"key":"file","value":{"path":"$clean","content":"${Base64.encodeToString(data, Base64.NO_WRAP)}","encoding":"base64","oid":"$oid"}}""").append('\n')
            }
            val commitUrl = "$hub/api/datasets/${shard.repoId}/commit/main"
            val commitStale = client.newCall(
                reqBuilder(commitUrl).post(ndjson.toRequestBody("application/x-ndjson".toMediaType())).build()
            ).execute().use { r ->
                rateLimiter.update(r.headers)
                if (r.code == 400 && attempt == 0) true
                else if (!r.isSuccessful) throw UpstreamUnavailableException("commit HTTP ${r.code}")
                else false
            }
            if (commitStale) { xetWriteToken = null; return@repeat }
            return
        }
    }

    override suspend fun deleteObject(key: String) {
        val clean = key.trimStart('/')
        val ndjson = buildString {
            append("""{"key":"header","value":{"summary":"hfnas delete"}}""").append('\n')
            append("""{"key":"deletedFile","value":{"path":"$clean"}}""").append('\n')
        }
        client.newCall(
            reqBuilder("$hub/api/datasets/${shard.repoId}/commit/main")
                .post(ndjson.toRequestBody("application/x-ndjson".toMediaType()))
                .build()
        ).execute().use { r ->
            if (!r.isSuccessful && r.code != 404) throw UpstreamUnavailableException("Dataset DELETE HTTP ${r.code}")
        }
    }
}
