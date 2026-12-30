"""Bounded local LRU disk cache with hit-rate telemetry for FUSE & WebDAV reads."""

from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path


class LruDiskCache:
    """Stores recently read media blobs on local disk up to max_bytes."""

    def __init__(self, cache_dir: str | Path, max_bytes: int = 10 * 1024 * 1024 * 1024) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max(1024 * 1024, max_bytes)
        self._lock = threading.RLock()
        self.hits = 0
        self.misses = 0

    def _path_for_key(self, cache_key: str) -> Path:
        digest = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()
        sub = self.cache_dir / digest[:2]
        sub.mkdir(parents=True, exist_ok=True)
        return sub / f"{digest}.bin"

    def get(self, cache_key: str, byte_range: tuple[int, int] | None = None) -> bytes | None:
        path = self._path_for_key(cache_key)
        with self._lock:
            if not path.is_file():
                self.misses += 1
                return None
            self.hits += 1
            now = time.time()
            os.utime(path, (now, now))
            with path.open("rb") as fh:
                if byte_range is None:
                    return fh.read()
                start, end = byte_range
                fh.seek(start)
                return fh.read(max(0, end - start + 1))

    def put(self, cache_key: str, data: bytes) -> Path:
        path = self._path_for_key(cache_key)
        tmp = path.with_suffix(".tmp")
        with self._lock:
            tmp.write_bytes(data)
            tmp.replace(path)
            self._evict_if_needed()
        return path

    def _evict_if_needed(self) -> None:
        files: list[tuple[float, int, Path]] = []
        total = 0
        for p in self.cache_dir.rglob("*.bin"):
            try:
                st = p.stat()
                files.append((st.st_atime, st.st_size, p))
                total += st.st_size
            except OSError:
                continue
        if total <= self.max_bytes:
            return
        files.sort(key=lambda t: t[0])
        for _, size, p in files:
            if total <= self.max_bytes:
                break
            try:
                p.unlink(missing_ok=True)
                total -= size
            except OSError:
                pass

    def hit_rate_pct(self) -> float:
        total = self.hits + self.misses
        return (self.hits / float(total)) * 100.0 if total > 0 else 0.0

    def used_bytes(self) -> int:
        total = 0
        for p in self.cache_dir.rglob("*.bin"):
            try:
                total += p.stat().st_size
            except OSError:
                pass
        return total
