"""Fallback driver for private Hugging Face Dataset repositories.

Uses Hub REST API:
- POST /api/datasets/<owner>/<repo>/preupload/main
- POST /api/datasets/<owner>/<repo>/commit/main (application/x-ndjson)

Hard constraints:
- Batches 50-100 files per commit to prevent Git history bloat.
- Detects HTTP 400 / missing-LFS-pointer / stale Xet write-token errors and invalidates
  cached write tokens before retrying.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import urllib.parse
from typing import Any, Callable, Sequence

from ..models import ShardConfig
from ..ratelimit import AdaptiveRateLimiter
from .base import (
    ObjectNotFoundError,
    RemoteObjectInfo,
    StorageDriver,
    UpstreamUnavailableError,
)

DEFAULT_COMMIT_BATCH_SIZE = 75  # Strictly inside 50-100 files per commit
MAX_RETRIES = 4
HUB_BASE = "https://huggingface.co"


def _is_stale_xet_or_lfs_error(status: int, body: bytes) -> bool:
    if status != 400:
        return False
    text = body.decode("utf-8", errors="ignore").lower()
    markers = (
        "lfs pointer",
        "missing lfs",
        "xet",
        "write token",
        "invalid token",
        "stale",
        "bad pointer",
    )
    return any(m in text for m in markers)


class HfDatasetDriver(StorageDriver):
    """Fallback storage driver backed by private HF Dataset repositories."""

    def __init__(
        self,
        shard: ShardConfig,
        rate_limiter: AdaptiveRateLimiter | None = None,
        request_fn: Callable[..., Any] | None = None,
        batch_size: int = DEFAULT_COMMIT_BATCH_SIZE,
    ) -> None:
        super().__init__(shard, rate_limiter)
        self._request_fn = request_fn
        self.batch_size = max(50, min(100, batch_size))
        self._xet_write_token: str | None = None

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        h: dict[str, str] = {"authorization": f"Bearer {self.shard.hf_token}"}
        if content_type:
            h["content-type"] = content_type
        if self._xet_write_token:
            h["x-xet-write-token"] = self._xet_write_token
        return h

    def invalidate_xet_cache(self) -> None:
        self._xet_write_token = None

    async def _send(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes]:
        async with self.rate_limiter.semaphore:
            last_err: Exception | None = None
            for attempt in range(MAX_RETRIES):
                try:
                    if self._request_fn is not None:
                        status, resp_headers, resp_body = await self._request_fn(method, url, headers, body)
                    else:
                        import httpx

                        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=20.0)) as client:
                            resp = await client.request(method, url, headers=headers, content=body)
                            status = resp.status_code
                            resp_headers = dict(resp.headers)
                            resp_body = resp.content
                    self.rate_limiter.update_from_headers(resp_headers)
                    if status == 429 or status in (500, 502, 503, 504):
                        if attempt + 1 < MAX_RETRIES:
                            await asyncio.sleep(self.rate_limiter.compute_backoff(attempt, resp_headers))
                            continue
                        raise UpstreamUnavailableError(f"HF Hub returned HTTP {status} for {method} {url}")
                    return status, resp_headers, resp_body
                except UpstreamUnavailableError:
                    raise
                except Exception as exc:
                    last_err = exc
                    if attempt + 1 < MAX_RETRIES:
                        await asyncio.sleep(self.rate_limiter.compute_backoff(attempt))
                        continue
            raise UpstreamUnavailableError(f"HF Hub request failed: {last_err}")

    async def list_prefix(self, prefix: str = "", delimiter: str = "/") -> tuple[list[RemoteObjectInfo], list[str]]:
        encoded_prefix = urllib.parse.quote(prefix.strip("/"), safe="/")
        url = f"{HUB_BASE}/api/datasets/{self.shard.repo_id}/tree/main"
        if encoded_prefix:
            url = f"{url}/{encoded_prefix}"
        status, _, body = await self._send("GET", url, self._headers())
        if status == 404:
            return [], []
        if status >= 400:
            raise UpstreamUnavailableError(f"Dataset tree list failed HTTP {status}")
        items = json.loads(body.decode("utf-8"))
        objects: list[RemoteObjectInfo] = []
        prefixes: list[str] = []
        for entry in items:
            if entry.get("type") == "directory":
                prefixes.append(str(entry["path"]).rstrip("/") + "/")
            elif entry.get("type") == "file":
                objects.append(
                    RemoteObjectInfo(
                        key=str(entry["path"]),
                        size=int(entry.get("size", 0)),
                        etag=str(entry.get("oid", "")),
                    )
                )
        return objects, prefixes

    async def get_bytes(self, key: str, byte_range: tuple[int, int] | None = None) -> bytes:
        headers = self._headers()
        if byte_range is not None:
            headers["range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
        encoded = urllib.parse.quote(key.lstrip("/"), safe="/")
        url = f"{HUB_BASE}/datasets/{self.shard.repo_id}/resolve/main/{encoded}"
        status, _, body = await self._send("GET", url, headers)
        if status == 404:
            raise ObjectNotFoundError(key)
        if status not in (200, 206):
            raise UpstreamUnavailableError(f"Dataset resolve {key} failed HTTP {status}")
        return body

    async def head_object(self, key: str) -> RemoteObjectInfo | None:
        encoded = urllib.parse.quote(key.lstrip("/"), safe="/")
        url = f"{HUB_BASE}/datasets/{self.shard.repo_id}/resolve/main/{encoded}"
        status, headers, _ = await self._send("HEAD", url, self._headers())
        if status == 404:
            return None
        if status >= 400:
            raise UpstreamUnavailableError(f"Dataset HEAD {key} failed HTTP {status}")
        lower = {k.lower(): v for k, v in headers.items()}
        return RemoteObjectInfo(
            key=key,
            size=int(lower.get("content-length", "0") or 0),
            etag=lower.get("etag", "").strip('"'),
        )

    async def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        await self.put_batch([(key, data, content_type)])

    async def put_batch(self, items: Sequence[tuple[str, bytes, str]]) -> None:
        if not items:
            return
        for start in range(0, len(items), self.batch_size):
            chunk = items[start : start + self.batch_size]
            await self._commit_chunk_with_xet_recovery(chunk)

    async def _commit_chunk_with_xet_recovery(self, chunk: Sequence[tuple[str, bytes, str]]) -> None:
        for recovery_attempt in range(2):
            preupload_url = f"{HUB_BASE}/api/datasets/{self.shard.repo_id}/preupload/main"
            pre_body = json.dumps(
                {
                    "files": [
                        {
                            "path": key.lstrip("/"),
                            "size": len(data),
                            "sample": base64.b64encode(data[:512]).decode("ascii"),
                        }
                        for key, data, _ in chunk
                    ]
                }
            ).encode("utf-8")
            ps, pheaders, pbody = await self._send(
                "POST", preupload_url, self._headers("application/json"), pre_body
            )
            if _is_stale_xet_or_lfs_error(ps, pbody) and recovery_attempt == 0:
                self.invalidate_xet_cache()
                continue
            if ps >= 400:
                raise UpstreamUnavailableError(f"preupload failed HTTP {ps}")

            # Refresh write token if provided by Hub
            new_tok = {k.lower(): v for k, v in pheaders.items()}.get("x-xet-write-token")
            if new_tok:
                self._xet_write_token = new_tok

            ndjson_lines = [
                json.dumps({"key": "header", "value": {"summary": f"hfnas batch ({len(chunk)} files)"}})
            ]
            for key, data, _ in chunk:
                ndjson_lines.append(
                    json.dumps(
                        {
                            "key": "file",
                            "value": {
                                "path": key.lstrip("/"),
                                "content": base64.b64encode(data).decode("ascii"),
                                "encoding": "base64",
                                "oid": hashlib.sha256(data).hexdigest(),
                            },
                        }
                    )
                )
            commit_url = f"{HUB_BASE}/api/datasets/{self.shard.repo_id}/commit/main"
            commit_body = ("\n".join(ndjson_lines) + "\n").encode("utf-8")
            cs, _, cbody = await self._send(
                "POST", commit_url, self._headers("application/x-ndjson"), commit_body
            )
            if _is_stale_xet_or_lfs_error(cs, cbody) and recovery_attempt == 0:
                self.invalidate_xet_cache()
                continue
            if cs >= 400:
                raise UpstreamUnavailableError(f"NDJSON commit failed HTTP {cs}")
            return

    async def delete_object(self, key: str) -> None:
        commit_url = f"{HUB_BASE}/api/datasets/{self.shard.repo_id}/commit/main"
        lines = [
            json.dumps({"key": "header", "value": {"summary": f"hfnas delete {key}"}}),
            json.dumps({"key": "deletedFile", "value": {"path": key.lstrip("/")}}),
        ]
        cs, _, _ = await self._send(
            "POST", commit_url, self._headers("application/x-ndjson"), ("\n".join(lines) + "\n").encode("utf-8")
        )
        if cs >= 400 and cs != 404:
            raise UpstreamUnavailableError(f"Dataset delete failed HTTP {cs}")
