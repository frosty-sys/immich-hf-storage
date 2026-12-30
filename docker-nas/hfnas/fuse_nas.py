"""Linux pyfuse3 Virtual NAS bridge with fail-closed sentinel protection.

Hard architectural rules:
- Uses pyfuse3 / libfuse3 (NEVER fusepy).
- All readdir/stat calls are answered from local WAL SQLite in milliseconds.
- Before serving listings, verifies .immich-library-check sentinel & index health.
- On upstream failure (5xx, 429, network outage) or missing sentinel, raises
  FUSEError(errno.EIO) or errno.ETIMEDOUT — NEVER returns an empty directory!
"""

from __future__ import annotations

import asyncio
import base64
import errno
import mimetypes
import stat
import time
from pathlib import Path
from typing import Callable

from . import SENTINEL_FILENAME
from .allocator import ShardAllocator
from .cache import LruDiskCache
from .crypto import decrypt_cse_blob, encrypt_cse_blob
from .drivers.base import SentinelMissingError, StorageDriver, UpstreamUnavailableError
from .index_db import LocalIndexDB
from .models import (
    IndexEntry,
    VaultPayload,
    build_physical_path,
    build_virtual_path,
    compute_sha256_hex,
    normalize_virtual_path,
)


class PoolHealthGuard:
    """Caches sentinel check for 30s and enforces fail-closed semantics."""

    def __init__(
        self,
        sentinel_checker: Callable[[], bool] | None = None,
        index_db: LocalIndexDB | None = None,
        ttl_seconds: float = 30.0,
    ) -> None:
        self._sentinel_checker = sentinel_checker
        self._index_db = index_db
        self._ttl = ttl_seconds
        self._last_checked = 0.0
        self._last_ok = False
        self.last_error = ""

    def ensure_healthy(self, force: bool = False) -> None:
        now = time.monotonic()
        if self._index_db is not None and not self._index_db.health_check():
            self._last_ok = False
            self.last_error = "Local SQLite index failed quick_check"
            raise SentinelMissingError(self.last_error)

        if not force and self._last_ok and (now - self._last_checked) < self._ttl:
            return

        if self._sentinel_checker is None:
            self._last_ok = True
            self._last_checked = now
            return

        try:
            ok = bool(self._sentinel_checker())
        except UpstreamUnavailableError as exc:
            self._last_ok = False
            self.last_error = str(exc)
            raise
        except Exception as exc:
            self._last_ok = False
            self.last_error = str(exc)
            raise UpstreamUnavailableError(f"Sentinel check error: {exc}") from exc

        if not ok:
            self._last_ok = False
            self.last_error = f"Missing or empty {SENTINEL_FILENAME} sentinel"
            raise SentinelMissingError(self.last_error)

        self._last_ok = True
        self._last_checked = now
        self.last_error = ""

    def is_healthy(self) -> bool:
        try:
            self.ensure_healthy()
            return True
        except Exception:
            return False


class WriteBackQueue:
    """Async write-back staging queue for read-write NAS mounts."""

    def __init__(
        self,
        staging_dir: str | Path,
        allocator: ShardAllocator,
        drivers: dict[str, StorageDriver],
        index_db: LocalIndexDB,
        vault: VaultPayload,
    ) -> None:
        self.staging_dir = Path(staging_dir)
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        self.allocator = allocator
        self.drivers = drivers
        self.index_db = index_db
        self.vault = vault
        self._queue: asyncio.Queue[tuple[Path, str, int]] = asyncio.Queue()

    async def enqueue(self, staged_path: Path, original_name: str, mtime: int) -> None:
        await self._queue.put((staged_path, original_name, mtime))

    async def flush_one(self) -> IndexEntry | None:
        staged_path, original_name, mtime = await self._queue.get()
        try:
            raw = staged_path.read_bytes()
            sha256_hex = compute_sha256_hex(raw)
            existing = self.index_db.find_by_sha256(sha256_hex)
            if existing is not None:
                return existing

            payload = raw
            encrypted = False
            if self.vault.cse_enabled and self.vault.cse_key_b64:
                key = base64.b64decode(self.vault.cse_key_b64)
                payload = encrypt_cse_blob(raw, key)
                encrypted = True

            shard = self.allocator.allocate(len(payload))
            vpath = build_virtual_path(sha256_hex, original_name, None, mtime)
            ppath = build_physical_path(sha256_hex, original_name, None, mtime, encrypted=encrypted)
            drv = self.drivers[shard.shard_id]
            mime, _ = mimetypes.guess_type(original_name)
            await drv.put_bytes(ppath, payload, mime or "application/octet-stream")
            self.allocator.record_upload(shard.shard_id, len(payload))
            entry = IndexEntry(
                op="upsert",
                id=sha256_hex[:16],
                sha256=sha256_hex,
                virtual_path=vpath,
                shard_id=shard.shard_id,
                physical_path=ppath,
                size_bytes=len(raw),
                mtime=mtime,
                mime_type=mime or "application/octet-stream",
                is_encrypted=encrypted,
                device_id="docker-writeback",
                updated_at=int(time.time()),
            )
            self.index_db.apply_entry(entry)
            return entry
        finally:
            staged_path.unlink(missing_ok=True)
            self._queue.task_done()


def build_fail_closed_ops(
    index_db: LocalIndexDB,
    health_guard: PoolHealthGuard,
    cache: LruDiskCache | None = None,
    drivers: dict[str, StorageDriver] | None = None,
    vault: VaultPayload | None = None,
    read_only: bool = True,
):
    """Build pyfuse3.Operations implementation. Raises EIO/ETIMEDOUT on unhealthy pool."""
    import pyfuse3  # imported here so tests on non-FUSE hosts can import PoolHealthGuard

    class HfNasFuseOps(pyfuse3.Operations):
        def __init__(self) -> None:
            super().__init__()
            self._inode_to_path: dict[int, str] = {pyfuse3.ROOT_INODE: "/"}
            self._path_to_inode: dict[str, int] = {"/": pyfuse3.ROOT_INODE}
            self._next_inode = pyfuse3.ROOT_INODE + 1
            self._fd_to_path: dict[int, str] = {}
            self._next_fd = 1

        def _get_or_alloc_inode(self, vpath: str) -> int:
            norm = normalize_virtual_path(vpath)
            if norm in self._path_to_inode:
                return self._path_to_inode[norm]
            ino = self._next_inode
            self._next_inode += 1
            self._path_to_inode[norm] = ino
            self._inode_to_path[ino] = norm
            return ino

        def _fail_closed(self) -> None:
            try:
                health_guard.ensure_healthy()
            except SentinelMissingError:
                raise pyfuse3.FUSEError(errno.EIO)
            except UpstreamUnavailableError:
                raise pyfuse3.FUSEError(errno.ETIMEDOUT)

        async def getattr(self, inode: int, ctx=None):
            self._fail_closed()
            vpath = self._inode_to_path.get(inode)
            if vpath is None:
                raise pyfuse3.FUSEError(errno.ENOENT)
            attr = pyfuse3.EntryAttributes()
            attr.st_ino = inode
            now_ns = int(time.time() * 1e9)
            if index_db.is_dir(vpath):
                attr.st_mode = stat.S_IFDIR | (0o555 if read_only else 0o755)
                attr.st_nlink = 2
                attr.st_size = 4096
                attr.st_atime_ns = now_ns
                attr.st_mtime_ns = now_ns
                attr.st_ctime_ns = now_ns
                return attr
            entry = index_db.stat(vpath)
            if entry is None:
                raise pyfuse3.FUSEError(errno.ENOENT)
            attr.st_mode = stat.S_IFREG | (0o444 if read_only else 0o644)
            attr.st_nlink = 1
            attr.st_size = entry.size_bytes
            ts_ns = int(entry.mtime * 1e9)
            attr.st_atime_ns = ts_ns
            attr.st_mtime_ns = ts_ns
            attr.st_ctime_ns = ts_ns
            return attr

        async def lookup(self, parent_inode: int, name: bytes, ctx=None):
            self._fail_closed()
            parent = self._inode_to_path.get(parent_inode)
            if parent is None:
                raise pyfuse3.FUSEError(errno.ENOENT)
            child_name = name.decode("utf-8", errors="replace")
            if child_name == SENTINEL_FILENAME:
                # Expose sentinel read-only if verified healthy
                ino = self._get_or_alloc_inode("/" + SENTINEL_FILENAME)
                return await self.getattr(ino)
            child_path = ("/" + child_name) if parent == "/" else (parent + "/" + child_name)
            if index_db.is_dir(child_path) or index_db.stat(child_path) is not None:
                ino = self._get_or_alloc_inode(child_path)
                return await self.getattr(ino)
            raise pyfuse3.FUSEError(errno.ENOENT)

        async def opendir(self, inode: int, ctx=None) -> int:
            self._fail_closed()
            vpath = self._inode_to_path.get(inode)
            if vpath is None or not index_db.is_dir(vpath):
                raise pyfuse3.FUSEError(errno.ENOTDIR)
            return inode

        async def readdir(self, fh: int, start_id: int, token):
            self._fail_closed()
            vpath = self._inode_to_path.get(fh)
            if vpath is None:
                raise pyfuse3.FUSEError(errno.ENOENT)
            dirs, files = index_db.list_dir(vpath)
            items: list[tuple[str, int]] = []
            for d in dirs:
                dp = ("/" + d) if vpath == "/" else (vpath + "/" + d)
                items.append((d, self._get_or_alloc_inode(dp)))
            for f in files:
                items.append((f.virtual_path.rsplit("/", 1)[-1], self._get_or_alloc_inode(f.virtual_path)))
            for idx in range(start_id, len(items)):
                name, ino = items[idx]
                attr = await self.getattr(ino)
                if not pyfuse3.readdir_reply(token, name.encode("utf-8"), attr, idx + 1):
                    break

        async def open(self, inode: int, flags: int, ctx=None):
            self._fail_closed()
            if read_only and (flags & (3)):  # O_WRONLY | O_RDWR
                raise pyfuse3.FUSEError(errno.EROFS)
            vpath = self._inode_to_path.get(inode)
            if vpath is None:
                raise pyfuse3.FUSEError(errno.ENOENT)
            fd = self._next_fd
            self._next_fd += 1
            self._fd_to_path[fd] = vpath
            return pyfuse3.FileInfo(fh=fd)

        async def read(self, fh: int, off: int, size: int) -> bytes:
            self._fail_closed()
            vpath = self._fd_to_path.get(fh)
            if vpath is None:
                raise pyfuse3.FUSEError(errno.EBADF)
            entry = index_db.stat(vpath)
            if entry is None:
                raise pyfuse3.FUSEError(errno.ENOENT)
            if off >= entry.size_bytes:
                return b""
            end = min(entry.size_bytes - 1, off + size - 1)
            cache_key = f"{entry.shard_id}:{entry.physical_path}"
            if cache is not None:
                cached = cache.get(cache_key, (off, end))
                if cached is not None:
                    return cached
            if drivers is None or entry.shard_id not in drivers:
                raise pyfuse3.FUSEError(errno.EIO)
            drv = drivers[entry.shard_id]
            try:
                if entry.is_encrypted and vault is not None and vault.cse_key_b64:
                    enc_data = await drv.get_bytes(entry.physical_path)
                    plain = decrypt_cse_blob(enc_data, base64.b64decode(vault.cse_key_b64))
                    if cache is not None:
                        cache.put(cache_key, plain)
                    return plain[off : end + 1]
                data = await drv.get_bytes(entry.physical_path, (off, end))
                return data
            except UpstreamUnavailableError:
                raise pyfuse3.FUSEError(errno.ETIMEDOUT)
            except Exception:
                raise pyfuse3.FUSEError(errno.EIO)

        async def release(self, fh: int) -> None:
            self._fd_to_path.pop(fh, None)

    return HfNasFuseOps()
