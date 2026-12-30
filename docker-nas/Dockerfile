# Multi-stage Dockerfile for HF-NAS for Immich Virtual NAS
# Supports linux/amd64 and linux/arm64 with libfuse3 / pyfuse3 + WebDAV fallback + FastAPI dashboard
FROM python:3.11-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      pkg-config \
      libfuse3-dev \
      libssl-dev \
      libffi-dev \
      zlib1g-dev \
      libjpeg62-turbo-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY requirements.txt .
RUN pip wheel --wheel-dir=/wheels -r requirements.txt

FROM python:3.11-slim-bookworm AS runtime

LABEL org.opencontainers.image.title="HF-NAS for Immich" \
      org.opencontainers.image.description="Multi-shard Hugging Face Virtual NAS & Storage Pooler with fail-closed pyfuse3 bridge for Immich External Libraries" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HFNAS_MODE=auto \
    HFNAS_MOUNT=/mnt/immich-pool \
    HFNAS_DB=/data/index.db \
    HFNAS_CACHE_DIR=/cache \
    HFNAS_CACHE_GB=10 \
    HFNAS_WEBDAV_PORT=8080 \
    HFNAS_DASHBOARD_PORT=8090

RUN apt-get update && apt-get install -y --no-install-recommends \
      fuse3 \
      libfuse3-3 \
      ca-certificates \
      tini \
      curl \
    && echo "user_allow_other" >> /etc/fuse.conf \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels

COPY hfnas ./hfnas
COPY scripts/check_host.sh /usr/local/bin/check_host.sh
RUN chmod +x /usr/local/bin/check_host.sh \
    && mkdir -p /data /cache /mnt/immich-pool

VOLUME ["/data", "/cache"]
EXPOSE 8080 8090

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8090/api/status | grep -q '"sentinel_healthy": true' || exit 1

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/check_host.sh"]
CMD ["python3", "-m", "hfnas.main"]
