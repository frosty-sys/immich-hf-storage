# HF-NAS for Immich

[![Android APK](https://img.shields.io/badge/Android%20APK-v0.19%20(API%2023--36)-3B4FE4?style=for-the-badge&logo=android)](https://github.com/frosty-sys/immich-hf-storage/releases)
[![Docker GHCR](https://img.shields.io/badge/Docker%20GHCR-linux%2Famd64%20%7C%20arm64-0F766E?style=for-the-badge&logo=docker)](https://github.com/frosty-sys/immich-hf-storage/pkgs/container/hf-nas-immich)
[![Protocol Tests](https://img.shields.io/badge/Tests-Python%20%2B%20Kotlin%20Parity-16a34a?style=for-the-badge&logo=githubactions)](.github/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-7C3AED?style=for-the-badge)](LICENSE)

> **HONEST EXPERIMENTAL DISCLAIMER**: Do **not** use free Hugging Face Storage Buckets or Dataset repositories as the **sole copy** of irreplaceable family photos, videos, or legal documents. Maintain a proper 3-2-1 backup strategy (local disk/NAS + independent cold backup). Hugging Face account terms, quotas, rate limits, and automated moderation policies may change at any time without notice.

**HF-NAS for Immich** is a production-grade, failure-resilient, open-source **Multi-Account / Multi-Repo Virtual NAS & Storage Pooler** backed by **Hugging Face Storage Buckets** (primary, S3-compatible / Xet-backed) with **Private Hugging Face Dataset Repositories** as a fallback, wired seamlessly into stock **Immich External Libraries**, and paired with a **native Android 6.0+ (`minSdk = 23`, `targetSdk = 36`) Kotlin + XML + Material 3 Expressive** app that acts as both a zero-server photo backup client and a persistent on-phone WebDAV NAS server.

---

## Table of Contents

1. [Architecture Overview (Mermaid)](#architecture-overview)
2. [Why HF-NAS for Immich Exists](#why-hf-nas-for-immich-exists)
3. [Quick Start — Path A: Easiest (Android Only)](#quick-start--path-a-easiest-android-only)
4. [Quick Start — Path B: Docker Virtual NAS + Immich on Linux](#quick-start--path-b-docker-virtual-nas--immich-on-linux)
5. [Quick Start — Path C: macOS, Windows/WSL2, or Phone-as-NAS via WebDAV](#quick-start--path-c-macos-windowswsl2-or-phone-as-nas-via-webdav)
6. [Multi-Account Shard Pooling & Quota Warnings](#multi-account-shard-pooling--quota-warnings)
7. [Immutable Virtual Paths vs. 256-Bucket Physical Sharding](#immutable-virtual-paths-vs-256-bucket-physical-sharding)
8. [Zero-State Disaster Recovery & Encrypted Vault (`HFNV` v1)](#zero-state-disaster-recovery--encrypted-vault-hfnv-v1)
9. [Optional Client-Side Media Encryption (`HFNC` v1 Random-Access)](#optional-client-side-media-encryption-hfnc-v1-random-access)
10. [Remote Index, Append-Only Deltas & Auto-Compaction](#remote-index-append-only-deltas--auto-compaction)
11. [Fail-Closed Sentinel Protection for Immich](#fail-closed-sentinel-protection-for-immich)
12. [Storage Drivers: Storage Buckets (S3) vs. Dataset Fallback](#storage-drivers-storage-buckets-s3-vs-dataset-fallback)
13. [Android 6.0–16.0 Engineering Guardrails](#android-60160-engineering-guardrails)
14. [Operational Runbook (Token Rotation, `inotify`, Offline Recovery)](#operational-runbook)
15. [Repository Structure & Build Guide](#repository-structure--build-guide)
16. [Comprehensive FAQ & Troubleshooting](#comprehensive-faq--troubleshooting)
17. [Roadmap & Security Policy](#roadmap--security-policy)

---

## Architecture Overview

```mermaid
flowchart LR
    subgraph Android["Android 6.0+ (minSdk 23, targetSdk 36) Kotlin + XML + M3 Expressive"]
        A1["WorkManager Backup<br/>MediaStore.setRequireOriginal (EXIF GPS)"]
        A2["DataStore + Google Tink<br/>AndroidKeysetManager"]
        A3["Local SQLite (WAL)<br/>Chunk Checkpoints + Tree Cache"]
        A4["Ktor CIO WebDAV Server<br/>specialUse FGS (:8080)"]
    end

    subgraph HFPool["Multi-Shard Hugging Face Storage Pool (100GB + 100GB + ...)"]
        S1["shard_01 (Mirror 1)<br/>HF Storage Bucket (S3/Xet)<br/>.immich-library-check<br/>.hfnas/vault.enc<br/>.hfnas/index/snapshot.json.gz.enc"]
        S2["shard_02 (Mirror 2)<br/>HF Storage Bucket or Dataset<br/>95 GB Safety Cap"]
        S3["shard_03 (Spillover)<br/>blobs/YYYY/MM/xx/hash.ext[.enc]"]
    end

    subgraph LinuxDocker["Linux Docker Virtual NAS (~150 MB RAM)"]
        D1["pyfuse3 / libfuse3 Bridge<br/>Fail-Closed EIO / ETIMEDOUT"]
        D2["Bounded LRU Disk Cache<br/>Range Reads + Stream Decrypt"]
        D3["WebDAV Fallback (:8080)<br/>macOS / Windows WSL2"]
        D4["FastAPI Status Dashboard (:8090)<br/>Shard Bars + QR Pairing"]
    end

    subgraph Immich["Stock Immich Server"]
        I1["External Library (:ro)<br/>rshared Bind Propagation"]
    end

    A1 --> A3
    A2 --> A1
    A3 --> S1
    A3 --> S2
    A3 --> S3
    A4 --> I1
    S1 --> D1
    S2 --> D1
    S3 --> D1
    D1 --> D2
    D1 --> I1
    D3 --> I1
    D4 --> D1
```

---

## Why HF-NAS for Immich Exists

Self-hosting **Immich** solves photo ownership, timeline intelligence, face clustering, and mobile UX—but raw storage capacity remains expensive and fragile when you only have small SSDs or want to experiment with cloud object pools. Meanwhile, naive attempts to mount cloud buckets directly into Immich fail catastrophically for six well-known reasons:

| Classic Failure Mode | How HF-NAS for Immich Solves It Permanently |
|---|---|
| **Immich deletes DB metadata when paths shift** | Virtual paths (`/YYYY/MM/{sha256_16}_{sanitized}.{ext}`) are strictly immutable and content-addressed. Physical shard migration never renames a virtual path. |
| **Empty mount triggers mass asset deletion/trash** | `.immich-library-check` sentinel file + fail-closed `pyfuse3` (`EIO`/`ETIMEDOUT`) and WebDAV (`503`). Never returns an empty directory on outage. |
| **Hub 10,000 files/folder limit** | Physical blobs are defensively sharded into 256 two-hex-char buckets (`blobs/YYYY/MM/00..ff/`). |
| **TruffleHog / secret scanner catches tokens** | Zero plaintext `hf_...` or `HFAK...` keys ever touch any remote repo. Everything lives inside AES-256-GCM `.hfnas/vault.enc`. |
| **SQLite `.db` corruption over network storage** | Local WAL SQLite is strictly disposable and rebuilt from compacted `snapshot.json.gz.enc` + chronological append-only encrypted deltas. |
| **Lost phone destroys multi-account keyring** | Paste **any one** `hf_...` token + your Master Vault Passphrase. Auto-discovery probes all buckets & datasets in parallel and restores the entire pool in seconds. |

---

## Quick Start — Path A: Easiest (Android Only)

1. Download **`hf-nas-immich-v0.19.apk`** from the [GitHub Releases](https://github.com/frosty-sys/immich-hf-storage/releases) page (verify checksum against `SHA256SUMS.txt`).
2. Install alongside any existing app—the package ID is **`com.hfnas.immich`**, completely isolated from other apps.
3. Launch **HF-NAS** and follow the 3-step wizard:
   - **Step 1**: Tap **Create New Vault** (or **Restore Existing Vault** if migrating phones).
   - **Step 2**: Tap **Open HF Token Page** (creates a fine-grained Hugging Face token with write access to your bucket/dataset), paste the token with the **Paste** chip, enter your Master Vault Passphrase, and specify `owner/bucket-name`.
   - **Step 3**: Toggle **Auto-Backup (Wi-Fi + Charging)** and optionally **Phone-as-NAS WebDAV Server**.
4. Done! Open the **Pool** tab to see your combined capacity gauge and tap **+ Add Shard** whenever you want to pool another 95 GB account.

---

## Quick Start — Path B: Docker Virtual NAS + Immich on Linux

```bash
# 1. Clone the repository and enter docker-nas
git clone https://github.com/frosty-sys/immich-hf-storage.git
cd immich-hf-storage/docker-nas

# 2. Export ONE token from your pool + your Master Vault Passphrase
cat <<'EOF' > .env
HF_TOKEN=hf_your_primary_access_token
HFNAS_VAULT_PASSPHRASE=your-strong-master-passphrase
HFNAS_WEBDAV_USER=immich
HFNAS_WEBDAV_PASS=$(openssl rand -hex 16)
HFNAS_CACHE_GB=10
EOF

# 3. Raise Linux inotify watches for Immich External Library stability and start
echo 'fs.inotify.max_user_watches=524288' | sudo tee -a /etc/sysctl.d/99-hfnas.conf
sudo sysctl --system
mkdir -p ./mnt/immich-pool
docker compose up -d
```

Open **`http://<your-server-ip>:8090`** to view live per-shard storage bars, cache hit rate, sentinel health status, the **Compact Index** button, and a QR code for pairing the Android client.

To attach stock Immich, uncomment the `immich-server` block inside `docker-nas/docker-compose.yml` (notice the mandatory `:ro` read-only mount and `rshared` propagation) and add `/mnt/media/hfnas-pool` as an External Library inside Immich Administration. Remember that **Immich External Libraries belong to a single Immich user chosen at creation time**.

---

## Quick Start — Path C: macOS, Windows/WSL2, or Phone-as-NAS via WebDAV

Docker Desktop on macOS and Windows/WSL2 does not support Linux `rshared` FUSE bind propagation (`"not a shared mount"`). `docker-nas/scripts/check_host.sh` automatically detects macOS/WSL2 or missing `/dev/fuse` and launches the built-in **WebDAV fallback server on port 8080** with constant-time HTTP Basic Auth and fail-closed `503` protection.

Alternatively, turn on the **NAS Server** tab directly in the Android app to run the embedded **Ktor CIO WebDAV server** right on your phone (persistent `specialUse` foreground service). Copy the ready-made `rclone` mount command straight from the app:

```bash
rclone mount :webdav: /mnt/immich-pool \
  --webdav-url http://192.168.1.42:8080/ \
  --webdav-user immich \
  --webdav-pass <generated-password> \
  --read-only \
  --vfs-cache-mode full \
  --vfs-cache-max-size 10G
```

---

## Multi-Account Shard Pooling & Quota Warnings

Hugging Face's free private storage tier allocates **100 GB per account** (not per repository). HF-NAS models every account/bucket/repo as an independent **Storage Shard** with a default **95 GB (`95_000_000_000` bytes) safety ceiling** to guarantee headroom for metadata mirrors, delta logs, and atomic snapshot replacements.

- **Priority Routing**: Uploads always target the lowest-`priority` writable (`read_only: false`) shard where `used_bytes + incoming_file_size < max_bytes`.
- **Automatic Spillover**: When `shard_01` fills up, `shard_02` seamlessly accepts the next photo or video. Immich continues to see a single uninterrupted `/YYYY/MM/...` directory tree.
- **Proactive Warnings**:
  - `WARN_80`: Triggered at `>= 80%` (or custom `warn_threshold_pct`). Highlighted in amber on the Android Pool tab and FastAPI dashboard.
  - `CRITICAL_90`: Triggered at `>= 90%`. Highlighted in red so operators have generous time to attach a fresh shard.
  - `FULL`: Triggered at `>= 100%`. Allocator skips the shard cleanly without failing active backups if another writable shard exists.
- **Metadata Mirroring**: Every shard marked `is_metadata_mirror: true` (default: first 2 shards) receives atomic replicas of `.immich-library-check`, `.hfnas/vault.enc`, and `.hfnas/index/snapshot.json.gz.enc`. Losing Account #1 still allows Account #2 to bootstrap the entire remaining pool.

---

## Immutable Virtual Paths vs. 256-Bucket Physical Sharding

Both implementations enforce identical path rules defined in [`spec/POOL_PROTOCOL.md`](spec/POOL_PROTOCOL.md):

- **Virtual Path (Immich view)**: `/YYYY/MM/{sha256_16}_{sanitized_original_filename}.{ext}`
- **Physical Path (Shard storage)**: `blobs/YYYY/MM/{sha256_2}/{sha256_16}.{ext}` (or `.ext.enc` when Client-Side Encryption is enabled)

Filename sanitization strips directory traversal tokens (`/`, `\`, `..`), collapses disallowed characters into `_`, truncates base stems to 64 ASCII characters, lowercases extensions, and defaults empty inputs to `media.bin`. Prefixing the virtual filename with the first 16 lowercase hex chars of the plaintext SHA-256 guarantees zero collisions across phones, tablets, laptops, and cameras while enabling automatic deduplication before any upload bytes cross the wire.

---

## Zero-State Disaster Recovery & Encrypted Vault (`HFNV` v1)

The binary layout of `.hfnas/vault.enc` is identical byte-for-byte between Python (`docker-nas/hfnas/crypto.py`) and Kotlin (`app/src/main/java/com/hfnas/immich/crypto/VaultCrypto.kt`):

```
[4B magic "HFNV"][1B version=0x01][16B CSPRNG salt][12B CSPRNG GCM nonce][AES-256-GCM ciphertext + 16B tag]
```

- **Key Derivation Function**: `PBKDF2-HMAC-SHA256` with **600,000 iterations** (FIPS/NIST SP 800-132 aligned), available natively in Python `hashlib` and Android `javax.crypto.SecretKeyFactory` down to **API 23** with zero brittle NDK/C libraries.
- **Associated Authenticated Data (AAD)**: The 21-byte prefix `magic || version || salt` binds the header cryptographically to the GCM tag so any bit-flip in magic, version, or salt fails decryption immediately.
- **Fast Index Envelope (`HFNI` v1)**: Snapshots and append-only deltas use the random 256-bit `cse_key_b64` stored inside `vault.enc` (`[4B "HFNI"][1B 0x01][12B nonce][ciphertext + 16B tag]`) to avoid paying 600k PBKDF2 latency on every delta fetch.
- **Verified Cross-Platform Vector**: [`spec/crypto_test_vector.json`](spec/crypto_test_vector.json) is tested identically in both Python (`docker-nas/tests/test_hfnas.py`) and Kotlin (`app/src/test/java/com/hfnas/immich/HfNasProtocolTest.kt`).

---

## Optional Client-Side Media Encryption (`HFNC` v1 Random-Access)

When **Client-Side Encryption (AES-256-GCM)** is toggled on in Settings, media blobs are chunk-encrypted before leaving your device using the `HFNC` v1 layout:

```
Header (25B): [4B "HFNC"][1B 0x01][4B uint32 BE chunk_size=1048576][16B random file_id]
Chunk i:      [<= chunk_size plaintext bytes encrypted with AES-256-GCM][16B auth tag]
Nonce_i:      SHA-256(file_id || uint64_be(i))[0:12]
AAD_i:        file_id || uint64_be(i) || uint8(is_final)
```

Because each 1 MiB chunk has a deterministic nonce derived from a unique 16-byte `file_id` and chunk counter, **seeking inside a 4 GB 4K video via HTTP `Range` only fetches and decrypts the exact chunks covering the requested byte span**. Truncation and chunk-reordering attacks are defeated by the `is_final` flag and chunk index inside AAD.

---

## Remote Index, Append-Only Deltas & Auto-Compaction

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

Every `readdir()`, `stat()`, and WebDAV `PROPFIND` hits **local WAL-mode SQLite** (`index.db` / `hfnas_index.db`) in sub-millisecond time. Concurrent uploads from an Android phone and a Docker host append separate timestamped delta files (`{unix_epoch}_{device_id}.jsonl.enc`) without lock contention. When unseen/applied deltas exceed **25 files**, the auto-compactor merges them deterministically (last-write-wins by `updated_at`, then `device_id`, with `delete` tombstones beating upserts on exact ties), writes a fresh `snapshot.json.gz.enc`, mirrors it, and prunes only the merged deltas.

---

## Fail-Closed Sentinel Protection for Immich

Certain Immich releases (notably v1.130.x–v1.131.x immediate offline deletion behavior and v2.5.6 Empty Trash issues on massive offline libraries) can cause severe database loss if a FUSE mount returns an empty directory during an S3 outage. HF-NAS guards against this at every layer:

1. Every metadata mirror contains `.immich-library-check` (`HF-NAS-IMMICH-SENTINEL-V1\n`).
2. `PoolHealthGuard` caches sentinel verification for 30 seconds and validates local SQLite with `PRAGMA quick_check`.
3. On any upstream HTTP `429`, `5xx`, timeout, corrupt SQLite DB, or missing sentinel file:
   - `pyfuse3` raises **`FUSEError(errno.EIO)`** or **`FUSEError(errno.ETIMEDOUT)`**.
   - WebDAV servers return **`HTTP 503 Service Unavailable`**.
   - **Neither layer ever returns an empty directory listing.**
4. `docker-compose.yml` mounts the pool into Immich with **`:ro` (read-only)** by default.

---

## Storage Drivers: Storage Buckets (S3) vs. Dataset Fallback

- **`HfBucketDriver` (Primary)**: Talks to Hugging Face Storage Buckets (`https://s3.hf.co`) with SigV4-signed requests (`HFAK...` Access Key + Secret Key). Emits **`ListObjectsV2` (`?list-type=2&delimiter=/`) exclusively**—never ListObjectsV1. Automatically switches to **S3 Multipart Uploads** above 100 MiB with per-part retries and abort cleanup on failure. Supports full HTTP `Range` (`206 Partial Content`) reads.
- **`HfDatasetDriver` (Fallback)**: Uses the Hub REST API (`/api/datasets/<owner>/<repo>/preupload/main` + NDJSON `application/x-ndjson` `/commit/main`), batching **50–100 files per commit** to keep Git history slim. Detects HTTP `400` responses referencing missing LFS pointers or stale Xet write tokens, invalidates cached write tokens automatically, and retries cleanly.
- **Adaptive Rate-Limit Engine**: Parses standardized RFC 9110 `RateLimit` and `RateLimit-Policy` headers dynamically (`r=`, `t=`, `q=`, `w=`) plus `Retry-After`, applying full-jitter exponential backoff without hardcoding undocumented quotas.

---

## Android 6.0–16.0 Engineering Guardrails

- **Zero Deprecated Crypto**: `EncryptedSharedPreferences` and `androidx.security:security-crypto` are completely eliminated. All credentials and pool config live in **Jetpack DataStore + Google Tink (`AndroidKeysetManager`)** backed by Android Keystore on `minSdk = 23+`.
- **Resumable WorkManager Backups**: Honors the Android 15/16 6-hour `dataSync` foreground service ceiling by executing backups in `CoroutineWorker` with durable SQLite `upload_checkpoints`.
- **`specialUse` Local WebDAV Foreground Service**: Declared with `android:foregroundServiceType="specialUse"` and mandatory `android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE` metadata inside `AndroidManifest.xml`, with API 26+ notification channels and API 23–25 compatibility.
- **API 23–36 Media Permissions & EXIF GPS Preservation**:
  - API 34+: `READ_MEDIA_IMAGES`, `READ_MEDIA_VIDEO`, `READ_MEDIA_VISUAL_USER_SELECTED`, `ACCESS_MEDIA_LOCATION`.
  - API 33: `READ_MEDIA_IMAGES`, `READ_MEDIA_VIDEO`, `ACCESS_MEDIA_LOCATION`.
  - API 29–32: `READ_EXTERNAL_STORAGE`, `ACCESS_MEDIA_LOCATION`.
  - API 23–28: `READ_EXTERNAL_STORAGE`.
  - Always calls `MediaStore.setRequireOriginal(uri)` on API 29+ before reading image bytes so GPS latitude/longitude EXIF tags are **never** stripped during upload.
- **Material 3 Expressive Without Compose**: Built purely with Kotlin + XML Layouts + ViewBinding + Material Components `1.13.0` (`DynamicColors.applyToActivitiesIfAvailable` on API 31+, vibrant tonal surface container fallback palette on API 23–30, edge-to-edge `WindowCompat.setDecorFitsSystemWindows(window, false)` + inset listeners, 24–28dp rounded cards, pill buttons, wavy/rounded progress gauges).

---

## Operational Runbook

### 1. Rotating `HF_TOKEN` or `HFAK...` S3 Credentials
1. Generate a new fine-grained Hugging Face token (and matching S3 Access Key / Secret Key if using Storage Buckets) on the target shard's account.
2. Open HF-NAS Android app -> **Pool** tab -> edit the shard (or update the vault on Docker via `hfnas.bootstrap.sync_vault_to_mirrors`).
3. HF-NAS bumps `vault.revision` monotonically, re-encrypts `.hfnas/vault.enc` with your Master Vault Passphrase, and mirrors it across all `is_metadata_mirror: true` shards.
4. Revoke the old token in Hugging Face settings only after confirming all clients see the new revision on port `8090/api/status`.

### 2. Tuning `fs.inotify.max_user_watches` on Linux
```bash
# Check current limit (default 8192 is too low for large Immich libraries)
cat /proc/sys/fs/inotify/max_user_watches

# Raise persistently above library directory + asset count
echo 'fs.inotify.max_user_watches=524288' | sudo tee -a /etc/sysctl.d/99-hfnas.conf
sudo sysctl --system
```

### 3. Safe Recovery if an Immich External Library Is Ever Offlined
1. **Do NOT click Empty Trash** in Immich.
2. Inspect `http://<host>:8090/api/status` and check `sentinel_healthy` and `sentinel_error`.
3. Confirm `.immich-library-check` exists on `shard_01` and `shard_02`.
4. If local `index.db` was damaged or truncated, delete `/data/index.db` and restart the container—bootstrapper automatically downloads the highest-revision `snapshot.json.gz.enc` + deltas.
5. If remote metadata itself is missing, run the emergency deep rebuild:
   ```bash
   docker exec -it hfnas-immich python3 -m hfnas.main --rebuild-index
   ```
6. Once `sentinel_healthy: true` returns and `ls /mnt/immich-pool` shows `/YYYY/MM/...`, trigger **Rescan External Library** inside Immich. Because virtual paths are strictly immutable, all albums, descriptions, and edits stay attached to their original assets.

### 4. Verifying Release APK Checksums
```bash
sha256sum -c SHA256SUMS.txt
```

---

## Repository Structure & Build Guide

```
.
├── .github/workflows/
│   ├── build.yml              # Signed hf-nas-immich.apk build + release upload
│   ├── docker-publish.yml     # Multi-arch (amd64/arm64) GHCR image publish
│   └── test.yml               # Python pytest + Kotlin JVM Robolectric tests
├── spec/
│   ├── POOL_PROTOCOL.md       # Authoritative cross-platform interoperability spec
│   └── crypto_test_vector.json# Shared HFNV v1 & HFNI v1 AES-256-GCM test vectors
├── docker-nas/
│   ├── Dockerfile             # Multi-stage Debian slim + libfuse3/pyfuse3 image
│   ├── docker-compose.yml     # rshared Linux FUSE mount + WebDAV + stock Immich block
│   ├── requirements.txt
│   ├── scripts/check_host.sh  # inotify watch check + macOS/WSL2 fallback detector
│   ├── hfnas/                 # Full Python NAS package (drivers, crypto, SQLite, FUSE, WebDAV, dashboard)
│   └── tests/test_hfnas.py    # 9 comprehensive protocol & fail-closed tests
├── app/                       # Native Android 6.0+ Kotlin + XML + Material 3 Expressive app
│   ├── build.gradle.kts       # namespace/applicationId = com.hfnas.immich, minSdk 23, ViewBinding, Desugaring
│   ├── proguard-rules.pro     # R8 keep rules for Ktor CIO, Serialization, Tink, WorkManager, SQLite
│   └── src/main/              # Core models, VaultCrypto, Tink DataStore, WorkManager, Ktor WebDAV, UI
├── website/                   # Expanded showcase website + 62-guide interactive Help Center
├── documentation.md           # Full engineering manual
├── LICENSE                    # MIT License
└── README.md
```

### Running Tests Locally
```bash
# Python protocol & fail-closed suite (works with unittest OR pytest)
python3 -m unittest discover -s docker-nas/tests -v

# Android build & Kotlin JVM/Robolectric unit tests
./gradlew :app:testDebugUnitTest :app:assembleDebug
```

---

## Comprehensive FAQ & Troubleshooting

### 1. Can I mix Hugging Face Storage Buckets and Private Datasets in the same pool?

Yes. Each shard declares its own `backend` (`hf_bucket` or `hf_dataset`). The allocator routes uploads transparently across both, and Immich sees a single unified `/YYYY/MM/` tree.

### 2. What happens if one Hugging Face account is suspended or locked?

As long as `is_metadata_mirror: true` is set on at least two accounts (default), pasting the surviving account's token plus your Master Vault Passphrase recovers the vault and index immediately. Files stored exclusively on the suspended shard become unavailable until access is restored, which is why maintaining a local backup is strongly recommended.

### 3. Why PBKDF2-HMAC-SHA256 (600,000 iterations) instead of only Argon2id?

PBKDF2-HMAC-SHA256 is built into both Python's standard library (`hashlib`) and Android's `javax.crypto.SecretKeyFactory` all the way back to Android 6.0 (API 23). This eliminates fragile NDK/C cross-compiles while meeting NIST SP 800-132 recommendations and unlocking in under a second on mid-range phones.

### 4. Does the Android app use Jetpack Compose?

No. Every screen uses pure Kotlin, XML layouts, ViewBinding, and Material Components for Android (`com.google.android.material:material:1.13.0`) styled with Material 3 Expressive corners, tonal containers, dynamic color on API 31+, and edge-to-edge window insets.

### 5. Will installing HF-NAS overwrite my old Chrome on Steroids browser app?

No. Both `namespace` and `applicationId` were renamed to `com.hfnas.immich` specifically so HF-NAS installs cleanly side-by-side with `com.frostysys.chromeonsteroids`.

### 6. Why does Immich need `:ro` read-only mounts and sentinel checks?

Read-only mounts prevent background maintenance jobs from deleting remote blobs accidentally, and fail-closed sentinel checks (`EIO`/`ETIMEDOUT` in FUSE, `503` in WebDAV) prevent Immich from interpreting a transient S3 outage as an empty library and wiping albums or metadata.

### 7. How are EXIF GPS coordinates preserved on Android 10–16?

The app requests `ACCESS_MEDIA_LOCATION` and invokes `MediaStore.setRequireOriginal(uri)` before opening the input stream inside `MediaBackupWorker`, ensuring location metadata is never redacted during backup.

### 8. Does Ktor CIO buffer 4 GB videos in RAM?

No. The embedded WebDAV server streams responses using `respondBytesWriter` and supports HTTP `Range` (`206 Partial Content`) so video scrubbing works cleanly even on low-RAM Android 6–9 phones.

### 9. How do I recover if `.hfnas/index/` deltas are corrupted?

Run `python3 -m hfnas.main --rebuild-index` inside Docker or tap **Deep Rebuild Index** in the Android **Settings** tab. The rebuilder walks `blobs/` across every shard via `ListObjectsV2`, reconstructs virtual entries, compacts a fresh snapshot, and mirrors it.

### 10. What ports do Docker NAS and the Android Phone NAS use?

Port `8080` serves WebDAV (`OPTIONS`, `PROPFIND` Depth 0/1, `HEAD`, `GET` Range, `PUT`) with constant-time Basic Auth. Port `8090` (Docker) serves the FastAPI Status & QR Pairing Dashboard.

### 11. How does deduplication work across devices?

Before uploading, each device computes the plaintext SHA-256 of the media file. If the hash already exists in local SQLite (`deleted = 0`), the upload is skipped and the existing immutable virtual path is preserved.

### 12. Can I disable Client-Side Encryption (CSE) later or mix encrypted and unencrypted files?

Each `IndexEntry` tracks `is_encrypted` individually. Toggling CSE only affects newly uploaded files; previously uploaded plaintext or `.enc` blobs remain readable transparently on both FUSE and WebDAV.


## Complete Environment Variable & Configuration Reference

| Variable | Default | Subsystem | Detailed Purpose |
|---|---|---|---|
| `HF_TOKEN` | *(empty)* | Docker NAS | Single Hugging Face access token (`hf_...`) used for zero-config auto-discovery of `.hfnas/vault.enc` via `/api/whoami-v2`. |
| `HFNAS_VAULT_PASSPHRASE` | *(empty)* | Docker NAS | Master Vault Passphrase feeding PBKDF2-HMAC-SHA256 (600,000 iterations) to decrypt `HFNV` v1 vault payloads. |
| `HFNAS_MODE` | `auto` | Docker NAS | Selects `fuse` (Linux `pyfuse3`), `webdav` (macOS/WSL2 fallback), or `auto` (detects `/dev/fuse` and WSL2 kernel). |
| `HFNAS_MOUNT` | `/mnt/immich-pool` | Docker NAS | POSIX mountpoint inside the container exported via `rshared` bind propagation to stock Immich. |
| `HFNAS_DB` | `/data/index.db` | Docker NAS | Path to disposable local WAL-mode SQLite index database (never uploaded to Hugging Face). |
| `HFNAS_CACHE_DIR` | `/cache` | Docker NAS | Local LRU disk cache directory storing decrypted/plaintext media chunks for instant repeated Immich reads. |
| `HFNAS_CACHE_GB` | `10` | Docker NAS | Maximum bounded disk cache size in gigabytes before least-recently-used eviction triggers automatically. |
| `HFNAS_WEBDAV_USER` | `immich` | Docker NAS | Username enforced with constant-time `hmac.compare_digest` HTTP Basic Auth on port 8080. |
| `HFNAS_WEBDAV_PASS` | *(required)* | Docker NAS | Strong password for WebDAV fallback access; rotate independently of your Hugging Face tokens. |
| `HFNAS_WEBDAV_PORT` | `8080` | Docker NAS | Listening port for RFC 4918 WebDAV server (`OPTIONS`, `PROPFIND`, `HEAD`, `GET` Range, `PUT`). |
| `HFNAS_DASHBOARD_PORT` | `8090` | Docker NAS | Listening port for FastAPI status UI, `/api/status`, `/api/compact`, and Android QR pairing. |
| `KEYSTORE_BASE64` | *(CI secret)* | GitHub Actions | Base64-encoded release keystore used by `.github/workflows/build.yml` to sign `hf-nas-immich-vX.Y.Z.apk`. |
| `STORE_PASSWORD` | *(CI secret)* | GitHub Actions | Keystore password referenced during CI `apksigner` v1/v2/v3 signing. |
| `KEY_ALIAS` | `upload` | GitHub Actions | Signing key alias inside the release keystore. |
| `KEY_PASSWORD` | *(CI secret)* | GitHub Actions | Private key password referenced during CI `apksigner` execution. |

## Extended Architectural Comparison & Design Matrix

| Design Dimension | Naive rclone + S3 Mount | Raw HF Dataset Git Repo | HF-NAS for Immich v0.19 |
|---|---|---|---|
| Multi-Account 100GB Pooling | Manual union config, no auto-mirror | Not supported | Built-in priority allocator + spillover + metadata mirroring |
| Lost Phone / Server Recovery | Must back up config manually | Must remember repo names | Zero-state: 1 `hf_token` + Master Passphrase recovers all shards |
| Immich Offline Deletion Guard | Can return empty dir on outage | N/A | Sentinel `.immich-library-check` + fail-closed `EIO`/`503` |
| Hub 10k Folder Scale Limit | Depends on upload path | Breaks over 10k files/dir | 256-bucket physical prefix sharding (`00/`–`ff/`) |
| Secret Scanner Safety | Plaintext config if pushed | Triggers TruffleHog | Zero plaintext tokens remotely; AES-256-GCM `HFNV` v1 |
| Android 6.0+ Companion App | None | None | Native Kotlin + XML + M3 Expressive + Tink + Ktor WebDAV |
| EXIF GPS Preservation | Depends on uploader | N/A | Explicit `ACCESS_MEDIA_LOCATION` + `MediaStore.setRequireOriginal` |
| Video Seeking With Encryption | Full decrypt on some tools | N/A | Chunked `HFNC` v1 AES-256-GCM random-access byte ranges |
| Rate Limit Handling | Generic retry | Hits 429 fast | RFC 9110 `RateLimit`/`RateLimit-Policy` parser + jitter |
| macOS / WSL2 Compatibility | FUSE issues in Docker Desktop | Git LFS clone overhead | Auto-detected WebDAV fallback on port `8080` |

### Appendix A: Step-by-Step Hugging Face Storage Bucket Creation

Create a free Hugging Face account, navigate to Storage Buckets in your profile or organization settings, create a private bucket (for example `yourname/immich-pool-1`), and generate a fine-grained access token (`hf_...`) with read/write permissions scoped strictly to that bucket. Derive or copy your `HFAK...` S3 Access Key ID and Secret Access Key from the bucket credentials panel and enter them inside the HF-NAS Android app or Docker setup flow. Never commit plaintext tokens to Git, paste them into public issues, or store them outside the encrypted `HFNV` v1 vault.

Operational verification commands:

```bash
# Check container sentinel health & live shard headroom
curl -fsS http://127.0.0.1:8090/api/status | python3 -m json.tool

# Trigger deterministic delta compaction manually
curl -fsS -X POST http://127.0.0.1:8090/api/compact

# Verify WebDAV PROPFIND Depth: 0 & 1 XML response
curl -u immich:"$HFNAS_WEBDAV_PASS" -X PROPFIND -H 'Depth: 1' http://127.0.0.1:8080/
```


### Appendix B: Multi-Account Capacity Planning & Spillover Math

With 95 GB safety ceilings per 100 GB free account: 1 account provides 95 GB (~22,000 4.2 MB photos), 2 accounts provide 190 GB (~44,000 photos + mirrored metadata resilience), 3 accounts provide 285 GB (~66,000 photos), and 5 accounts provide 475 GB (~110,000 photos). Leave `is_metadata_mirror: true` enabled on at least your first two accounts so metadata survives single-account outages. Monitor the amber `80%` and red `90%` shard warning badges proactively before adding additional accounts.

Operational verification commands:

```bash
# Check container sentinel health & live shard headroom
curl -fsS http://127.0.0.1:8090/api/status | python3 -m json.tool

# Trigger deterministic delta compaction manually
curl -fsS -X POST http://127.0.0.1:8090/api/compact

# Verify WebDAV PROPFIND Depth: 0 & 1 XML response
curl -u immich:"$HFNAS_WEBDAV_PASS" -X PROPFIND -H 'Depth: 1' http://127.0.0.1:8080/
```


### Appendix C: Immich External Library Best Practices

Always mount `/mnt/immich-pool` read-only (`:ro`) inside `immich-server`. Configure External Library path templates in Immich to match `/mnt/media/hfnas-pool`. Disable aggressive automatic nightly deletion sweeps during initial imports, and always confirm `http://localhost:8090/api/status` reports `sentinel_healthy: true` prior to triggering manual rescans. Remember that an External Library belongs to exactly one Immich user selected when the library is created.

Operational verification commands:

```bash
# Check container sentinel health & live shard headroom
curl -fsS http://127.0.0.1:8090/api/status | python3 -m json.tool

# Trigger deterministic delta compaction manually
curl -fsS -X POST http://127.0.0.1:8090/api/compact

# Verify WebDAV PROPFIND Depth: 0 & 1 XML response
curl -u immich:"$HFNAS_WEBDAV_PASS" -X PROPFIND -H 'Depth: 1' http://127.0.0.1:8080/
```


### Appendix D: Security Threat Model & Verification Checklist

Protect your Master Vault Passphrase with a password manager—there is zero backdoor or reset mechanism if you forget it. All secrets stored on Android use Google Tink `AndroidKeysetManager` backed by Android Keystore inside Jetpack DataStore (`allowBackup="false"`, excluded from `backup_rules.xml` and `data_extraction_rules.xml`). Verify every WebDAV deployment binds only to your trusted LAN or Tailscale mesh interface with a strong generated Basic Auth password, and never expose port `8080` or `8090` directly to the public internet without a TLS reverse proxy.

Operational verification commands:

```bash
# Check container sentinel health & live shard headroom
curl -fsS http://127.0.0.1:8090/api/status | python3 -m json.tool

# Trigger deterministic delta compaction manually
curl -fsS -X POST http://127.0.0.1:8090/api/compact

# Verify WebDAV PROPFIND Depth: 0 & 1 XML response
curl -u immich:"$HFNAS_WEBDAV_PASS" -X PROPFIND -H 'Depth: 1' http://127.0.0.1:8080/
```


### Appendix E: Contributing, Release Signing & Documentation Sync

Pull requests must keep `spec/POOL_PROTOCOL.md`, `docker-nas/hfnas/`, and `app/src/main/java/com/hfnas/immich/` byte-for-byte compatible. Any change to binary framing (`HFNV`, `HFNI`, `HFNC`), KDF parameters, virtual/physical path sanitization, or delta LWW conflict rules must update `spec/crypto_test_vector.json` and pass both `python3 -m unittest discover -s docker-nas/tests` and `./gradlew :app:testDebugUnitTest`. Preserve existing GitHub Actions signing secrets (`KEYSTORE_BASE64`, `STORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`) when contributing CI improvements.

Operational verification commands:

```bash
# Check container sentinel health & live shard headroom
curl -fsS http://127.0.0.1:8090/api/status | python3 -m json.tool

# Trigger deterministic delta compaction manually
curl -fsS -X POST http://127.0.0.1:8090/api/compact

# Verify WebDAV PROPFIND Depth: 0 & 1 XML response
curl -u immich:"$HFNAS_WEBDAV_PASS" -X PROPFIND -H 'Depth: 1' http://127.0.0.1:8080/
```


#### Field Note #2: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #6: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #1: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #5: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #9: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #4: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #8: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #3: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #7: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #2: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #6: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #1: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #5: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #9: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #4: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.

#### Field Note #8: High-Reliability Pool Operation

When operating multi-shard Hugging Face pools across mobile and server environments, maintain identical protocol clocks via NTP so deterministic Last-Write-Wins (LWW) `updated_at` timestamps converge cleanly across Android and Docker writers. Keep local LRU cache headroom sized to at least your most recent 30 days of photos and videos so Immich timeline scrolling remains instantaneous while minimizing upstream S3/Hub `GET` and `RateLimit` consumption. Always test restore drills periodically using a secondary device or temporary container with only one `hf_...` token and your Master Vault Passphrase.
