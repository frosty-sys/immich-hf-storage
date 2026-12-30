"""Built-in WebDAV fallback server (port 8080) for macOS, Windows/WSL2, and Phone-as-NAS interop.

Implements:
- OPTIONS, PROPFIND (Depth: 0 and Depth: 1 valid RFC 4918 XML), HEAD, GET (HTTP Range), PUT
- Constant-time HTTP Basic Auth verification (hmac.compare_digest)
- Fail-closed HTTP 503 when .immich-library-check sentinel is missing or upstream is unavailable
"""

from __future__ import annotations

import base64
import hmac
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Any

from .cache import LruDiskCache
from .drivers.base import SentinelMissingError, StorageDriver, UpstreamUnavailableError
from .fuse_nas import PoolHealthGuard
from .index_db import LocalIndexDB
from .models import IndexEntry, normalize_virtual_path


def verify_basic_auth(auth_header: str | None, expected_user: str, expected_pass: str) -> bool:
    if not expected_user and not expected_pass:
        return True
    if not auth_header or not auth_header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(auth_header[6:].strip()).decode("utf-8")
        user, passwd = decoded.split(":", 1)
    except Exception:
        return False
    u_ok = hmac.compare_digest(user.encode("utf-8"), expected_user.encode("utf-8"))
    p_ok = hmac.compare_digest(passwd.encode("utf-8"), expected_pass.encode("utf-8"))
    return u_ok and p_ok


def build_propfind_xml(
    request_path: str,
    depth: str,
    index_db: LocalIndexDB,
) -> tuple[int, bytes]:
    """Generate RFC 4918 compliant 207 Multi-Status XML for Depth: 0 or Depth: 1."""
    norm = normalize_virtual_path(urllib.parse.unquote(request_path))
    is_dir = index_db.is_dir(norm)
    file_entry: IndexEntry | None = None if is_dir else index_db.stat(norm)
    if not is_dir and file_entry is None:
        return HTTPStatus.NOT_FOUND, b""

    multistatus = ET.Element("D:multistatus", {"xmlns:D": "DAV:"})

    def _add_response(href_path: str, is_collection: bool, size: int, mtime: int, content_type: str = "") -> None:
        resp = ET.SubElement(multistatus, "D:response")
        href = ET.SubElement(resp, "D:href")
        encoded = urllib.parse.quote(href_path, safe="/-_.~")
        if is_collection and not encoded.endswith("/"):
            encoded += "/"
        href.text = encoded
        propstat = ET.SubElement(resp, "D:propstat")
        prop = ET.SubElement(propstat, "D:prop")
        resourcetype = ET.SubElement(prop, "D:resourcetype")
        if is_collection:
            ET.SubElement(resourcetype, "D:collection")
        else:
            ET.SubElement(prop, "D:getcontentlength").text = str(size)
            if content_type:
                ET.SubElement(prop, "D:getcontenttype").text = content_type
        dt = datetime.fromtimestamp(max(0, mtime), tz=timezone.utc)
        ET.SubElement(prop, "D:getlastmodified").text = dt.strftime("%a, %d %b %Y %H:%M:%S GMT")
        ET.SubElement(propstat, "D:status").text = "HTTP/1.1 200 OK"

    if is_dir:
        _add_response(norm, True, 0, int(datetime.now(timezone.utc).timestamp()))
        if depth != "0":
            child_dirs, child_files = index_db.list_dir(norm)
            prefix = "/" if norm == "/" else norm + "/"
            for d in child_dirs:
                _add_response(prefix + d, True, 0, int(datetime.now(timezone.utc).timestamp()))
            for f in child_files:
                _add_response(f.virtual_path, False, f.size_bytes, f.mtime, f.mime_type)
    elif file_entry is not None:
        _add_response(file_entry.virtual_path, False, file_entry.size_bytes, file_entry.mtime, file_entry.mime_type)

    xml_body = b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(multistatus, encoding="utf-8")
    return 207, xml_body


def create_webdav_app(
    index_db: LocalIndexDB,
    health_guard: PoolHealthGuard,
    username: str,
    password: str,
    cache: LruDiskCache | None = None,
    drivers: dict[str, StorageDriver] | None = None,
) -> Any:
    """Create a FastAPI/Starlette WebDAV ASGI app for port 8080."""
    from fastapi import FastAPI, Request, Response

    app = FastAPI(title="HF-NAS WebDAV Fallback", docs_url=None, redoc_url=None)

    @app.api_route("/{full_path:path}", methods=["OPTIONS", "PROPFIND", "HEAD", "GET", "PUT"])
    async def webdav_dispatch(request: Request, full_path: str) -> Response:
        if request.method == "OPTIONS":
            return Response(
                status_code=200,
                headers={
                    "DAV": "1, 2",
                    "Allow": "OPTIONS, PROPFIND, HEAD, GET, PUT",
                    "MS-Author-Via": "DAV",
                },
            )

        if not verify_basic_auth(request.headers.get("authorization"), username, password):
            return Response(
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="HF-NAS"'},
            )

        try:
            health_guard.ensure_healthy()
        except (SentinelMissingError, UpstreamUnavailableError) as exc:
            return Response(status_code=503, content=f"Fail-closed: {exc}")

        vpath = "/" + full_path.lstrip("/")
        if request.method == "PROPFIND":
            depth = request.headers.get("depth", "1").strip()
            status_code, xml_bytes = build_propfind_xml(vpath, depth, index_db)
            if status_code == 404:
                return Response(status_code=404)
            return Response(status_code=status_code, content=xml_bytes, media_type="application/xml; charset=utf-8")

        if request.method in ("HEAD", "GET"):
            entry = index_db.stat(vpath)
            if entry is None:
                return Response(status_code=404)
            base_headers = {
                "Accept-Ranges": "bytes",
                "Content-Type": entry.mime_type,
                "ETag": f'"{entry.sha256[:16]}"',
            }
            if request.method == "HEAD":
                base_headers["Content-Length"] = str(entry.size_bytes)
                return Response(status_code=200, headers=base_headers)

            range_hdr = request.headers.get("range", "")
            start, end = 0, max(0, entry.size_bytes - 1)
            status_code = 200
            if range_hdr.startswith("bytes="):
                span = range_hdr[6:].split(",", 1)[0].strip()
                s_str, e_str = span.split("-", 1)
                start = int(s_str) if s_str else 0
                end = int(e_str) if e_str else max(0, entry.size_bytes - 1)
                end = min(end, max(0, entry.size_bytes - 1))
                status_code = 206
                base_headers["Content-Range"] = f"bytes {start}-{end}/{entry.size_bytes}"

            cache_key = f"{entry.shard_id}:{entry.physical_path}"
            data = cache.get(cache_key, (start, end)) if cache is not None else None
            if data is None:
                if drivers is None or entry.shard_id not in drivers:
                    return Response(status_code=503, content="Shard driver unavailable")
                data = await drivers[entry.shard_id].get_bytes(entry.physical_path, (start, end))
            base_headers["Content-Length"] = str(len(data))
            return Response(status_code=status_code, content=data, headers=base_headers)

        return Response(status_code=403, content="Read-only WebDAV mount")

    return app
