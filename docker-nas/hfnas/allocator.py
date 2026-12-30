"""Multi-shard capacity allocator and quota warning engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .models import ShardConfig

QuotaLevel = Literal["OK", "WARN_80", "CRITICAL_90", "FULL"]


class InsufficientPoolCapacityError(RuntimeError):
    """Raised when no writable shard has enough remaining capacity."""


@dataclass(frozen=True)
class QuotaWarning:
    shard_id: str
    level: QuotaLevel
    used_bytes: int
    max_bytes: int
    used_pct: float
    message: str


class ShardAllocator:
    """Routes uploads to the highest-priority writable shard with room."""

    def __init__(self, shards: list[ShardConfig]) -> None:
        self.shards = list(shards)

    def sorted_writable(self) -> list[ShardConfig]:
        writable = [s for s in self.shards if not s.read_only]
        writable.sort(key=lambda s: (s.priority, s.shard_id))
        return writable

    def mirror_shards(self) -> list[ShardConfig]:
        mirrors = [s for s in self.shards if s.is_metadata_mirror]
        if not mirrors:
            mirrors = sorted(self.shards, key=lambda s: (s.priority, s.shard_id))[:2]
        else:
            mirrors.sort(key=lambda s: (s.priority, s.shard_id))
        return mirrors

    def allocate(self, incoming_bytes: int) -> ShardConfig:
        if incoming_bytes < 0:
            raise ValueError("incoming_bytes cannot be negative")
        for shard in self.sorted_writable():
            if shard.used_bytes + incoming_bytes < shard.max_bytes:
                return shard
        raise InsufficientPoolCapacityError(
            f"No writable shard can accept {incoming_bytes} bytes across {len(self.shards)} shard(s)"
        )

    def record_upload(self, shard_id: str, byte_count: int) -> list[QuotaWarning]:
        for shard in self.shards:
            if shard.shard_id == shard_id:
                shard.used_bytes += max(0, byte_count)
                break
        return self.check_quotas()

    def record_delete(self, shard_id: str, byte_count: int) -> None:
        for shard in self.shards:
            if shard.shard_id == shard_id:
                shard.used_bytes = max(0, shard.used_bytes - max(0, byte_count))
                break

    def check_quotas(self) -> list[QuotaWarning]:
        warnings: list[QuotaWarning] = []
        for shard in sorted(self.shards, key=lambda s: (s.priority, s.shard_id)):
            pct = shard.usage_ratio() * 100.0
            if shard.used_bytes >= shard.max_bytes:
                warnings.append(
                    QuotaWarning(
                        shard_id=shard.shard_id,
                        level="FULL",
                        used_bytes=shard.used_bytes,
                        max_bytes=shard.max_bytes,
                        used_pct=pct,
                        message=f"Shard {shard.shard_id} ({shard.label}) reached 100% safety cap ({pct:.1f}%)",
                    )
                )
            elif pct >= 90.0:
                warnings.append(
                    QuotaWarning(
                        shard_id=shard.shard_id,
                        level="CRITICAL_90",
                        used_bytes=shard.used_bytes,
                        max_bytes=shard.max_bytes,
                        used_pct=pct,
                        message=f"Shard {shard.shard_id} ({shard.label}) exceeded 90% quota ({pct:.1f}%)",
                    )
                )
            elif pct >= 80.0 or pct >= float(shard.warn_threshold_pct):
                warnings.append(
                    QuotaWarning(
                        shard_id=shard.shard_id,
                        level="WARN_80",
                        used_bytes=shard.used_bytes,
                        max_bytes=shard.max_bytes,
                        used_pct=pct,
                        message=f"Shard {shard.shard_id} ({shard.label}) exceeded warning threshold ({pct:.1f}%)",
                    )
                )
        return warnings

    def get_by_id(self, shard_id: str) -> ShardConfig:
        for shard in self.shards:
            if shard.shard_id == shard_id:
                return shard
        raise KeyError(f"Unknown shard_id: {shard_id}")

    def total_capacity(self) -> tuple[int, int]:
        return sum(s.used_bytes for s in self.shards), sum(s.max_bytes for s in self.shards)
