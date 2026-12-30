"""Zero-Config Auto-Discovery Bootstrapper & Emergency Deep Index Rebuild."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from typing import Any

from . import DELTAS_REMOTE_PREFIX, SENTINEL_CONTENT, SENTINEL_FILENAME, SNAPSHOT_REMOTE_PATH, VAULT_REMOTE_PATH
from .allocator import ShardAllocator
from .crypto import (
    VaultCryptoError,
    decrypt_index_envelope,
    decrypt_snapshot_json,
    decrypt_vault_bytes,
    encrypt_snapshot_json,
    encrypt_vault_bytes,
)
from .drivers.base import ObjectNotFoundError, StorageDriver
from .drivers.hf_bucket import HfBucketDriver
from .drivers.hf_dataset import HfDatasetDriver
from .index_db import LocalIndexDB
from .models import IndexEntry, ShardConfig, VaultPayload

HUB_BASE = "https://huggingface.co"
_BLOB_PATH_RE = re.compile(r"^blobs/(\d{4})/(\d{2})/([0-9a-f]{2})/([0-9a-f]{16})\.([a-z0-9]+)(\.enc)?$")


def driver_for_shard(shard: ShardConfig) -> StorageDriver:
    if shard.backend == "hf_bucket":
        return HfBucketDriver(shard)
    return HfDatasetDriver(shard)


async def auto_discover_vault(hf_token: str, master_passphrase: str) -> VaultPayload:
    """Given ONE hf_token + Master Passphrase, discover highest-revision .hfnas/vault.enc."""
    import httpx

    headers = {"authorization": f"Bearer {hf_token}"}
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
        whoami = await client.get(f"{HUB_BASE}/api/whoami-v2", headers=headers)
        whoami.raise_for_status()
        me = whoami.json()
        namespaces = [me["name"]] + [org["name"] for org in (me.get("orgs") or []) if org.get("name")]

        candidates: list[tuple[str, str]] = []  # (backend, repo_id)
        for ns in namespaces:
            b_resp = await client.get(f"{HUB_BASE}/api/buckets/{ns}", headers=headers)
            if b_resp.status_code == 200:
                for b in b_resp.json():
                    repo_id = b.get("id") or f"{ns}/{b.get('name', '')}"
                    if "/" in repo_id:
                        candidates.append(("hf_bucket", repo_id))
            d_resp = await client.get(f"{HUB_BASE}/api/datasets?author={ns}&limit=100", headers=headers)
            if d_resp.status_code == 200:
                for d in d_resp.json():
                    repo_id = d.get("id", "")
                    if "/" in repo_id:
                        candidates.append(("hf_dataset", repo_id))

    async def _probe(backend: str, repo_id: str) -> VaultPayload | None:
        shard = ShardConfig(
            shard_id="probe_tmp",
            label="probe",
            backend=backend,  # type: ignore[arg-type]
            repo_id=repo_id,
            hf_token=hf_token,
        )
        drv = driver_for_shard(shard)
        try:
            blob = await drv.get_bytes(VAULT_REMOTE_PATH)
            pt = decrypt_vault_bytes(blob, master_passphrase)
            return VaultPayload.from_dict(json.loads(pt.decode("utf-8")))
        except (ObjectNotFoundError, VaultCryptoError, Exception):
            return None

    results = await asyncio.gather(*(_probe(b, r) for b, r in candidates))
    found = [v for v in results if v is not None]
    if not found:
        raise VaultCryptoError("No decryptable .hfnas/vault.enc found for the provided token & passphrase")
    found.sort(key=lambda v: (v.revision, v.updated_at), reverse=True)
    return found[0]


async def sync_vault_to_mirrors(vault: VaultPayload, passphrase: str) -> None:
    """Encrypt vault.enc and replicate atomically to all is_metadata_mirror shards."""
    vault.revision += 1
    vault.updated_at = int(time.time())
    raw = json.dumps(vault.to_dict(), separators=(",", ":"), sort_keys=True).encode("utf-8")
    enc_blob = encrypt_vault_bytes(raw, passphrase)
    allocator = ShardAllocator(vault.shards)
    for mirror in allocator.mirror_shards():
        drv = driver_for_shard(mirror)
        await drv.put_bytes(VAULT_REMOTE_PATH, enc_blob, "application/octet-stream")
        await drv.put_bytes(SENTINEL_FILENAME, SENTINEL_CONTENT, "text/plain")


async def rebuild_local_index_from_mirrors(vault: VaultPayload, index_db: LocalIndexDB) -> int:
    """Download highest-revision snapshot.json.gz.enc + apply chronological deltas."""
    data_key = base64.b64decode(vault.cse_key_b64)
    allocator = ShardAllocator(vault.shards)
    best_snap: dict[str, Any] | None = None
    best_drv: StorageDriver | None = None

    for mirror in allocator.mirror_shards():
        drv = driver_for_shard(mirror)
        try:
            enc_snap = await drv.get_bytes(SNAPSHOT_REMOTE_PATH)
            snap = decrypt_snapshot_json(enc_snap, data_key)
            if best_snap is None or int(snap.get("revision", 0)) > int(best_snap.get("revision", 0)):
                best_snap = snap
                best_drv = drv
        except ObjectNotFoundError:
            continue

    count = 0
    if best_snap is not None:
        count = index_db.replace_from_snapshot(best_snap)
    if best_drv is not None:
        objs, _ = await best_drv.list_prefix(DELTAS_REMOTE_PREFIX, delimiter="/")
        for obj in sorted(objs, key=lambda o: o.key):
            if not obj.key.endswith(".jsonl.enc"):
                continue
            enc_delta = await best_drv.get_bytes(obj.key)
            lines = decrypt_index_envelope(enc_delta, data_key).decode("utf-8").splitlines()
            count += index_db.apply_delta_file(obj.key.split("/")[-1], lines)
    return count


async def compact_index_if_needed(vault: VaultPayload, index_db: LocalIndexDB, force: bool = False) -> bool:
    """Merge >25 deltas into a fresh snapshot.json.gz.enc, mirror it, and prune merged deltas."""
    if not force and not index_db.needs_compaction():
        return False
    merged_deltas = index_db.list_applied_deltas()
    snapshot = index_db.build_snapshot()
    data_key = base64.b64decode(vault.cse_key_b64)
    enc_snap = encrypt_snapshot_json(snapshot, data_key)
    allocator = ShardAllocator(vault.shards)
    for mirror in allocator.mirror_shards():
        drv = driver_for_shard(mirror)
        await drv.put_bytes(SNAPSHOT_REMOTE_PATH, enc_snap, "application/octet-stream")
        for fname in merged_deltas:
            await drv.delete_object(f"{DELTAS_REMOTE_PREFIX}{fname}")
    index_db.clear_applied_deltas(merged_deltas)
    return True


async def deep_rebuild_from_blobs(vault: VaultPayload, index_db: LocalIndexDB) -> int:
    """Emergency --rebuild-index: walk blobs/ across all shards via ListObjectsV2."""
    rebuilt = 0
    for shard in vault.shards:
        drv = driver_for_shard(shard)
        stack = ["blobs/"]
        while stack:
            prefix = stack.pop()
            objs, subprefixes = await drv.list_prefix(prefix, delimiter="/")
            stack.extend(subprefixes)
            for obj in objs:
                m = _BLOB_PATH_RE.match(obj.key)
                if not m:
                    continue
                year, month, _, sha16, ext, enc_suffix = m.groups()
                is_enc = enc_suffix is not None
                vpath = f"/{year}/{month}/{sha16}_recovered.{ext}"
                entry = IndexEntry(
                    op="upsert",
                    id=sha16,
                    sha256=sha16,
                    virtual_path=vpath,
                    shard_id=shard.shard_id,
                    physical_path=obj.key,
                    size_bytes=obj.size,
                    mtime=int(time.time()),
                    mime_type="image/jpeg" if ext in ("jpg", "jpeg") else "application/octet-stream",
                    is_encrypted=is_enc,
                    device_id="deep-rebuild",
                    updated_at=int(time.time()),
                )
                index_db.apply_entry(entry)
                rebuilt += 1
    await compact_index_if_needed(vault, index_db, force=True)
    return rebuilt
