"""Local WAL-mode SQLite index with deterministic LWW delta merging and auto-compaction."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from . import COMPACTION_THRESHOLD
from .models import IndexEntry, normalize_virtual_path

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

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
);

CREATE INDEX IF NOT EXISTS idx_entries_parent ON entries(parent_dir, deleted);
CREATE INDEX IF NOT EXISTS idx_entries_sha256 ON entries(sha256, deleted);
CREATE INDEX IF NOT EXISTS idx_entries_shard ON entries(shard_id, deleted);

CREATE TABLE IF NOT EXISTS applied_deltas (
    filename TEXT PRIMARY KEY,
    applied_at INTEGER NOT NULL
);
"""


def _split_parent_name(vpath: str) -> tuple[str, str]:
    norm = normalize_virtual_path(vpath)
    if norm == "/":
        return "/", ""
    parent, name = norm.rsplit("/", 1)
    return (parent if parent else "/"), name


def should_replace(existing_updated_at: int, existing_device_id: str, existing_deleted: bool, incoming: IndexEntry) -> bool:
    """Deterministic LWW merge rule from spec §5."""
    incoming_deleted = incoming.op == "delete"
    if incoming.updated_at != existing_updated_at:
        return incoming.updated_at > existing_updated_at
    if incoming.device_id != existing_device_id:
        return incoming.device_id > existing_device_id
    if incoming_deleted != existing_deleted:
        return incoming_deleted
    return False


class LocalIndexDB:
    """Disposable local SQLite database answering readdir/stat/PROPFIND in milliseconds."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.executescript(_SCHEMA_SQL)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            self._conn.commit()

    def health_check(self) -> bool:
        try:
            with self._lock:
                row = self._conn.execute("PRAGMA quick_check;").fetchone()
                return bool(row and row[0] == "ok")
        except sqlite3.Error:
            return False

    def apply_entry(self, entry: IndexEntry) -> bool:
        """Apply a single delta/snapshot entry using deterministic LWW. Returns True if applied."""
        vpath = normalize_virtual_path(entry.virtual_path)
        parent_dir, name = _split_parent_name(vpath)
        deleted = 1 if entry.op == "delete" else 0
        with self._lock:
            row = self._conn.execute(
                "SELECT updated_at, device_id, deleted FROM entries WHERE id = ? OR virtual_path = ? LIMIT 1",
                (entry.id, vpath),
            ).fetchone()
            if row is not None:
                if not should_replace(
                    int(row["updated_at"]),
                    str(row["device_id"]),
                    bool(row["deleted"]),
                    entry,
                ):
                    return False
                self._conn.execute("DELETE FROM entries WHERE id = ? OR virtual_path = ?", (entry.id, vpath))
            self._conn.execute(
                """
                INSERT INTO entries (
                    id, sha256, virtual_path, parent_dir, name, shard_id, physical_path,
                    size_bytes, mtime, exif_taken_at, mime_type, width, height,
                    is_encrypted, device_id, updated_at, deleted
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.id,
                    entry.sha256,
                    vpath,
                    parent_dir,
                    name,
                    entry.shard_id,
                    entry.physical_path,
                    entry.size_bytes,
                    entry.mtime,
                    entry.exif_taken_at,
                    entry.mime_type,
                    entry.width,
                    entry.height,
                    1 if entry.is_encrypted else 0,
                    entry.device_id,
                    entry.updated_at,
                    deleted,
                ),
            )
            self._conn.commit()
            return True

    def apply_delta_file(self, filename: str, lines: Iterable[str]) -> int:
        with self._lock:
            seen = self._conn.execute("SELECT 1 FROM applied_deltas WHERE filename = ?", (filename,)).fetchone()
            if seen:
                return 0
        count = 0
        for raw in lines:
            text = raw.strip()
            if not text:
                continue
            entry = IndexEntry.from_dict(json.loads(text))
            if self.apply_entry(entry):
                count += 1
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO applied_deltas(filename, applied_at) VALUES (?, ?)",
                (filename, int(time.time())),
            )
            self._conn.commit()
        return count

    def list_applied_deltas(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute("SELECT filename FROM applied_deltas ORDER BY filename ASC").fetchall()
            return [str(r["filename"]) for r in rows]

    def needs_compaction(self, threshold: int = COMPACTION_THRESHOLD) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM applied_deltas").fetchone()
            return int(row["c"]) > threshold

    def clear_applied_deltas(self, filenames: Iterable[str]) -> None:
        with self._lock:
            self._conn.executemany("DELETE FROM applied_deltas WHERE filename = ?", [(f,) for f in filenames])
            self._conn.commit()

    def replace_from_snapshot(self, snapshot: dict[str, Any]) -> int:
        entries = [IndexEntry.from_dict(item) for item in (snapshot.get("entries") or [])]
        with self._lock:
            self._conn.execute("DELETE FROM entries")
            self._conn.execute("DELETE FROM applied_deltas")
            self._conn.commit()
        for e in entries:
            self.apply_entry(e)
        self.set_meta("revision", str(int(snapshot.get("revision", 1))))
        return len(entries)

    def build_snapshot(self, purge_tombstones_older_than_days: int = 30) -> dict[str, Any]:
        cutoff = int(time.time()) - purge_tombstones_older_than_days * 86400
        with self._lock:
            rows = self._conn.execute("SELECT * FROM entries ORDER BY virtual_path ASC").fetchall()
        entries: list[dict[str, Any]] = []
        for r in rows:
            if r["deleted"] and int(r["updated_at"]) < cutoff:
                continue
            entries.append(self._row_to_entry(r).to_dict())
        rev = int(self.get_meta("revision", "0")) + 1
        self.set_meta("revision", str(rev))
        return {
            "schema_version": 1,
            "revision": rev,
            "compacted_at": int(time.time()),
            "entries": entries,
        }

    def find_by_sha256(self, sha256_hex: str) -> IndexEntry | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM entries WHERE sha256 = ? AND deleted = 0 LIMIT 1",
                (sha256_hex.lower(),),
            ).fetchone()
            return self._row_to_entry(row) if row else None

    def stat(self, virtual_path: str) -> IndexEntry | None:
        norm = normalize_virtual_path(virtual_path)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM entries WHERE virtual_path = ? AND deleted = 0 LIMIT 1",
                (norm,),
            ).fetchone()
            return self._row_to_entry(row) if row else None

    def is_dir(self, virtual_path: str) -> bool:
        norm = normalize_virtual_path(virtual_path)
        if norm == "/":
            return True
        prefix = norm + "/"
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM entries WHERE deleted = 0 AND (parent_dir = ? OR virtual_path LIKE ?) LIMIT 1",
                (norm, prefix + "%"),
            ).fetchone()
            return row is not None

    def list_dir(self, virtual_path: str) -> tuple[list[str], list[IndexEntry]]:
        """Return (sorted child_dir_names, sorted child_file_entries) in milliseconds."""
        norm = normalize_virtual_path(virtual_path)
        prefix = "/" if norm == "/" else norm + "/"
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM entries WHERE deleted = 0 AND virtual_path LIKE ? ORDER BY name ASC",
                (prefix + "%",),
            ).fetchall()
        dirs: set[str] = set()
        files: list[IndexEntry] = []
        for r in rows:
            vp = str(r["virtual_path"])
            rel = vp[len(prefix) :]
            if "/" in rel:
                dirs.add(rel.split("/", 1)[0])
            else:
                files.append(self._row_to_entry(r))
        return sorted(dirs), files

    def count_files(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM entries WHERE deleted = 0").fetchone()
            return int(row["c"])

    def usage_by_shard(self) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT shard_id, SUM(size_bytes) AS total FROM entries WHERE deleted = 0 GROUP BY shard_id"
            ).fetchall()
            return {str(r["shard_id"]): int(r["total"] or 0) for r in rows}

    @staticmethod
    def _row_to_entry(r: sqlite3.Row) -> IndexEntry:
        return IndexEntry(
            op="delete" if r["deleted"] else "upsert",
            id=str(r["id"]),
            sha256=str(r["sha256"]),
            virtual_path=str(r["virtual_path"]),
            shard_id=str(r["shard_id"]),
            physical_path=str(r["physical_path"]),
            size_bytes=int(r["size_bytes"]),
            mtime=int(r["mtime"]),
            exif_taken_at=int(r["exif_taken_at"]) if r["exif_taken_at"] is not None else None,
            mime_type=str(r["mime_type"]),
            width=int(r["width"]) if r["width"] is not None else None,
            height=int(r["height"]) if r["height"] is not None else None,
            is_encrypted=bool(r["is_encrypted"]),
            device_id=str(r["device_id"]),
            updated_at=int(r["updated_at"]),
        )
