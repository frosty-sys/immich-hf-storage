"""Unit & protocol verification tests runnable with BOTH pytest and python3 -m unittest."""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKER_NAS = ROOT / "docker-nas"
if str(DOCKER_NAS) not in sys.path:
    sys.path.insert(0, str(DOCKER_NAS))

from hfnas.allocator import InsufficientPoolCapacityError, ShardAllocator  # noqa: E402
from hfnas.crypto import (  # noqa: E402
    VaultCryptoError,
    decrypt_cse_blob,
    decrypt_index_envelope,
    decrypt_vault_bytes,
    encrypt_cse_blob,
    encrypt_vault_bytes,
)
from hfnas.drivers.base import SentinelMissingError, UpstreamUnavailableError  # noqa: E402
from hfnas.drivers.hf_bucket import HfBucketDriver, parse_list_objects_v2_xml  # noqa: E402
from hfnas.drivers.hf_dataset import HfDatasetDriver  # noqa: E402
from hfnas.fuse_nas import PoolHealthGuard  # noqa: E402
from hfnas.index_db import LocalIndexDB  # noqa: E402
from hfnas.models import (  # noqa: E402
    IndexEntry,
    ShardConfig,
    build_physical_path,
    build_virtual_path,
)
from hfnas.ratelimit import AdaptiveRateLimiter, parse_rate_limit_headers  # noqa: E402
from hfnas.webdav_server import build_propfind_xml, verify_basic_auth  # noqa: E402


class TestHfNasProtocol(unittest.TestCase):
    def test_cross_platform_crypto_vector_parity(self) -> None:
        vec = json.loads((ROOT / "spec" / "crypto_test_vector.json").read_text(encoding="utf-8"))
        v = vec["vault"]
        blob = base64.b64decode(v["vault_enc_b64"])
        decrypted = decrypt_vault_bytes(blob, v["passphrase"], iterations=v["iterations"])
        self.assertEqual(decrypted.decode("utf-8"), v["plaintext_utf8"])

        # Tampered byte must fail GCM authentication
        tampered = bytearray(blob)
        tampered[-1] ^= 0xFF
        with self.assertRaises(VaultCryptoError):
            decrypt_vault_bytes(bytes(tampered), v["passphrase"], iterations=v["iterations"])

        # HFNI index envelope vector
        idx_v = vec["index_envelope"]
        idx_key = bytes.fromhex(idx_v["key_hex"])
        idx_blob = base64.b64decode(idx_v["hfni_b64"])
        self.assertEqual(decrypt_index_envelope(idx_blob, idx_key).decode("utf-8"), idx_v["plaintext_utf8"])

    def test_chunked_cse_roundtrip(self) -> None:
        key = bytes.fromhex("22" * 32)
        payload = b"HFNAS-VIDEO-DATA-" * 15000  # multi-chunk with small chunk size
        enc = encrypt_cse_blob(payload, key, chunk_size=65536)
        self.assertTrue(enc.startswith(b"HFNC\x01"))
        dec = decrypt_cse_blob(enc, key)
        self.assertEqual(dec, payload)

    def test_virtual_and_physical_paths_immutable_and_sharded(self) -> None:
        sha = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
        vp = build_virtual_path(sha, "../DCIM/My Vacation (2026)!.JPG", 1767101850, 1767101900)
        pp = build_physical_path(sha, "../DCIM/My Vacation (2026)!.JPG", 1767101850, 1767101900, encrypted=False)
        pp_enc = build_physical_path(sha, "photo.jpg", 1767101850, 1767101900, encrypted=True)
        self.assertEqual(vp, "/2025/12/9f86d081884c7d65_My_Vacation_2026.jpg")
        self.assertEqual(pp, "blobs/2025/12/9f/9f86d081884c7d65.jpg")
        self.assertEqual(pp_enc, "blobs/2025/12/9f/9f86d081884c7d65.jpg.enc")

    def test_shard_allocator_spillover_and_quota_warnings(self) -> None:
        s1 = ShardConfig("shard_01", "S1", "hf_bucket", repo_id="u/b1", max_bytes=1000, used_bytes=810, priority=1)
        s2 = ShardConfig("shard_02", "S2", "hf_bucket", repo_id="u/b2", max_bytes=1000, used_bytes=920, priority=2)
        s3 = ShardConfig("shard_03", "S3", "hf_bucket", repo_id="u/b3", max_bytes=1000, used_bytes=100, priority=3)
        alloc = ShardAllocator([s3, s1, s2])

        # Incoming 250 bytes skips s1 (810+250 >= 1000) and s2 (920+250 >= 1000), lands on s3
        chosen = alloc.allocate(250)
        self.assertEqual(chosen.shard_id, "shard_03")

        warnings = {w.shard_id: w.level for w in alloc.check_quotas()}
        self.assertEqual(warnings["shard_01"], "WARN_80")
        self.assertEqual(warnings["shard_02"], "CRITICAL_90")
        self.assertNotIn("shard_03", warnings)

        with self.assertRaises(InsufficientPoolCapacityError):
            alloc.allocate(9999)

    def test_deterministic_delta_merge_tombstone_and_compaction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = LocalIndexDB(Path(tmp) / "index.db")
            try:
                base = IndexEntry(
                    op="upsert",
                    id="abc1",
                    sha256="abc1" * 16,
                    virtual_path="/2026/12/abc1_photo.jpg",
                    shard_id="shard_01",
                    physical_path="blobs/2026/12/ab/abc1.jpg",
                    size_bytes=500,
                    mtime=100,
                    device_id="android",
                    updated_at=100,
                )
                self.assertTrue(db.apply_entry(base))

                # Older entry must be ignored
                stale = IndexEntry(**{**base.to_dict(), "updated_at": 90, "size_bytes": 999})
                self.assertFalse(db.apply_entry(stale))
                self.assertEqual(db.stat("/2026/12/abc1_photo.jpg").size_bytes, 500)

                # Same timestamp: delete tombstone beats upsert
                tombstone = IndexEntry(**{**base.to_dict(), "op": "delete", "updated_at": 100})
                self.assertTrue(db.apply_entry(tombstone))
                self.assertIsNone(db.stat("/2026/12/abc1_photo.jpg"))

                # Trigger auto-compaction flag when >25 deltas applied
                for i in range(26):
                    db.apply_delta_file(f"{1767100000 + i}_android.jsonl.enc", [])
                self.assertTrue(db.needs_compaction(25))
            finally:
                db.close()

    def test_s3_list_objects_v2_and_ratelimit_backoff(self) -> None:
        seen_urls: list[str] = []
        calls = {"n": 0}

        async def fake_request(method: str, url: str, headers: dict[str, str], body: bytes):
            seen_urls.append(url)
            calls["n"] += 1
            if calls["n"] == 1:
                return 429, {"RateLimit": '"api";r=0;t=1', "RateLimit-Policy": '"api";q=100;w=60'}, b""
            xml = (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                b"<IsTruncated>false</IsTruncated>"
                b"<Contents><Key>blobs/2026/12/aa/aabb.jpg</Key><Size>42</Size></Contents>"
                b"<CommonPrefixes><Prefix>blobs/2026/11/</Prefix></CommonPrefixes>"
                b"</ListBucketResult>"
            )
            return 200, {"RateLimit": '"api";r=85;t=50', "RateLimit-Policy": '"api";q=100;w=60'}, xml

        shard = ShardConfig(
            "shard_01", "S1", "hf_bucket", repo_id="owner/bucket", s3_access_key="HFAK1", s3_secret_key="sec"
        )
        rl = AdaptiveRateLimiter(max_concurrency=2, base_delay=0.01, max_delay=0.05)
        drv = HfBucketDriver(shard, rate_limiter=rl, request_fn=fake_request)
        objs, prefs = asyncio.run(drv.list_prefix("blobs/2026/", delimiter="/"))
        self.assertTrue(all("list-type=2" in u and "delimiter=%2F" in u for u in seen_urls))
        self.assertEqual(len(objs), 1)
        self.assertEqual(prefs, ["blobs/2026/11/"])
        parsed = parse_rate_limit_headers({"RateLimit": '"api";r=85;t=50', "RateLimit-Policy": '"api";q=100;w=60'})
        self.assertEqual(parsed.headroom_pct(), 85.0)

    def test_dataset_driver_stale_xet_recovery(self) -> None:
        attempts = {"pre": 0}

        async def fake_request(method: str, url: str, headers: dict[str, str], body: bytes):
            if "/preupload/" in url:
                attempts["pre"] += 1
                if attempts["pre"] == 1:
                    return 400, {}, b"stale xet write token / missing lfs pointer"
                return 200, {"x-xet-write-token": "fresh-tok"}, b"{}"
            return 200, {}, b"{}"

        shard = ShardConfig("s2", "Fallback", "hf_dataset", repo_id="owner/ds", hf_token="dummy")
        drv = HfDatasetDriver(shard, request_fn=fake_request)
        asyncio.run(drv.put_bytes("blobs/2026/12/aa/aabb.jpg", b"hello"))
        self.assertEqual(attempts["pre"], 2)

    def test_fail_closed_sentinel_guard(self) -> None:
        missing_guard = PoolHealthGuard(sentinel_checker=lambda: False, ttl_seconds=0.0)
        with self.assertRaises(SentinelMissingError):
            missing_guard.ensure_healthy()

        def _boom() -> bool:
            raise UpstreamUnavailableError("HTTP 503")

        outage_guard = PoolHealthGuard(sentinel_checker=_boom, ttl_seconds=0.0)
        with self.assertRaises(UpstreamUnavailableError):
            outage_guard.ensure_healthy()

    def test_webdav_propfind_xml_and_constant_time_auth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = LocalIndexDB(Path(tmp) / "index.db")
            try:
                db.apply_entry(
                    IndexEntry(
                        op="upsert",
                        id="id1",
                        sha256="11" * 32,
                        virtual_path="/2026/12/id1_cat.jpg",
                        shard_id="shard_01",
                        physical_path="blobs/2026/12/11/id1.jpg",
                        size_bytes=1234,
                        mtime=1767105600,
                        mime_type="image/jpeg",
                    )
                )
                code0, xml0 = build_propfind_xml("/", "0", db)
                self.assertEqual(code0, 207)
                root0 = ET.fromstring(xml0)
                self.assertEqual(len(root0.findall("{DAV:}response")), 1)

                code1, xml1 = build_propfind_xml("/2026/12", "1", db)
                self.assertEqual(code1, 207)
                root1 = ET.fromstring(xml1)
                self.assertEqual(len(root1.findall("{DAV:}response")), 2)

                creds = base64.b64encode(b"immich:secretpass").decode("ascii")
                self.assertTrue(verify_basic_auth(f"Basic {creds}", "immich", "secretpass"))
                self.assertFalse(verify_basic_auth(f"Basic {creds}", "immich", "wrong"))
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
