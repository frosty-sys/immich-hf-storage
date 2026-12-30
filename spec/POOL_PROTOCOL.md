# HF-NAS for Immich — Multi-Shard Pool Protocol Specification (v1.0)

> **Interoperability Contract**: Both the Python Linux Docker Virtual NAS (`/docker-nas`) and the native Android 6.0+ Kotlin client (`/app`) **MUST** implement every byte layout, hash rule, path rule, KDF parameter, and HTTP/S3 semantic in this document identically.

---

## 1. Design Goals & Hard Invariants

1. **Zero Irreversible Local State**: Local SQLite databases (`index.db`) on Android and Docker are strictly disposable, rebuildable caches. Reinstalling the app or wiping the server requires **only one** Hugging Face access token (`hf_...`) from the pool plus the **Master Vault Passphrase**.
2. **Immutable Virtual Paths for Immich**: Once a media asset is assigned a virtual path, that path **never** changes—even if its backing shard changes, a shard is migrated, or compaction runs.
3. **Secret-Scanner Safety**: Plaintext `hf_...` tokens, `HFAK...` S3 access keys, S3 secret keys, and WebDAV passwords are **never** written to any Hugging Face Storage Bucket or Dataset repository. All secrets reside strictly inside `.hfnas/vault.enc` encrypted with AES-256-GCM.
4. **No Raw SQLite Uploads**: Media blobs are never stored inside SQLite, and `.db` files are never uploaded to Hugging Face.
5. **Fail-Closed Immich Protection**: On upstream network failure, S3 `5xx`, `429`, or missing/corrupt `.immich-library-check` sentinel, the FUSE bridge returns `EIO`/`ETIMEDOUT`—**never** an empty directory.
6. **Hub Directory Scale Safety**: Physical paths are sharded into 256 two-hex-char prefix buckets (`00/`–`ff/`) per `YYYY/MM` directory.

---

## 2. Multi-Account / Multi-Repo Shard Model

Each shard entry inside the decrypted `vault.enc` JSON payload has the exact schema:

```json
{
  "shard_id": "shard_01",
  "label": "Main HF Account",
  "backend": "hf_bucket",
  "region": "us",
  "repo_id": "owner/bucket-or-repo-name",
  "hf_token": "hf_...",
  "s3_access_key": "HFAK...",
  "s3_secret_key": "...",
  "s3_endpoint": "https://s3.hf.co",
  "max_bytes": 95000000000,
  "used_bytes": 0,
  "warn_threshold_pct": 85,
  "priority": 1,
  "read_only": false,
  "is_metadata_mirror": true
}
```

### Field Semantics
- `shard_id`: Stable unique identifier matching `^[a-zA-Z0-9_-]{3,48}$`. Never reused after deletion.
- `backend`: `"hf_bucket"` (primary, S3-compatible Xet-backed) or `"hf_dataset"` (fallback, Hub REST `/preupload/main` + NDJSON `/commit/main`).
- `region`: `"us"` or `"eu"` (informational/endpoint hint for Storage Buckets).
- `repo_id`: `"<owner>/<bucket-or-dataset-name>"`.
- `max_bytes`: Safety cap in bytes. Defaults to `95_000_000_000` (95 GB) on 100 GB free private Hugging Face accounts.
- `priority`: Ascending integer (`1` is highest priority).
- `is_metadata_mirror`: If `true`, `.hfnas/vault.enc`, `.hfnas/index/snapshot.json.gz.enc`, and `.immich-library-check` are replicated to this shard on every mutation. Default: first 2 writable shards.

### Shard Allocation Algorithm
1. Filter shards where `read_only == false`.
2. Sort by `(priority ASC, shard_id ASC)`.
3. Pick the first shard where `used_bytes + incoming_file_size < max_bytes`.
4. If no shard has sufficient room, fail the upload with `InsufficientPoolCapacityError` (do not silently drop or overwrite data).
5. Emit quota warnings:
   - **WARN_80**: when `used_bytes / max_bytes >= 0.80` (or `>= warn_threshold_pct / 100.0`).
   - **CRITICAL_90**: when `used_bytes / max_bytes >= 0.90`.

---

## 3. Virtual Paths vs. Physical Paths

### 3.1 Virtual Path (Immich External Library View)
```
/YYYY/MM/{sha256_16}_{sanitized_original_filename}.{ext}
```
Rules:
- `YYYY` / `MM` are derived from `exif_taken_at` if valid (`1970..2100`), falling back to `mtime` (UTC).
- `sha256_16` is the first 16 **lowercase** hexadecimal characters of the plaintext media file's SHA-256 digest.
- `sanitized_original_filename`:
  - Strip directory separators and path traversal tokens (`/`, `\`, `..`).
  - Keep ASCII alphanumeric characters, `-`, and `_`; replace spaces and disallowed characters with `_`.
  - Collapse consecutive `_` and trim leading/trailing `_`.
  - Truncate base name to max 64 characters; fallback to `"media"` if empty.
- `ext`: lowercase file extension without leading dot, sanitized to `[a-z0-9]{1,10}`, fallback `"bin"`.
- **Immutability**: If an entry with the same `sha256` already exists in the index with `op != "delete"`, **deduplicate** and return the existing virtual path—do not create a duplicate or rename.

### 3.2 Physical Path (Stored on Assigned Shard)
Plaintext blob:
```
blobs/YYYY/MM/{sha256_2}/{sha256_16}.{ext}
```
Client-side encrypted (CSE) blob:
```
blobs/YYYY/MM/{sha256_2}/{sha256_16}.{ext}.enc
```
Where `sha256_2` is `sha256_16[0:2]` (`00` through `ff`).

### 3.3 Repository Layout
```
shard_01 (Primary Index + mirrored to shard_02)
├── .immich-library-check
├── .hfnas/
│   ├── vault.enc
│   └── index/
│       ├── snapshot.json.gz.enc
│       └── deltas/
│           ├── 1767102000_android.jsonl.enc
│           └── 1767105600_docker.jsonl.enc
└── blobs/
    └── 2026/
        └── 12/
            └── 9f/
                └── 9f86d081884c7d65.jpg
```

---

## 4. Binary Encrypted Container Format (`.hfnas/vault.enc`, Index, and CSE Blobs)

All encrypted metadata containers share the exact `HFNV` v1 binary header:

| Offset | Size (bytes) | Field | Value / Description |
|---:|---:|---|---|
| `0` | `4` | `magic` | ASCII `"HFNV"` (`0x48 0x46 0x4E 0x56`) |
| `4` | `1` | `version` | `0x01` |
| `5` | `16` | `salt` | CSPRNG salt for KDF |
| `21` | `12` | `nonce` | CSPRNG AES-GCM 96-bit IV |
| `33` | `N + 16` | `ciphertext_and_tag` | AES-256-GCM ciphertext followed by 16-byte authentication tag |

### Key Derivation & AAD Rules
- **Version `0x01` KDF**: `PBKDF2-HMAC-SHA256`
  - Password: UTF-8 bytes of the Master Vault Passphrase
  - Salt: 16 bytes from header offset `5..20`
  - Iterations: `600,000`
  - Output key length: `32` bytes (256-bit AES key)
- **Associated Authenticated Data (AAD)**: The exact 21-byte prefix `header[0:21]` (`magic || version || salt`) is passed as AAD to AES-256-GCM so header tampering fails authentication immediately.
- **Optional Version `0x02` (Reserved Flag)**: `kdf_id` byte `0x02` indicates Argon2id for future desktop/high-RAM clients; v0.1 defaults strictly to `0x01` (`PBKDF2-HMAC-SHA256`) for 100% parity down to Android 6.0 (API 23) without native C/NDK dependencies.

### Vault JSON Payload (Inside `vault.enc`)
```json
{
  "schema_version": 1,
  "pool_id": "uuid-v4",
  "pool_name": "My Immich HF Pool",
  "revision": 42,
  "updated_at": 1767105600,
  "updated_by": "android-pixel9",
  "cse_enabled": false,
  "cse_key_b64": "<32 random bytes base64-encoded for media blob encryption>",
  "settings": {
    "auto_backup_wifi_only": true,
    "auto_backup_charging_only": false,
    "backup_folders": ["DCIM/Camera", "Pictures"],
    "rate_limit_concurrency": 4,
    "cache_max_gb": 10
  },
  "shards": [ ... ]
}
```

### Snapshot & Delta Encryption
- **Snapshot (`.hfnas/index/snapshot.json.gz.enc`)**:
  GZIP-compressed UTF-8 JSON containing `revision`, `compacted_at`, `entries` array, wrapped in an `HFNV` v1 envelope derived from the Master Vault Passphrase (or directly using `cse_key_b64` inside `HFNV`—**for v1.0 interoperability, `snapshot.json.gz.enc` and `deltas/*.jsonl.enc` MUST use the same Master Vault Passphrase `HFNV` envelope or the vault's derived AES-256 master key**).
  - Specifically, for speed on frequent delta syncs:
    - `vault.enc` uses `PBKDF2-HMAC-SHA256(passphrase, salt, 600_000)`.
    - `snapshot.json.gz.enc` and `deltas/*.jsonl.enc` use `HFNI` (`0x48 0x46 0x4E 0x49`) v1 header with the `cse_key_b64` (256-bit random data key stored inside `vault.enc`), eliminating 600k PBKDF2 delay on every delta fetch while keeping full AES-256-GCM confidentiality and AAD authentication!
    - Header `HFNI`: `[4B "HFNI"][1B version=0x01][12B random GCM nonce][ciphertext + 16B tag]`, AAD = `header[0:5]`.

### Media Client-Side Encryption (Optional CSE, `.enc` Blobs)
- Uses the exact same `HFNC` (`0x48 0x46 0x4E 0x43`) chunked AES-256-GCM format so **random-access HTTP Range reads** work without downloading an entire 4 GB video:
  - Header (25 bytes): `[4B "HFNC"][1B version=0x01][4B uint32 BE chunk_size=1048576][16B random file_id]`
  - Chunk `i` (`0, 1, 2, ...`):
    - Deterministic 12-byte GCM nonce: `SHA-256(file_id || uint64_be(i))[0:12]`
    - AAD: `file_id || uint64_be(i) || uint8(is_final)`
    - Stored chunk payload: `[plaintext_len <= chunk_size bytes][16B GCM auth tag]`
  - To read plaintext byte range `[start, end]`, compute `first_chunk = start / chunk_size` and `last_chunk = end / chunk_size`, fetch only the corresponding encrypted byte range via HTTP `Range`, decrypt only those chunks, and slice.

---

## 5. Append-Only Delta Log & Deterministic Merge

Each line in `.hfnas/index/deltas/{unix_epoch_sec}_{device_id}.jsonl.enc` (decrypted UTF-8 NDJSON):

```json
{
  "op": "upsert",
  "id": "9f86d081884c7d65",
  "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "virtual_path": "/2026/12/9f86d081884c7d65_IMG_20261230.jpg",
  "shard_id": "shard_01",
  "physical_path": "blobs/2026/12/9f/9f86d081884c7d65.jpg",
  "size_bytes": 4281920,
  "mtime": 1767101900,
  "exif_taken_at": 1767101850,
  "mime_type": "image/jpeg",
  "width": 4032,
  "height": 3024,
  "is_encrypted": false,
  "device_id": "android_pixel9",
  "updated_at": 1767102000
}
```

### Deterministic Last-Write-Wins (LWW) Merge Rule
When comparing two records `A` and `B` with the same `id` (or `virtual_path`):
1. Record with greater `updated_at` wins.
2. Tie-breaker: lexicographically greater `device_id` wins.
3. Tie-breaker: `"delete"` tombstone beats `"upsert"`/`"update"` (prevents zombie resurrection).
4. Records with `op == "delete"` are retained as tombstones in SQLite (`deleted = 1`) and excluded from `readdir()`/`PROPFIND`. Tombstones older than 30 days may be purged during compaction.

### Auto-Compaction Rule
Whenever the count of unseen/active delta files in `.hfnas/index/deltas/` exceeds **25**:
1. Load `snapshot.json.gz.enc` and apply all delta files sorted chronologically by filename.
2. Increment `revision` monotonically.
3. Write compacted `snapshot.json.gz.enc` atomically (upload to mirror shards, verify checksum/size).
4. Delete only the delta filenames that were included in the compacted snapshot (never delete a concurrently uploaded new delta).

---

## 6. Zero-Config Auto-Discovery Bootstrapper

Given a single `hf_token` and `master_passphrase`:
1. `GET https://huggingface.co/api/whoami-v2` (`Authorization: Bearer <hf_token>`) -> extract `name` and `orgs[].name` namespaces.
2. For each namespace, in parallel:
   - `GET https://huggingface.co/api/buckets/{namespace}` (list Storage Buckets)
   - `GET https://huggingface.co/api/datasets?author={namespace}&limit=100` (list private Datasets)
3. Probe discovered candidates in parallel for `.hfnas/vault.enc` (`HEAD` / `GET` via S3 or Hub API).
4. Decrypt each found `vault.enc` using `master_passphrase`; select the payload with the highest `revision`.
5. Unlock all shards contained in `vault.shards`.
6. Download the highest-revision `.hfnas/index/snapshot.json.gz.enc` across all mirror shards, apply any chronological `.hfnas/index/deltas/*.jsonl.enc`, and populate the local SQLite database.

---

## 7. Sentinel File & Fail-Closed Contract

- Path on every mirror shard: `.immich-library-check`
- Content: static UTF-8 marker `HF-NAS-IMMICH-SENTINEL-V1\n`
- **Before serving Immich directory listings**:
  - Verify `.immich-library-check` exists and is readable (cached for up to 30 seconds; re-verified on error).
  - Verify local SQLite index is initialized and non-corrupt.
- **On failure** (missing sentinel, upstream HTTP `429`/`5xx`, timeout, corrupted vault):
  - **Linux FUSE (`pyfuse3`)**: Return `-errno.EIO` or `-errno.ETIMEDOUT`. **Never** return `[]`.
  - **WebDAV (`Ktor CIO` / Python fallback)**: Return HTTP `503 Service Unavailable`. **Never** return an empty `207 Multi-Status`.

---

## 8. S3 & Hub API Requirements

1. **Storage Buckets (`hf_bucket`)**:
   - Use **ListObjectsV2** (`?list-type=2&delimiter=/`) **exclusively**. Never emit ListObjectsV1.
   - Use **S3 Multipart Upload** for payloads `> 100 MB` (`8 MB`–`16 MB` part size on mobile, `64 MB` on server) with per-part retries and durable local checkpointing.
   - Honor HTTP `Range: bytes=start-end` (`206 Partial Content`) for video streaming and chunked CSE decryption.
2. **Datasets Fallback (`hf_dataset`)**:
   - Use `POST /api/datasets/<repo>/preupload/main` + NDJSON `application/x-ndjson` `POST /api/datasets/<repo>/commit/main`.
   - Batch **50–100 files per commit** to avoid Git bloat.
   - On HTTP `400` / missing-LFS-pointer / stale Xet write-token errors, invalidate cached write tokens and retry cleanly.
3. **Adaptive Rate Limiting**:
   - Dynamically parse `RateLimit` and `RateLimit-Policy` headers (RFC 9110 / IETF fixed-window draft).
   - Apply exponential backoff with full jitter on `429` and transient `5xx` errors (`500`, `502`, `503`, `504`).
   - Do **not** hardcode undocumented Hugging Face rate-limit numbers.
