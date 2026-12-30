"""Primary driver for Hugging Face Storage Buckets (S3-compatible / Xet-backed).

Hard constraints enforced:
- Uses ListObjectsV2 (?list-type=2&delimiter=/) exclusively. Never emits ListObjectsV1.
- Uses S3 Multipart Uploads for large files (>100 MB) with per-part retries.
- Supports HTTP Range reads for video streaming & chunked CSE decryption.
- Dynamically parses RateLimit / RateLimit-Policy headers with jittered exponential backoff.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Callable, Sequence

from ..models import ShardConfig
from ..ratelimit import AdaptiveRateLimiter
from .base import (
    ObjectNotFoundError,
    RemoteObjectInfo,
    StorageDriver,
    UpstreamUnavailableError,
)

MULTIPART_THRESHOLD_BYTES = 100 * 1024 * 1024  # 100 MiB
MULTIPART_PART_SIZE_BYTES = 64 * 1024 * 1024  # 64 MiB
MAX_RETRIES = 5


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def build_sigv4_headers(
    method: str,
    url: str,
    access_key: str,
    secret_key: str,
    region: str = "us-east-1",
    service: str = "s3",
    payload: bytes = b"",
    extra_headers: dict[str, str] | None = None,
    now: datetime | None = None,
) -> dict[str, str]:
    """Build AWS Signature Version 4 headers using Python stdlib only."""
    dt = now or datetime.now(timezone.utc)
    amz_date = dt.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = dt.strftime("%Y%m%d")
    parsed = urllib.parse.urlsplit(url)
    host = parsed.netloc
    payload_hash = _sha256_hex(payload)

    headers: dict[str, str] = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if extra_headers:
        for k, v in extra_headers.items():
            headers[k.lower()] = v.strip()

    sorted_keys = sorted(headers.keys())
    canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted_keys)
    signed_headers = ";".join(sorted_keys)

    q_items = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    q_items.sort(key=lambda kv: (kv[0], kv[1]))
    canonical_query = "&".join(
        f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}" for k, v in q_items
    )
    canonical_uri = urllib.parse.quote(parsed.path or "/", safe="/-_.~")
    canonical_req = "\n".join(
        [method.upper(), canonical_uri, canonical_query, canonical_headers, signed_headers, payload_hash]
    )
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, _sha256_hex(canonical_req.encode("utf-8"))])

    k_date = _hmac_sha256(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    k_signing = _hmac_sha256(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return headers


def parse_list_objects_v2_xml(xml_bytes: bytes) -> tuple[list[RemoteObjectInfo], list[str], str | None]:
    """Parse S3 ListObjectsV2 XML response."""
    root = ET.fromstring(xml_bytes)

    def _strip_ns(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    objects: list[RemoteObjectInfo] = []
    prefixes: list[str] = []
    next_token: str | None = None
    is_truncated = False

    for child in root:
        name = _strip_ns(child.tag)
        if name == "IsTruncated" and (child.text or "").lower() == "true":
            is_truncated = True
        elif name == "NextContinuationToken" and child.text:
            next_token = child.text.strip()
        elif name == "Contents":
            key = ""
            size = 0
            etag = ""
            lm = ""
            for f in child:
                fn = _strip_ns(f.tag)
                if fn == "Key" and f.text:
                    key = f.text
                elif fn == "Size" and f.text:
                    size = int(f.text)
                elif fn == "ETag" and f.text:
                    etag = f.text.strip('"')
                elif fn == "LastModified" and f.text:
                    lm = f.text
            if key:
                objects.append(RemoteObjectInfo(key=key, size=size, etag=etag, last_modified=lm))
        elif name == "CommonPrefixes":
            for f in child:
                if _strip_ns(f.tag) == "Prefix" and f.text:
                    prefixes.append(f.text)

    return objects, prefixes, (next_token if is_truncated else None)


class HfBucketDriver(StorageDriver):
    """Async S3-compatible driver for Hugging Face Storage Buckets."""

    def __init__(
        self,
        shard: ShardConfig,
        rate_limiter: AdaptiveRateLimiter | None = None,
        http_client: Any | None = None,
        request_fn: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__(shard, rate_limiter)
        self._http_client = http_client
        self._request_fn = request_fn
        endpoint = (shard.s3_endpoint or "https://s3.hf.co").rstrip("/")
        self._endpoint = endpoint
        parts = shard.repo_id.split("/", 1)
        self._namespace = parts[0] if len(parts) == 2 else ""
        self._bucket = parts[1] if len(parts) == 2 else shard.repo_id

    def _object_url(self, key: str, query: dict[str, str] | None = None) -> str:
        clean_key = key.lstrip("/")
        path = f"/{self._namespace}/{self._bucket}" + (f"/{clean_key}" if clean_key else "")
        qs = urllib.parse.urlencode(query) if query else ""
        return f"{self._endpoint}{path}" + (f"?{qs}" if qs else "")

    async def _send(
        self,
        method: str,
        url: str,
        body: bytes = b"",
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        headers = build_sigv4_headers(
            method=method,
            url=url,
            access_key=self.shard.s3_access_key,
            secret_key=self.shard.s3_secret_key,
            region=self.shard.region or "us",
            payload=body,
            extra_headers=extra_headers,
        )
        if self.shard.hf_token:
            headers.setdefault("x-hf-token", self.shard.hf_token)

        async with self.rate_limiter.semaphore:
            last_err: Exception | None = None
            for attempt in range(MAX_RETRIES):
                try:
                    if self._request_fn is not None:
                        resp_status, resp_headers, resp_body = await self._request_fn(method, url, headers, body)
                    else:
                        import httpx  # imported lazily for zero-dep unit tests

                        client = self._http_client
                        owns = client is None
                        if owns:
                            client = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=20.0))
                        try:
                            resp = await client.request(method, url, headers=headers, content=body)
                            resp_status = resp.status_code
                            resp_headers = dict(resp.headers)
                            resp_body = resp.content
                        finally:
                            if owns:
                                await client.aclose()

                    self.rate_limiter.update_from_headers(resp_headers)
                    if resp_status == 429 or resp_status in (500, 502, 503, 504):
                        delay = self.rate_limiter.compute_backoff(attempt, resp_headers)
                        if attempt + 1 < MAX_RETRIES:
                            await asyncio.sleep(delay)
                            continue
                        raise UpstreamUnavailableError(
                            f"S3 upstream returned HTTP {resp_status} for {method} {url} after {MAX_RETRIES} retries"
                        )
                    return resp_status, resp_headers, resp_body
                except UpstreamUnavailableError:
                    raise
                except Exception as exc:
                    last_err = exc
                    if attempt + 1 < MAX_RETRIES:
                        await asyncio.sleep(self.rate_limiter.compute_backoff(attempt))
                        continue
            raise UpstreamUnavailableError(f"S3 request failed for {method} {url}: {last_err}")

    async def list_prefix(self, prefix: str = "", delimiter: str = "/") -> tuple[list[RemoteObjectInfo], list[str]]:
        """List objects using S3 ListObjectsV2 exclusively with Delimiter='/'."""
        all_objects: list[RemoteObjectInfo] = []
        all_prefixes: list[str] = []
        token: str | None = None
        while True:
            query: dict[str, str] = {"list-type": "2", "delimiter": delimiter, "max-keys": "1000"}
            if prefix:
                query["prefix"] = prefix
            if token:
                query["continuation-token"] = token
            url = self._object_url("", query=query)
            status, _, body = await self._send("GET", url)
            if status == 404:
                return [], []
            if status >= 400:
                raise UpstreamUnavailableError(f"ListObjectsV2 failed HTTP {status}")
            objs, prefs, next_tok = parse_list_objects_v2_xml(body)
            all_objects.extend(objs)
            all_prefixes.extend(prefs)
            if not next_tok:
                break
            token = next_tok
        return all_objects, all_prefixes

    async def get_bytes(self, key: str, byte_range: tuple[int, int] | None = None) -> bytes:
        extra: dict[str, str] = {}
        if byte_range is not None:
            extra["range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
        status, _, body = await self._send("GET", self._object_url(key), extra_headers=extra)
        if status == 404:
            raise ObjectNotFoundError(key)
        if status not in (200, 206):
            raise UpstreamUnavailableError(f"GET {key} failed HTTP {status}")
        return body

    async def head_object(self, key: str) -> RemoteObjectInfo | None:
        status, headers, _ = await self._send("HEAD", self._object_url(key))
        if status == 404:
            return None
        if status >= 400:
            raise UpstreamUnavailableError(f"HEAD {key} failed HTTP {status}")
        lower = {k.lower(): v for k, v in headers.items()}
        return RemoteObjectInfo(
            key=key,
            size=int(lower.get("content-length", "0") or 0),
            etag=lower.get("etag", "").strip('"'),
            last_modified=lower.get("last-modified", ""),
        )

    async def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        if len(data) > MULTIPART_THRESHOLD_BYTES:
            await self.put_multipart(key, data, content_type=content_type)
            return
        status, _, _ = await self._send(
            "PUT",
            self._object_url(key),
            body=data,
            extra_headers={"content-type": content_type},
        )
        if status not in (200, 201, 204):
            raise UpstreamUnavailableError(f"PUT {key} failed HTTP {status}")

    async def put_multipart(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        part_size: int = MULTIPART_PART_SIZE_BYTES,
    ) -> None:
        init_url = self._object_url(key, query={"uploads": ""})
        status, _, init_body = await self._send(
            "POST", init_url, extra_headers={"content-type": content_type}
        )
        if status not in (200, 201):
            raise UpstreamUnavailableError(f"CreateMultipartUpload failed HTTP {status}")
        root = ET.fromstring(init_body)
        upload_id = next(
            (el.text.strip() for el in root.iter() if el.tag.endswith("UploadId") and el.text),
            "",
        )
        if not upload_id:
            raise UpstreamUnavailableError("Missing UploadId in CreateMultipartUpload response")

        etags: list[tuple[int, str]] = []
        try:
            offset = 0
            part_num = 1
            while offset < len(data):
                chunk = data[offset : offset + part_size]
                part_url = self._object_url(key, query={"partNumber": str(part_num), "uploadId": upload_id})
                ps, pheaders, _ = await self._send("PUT", part_url, body=chunk)
                if ps not in (200, 201):
                    raise UpstreamUnavailableError(f"UploadPart {part_num} failed HTTP {ps}")
                etag = {k.lower(): v for k, v in pheaders.items()}.get("etag", "").strip('"')
                etags.append((part_num, etag))
                offset += len(chunk)
                part_num += 1

            parts_xml = "".join(
                f"<Part><PartNumber>{pn}</PartNumber><ETag>\"{et}\"</ETag></Part>" for pn, et in etags
            )
            complete_xml = f"<CompleteMultipartUpload>{parts_xml}</CompleteMultipartUpload>".encode("utf-8")
            complete_url = self._object_url(key, query={"uploadId": upload_id})
            cs, _, _ = await self._send(
                "POST",
                complete_url,
                body=complete_xml,
                extra_headers={"content-type": "application/xml"},
            )
            if cs not in (200, 201):
                raise UpstreamUnavailableError(f"CompleteMultipartUpload failed HTTP {cs}")
        except Exception:
            try:
                await self._send("DELETE", self._object_url(key, query={"uploadId": upload_id}))
            except Exception:
                pass
            raise

    async def put_batch(self, items: Sequence[tuple[str, bytes, str]]) -> None:
        await asyncio.gather(*(self.put_bytes(k, d, ct) for k, d, ct in items))

    async def delete_object(self, key: str) -> None:
        status, _, _ = await self._send("DELETE", self._object_url(key))
        if status not in (200, 204, 404):
            raise UpstreamUnavailableError(f"DELETE {key} failed HTTP {status}")
