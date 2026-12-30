"""CLI entrypoint for HF-NAS Docker Virtual NAS."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sys
from pathlib import Path

from .allocator import ShardAllocator
from .bootstrap import (
    auto_discover_vault,
    compact_index_if_needed,
    deep_rebuild_from_blobs,
    driver_for_shard,
    rebuild_local_index_from_mirrors,
)
from .cache import LruDiskCache
from .crypto import decrypt_vault_bytes
from .dashboard import create_dashboard_app
from .fuse_nas import PoolHealthGuard, build_fail_closed_ops
from .index_db import LocalIndexDB
from .models import VaultPayload
from .ratelimit import AdaptiveRateLimiter
from .webdav_server import create_webdav_app


def _is_non_linux_or_wsl() -> bool:
    if platform.system() != "Linux":
        return True
    try:
        release = Path("/proc/sys/kernel/osrelease").read_text(encoding="utf-8").lower()
        return "microsoft" in release or "wsl" in release
    except OSError:
        return False


def _load_vault_local_or_discover(config_path: Path | None) -> VaultPayload:
    hf_token = os.environ.get("HF_TOKEN", "").strip()
    passphrase = os.environ.get("HFNAS_VAULT_PASSPHRASE", "").strip()
    if config_path and config_path.is_file():
        raw = config_path.read_bytes()
        if raw[:4] == b"HFNV" and passphrase:
            return VaultPayload.from_dict(json.loads(decrypt_vault_bytes(raw, passphrase).decode("utf-8")))
        return VaultPayload.from_dict(json.loads(raw.decode("utf-8")))
    if hf_token and passphrase:
        return asyncio.run(auto_discover_vault(hf_token, passphrase))
    raise SystemExit("Provide --config or set HF_TOKEN + HFNAS_VAULT_PASSPHRASE for zero-config discovery.")


async def _serve_webdav_and_dashboard(
    vault: VaultPayload,
    index_db: LocalIndexDB,
    cache: LruDiskCache,
    health_guard: PoolHealthGuard,
    rate_limiter: AdaptiveRateLimiter,
    webdav_port: int,
    dashboard_port: int,
) -> None:
    import uvicorn

    drivers = {s.shard_id: driver_for_shard(s) for s in vault.shards}
    dav_user = os.environ.get("HFNAS_WEBDAV_USER", "immich")
    dav_pass = os.environ.get("HFNAS_WEBDAV_PASS", "")
    dav_app = create_webdav_app(index_db, health_guard, dav_user, dav_pass, cache=cache, drivers=drivers)
    dash_app = create_dashboard_app(
        vault, index_db, health_guard, cache, rate_limiter, webdav_url=f"http://localhost:{webdav_port}/"
    )
    cfg_dav = uvicorn.Config(dav_app, host="0.0.0.0", port=webdav_port, log_level="info")
    cfg_dash = uvicorn.Config(dash_app, host="0.0.0.0", port=dashboard_port, log_level="info")
    await asyncio.gather(uvicorn.Server(cfg_dav).serve(), uvicorn.Server(cfg_dash).serve())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HF-NAS for Immich Virtual NAS")
    parser.add_argument("--mode", choices=["auto", "fuse", "webdav"], default=os.environ.get("HFNAS_MODE", "auto"))
    parser.add_argument("--mount", default=os.environ.get("HFNAS_MOUNT", "/mnt/immich-pool"))
    parser.add_argument("--db", default=os.environ.get("HFNAS_DB", "/data/index.db"))
    parser.add_argument("--cache-dir", default=os.environ.get("HFNAS_CACHE_DIR", "/cache"))
    parser.add_argument("--cache-gb", type=float, default=float(os.environ.get("HFNAS_CACHE_GB", "10")))
    parser.add_argument("--webdav-port", type=int, default=int(os.environ.get("HFNAS_WEBDAV_PORT", "8080")))
    parser.add_argument("--dashboard-port", type=int, default=int(os.environ.get("HFNAS_DASHBOARD_PORT", "8090")))
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--rebuild-index", action="store_true")
    parser.add_argument("--compact-index", action="store_true")
    args = parser.parse_args(argv)

    vault = _load_vault_local_or_discover(args.config)
    index_db = LocalIndexDB(args.db)
    cache = LruDiskCache(args.cache_dir, max_bytes=int(args.cache_gb * 1024**3))
    rate_limiter = AdaptiveRateLimiter(max_concurrency=int(vault.settings.get("rate_limit_concurrency", 4)))

    if args.rebuild_index:
        count = asyncio.run(deep_rebuild_from_blobs(vault, index_db))
        print(f"Deep rebuild complete: {count} file(s) recovered.")
        return 0
    if args.compact_index:
        compacted = asyncio.run(compact_index_if_needed(vault, index_db, force=True))
        print(f"Compact index complete: compacted={compacted}")
        return 0

    if index_db.count_files() == 0:
        asyncio.run(rebuild_local_index_from_mirrors(vault, index_db))

    allocator = ShardAllocator(vault.shards)
    mirror_drv = driver_for_shard(allocator.mirror_shards()[0]) if vault.shards else None

    def _check_sentinel() -> bool:
        if mirror_drv is None:
            return False
        return asyncio.run(mirror_drv.verify_sentinel())

    health_guard = PoolHealthGuard(sentinel_checker=_check_sentinel, index_db=index_db)

    mode = args.mode
    if mode == "auto":
        if _is_non_linux_or_wsl() or not Path("/dev/fuse").exists():
            print("WARN: macOS/WSL2 or missing /dev/fuse detected; falling back to WebDAV server on port", args.webdav_port)
            mode = "webdav"
        else:
            mode = "fuse"

    if mode == "fuse":
        import pyfuse3
        import trio

        Path(args.mount).mkdir(parents=True, exist_ok=True)
        drivers = {s.shard_id: driver_for_shard(s) for s in vault.shards}
        ops = build_fail_closed_ops(index_db, health_guard, cache=cache, drivers=drivers, vault=vault, read_only=True)
        fuse_options = set(pyfuse3.default_options)
        fuse_options.add("fsname=hfnas")
        fuse_options.add("ro")
        pyfuse3.init(ops, args.mount, fuse_options)
        try:
            trio.run(pyfuse3.main)
        finally:
            pyfuse3.close(unmount=True)
        return 0

    asyncio.run(
        _serve_webdav_and_dashboard(
            vault, index_db, cache, health_guard, rate_limiter, args.webdav_port, args.dashboard_port
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
