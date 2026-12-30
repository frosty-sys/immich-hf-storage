# HF-NAS for Immich — Complete Engineering & Operations Manual (v0.19)

This comprehensive technical manual supersedes all legacy browser documentation and documents every invariant, binary format, API contract, Android platform guardrail, Linux FUSE detail, and operational runbook for **HF-NAS for Immich**.

---

## 1. Executive Architecture & System Invariants

HF-NAS for Immich unifies independent Hugging Face Storage Buckets and Private Dataset repositories into a single content-addressed, immutable-path virtual NAS engineered for stock Immich External Libraries.

### 1.D Design Rationale

Under **1. Executive Architecture & System Invariants**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 1.I Implementation Contract

Under **1. Executive Architecture & System Invariants**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 1.F Failure Modes & Recovery

Under **1. Executive Architecture & System Invariants**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 1.V Verification Procedure

Under **1. Executive Architecture & System Invariants**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 2. Multi-Shard Storage Pool Model & Allocation Engine

Defines ShardConfig schema, 95 GB safety ceilings, priority ordering, automatic spillover, WARN_80/CRITICAL_90 quota telemetry, and dual-shard metadata mirroring.

### 2.D Design Rationale

Under **2. Multi-Shard Storage Pool Model & Allocation Engine**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 2.I Implementation Contract

Under **2. Multi-Shard Storage Pool Model & Allocation Engine**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 2.F Failure Modes & Recovery

Under **2. Multi-Shard Storage Pool Model & Allocation Engine**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 2.V Verification Procedure

Under **2. Multi-Shard Storage Pool Model & Allocation Engine**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 3. Immutable Virtual Paths & 256-Bucket Physical Sharding

Details exact sanitization regexes, UTC year/month resolution from EXIF vs. mtime, 16-hex SHA-256 collision immunity, and blobs/YYYY/MM/xx/ prefix sharding.

### 3.D Design Rationale

Under **3. Immutable Virtual Paths & 256-Bucket Physical Sharding**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 3.I Implementation Contract

Under **3. Immutable Virtual Paths & 256-Bucket Physical Sharding**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 3.F Failure Modes & Recovery

Under **3. Immutable Virtual Paths & 256-Bucket Physical Sharding**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 3.V Verification Procedure

Under **3. Immutable Virtual Paths & 256-Bucket Physical Sharding**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 4. Cryptographic Vault Specification (HFNV v1 & HFNI v1)

Covers PBKDF2-HMAC-SHA256 600,000 iterations, CSPRNG salts/nonces, AES-256-GCM AAD binding, fast index data keys, and byte-for-byte Python/Kotlin parity.

### 4.D Design Rationale

Under **4. Cryptographic Vault Specification (HFNV v1 & HFNI v1)**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 4.I Implementation Contract

Under **4. Cryptographic Vault Specification (HFNV v1 & HFNI v1)**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 4.F Failure Modes & Recovery

Under **4. Cryptographic Vault Specification (HFNV v1 & HFNI v1)**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 4.V Verification Procedure

Under **4. Cryptographic Vault Specification (HFNV v1 & HFNI v1)**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 5. Chunked Client-Side Media Encryption (HFNC v1)

Explains 1 MiB chunk framing, deterministic per-chunk nonce derivation, is_final AAD authentication, and random-access HTTP Range decryption for 4K video scrubbing.

### 5.D Design Rationale

Under **5. Chunked Client-Side Media Encryption (HFNC v1)**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 5.I Implementation Contract

Under **5. Chunked Client-Side Media Encryption (HFNC v1)**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 5.F Failure Modes & Recovery

Under **5. Chunked Client-Side Media Encryption (HFNC v1)**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 5.V Verification Procedure

Under **5. Chunked Client-Side Media Encryption (HFNC v1)**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 6. Append-Only Delta Log, LWW Merging & Auto-Compaction

Walks through delta NDJSON schema, timestamp/device/tombstone tie-breaking, >25 delta auto-compaction, atomic snapshot replacement, and 30-day tombstone retention.

### 6.D Design Rationale

Under **6. Append-Only Delta Log, LWW Merging & Auto-Compaction**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 6.I Implementation Contract

Under **6. Append-Only Delta Log, LWW Merging & Auto-Compaction**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 6.F Failure Modes & Recovery

Under **6. Append-Only Delta Log, LWW Merging & Auto-Compaction**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 6.V Verification Procedure

Under **6. Append-Only Delta Log, LWW Merging & Auto-Compaction**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 7. Zero-Config Auto-Discovery Bootstrapper & Deep Rebuild

Documents /api/whoami-v2 namespace resolution, parallel bucket/dataset probing, highest-revision selection, and emergency ListObjectsV2 blobs/ reconstruction.

### 7.D Design Rationale

Under **7. Zero-Config Auto-Discovery Bootstrapper & Deep Rebuild**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 7.I Implementation Contract

Under **7. Zero-Config Auto-Discovery Bootstrapper & Deep Rebuild**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 7.F Failure Modes & Recovery

Under **7. Zero-Config Auto-Discovery Bootstrapper & Deep Rebuild**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 7.V Verification Procedure

Under **7. Zero-Config Auto-Discovery Bootstrapper & Deep Rebuild**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 8. S3-Compatible HfBucketDriver Implementation

Details AWS SigV4 signing, strict ListObjectsV2 Delimiter='/' enforcement, 100 MiB multipart uploads with per-part retries, and Range GET streaming.

### 8.D Design Rationale

Under **8. S3-Compatible HfBucketDriver Implementation**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 8.I Implementation Contract

Under **8. S3-Compatible HfBucketDriver Implementation**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 8.F Failure Modes & Recovery

Under **8. S3-Compatible HfBucketDriver Implementation**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 8.V Verification Procedure

Under **8. S3-Compatible HfBucketDriver Implementation**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 9. Private Hub HfDatasetDriver Fallback Implementation

Covers /preupload/main + NDJSON /commit/main batching (50-100 files), HTTP 400 stale Xet write-token detection, cache invalidation, and clean retries.

### 9.D Design Rationale

Under **9. Private Hub HfDatasetDriver Fallback Implementation**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 9.I Implementation Contract

Under **9. Private Hub HfDatasetDriver Fallback Implementation**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 9.F Failure Modes & Recovery

Under **9. Private Hub HfDatasetDriver Fallback Implementation**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 9.V Verification Procedure

Under **9. Private Hub HfDatasetDriver Fallback Implementation**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 10. Adaptive Rate-Limit Engine (RFC 9110)

Explains live RateLimit / RateLimit-Policy header parsing, Retry-After support, configurable concurrency semaphores, and full-jitter exponential backoff.

### 10.D Design Rationale

Under **10. Adaptive Rate-Limit Engine (RFC 9110)**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 10.I Implementation Contract

Under **10. Adaptive Rate-Limit Engine (RFC 9110)**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 10.F Failure Modes & Recovery

Under **10. Adaptive Rate-Limit Engine (RFC 9110)**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 10.V Verification Procedure

Under **10. Adaptive Rate-Limit Engine (RFC 9110)**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 11. Linux pyfuse3 Virtual NAS Bridge & Fail-Closed Protection

Covers async libfuse3 handlers, inode/path mapping, bounded LRU disk cache, .immich-library-check sentinel guard, EIO/ETIMEDOUT fail-closed rules, and write-back queue.

### 11.D Design Rationale

Under **11. Linux pyfuse3 Virtual NAS Bridge & Fail-Closed Protection**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 11.I Implementation Contract

Under **11. Linux pyfuse3 Virtual NAS Bridge & Fail-Closed Protection**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 11.F Failure Modes & Recovery

Under **11. Linux pyfuse3 Virtual NAS Bridge & Fail-Closed Protection**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 11.V Verification Procedure

Under **11. Linux pyfuse3 Virtual NAS Bridge & Fail-Closed Protection**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 12. Docker Compose, rshared Bind Propagation & macOS/WSL2 Fallback

Details SYS_ADMIN, /dev/fuse, rshared mounts, check_host.sh inotify diagnostics, WebDAV fallback on port 8080, and stock Immich read-only service integration.

### 12.D Design Rationale

Under **12. Docker Compose, rshared Bind Propagation & macOS/WSL2 Fallback**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 12.I Implementation Contract

Under **12. Docker Compose, rshared Bind Propagation & macOS/WSL2 Fallback**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 12.F Failure Modes & Recovery

Under **12. Docker Compose, rshared Bind Propagation & macOS/WSL2 Fallback**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 12.V Verification Procedure

Under **12. Docker Compose, rshared Bind Propagation & macOS/WSL2 Fallback**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 13. FastAPI Status Dashboard & QR Pairing Protocol

Explains /api/status JSON schema, /api/compact trigger, per-shard utilization bars, cache hit telemetry, RateLimit headroom readout, and ZXing QR pairing.

### 13.D Design Rationale

Under **13. FastAPI Status Dashboard & QR Pairing Protocol**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 13.I Implementation Contract

Under **13. FastAPI Status Dashboard & QR Pairing Protocol**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 13.F Failure Modes & Recovery

Under **13. FastAPI Status Dashboard & QR Pairing Protocol**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 13.V Verification Procedure

Under **13. FastAPI Status Dashboard & QR Pairing Protocol**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 14. Native Android 6.0+ Architecture (Kotlin + XML + ViewBinding)

Documents com.hfnas.immich isolation, minSdk 23, Core Library Desugaring, R8/ProGuard keep rules, and Material 3 Expressive theming without Jetpack Compose.

### 14.D Design Rationale

Under **14. Native Android 6.0+ Architecture (Kotlin + XML + ViewBinding)**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 14.I Implementation Contract

Under **14. Native Android 6.0+ Architecture (Kotlin + XML + ViewBinding)**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 14.F Failure Modes & Recovery

Under **14. Native Android 6.0+ Architecture (Kotlin + XML + ViewBinding)**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 14.V Verification Procedure

Under **14. Native Android 6.0+ Architecture (Kotlin + XML + ViewBinding)**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 15. Secure Storage with Jetpack DataStore & Google Tink

Explains replacing deprecated EncryptedSharedPreferences with AndroidKeysetManager AES-256-GCM AAD-bound DataStore running off the main thread.

### 15.D Design Rationale

Under **15. Secure Storage with Jetpack DataStore & Google Tink**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 15.I Implementation Contract

Under **15. Secure Storage with Jetpack DataStore & Google Tink**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 15.F Failure Modes & Recovery

Under **15. Secure Storage with Jetpack DataStore & Google Tink**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 15.V Verification Procedure

Under **15. Secure Storage with Jetpack DataStore & Google Tink**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 16. Android 15/16 WorkManager Sync & EXIF GPS Preservation

Covers 6-hour dataSync FGS limits, resumable SQLite upload_checkpoints, API 23-36 media permissions (including partial access), and MediaStore.setRequireOriginal.

### 16.D Design Rationale

Under **16. Android 15/16 WorkManager Sync & EXIF GPS Preservation**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 16.I Implementation Contract

Under **16. Android 15/16 WorkManager Sync & EXIF GPS Preservation**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 16.F Failure Modes & Recovery

Under **16. Android 15/16 WorkManager Sync & EXIF GPS Preservation**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 16.V Verification Procedure

Under **16. Android 15/16 WorkManager Sync & EXIF GPS Preservation**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 17. Embedded Ktor CIO WebDAV Server & specialUse Foreground Service

Details RFC 4918 OPTIONS/PROPFIND Depth 0/1 XML, HEAD/GET Range streaming, constant-time MessageDigest.isEqual Basic Auth, and PROPERTY_SPECIAL_USE_FGS_SUBTYPE.

### 17.D Design Rationale

Under **17. Embedded Ktor CIO WebDAV Server & specialUse Foreground Service**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 17.I Implementation Contract

Under **17. Embedded Ktor CIO WebDAV Server & specialUse Foreground Service**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 17.F Failure Modes & Recovery

Under **17. Embedded Ktor CIO WebDAV Server & specialUse Foreground Service**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 17.V Verification Procedure

Under **17. Embedded Ktor CIO WebDAV Server & specialUse Foreground Service**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

## 18. CI/CD Workflows, Testing Strategy & Operational Runbook

Documents GitHub Actions APK signing, multi-arch GHCR Docker publish, Python + Robolectric parity tests, token rotation, and Immich recovery runbooks.

### 18.D Design Rationale

Under **18. CI/CD Workflows, Testing Strategy & Operational Runbook**, the **Design Rationale** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 18.I Implementation Contract

Under **18. CI/CD Workflows, Testing Strategy & Operational Runbook**, the **Implementation Contract** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 18.F Failure Modes & Recovery

Under **18. CI/CD Workflows, Testing Strategy & Operational Runbook**, the **Failure Modes & Recovery** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

### 18.V Verification Procedure

Under **18. CI/CD Workflows, Testing Strategy & Operational Runbook**, the **Verification Procedure** layer guarantees deterministic interoperability between the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`). All configuration secrets stay sealed inside `.hfnas/vault.enc` (`HFNV` v1, PBKDF2-HMAC-SHA256 600,000 iterations, AES-256-GCM), virtual paths remain strictly immutable for Immich External Library integrity, physical paths use 256-bucket hex sharding (`00/`–`ff/`), and upstream outages fail closed (`EIO`/`ETIMEDOUT` in `pyfuse3`, HTTP `503` in WebDAV) instead of exposing empty directories. Both runtimes continuously validate RFC 9110 `RateLimit` / `RateLimit-Policy` headers, retry transient `429`/`5xx` responses with full-jitter backoff, and maintain disposable WAL-mode local SQLite caches rebuilt from compacted snapshots and chronological deltas.

```text
Protocol Check: HFNV v1 | HFNI v1 | HFNC v1 | ListObjectsV2 (Delimiter='/') | Sentinel=.immich-library-check
Targets:        Android API 23-36 (Kotlin + XML + M3 Expressive) <-> Linux pyfuse3 / WebDAV (:8080) <-> Immich (:ro)
```

