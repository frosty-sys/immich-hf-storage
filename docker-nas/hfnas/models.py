from __future__ import annotations

import hashlib
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

BackendType = Literal["hf_bucket", "hf_dataset"]
DeltaOpType = Literal["upsert", "update", "delete"]

_UNSAFE_CHARS_RE = re.compile(r"[^a-zA-Z0-9_-]+")
_MULTI_UNDERSCORE_RE = re.compile(r"_+")
_SAFE_EXT_RE = re.compile(r"[^a-z0-9]+")
_SHARD_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,48}$")


@dataclass
class ShardConfig:
    shard_id: str
    label: str
    backend: BackendType
    region: str = "us"
    repo_id: str = ""
    hf_token: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_endpoint: str = "https://s3.hf.co"
    max_bytes: int = 95_000_000_000
    used_bytes: int = 0
    warn_threshold_pct: int = 85
    priority: int = 1
    read_only: bool = False
    is_metadata_mirror: bool = False

    def validate(self) -> None:
        if not _SHARD_ID_RE.match(self.shard_id):
            raise ValueError(f"Invalid shard_id: {self.shard_id!r}")
        if self.backend not in ("hf_bucket", "hf_dataset"):
            raise ValueError(f"Unsupported backend: {self.backend!r}")
        if not self.repo_id or "/" not in self.repo_id:
            raise ValueError(f"Invalid repo_id (expected owner/name): {self.repo_id!r}")
        if self.max_bytes <= 0:
            raise ValueError("max_bytes must be positive")

    def usage_ratio(self) -> float:
        return self.used_bytes / float(self.max_bytes) if self.max_bytes > 0 else 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ShardConfig":
        return cls(
            shard_id=str(data["shard_id"]),
            label=str(data.get("label", data["shard_id"])),
            backend=data.get("backend", "hf_bucket"),
            region=str(data.get("region", "us")),
            repo_id=str(data.get("repo_id", "")),
            hf_token=str(data.get("hf_token", "")),
            s3_access_key=str(data.get("s3_access_key", "")),
            s3_secret_key=str(data.get("s3_secret_key", "")),
            s3_endpoint=str(data.get("s3_endpoint", "https://s3.hf.co")),
            max_bytes=int(data.get("max_bytes", 95_000_000_000)),
            used_bytes=int(data.get("used_bytes", 0)),
            warn_threshold_pct=int(data.get("warn_threshold_pct", 85)),
            priority=int(data.get("priority", 1)),
            read_only=bool(data.get("read_only", False)),
            is_metadata_mirror=bool(data.get("is_metadata_mirror", False)),
        )


@dataclass
class VaultPayload:
    schema_version: int = 1
    pool_id: str = ""
    pool_name: str = "HF-NAS Pool"
    revision: int = 1
    updated_at: int = field(default_factory=lambda: int(time.time()))
    updated_by: str = "docker-nas"
    cse_enabled: bool = False
    cse_key_b64: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    shards: list[ShardConfig] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "pool_id": self.pool_id,
            "pool_name": self.pool_name,
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
            "cse_enabled": self.cse_enabled,
            "cse_key_b64": self.cse_key_b64,
            "settings": self.settings,
            "shards": [s.to_dict() for s in self.shards],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VaultPayload":
        return cls(
            schema_version=int(data.get("schema_version", 1)),
            pool_id=str(data.get("pool_id", "")),
            pool_name=str(data.get("pool_name", "HF-NAS Pool")),
            revision=int(data.get("revision", 1)),
            updated_at=int(data.get("updated_at", 0)),
            updated_by=str(data.get("updated_by", "")),
            cse_enabled=bool(data.get("cse_enabled", False)),
            cse_key_b64=str(data.get("cse_key_b64", "")),
            settings=dict(data.get("settings") or {}),
            shards=[ShardConfig.from_dict(s) for s in (data.get("shards") or [])],
        )


@dataclass
class IndexEntry:
    op: DeltaOpType
    id: str
    sha256: str
    virtual_path: str
    shard_id: str
    physical_path: str
    size_bytes: int
    mtime: int
    exif_taken_at: int | None = None
    mime_type: str = "application/octet-stream"
    width: int | None = None
    height: int | None = None
    is_encrypted: bool = False
    device_id: str = "docker"
    updated_at: int = field(default_factory=lambda: int(time.time()))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IndexEntry":
        return cls(
            op=data.get("op", "upsert"),
            id=str(data["id"]),
            sha256=str(data.get("sha256", "")),
            virtual_path=normalize_virtual_path(str(data["virtual_path"])),
            shard_id=str(data["shard_id"]),
            physical_path=str(data["physical_path"]),
            size_bytes=int(data.get("size_bytes", 0)),
            mtime=int(data.get("mtime", 0)),
            exif_taken_at=int(data["exif_taken_at"]) if data.get("exif_taken_at") is not None else None,
            mime_type=str(data.get("mime_type", "application/octet-stream")),
            width=int(data["width"]) if data.get("width") is not None else None,
            height=int(data["height"]) if data.get("height") is not None else None,
            is_encrypted=bool(data.get("is_encrypted", False)),
            device_id=str(data.get("device_id", "")),
            updated_at=int(data.get("updated_at", 0)),
        )


def compute_sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def sanitize_filename(original_name: str) -> tuple[str, str]:
    """Sanitize filename per spec §3.1 returning (safe_stem, safe_ext)."""
    base = original_name.replace("\\", "/").split("/")[-1]
    base = base.replace("..", "")
    if "." in base:
        stem_raw, ext_raw = base.rsplit(".", 1)
    else:
        stem_raw, ext_raw = base, "bin"
    stem = _UNSAFE_CHARS_RE.sub("_", stem_raw)
    stem = _MULTI_UNDERSCORE_RE.sub("_", stem).strip("_")
    stem = stem[:64] if stem else "media"
    ext = _SAFE_EXT_RE.sub("", ext_raw.lower())[:10]
    if not ext:
        ext = "bin"
    return stem, ext


def _resolve_year_month(exif_taken_at: int | None, mtime: int) -> tuple[str, str]:
    ts = mtime
    if exif_taken_at is not None and 0 <= exif_taken_at <= 4102444800:
        ts = exif_taken_at
    dt = datetime.fromtimestamp(max(0, ts), tz=timezone.utc)
    if dt.year < 1970 or dt.year > 2100:
        dt = datetime.fromtimestamp(0, tz=timezone.utc)
    return f"{dt.year:04d}", f"{dt.month:02d}"


def build_virtual_path(
    sha256_hex: str,
    original_filename: str,
    exif_taken_at: int | None,
    mtime: int,
) -> str:
    """Build immutable Immich virtual path: /YYYY/MM/{sha256_16}_{safe_stem}.{ext}."""
    sha16 = sha256_hex.lower()[:16]
    stem, ext = sanitize_filename(original_filename)
    year, month = _resolve_year_month(exif_taken_at, mtime)
    return f"/{year}/{month}/{sha16}_{stem}.{ext}"


def build_physical_path(
    sha256_hex: str,
    original_filename: str,
    exif_taken_at: int | None,
    mtime: int,
    encrypted: bool = False,
) -> str:
    """Build 256-bucket physical path: blobs/YYYY/MM/{sha256_2}/{sha256_16}.{ext}[.enc]."""
    sha16 = sha256_hex.lower()[:16]
    bucket = sha16[:2]
    _, ext = sanitize_filename(original_filename)
    year, month = _resolve_year_month(exif_taken_at, mtime)
    suffix = f".{ext}.enc" if encrypted else f".{ext}"
    return f"blobs/{year}/{month}/{bucket}/{sha16}{suffix}"


def normalize_virtual_path(path: str) -> str:
    """Normalize and reject path traversal attempts."""
    if not path:
        return "/"
    cleaned = path.replace("\\", "/")
    parts: list[str] = []
    for part in cleaned.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError(f"Path traversal rejected: {path!r}")
        parts.append(part)
    return "/" + "/".join(parts)
