package com.hfnas.immich.data

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.hfnas.immich.core.IndexEntry
import com.hfnas.immich.core.PoolConstants
import com.hfnas.immich.core.PoolPaths
import com.hfnas.immich.core.SnapshotPayload

data class UploadCheckpoint(
    val uriString: String,
    val sha256: String,
    val shardId: String,
    val physicalPath: String,
    val uploadId: String,
    val lastPartNumber: Int,
    val totalBytes: Long,
    val updatedAt: Long
)

/**
 * Strictly local, disposable WAL-mode SQLite index + resumable upload chunk checkpoint store.
 * Never uploaded to Hugging Face and never stores raw media blobs.
 */
class LocalIndexDb(context: Context, dbName: String = "hfnas_index.db") :
    SQLiteOpenHelper(context, dbName, null, 1) {

    override fun onConfigure(db: SQLiteDatabase) {
        super.onConfigure(db)
        db.enableWriteAheadLogging()
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """.trimIndent()
        )
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id TEXT PRIMARY KEY,
                sha256 TEXT NOT NULL,
                virtual_path TEXT NOT NULL UNIQUE,
                parent_dir TEXT NOT NULL,
                name TEXT NOT NULL,
                shard_id TEXT NOT NULL,
                physical_path TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                mtime INTEGER NOT NULL,
                exif_taken_at INTEGER,
                mime_type TEXT NOT NULL,
                width INTEGER,
                height INTEGER,
                is_encrypted INTEGER NOT NULL DEFAULT 0,
                device_id TEXT NOT NULL DEFAULT '',
                updated_at INTEGER NOT NULL,
                deleted INTEGER NOT NULL DEFAULT 0
            )
            """.trimIndent()
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_parent ON entries(parent_dir, deleted)")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_sha256 ON entries(sha256, deleted)")
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS applied_deltas (
                filename TEXT PRIMARY KEY,
                applied_at INTEGER NOT NULL
            )
            """.trimIndent()
        )
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS upload_checkpoints (
                uri_string TEXT PRIMARY KEY,
                sha256 TEXT NOT NULL,
                shard_id TEXT NOT NULL,
                physical_path TEXT NOT NULL,
                upload_id TEXT NOT NULL,
                last_part_number INTEGER NOT NULL,
                total_bytes INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    private fun splitParentName(vpath: String): Pair<String, String> {
        val norm = PoolPaths.normalizeVirtualPath(vpath)
        if (norm == "/") return "/" to ""
        val idx = norm.lastIndexOf('/')
        val parent = if (idx <= 0) "/" else norm.substring(0, idx)
        val name = norm.substring(idx + 1)
        return parent to name
    }

    private fun shouldReplace(
        existingUpdatedAt: Long,
        existingDeviceId: String,
        existingDeleted: Boolean,
        incoming: IndexEntry
    ): Boolean {
        val incomingDeleted = incoming.op == "delete"
        if (incoming.updatedAt != existingUpdatedAt) return incoming.updatedAt > existingUpdatedAt
        if (incoming.deviceId != existingDeviceId) return incoming.deviceId > existingDeviceId
        if (incomingDeleted != existingDeleted) return incomingDeleted
        return false
    }

    @Synchronized
    fun applyEntry(entry: IndexEntry): Boolean {
        val db = writableDatabase
        val vpath = PoolPaths.normalizeVirtualPath(entry.virtualPath)
        val (parentDir, name) = splitParentName(vpath)
        val deleted = if (entry.op == "delete") 1 else 0
        db.rawQuery(
            "SELECT updated_at, device_id, deleted FROM entries WHERE id = ? OR virtual_path = ? LIMIT 1",
            arrayOf(entry.id, vpath)
        ).use { c ->
            if (c.moveToFirst()) {
                val replace = shouldReplace(c.getLong(0), c.getString(1), c.getInt(2) != 0, entry)
                if (!replace) return false
                db.delete("entries", "id = ? OR virtual_path = ?", arrayOf(entry.id, vpath))
            }
        }
        val cv = ContentValues().apply {
            put("id", entry.id)
            put("sha256", entry.sha256)
            put("virtual_path", vpath)
            put("parent_dir", parentDir)
            put("name", name)
            put("shard_id", entry.shardId)
            put("physical_path", entry.physicalPath)
            put("size_bytes", entry.sizeBytes)
            put("mtime", entry.mtime)
            if (entry.exifTakenAt != null) put("exif_taken_at", entry.exifTakenAt) else putNull("exif_taken_at")
            put("mime_type", entry.mimeType)
            if (entry.width != null) put("width", entry.width) else putNull("width")
            if (entry.height != null) put("height", entry.height) else putNull("height")
            put("is_encrypted", if (entry.isEncrypted) 1 else 0)
            put("device_id", entry.deviceId)
            put("updated_at", entry.updatedAt)
            put("deleted", deleted)
        }
        db.insertWithOnConflict("entries", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        return true
    }

    @Synchronized
    fun replaceFromSnapshot(snapshot: SnapshotPayload): Int {
        val db = writableDatabase
        db.beginTransaction()
        return try {
            db.delete("entries", null, null)
            db.delete("applied_deltas", null, null)
            snapshot.entries.forEach { applyEntry(it) }
            val cv = ContentValues().apply {
                put("key", "revision")
                put("value", snapshot.revision.toString())
            }
            db.insertWithOnConflict("meta", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
            db.setTransactionSuccessful()
            snapshot.entries.size
        } finally {
            db.endTransaction()
        }
    }

    @Synchronized
    fun stat(virtualPath: String): IndexEntry? {
        val norm = PoolPaths.normalizeVirtualPath(virtualPath)
        readableDatabase.rawQuery(
            "SELECT * FROM entries WHERE virtual_path = ? AND deleted = 0 LIMIT 1",
            arrayOf(norm)
        ).use { c ->
            return if (c.moveToFirst()) readEntry(c) else null
        }
    }

    @Synchronized
    fun isDir(virtualPath: String): Boolean {
        val norm = PoolPaths.normalizeVirtualPath(virtualPath)
        if (norm == "/") return true
        val prefix = "$norm/%"
        readableDatabase.rawQuery(
            "SELECT 1 FROM entries WHERE deleted = 0 AND (parent_dir = ? OR virtual_path LIKE ?) LIMIT 1",
            arrayOf(norm, prefix)
        ).use { c ->
            return c.moveToFirst()
        }
    }

    @Synchronized
    fun listDir(virtualPath: String): Pair<List<String>, List<IndexEntry>> {
        val norm = PoolPaths.normalizeVirtualPath(virtualPath)
        val prefix = if (norm == "/") "/" else "$norm/"
        val dirs = sortedSetOf<String>()
        val files = mutableListOf<IndexEntry>()
        readableDatabase.rawQuery(
            "SELECT * FROM entries WHERE deleted = 0 AND virtual_path LIKE ? ORDER BY name ASC",
            arrayOf("$prefix%")
        ).use { c ->
            while (c.moveToNext()) {
                val entry = readEntry(c)
                val rel = entry.virtualPath.removePrefix(prefix)
                if (rel.contains('/')) {
                    dirs.add(rel.substringBefore('/'))
                } else {
                    files.add(entry)
                }
            }
        }
        return dirs.toList() to files
    }

    @Synchronized
    fun searchEntries(query: String, limit: Int = 200): List<IndexEntry> {
        val result = mutableListOf<IndexEntry>()
        val sql = if (query.isBlank()) {
            "SELECT * FROM entries WHERE deleted = 0 ORDER BY mtime DESC LIMIT ?"
        } else {
            "SELECT * FROM entries WHERE deleted = 0 AND virtual_path LIKE ? ORDER BY mtime DESC LIMIT ?"
        }
        val args = if (query.isBlank()) arrayOf(limit.toString()) else arrayOf("%$query%", limit.toString())
        readableDatabase.rawQuery(sql, args).use { c ->
            while (c.moveToNext()) result.add(readEntry(c))
        }
        return result
    }

    @Synchronized
    fun findBySha256(sha256: String): IndexEntry? {
        readableDatabase.rawQuery(
            "SELECT * FROM entries WHERE sha256 = ? AND deleted = 0 LIMIT 1",
            arrayOf(sha256.lowercase())
        ).use { c ->
            return if (c.moveToFirst()) readEntry(c) else null
        }
    }

    @Synchronized
    fun countFiles(): Int {
        readableDatabase.rawQuery("SELECT COUNT(*) FROM entries WHERE deleted = 0", null).use { c ->
            return if (c.moveToFirst()) c.getInt(0) else 0
        }
    }

    @Synchronized
    fun usageByShard(): Map<String, Long> {
        val map = mutableMapOf<String, Long>()
        readableDatabase.rawQuery(
            "SELECT shard_id, SUM(size_bytes) FROM entries WHERE deleted = 0 GROUP BY shard_id",
            null
        ).use { c ->
            while (c.moveToNext()) map[c.getString(0)] = c.getLong(1)
        }
        return map
    }

    @Synchronized
    fun buildSnapshot(): SnapshotPayload {
        val entries = mutableListOf<IndexEntry>()
        readableDatabase.rawQuery("SELECT * FROM entries ORDER BY virtual_path ASC", null).use { c ->
            while (c.moveToNext()) entries.add(readEntry(c))
        }
        val nextRev = getRevision() + 1
        setMeta("revision", nextRev.toString())
        return SnapshotPayload(
            revision = nextRev,
            compactedAt = System.currentTimeMillis() / 1000L,
            entries = entries
        )
    }

    @Synchronized
    fun getRevision(): Int {
        readableDatabase.rawQuery("SELECT value FROM meta WHERE key = 'revision' LIMIT 1", null).use { c ->
            return if (c.moveToFirst()) c.getString(0).toIntOrNull() ?: 0 else 0
        }
    }

    @Synchronized
    fun setMeta(key: String, value: String) {
        val cv = ContentValues().apply {
            put("key", key)
            put("value", value)
        }
        writableDatabase.insertWithOnConflict("meta", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    @Synchronized
    fun needsCompaction(): Boolean {
        readableDatabase.rawQuery("SELECT COUNT(*) FROM applied_deltas", null).use { c ->
            return c.moveToFirst() && c.getInt(0) > PoolConstants.COMPACTION_THRESHOLD
        }
    }

    @Synchronized
    fun saveCheckpoint(cp: UploadCheckpoint) {
        val cv = ContentValues().apply {
            put("uri_string", cp.uriString)
            put("sha256", cp.sha256)
            put("shard_id", cp.shardId)
            put("physical_path", cp.physicalPath)
            put("upload_id", cp.uploadId)
            put("last_part_number", cp.lastPartNumber)
            put("total_bytes", cp.totalBytes)
            put("updated_at", cp.updatedAt)
        }
        writableDatabase.insertWithOnConflict("upload_checkpoints", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    @Synchronized
    fun getCheckpoint(uriString: String): UploadCheckpoint? {
        readableDatabase.rawQuery(
            "SELECT * FROM upload_checkpoints WHERE uri_string = ? LIMIT 1",
            arrayOf(uriString)
        ).use { c ->
            if (!c.moveToFirst()) return null
            return UploadCheckpoint(
                uriString = c.getString(0),
                sha256 = c.getString(1),
                shardId = c.getString(2),
                physicalPath = c.getString(3),
                uploadId = c.getString(4),
                lastPartNumber = c.getInt(5),
                totalBytes = c.getLong(6),
                updatedAt = c.getLong(7)
            )
        }
    }

    @Synchronized
    fun deleteCheckpoint(uriString: String) {
        writableDatabase.delete("upload_checkpoints", "uri_string = ?", arrayOf(uriString))
    }

    private fun readEntry(c: Cursor): IndexEntry {
        val exifIdx = c.getColumnIndexOrThrow("exif_taken_at")
        val wIdx = c.getColumnIndexOrThrow("width")
        val hIdx = c.getColumnIndexOrThrow("height")
        return IndexEntry(
            op = if (c.getInt(c.getColumnIndexOrThrow("deleted")) != 0) "delete" else "upsert",
            id = c.getString(c.getColumnIndexOrThrow("id")),
            sha256 = c.getString(c.getColumnIndexOrThrow("sha256")),
            virtualPath = c.getString(c.getColumnIndexOrThrow("virtual_path")),
            shardId = c.getString(c.getColumnIndexOrThrow("shard_id")),
            physicalPath = c.getString(c.getColumnIndexOrThrow("physical_path")),
            sizeBytes = c.getLong(c.getColumnIndexOrThrow("size_bytes")),
            mtime = c.getLong(c.getColumnIndexOrThrow("mtime")),
            exifTakenAt = if (c.isNull(exifIdx)) null else c.getLong(exifIdx),
            mimeType = c.getString(c.getColumnIndexOrThrow("mime_type")),
            width = if (c.isNull(wIdx)) null else c.getInt(wIdx),
            height = if (c.isNull(hIdx)) null else c.getInt(hIdx),
            isEncrypted = c.getInt(c.getColumnIndexOrThrow("is_encrypted")) != 0,
            deviceId = c.getString(c.getColumnIndexOrThrow("device_id")),
            updatedAt = c.getLong(c.getColumnIndexOrThrow("updated_at"))
        )
    }
}
