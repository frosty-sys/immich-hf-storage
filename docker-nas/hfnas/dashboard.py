"""Minimal FastAPI status & setup dashboard (port 8090) with Android QR pairing."""

from __future__ import annotations

import base64
import html
import io
import json
from typing import Any

from .allocator import ShardAllocator
from .bootstrap import compact_index_if_needed
from .cache import LruDiskCache
from .fuse_nas import PoolHealthGuard
from .index_db import LocalIndexDB
from .models import VaultPayload
from .ratelimit import AdaptiveRateLimiter


def _generate_qr_data_uri(payload: str) -> str:
    try:
        import qrcode  # type: ignore

        img = qrcode.make(payload)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


def create_dashboard_app(
    vault: VaultPayload,
    index_db: LocalIndexDB,
    health_guard: PoolHealthGuard,
    cache: LruDiskCache,
    rate_limiter: AdaptiveRateLimiter,
    webdav_url: str = "http://localhost:8080/",
) -> Any:
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse, JSONResponse

    app = FastAPI(title="HF-NAS Status Dashboard")

    def _status_dict() -> dict[str, Any]:
        allocator = ShardAllocator(vault.shards)
        used, total = allocator.total_capacity()
        warnings = [w.__dict__ for w in allocator.check_quotas()]
        return {
            "pool_name": vault.pool_name,
            "revision": vault.revision,
            "total_files": index_db.count_files(),
            "used_bytes": used,
            "max_bytes": total,
            "cache_used_bytes": cache.used_bytes(),
            "cache_hit_rate_pct": round(cache.hit_rate_pct(), 1),
            "rate_limit_headroom_pct": rate_limiter.last_state.headroom_pct(),
            "sentinel_healthy": health_guard.is_healthy(),
            "sentinel_error": health_guard.last_error,
            "quota_warnings": warnings,
            "shards": [
                {
                    "shard_id": s.shard_id,
                    "label": s.label,
                    "backend": s.backend,
                    "repo_id": s.repo_id,
                    "used_bytes": s.used_bytes,
                    "max_bytes": s.max_bytes,
                    "pct": round(s.usage_ratio() * 100.0, 1),
                    "read_only": s.read_only,
                    "is_metadata_mirror": s.is_metadata_mirror,
                }
                for s in vault.shards
            ],
            "webdav_url": webdav_url,
        }

    @app.get("/api/status")
    async def api_status() -> JSONResponse:
        return JSONResponse(_status_dict())

    @app.post("/api/compact")
    async def api_compact() -> JSONResponse:
        compacted = await compact_index_if_needed(vault, index_db, force=True)
        return JSONResponse({"compacted": compacted, "revision": index_db.get_meta("revision", "0")})

    @app.get("/", response_class=HTMLResponse)
    async def home() -> HTMLResponse:
        st = _status_dict()
        qr_payload = json.dumps({"pool_name": vault.pool_name, "webdav_url": webdav_url, "revision": vault.revision})
        qr_uri = _generate_qr_data_uri(qr_payload)
        bars_html = ""
        for s in st["shards"]:
            pct = min(100.0, float(s["pct"]))
            color = "#ef4444" if pct >= 90 else ("#f59e0b" if pct >= 80 else "#4f46e5")
            bars_html += (
                f'<div class="card"><div class="row"><strong>{html.escape(s["label"])}</strong>'
                f'<span>{s["used_bytes"]/1e9:.1f} / {s["max_bytes"]/1e9:.1f} GB ({pct:.1f}%)</span></div>'
                f'<div class="bar"><div style="width:{pct}%;background:{color}"></div></div>'
                f'<small>{html.escape(s["backend"])} • {html.escape(s["repo_id"])}</small></div>'
            )
        sentinel_badge = "HEALTHY" if st["sentinel_healthy"] else "FAIL-CLOSED"
        sentinel_color = "#10b981" if st["sentinel_healthy"] else "#ef4444"
        qr_block = (
            f'<img src="{qr_uri}" alt="Android Pairing QR" style="width:180px;border-radius:16px;background:#fff;padding:8px"/>'
            if qr_uri
            else f'<code>{html.escape(qr_payload)}</code>'
        )
        page = f"""<!doctype html><html><head><meta charset="utf-8"><title>HF-NAS Dashboard</title>
<style>body{{font-family:system-ui,sans-serif;background:#0f1117;color:#e5e7eb;max-width:860px;margin:2rem auto;padding:0 1rem}}
.card{{background:#181b25;border:1px solid #2b3042;border-radius:18px;padding:1rem 1.25rem;margin:.75rem 0}}
.row{{display:flex;justify-content:space-between;align-items:center}}.bar{{height:12px;background:#262b3d;border-radius:99px;overflow:hidden;margin:.5rem 0}}
.bar div{{height:100%;border-radius:99px}}button{{background:#4f46e5;color:#fff;border:0;border-radius:99px;padding:.65rem 1.2rem;font-weight:600;cursor:pointer}}
.pill{{display:inline-block;padding:.25rem .7rem;border-radius:99px;font-size:.8rem;font-weight:700;background:{sentinel_color};color:#fff}}</style></head>
<body><div class="row"><h1>HF-NAS for Immich</h1><span class="pill">{sentinel_badge}</span></div>
<div class="card"><div class="row"><div><strong>Combined Pool</strong><div>{st["used_bytes"]/1e9:.2f} / {st["max_bytes"]/1e9:.2f} GB • {st["total_files"]} files</div></div>
<div>Cache hit rate: <strong>{st["cache_hit_rate_pct"]}%</strong></div></div></div>
{bars_html}
<div class="card row"><div><strong>Maintenance</strong><div>WebDAV URL: <code>{html.escape(webdav_url)}</code></div></div>
<button onclick="fetch('/api/compact',{{method:'POST'}}).then(()=>location.reload())">Compact Index</button></div>
<div class="card"><strong>Pair Android App</strong><div style="margin-top:.75rem">{qr_block}</div></div></body></html>"""
        return HTMLResponse(page)

    return app
