package com.hfnas.immich.webdav

import android.util.Base64
import com.hfnas.immich.core.IndexEntry
import com.hfnas.immich.core.PoolPaths
import com.hfnas.immich.crypto.VaultCrypto
import com.hfnas.immich.data.LocalIndexDb
import com.hfnas.immich.data.SecureVaultStore
import com.hfnas.immich.storage.StorageHttp
import io.ktor.http.ContentType
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpMethod
import io.ktor.http.HttpStatusCode
import io.ktor.server.application.call
import io.ktor.server.cio.CIO
import io.ktor.server.engine.EmbeddedServer
import io.ktor.server.engine.embeddedServer
import io.ktor.server.request.httpMethod
import io.ktor.server.request.path
import io.ktor.server.request.receiveChannel
import io.ktor.server.response.header
import io.ktor.server.response.respondBytes
import io.ktor.server.response.respondBytesWriter
import io.ktor.server.response.respondText
import io.ktor.server.routing.route
import io.ktor.server.routing.routing
import io.ktor.utils.io.toByteArray
import io.ktor.utils.io.writeFully
import java.net.URLDecoder
import java.net.URLEncoder
import java.security.MessageDigest
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * Pure Kotlin RFC 4918 WebDAV XML & constant-time auth helpers (directly JVM unit-testable).
 */
object WebDavProtocol {

    val PROPFINDF_METHOD = HttpMethod("PROPFIND")

    fun verifyBasicAuth(authHeader: String?, expectedUser: String, expectedPass: String): Boolean {
        if (expectedUser.isEmpty() && expectedPass.isEmpty()) return true
        if (authHeader.isNullOrBlank() || !authHeader.startsWith("Basic ")) return false
        return try {
            val decoded = Base64.decode(authHeader.removePrefix("Basic ").trim(), Base64.DEFAULT).decodeToString()
            val idx = decoded.indexOf(':')
            if (idx < 0) return false
            val u = decoded.substring(0, idx).encodeToByteArray()
            val p = decoded.substring(idx + 1).encodeToByteArray()
            MessageDigest.isEqual(u, expectedUser.encodeToByteArray()) &&
                MessageDigest.isEqual(p, expectedPass.encodeToByteArray())
        } catch (_: Exception) {
            false
        }
    }

    fun buildPropfindXml(
        requestPath: String,
        depth: String,
        isDir: Boolean,
        fileEntry: IndexEntry?,
        childDirs: List<String>,
        childFiles: List<IndexEntry>
    ): String {
        val norm = PoolPaths.normalizeVirtualPath(URLDecoder.decode(requestPath, "UTF-8"))
        val fmt = DateTimeFormatter.ofPattern("EEE, dd MMM yyyy HH:mm:ss 'GMT'", Locale.US)
        fun httpDate(epochSec: Long): String =
            Instant.ofEpochSecond(epochSec.coerceAtLeast(0L)).atZone(ZoneOffset.UTC).format(fmt)

        fun encodeHref(p: String, dir: Boolean): String {
            val enc = p.split("/").joinToString("/") { URLEncoder.encode(it, "UTF-8").replace("+", "%20") }
            return if (dir && !enc.endsWith("/")) "$enc/" else enc.ifEmpty { "/" }
        }

        fun escapeXml(s: String): String =
            s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        fun appendResponse(sb: StringBuilder, href: String, dir: Boolean, size: Long, mtime: Long, mime: String) {
            sb.append("<D:response><D:href>").append(escapeXml(encodeHref(href, dir))).append("</D:href>")
            sb.append("<D:propstat><D:prop><D:resourcetype>")
            if (dir) sb.append("<D:collection/>")
            sb.append("</D:resourcetype>")
            if (!dir) {
                sb.append("<D:getcontentlength>").append(size).append("</D:getcontentlength>")
                sb.append("<D:getcontenttype>").append(escapeXml(mime)).append("</D:getcontenttype>")
            }
            sb.append("<D:getlastmodified>").append(httpDate(mtime)).append("</D:getlastmodified>")
            sb.append("</D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>")
        }

        val now = System.currentTimeMillis() / 1000L
        return buildString {
            append("""<?xml version="1.0" encoding="utf-8"?>""")
            append("""<D:multistatus xmlns:D="DAV:">""")
            if (isDir) {
                appendResponse(this, norm, true, 0L, now, "")
                if (depth != "0") {
                    val prefix = if (norm == "/") "/" else "$norm/"
                    childDirs.forEach { d -> appendResponse(this, prefix + d, true, 0L, now, "") }
                    childFiles.forEach { f -> appendResponse(this, f.virtualPath, false, f.sizeBytes, f.mtime, f.mimeType) }
                }
            } else if (fileEntry != null) {
                appendResponse(this, fileEntry.virtualPath, false, fileEntry.sizeBytes, fileEntry.mtime, fileEntry.mimeType)
            }
            append("</D:multistatus>")
        }
    }
}

/**
 * Embedded Ktor CIO WebDAV server for Phone-as-NAS mounting into Immich/rclone.
 * Streams responses end-to-end and enforces constant-time Basic Auth.
 */
class KtorWebDavServer(
    private val indexDb: LocalIndexDb,
    private val vaultStore: SecureVaultStore,
    private val port: Int = 8080
) {
    private var server: EmbeddedServer<*, *>? = null

    fun isRunning(): Boolean = server != null

    fun start() {
        if (server != null) return
        server = embeddedServer(CIO, host = "0.0.0.0", port = port) {
            routing {
                route("{...}") {
                    handle {
                        val method = call.request.httpMethod
                        if (method == HttpMethod.Options) {
                            call.response.header("DAV", "1, 2")
                            call.response.header("Allow", "OPTIONS, PROPFIND, HEAD, GET, PUT")
                            call.response.header("MS-Author-Via", "DAV")
                            call.respondText("", status = HttpStatusCode.OK)
                            return@handle
                        }

                        val state = vaultStore.current()
                        if (!WebDavProtocol.verifyBasicAuth(
                                call.request.headers[HttpHeaders.Authorization],
                                state.webdavUser,
                                state.webdavPass
                            )
                        ) {
                            call.response.header(HttpHeaders.WWWAuthenticate, """Basic realm="HF-NAS"""")
                            call.respondText("Unauthorized", status = HttpStatusCode.Unauthorized)
                            return@handle
                        }

                        val path = PoolPaths.normalizeVirtualPath(call.request.path())
                        when (method.value.uppercase(Locale.US)) {
                            "PROPFIND" -> {
                                val depth = call.request.headers["Depth"]?.trim() ?: "1"
                                val isDir = indexDb.isDir(path)
                                val entry = if (isDir) null else indexDb.stat(path)
                                if (!isDir && entry == null) {
                                    call.respondText("Not Found", status = HttpStatusCode.NotFound)
                                    return@handle
                                }
                                val (dirs, files) = if (isDir && depth != "0") indexDb.listDir(path) else emptyList<String>() to emptyList()
                                val xml = WebDavProtocol.buildPropfindXml(path, depth, isDir, entry, dirs, files)
                                call.respondBytes(
                                    xml.encodeToByteArray(),
                                    ContentType.Application.Xml,
                                    HttpStatusCode.MultiStatus
                                )
                            }
                            "HEAD", "GET" -> {
                                val entry = indexDb.stat(path)
                                if (entry == null) {
                                    call.respondText("Not Found", status = HttpStatusCode.NotFound)
                                    return@handle
                                }
                                call.response.header(HttpHeaders.AcceptRanges, "bytes")
                                call.response.header(HttpHeaders.ETag, """"${entry.sha256.take(16)}"""")
                                if (method == HttpMethod.Head) {
                                    call.response.header(HttpHeaders.ContentLength, entry.sizeBytes.toString())
                                    call.respondText("", status = HttpStatusCode.OK)
                                    return@handle
                                }
                                val vault = state.vault
                                val shard = vault?.shards?.firstOrNull { it.shardId == entry.shardId }
                                if (shard == null) {
                                    call.respondText("Shard unavailable", status = HttpStatusCode.ServiceUnavailable)
                                    return@handle
                                }
                                val rangeHeader = call.request.headers[HttpHeaders.Range]
                                var range: LongRange? = null
                                var status = HttpStatusCode.OK
                                if (rangeHeader != null && rangeHeader.startsWith("bytes=")) {
                                    val span = rangeHeader.removePrefix("bytes=").substringBefore(",").trim()
                                    val start = span.substringBefore("-").toLongOrNull() ?: 0L
                                    val end = span.substringAfter("-").toLongOrNull() ?: (entry.sizeBytes - 1L).coerceAtLeast(0L)
                                    range = start..end.coerceAtMost((entry.sizeBytes - 1L).coerceAtLeast(0L))
                                    call.response.header(HttpHeaders.ContentRange, "bytes ${range.first}-${range.last}/${entry.sizeBytes}")
                                    status = HttpStatusCode.PartialContent
                                }
                                val data = if (entry.isEncrypted && vault.cseKeyB64.isNotBlank()) {
                                    val enc = StorageHttp.driverFor(shard).getBytes(entry.physicalPath)
                                    val plain = VaultCrypto.decryptCseBlob(enc, Base64.decode(vault.cseKeyB64, Base64.DEFAULT))
                                    if (range != null) plain.copyOfRange(range.first.toInt(), (range.last.toInt() + 1).coerceAtMost(plain.size))
                                    else plain
                                } else {
                                    StorageHttp.driverFor(shard).getBytes(entry.physicalPath, range)
                                }
                                call.respondBytesWriter(
                                    contentType = ContentType.parse(entry.mimeType),
                                    status = status,
                                    contentLength = data.size.toLong()
                                ) {
                                    writeFully(data)
                                }
                            }
                            "PUT" -> {
                                // Drain incoming stream cleanly and reject writes on read-only virtual NAS
                                call.receiveChannel().toByteArray()
                                call.respondText("Read-only pool mount", status = HttpStatusCode.Forbidden)
                            }
                            else -> call.respondText("Method Not Allowed", status = HttpStatusCode.MethodNotAllowed)
                        }
                    }
                }
            }
        }.start(wait = false)
    }

    fun stop() {
        server?.stop(500, 1000)
        server = null
    }
}
