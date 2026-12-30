"""HF-NAS for Immich — Multi-shard Hugging Face Virtual NAS & Storage Pooler."""

__version__ = "0.19.0"
PROTOCOL_VERSION = 1
SENTINEL_FILENAME = ".immich-library-check"
SENTINEL_CONTENT = b"HF-NAS-IMMICH-SENTINEL-V1\n"
VAULT_REMOTE_PATH = ".hfnas/vault.enc"
SNAPSHOT_REMOTE_PATH = ".hfnas/index/snapshot.json.gz.enc"
DELTAS_REMOTE_PREFIX = ".hfnas/index/deltas/"
COMPACTION_THRESHOLD = 25
