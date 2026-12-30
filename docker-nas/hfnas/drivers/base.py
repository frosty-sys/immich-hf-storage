"""Abstract storage driver contract for HF Storage Buckets & HF Dataset repos."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Sequence

from ..models import ShardConfig
from ..ratelimit import AdaptiveRateLimiter


class StorageError(RuntimeError):
    """Base error for remote storage operations."""


class ObjectNotFoundError(StorageError):
    """Raised when a requested remote key does not exist."""


class UpstreamUnavailableError(StorageError):
    """Raised on network outage, HTTP 429 exhaustion, or 5xx responses (triggers fail-closed)."""


class SentinelMissingError(StorageError):
    """Raised when .immich-library-check cannot be read on a shard."""


@dataclass(frozen=True)
class RemoteObjectInfo:
    key: str
    size: int
    etag: str = ""
    last_modified: str = ""


class StorageDriver(ABC):
    """Unified async interface implemented by HfBucketDriver and HfDatasetDriver."""

    def __init__(self, shard: ShardConfig, rate_limiter: AdaptiveRateLimiter | None = None) -> None:
        self.shard = shard
        self.rate_limiter = rate_limiter or AdaptiveRateLimiter(max_concurrency=4)

    @abstractmethod
    async def list_prefix(self, prefix: str = "", delimiter: str = "/") -> tuple[list[RemoteObjectInfo], list[str]]:
        """List objects under prefix using Delimiter='/' (ListObjectsV2 exclusively on S3)."""

    @abstractmethod
    async def get_bytes(self, key: str, byte_range: tuple[int, int] | None = None) -> bytes:
        """Read full object or inclusive byte_range (start, end)."""

    @abstractmethod
    async def head_object(self, key: str) -> RemoteObjectInfo | None:
        """Return metadata for key, or None if absent."""

    @abstractmethod
    async def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        """Upload object bytes, automatically using multipart upload for large payloads."""

    @abstractmethod
    async def put_batch(self, items: Sequence[tuple[str, bytes, str]]) -> None:
        """Upload a batch of (key, data, content_type) objects (50-100 per commit on Datasets)."""

    @abstractmethod
    async def delete_object(self, key: str) -> None:
        """Delete a remote object key."""

    async def verify_sentinel(self, sentinel_key: str = ".immich-library-check") -> bool:
        info = await self.head_object(sentinel_key)
        return info is not None and info.size > 0
