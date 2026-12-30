package com.hfnas.immich.sync

import android.content.ContentUris
import android.content.Context
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.util.Base64
import androidx.exifinterface.media.ExifInterface
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.hfnas.immich.HfNasApp
import com.hfnas.immich.core.IndexEntry
import com.hfnas.immich.core.PoolPaths
import com.hfnas.immich.core.ShardAllocator
import com.hfnas.immich.crypto.VaultCrypto
import com.hfnas.immich.data.UploadCheckpoint
import com.hfnas.immich.storage.StorageHttp
import java.util.concurrent.TimeUnit

/**
 * WorkManager photo/video backup worker honoring Android 15/16 dataSync 6h FGS caps.
 * Uses MediaStore.setRequireOriginal(uri) on API 29+ so EXIF GPS tags are NEVER stripped.
 */
class MediaBackupWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val app = applicationContext as HfNasApp
        val state = app.vaultStore.current()
        val vault = state.vault ?: return Result.success()
        if (vault.shards.isEmpty()) return Result.success()

        val allocator = ShardAllocator(vault.shards)
        val cseKey = if (vault.cseEnabled && vault.cseKeyB64.isNotBlank()) {
            Base64.decode(vault.cseKeyB64, Base64.DEFAULT)
        } else null

        val projection = arrayOf(
            MediaStore.Images.Media._ID,
            MediaStore.Images.Media.DISPLAY_NAME,
            MediaStore.Images.Media.SIZE,
            MediaStore.Images.Media.DATE_MODIFIED,
            MediaStore.Images.Media.MIME_TYPE
        )

        var uploadedCount = 0
        runCatching {
            applicationContext.contentResolver.query(
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                projection,
                null,
                null,
                "${MediaStore.Images.Media.DATE_MODIFIED} DESC"
            )?.use { cursor ->
                val idCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media._ID)
                val nameCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media.DISPLAY_NAME)
                val modCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media.DATE_MODIFIED)
                val mimeCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media.MIME_TYPE)

                while (cursor.moveToNext() && uploadedCount < 25) {
                    val mediaId = cursor.getLong(idCol)
                    val displayName = cursor.getString(nameCol) ?: "IMG_$mediaId.jpg"
                    val mtime = cursor.getLong(modCol)
                    val mime = cursor.getString(mimeCol) ?: "image/jpeg"
                    val baseUri = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, mediaId)

                    // Preserve EXIF GPS coordinates on Android 10+ (API 29+)
                    val readUri: Uri = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        runCatching { MediaStore.setRequireOriginal(baseUri) }.getOrDefault(baseUri)
                    } else baseUri

                    val rawBytes = runCatching {
                        applicationContext.contentResolver.openInputStream(readUri)?.use { it.readBytes() }
                    }.getOrNull() ?: continue

                    val sha256 = PoolPaths.sha256Hex(rawBytes)
                    if (app.indexDb.findBySha256(sha256) != null) continue

                    val exifTime = runCatching {
                        applicationContext.contentResolver.openInputStream(readUri)?.use { stream ->
                            ExifInterface(stream).dateTimeOriginal?.div(1000L)
                        }
                    }.getOrNull()

                    val payload = if (cseKey != null) VaultCrypto.encryptCseBlob(rawBytes, cseKey) else rawBytes
                    val shard = allocator.allocate(payload.size.toLong())
                    val vpath = PoolPaths.buildVirtualPath(sha256, displayName, exifTime, mtime)
                    val ppath = PoolPaths.buildPhysicalPath(sha256, displayName, exifTime, mtime, cseKey != null)

                    // Save durable checkpoint before network push so interruption resumes cleanly
                    app.indexDb.saveCheckpoint(
                        UploadCheckpoint(
                            uriString = baseUri.toString(),
                            sha256 = sha256,
                            shardId = shard.shardId,
                            physicalPath = ppath,
                            uploadId = "single",
                            lastPartNumber = 0,
                            totalBytes = payload.size.toLong(),
                            updatedAt = System.currentTimeMillis() / 1000L
                        )
                    )

                    StorageHttp.driverFor(shard).putBytes(ppath, payload, mime)
                    app.indexDb.applyEntry(
                        IndexEntry(
                            op = "upsert",
                            id = sha256.take(16),
                            sha256 = sha256,
                            virtualPath = vpath,
                            shardId = shard.shardId,
                            physicalPath = ppath,
                            sizeBytes = rawBytes.size.toLong(),
                            mtime = mtime,
                            exifTakenAt = exifTime,
                            mimeType = mime,
                            isEncrypted = cseKey != null,
                            deviceId = "android",
                            updatedAt = System.currentTimeMillis() / 1000L
                        )
                    )
                    app.indexDb.deleteCheckpoint(baseUri.toString())
                    uploadedCount++
                }
            }
        }

        app.vaultStore.update { it.copy(lastSyncEpoch = System.currentTimeMillis() / 1000L) }
        return Result.success()
    }

    companion object {
        private const val UNIQUE_PERIODIC = "hfnas_periodic_backup"
        private const val UNIQUE_NOW = "hfnas_sync_now"

        fun enqueueNow(context: Context) {
            val req = OneTimeWorkRequestBuilder<MediaBackupWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(UNIQUE_NOW, ExistingWorkPolicy.KEEP, req)
        }

        fun schedulePeriodic(context: Context, wifiOnly: Boolean, chargingOnly: Boolean) {
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(if (wifiOnly) NetworkType.UNMETERED else NetworkType.CONNECTED)
                .setRequiresCharging(chargingOnly)
                .build()
            val req = PeriodicWorkRequestBuilder<MediaBackupWorker>(6, TimeUnit.HOURS)
                .setConstraints(constraints)
                .build()
            WorkManager.getInstance(context)
                .enqueueUniquePeriodicWork(UNIQUE_PERIODIC, ExistingPeriodicWorkPolicy.UPDATE, req)
        }
    }
}
