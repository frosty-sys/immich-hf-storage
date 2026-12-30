"""Cross-platform vault & media encryption matching spec/POOL_PROTOCOL.md §4.

Formats:
- HFNV v1 (.hfnas/vault.enc):
  [4B "HFNV"][1B 0x01][16B salt][12B nonce][AES-256-GCM ciphertext + 16B tag]
  KDF: PBKDF2-HMAC-SHA256, 600,000 iterations, AAD = header[0:21].
- HFNI v1 (snapshot.json.gz.enc & deltas/*.jsonl.enc):
  [4B "HFNI"][1B 0x01][12B nonce][AES-256-GCM ciphertext + 16B tag]
  Key: 32-byte random data key stored inside vault.enc (cse_key_b64). AAD = header[0:5].
- HFNC v1 (chunked random-access client-side encrypted media blobs):
  [4B "HFNC"][1B 0x01][4B uint32 BE chunk_size][16B file_id][chunk_0 ... chunk_n]
  Nonce_i = SHA-256(file_id || uint64_be(i))[0:12]
  AAD_i   = file_id || uint64_be(i) || uint8(is_final)

Uses the `cryptography` package when installed (Docker/CI), falling back to OpenSSL 3
libcrypto via ctypes in minimal Python environments.
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.util
import gzip
import hashlib
import json
import os
import struct
from typing import Any

MAGIC_VAULT = b"HFNV"
MAGIC_INDEX = b"HFNI"
MAGIC_CHUNKED = b"HFNC"
VERSION_V1 = 0x01
PBKDF2_ITERATIONS = 600_000
SALT_LEN = 16
NONCE_LEN = 12
TAG_LEN = 16
KEY_LEN = 32
DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB


class VaultCryptoError(Exception):
    """Raised when decryption or authentication fails."""


try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM as _AESGCM  # type: ignore

    def _aes_gcm_encrypt(key: bytes, nonce: bytes, aad: bytes, plaintext: bytes) -> bytes:
        return _AESGCM(key).encrypt(nonce, plaintext, aad)

    def _aes_gcm_decrypt(key: bytes, nonce: bytes, aad: bytes, ct_and_tag: bytes) -> bytes:
        try:
            return _AESGCM(key).decrypt(nonce, ct_and_tag, aad)
        except Exception as exc:
            raise VaultCryptoError("AES-256-GCM authentication failed") from exc

except ImportError:
    _lib_path = ctypes.util.find_library("crypto") or "libcrypto.so.3"
    _libcrypto = ctypes.CDLL(_lib_path)
    _EVP_CTRL_GCM_SET_IVLEN = 0x9
    _EVP_CTRL_GCM_GET_TAG = 0x10
    _EVP_CTRL_GCM_SET_TAG = 0x11

    _libcrypto.EVP_CIPHER_CTX_new.restype = ctypes.c_void_p
    _libcrypto.EVP_CIPHER_CTX_free.argtypes = [ctypes.c_void_p]
    _libcrypto.EVP_aes_256_gcm.restype = ctypes.c_void_p
    _libcrypto.EVP_CIPHER_CTX_ctrl.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
    ]
    _libcrypto.EVP_EncryptInit_ex.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
    ]
    _libcrypto.EVP_EncryptUpdate.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_char_p,
        ctypes.c_int,
    ]
    _libcrypto.EVP_EncryptFinal_ex.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_int),
    ]
    _libcrypto.EVP_DecryptInit_ex.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
    ]
    _libcrypto.EVP_DecryptUpdate.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_char_p,
        ctypes.c_int,
    ]
    _libcrypto.EVP_DecryptFinal_ex.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_int),
    ]

    def _aes_gcm_encrypt(key: bytes, nonce: bytes, aad: bytes, plaintext: bytes) -> bytes:
        ctx = _libcrypto.EVP_CIPHER_CTX_new()
        if not ctx:
            raise VaultCryptoError("OpenSSL EVP_CIPHER_CTX_new failed")
        try:
            if _libcrypto.EVP_EncryptInit_ex(ctx, _libcrypto.EVP_aes_256_gcm(), None, None, None) != 1:
                raise VaultCryptoError("EVP_EncryptInit_ex cipher failed")
            if _libcrypto.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_SET_IVLEN, len(nonce), None) != 1:
                raise VaultCryptoError("EVP_CTRL_GCM_SET_IVLEN failed")
            if _libcrypto.EVP_EncryptInit_ex(ctx, None, None, key, nonce) != 1:
                raise VaultCryptoError("EVP_EncryptInit_ex key/iv failed")
            outlen = ctypes.c_int(0)
            if aad:
                if _libcrypto.EVP_EncryptUpdate(ctx, None, ctypes.byref(outlen), aad, len(aad)) != 1:
                    raise VaultCryptoError("EVP_EncryptUpdate AAD failed")
            ct_buf = ctypes.create_string_buffer(len(plaintext) + 16)
            if _libcrypto.EVP_EncryptUpdate(ctx, ct_buf, ctypes.byref(outlen), plaintext, len(plaintext)) != 1:
                raise VaultCryptoError("EVP_EncryptUpdate plaintext failed")
            total = outlen.value
            final_buf = ctypes.create_string_buffer(16)
            if _libcrypto.EVP_EncryptFinal_ex(ctx, final_buf, ctypes.byref(outlen)) != 1:
                raise VaultCryptoError("EVP_EncryptFinal_ex failed")
            tag_buf = ctypes.create_string_buffer(TAG_LEN)
            if _libcrypto.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_GET_TAG, TAG_LEN, tag_buf) != 1:
                raise VaultCryptoError("EVP_CTRL_GCM_GET_TAG failed")
            return ct_buf.raw[:total] + final_buf.raw[: outlen.value] + tag_buf.raw
        finally:
            _libcrypto.EVP_CIPHER_CTX_free(ctx)

    def _aes_gcm_decrypt(key: bytes, nonce: bytes, aad: bytes, ct_and_tag: bytes) -> bytes:
        if len(ct_and_tag) < TAG_LEN:
            raise VaultCryptoError("Ciphertext shorter than GCM tag")
        ct = ct_and_tag[:-TAG_LEN]
        tag = ct_and_tag[-TAG_LEN:]
        ctx = _libcrypto.EVP_CIPHER_CTX_new()
        if not ctx:
            raise VaultCryptoError("OpenSSL EVP_CIPHER_CTX_new failed")
        try:
            if _libcrypto.EVP_DecryptInit_ex(ctx, _libcrypto.EVP_aes_256_gcm(), None, None, None) != 1:
                raise VaultCryptoError("EVP_DecryptInit_ex cipher failed")
            if _libcrypto.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_SET_IVLEN, len(nonce), None) != 1:
                raise VaultCryptoError("EVP_CTRL_GCM_SET_IVLEN failed")
            if _libcrypto.EVP_DecryptInit_ex(ctx, None, None, key, nonce) != 1:
                raise VaultCryptoError("EVP_DecryptInit_ex key/iv failed")
            outlen = ctypes.c_int(0)
            if aad:
                if _libcrypto.EVP_DecryptUpdate(ctx, None, ctypes.byref(outlen), aad, len(aad)) != 1:
                    raise VaultCryptoError("EVP_DecryptUpdate AAD failed")
            pt_buf = ctypes.create_string_buffer(max(1, len(ct)))
            if ct:
                if _libcrypto.EVP_DecryptUpdate(ctx, pt_buf, ctypes.byref(outlen), ct, len(ct)) != 1:
                    raise VaultCryptoError("EVP_DecryptUpdate ciphertext failed")
                total = outlen.value
            else:
                total = 0
            tag_buf = ctypes.create_string_buffer(tag, TAG_LEN)
            if _libcrypto.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_SET_TAG, TAG_LEN, tag_buf) != 1:
                raise VaultCryptoError("EVP_CTRL_GCM_SET_TAG failed")
            final_buf = ctypes.create_string_buffer(16)
            if _libcrypto.EVP_DecryptFinal_ex(ctx, final_buf, ctypes.byref(outlen)) != 1:
                raise VaultCryptoError("AES-256-GCM authentication failed")
            return pt_buf.raw[:total] + final_buf.raw[: outlen.value]
        finally:
            _libcrypto.EVP_CIPHER_CTX_free(ctx)


def derive_vault_key(passphrase: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    if len(salt) != SALT_LEN:
        raise ValueError(f"Expected {SALT_LEN}-byte salt, got {len(salt)}")
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations, dklen=KEY_LEN)


def generate_data_key_b64() -> str:
    return base64.b64encode(os.urandom(KEY_LEN)).decode("ascii")


def encrypt_vault_bytes(
    plaintext: bytes,
    passphrase: str,
    salt: bytes | None = None,
    nonce: bytes | None = None,
    iterations: int = PBKDF2_ITERATIONS,
) -> bytes:
    salt_b = salt if salt is not None else os.urandom(SALT_LEN)
    nonce_b = nonce if nonce is not None else os.urandom(NONCE_LEN)
    header_prefix = MAGIC_VAULT + bytes([VERSION_V1]) + salt_b
    key = derive_vault_key(passphrase, salt_b, iterations=iterations)
    ct_and_tag = _aes_gcm_encrypt(key, nonce_b, header_prefix, plaintext)
    return header_prefix + nonce_b + ct_and_tag


def decrypt_vault_bytes(
    blob: bytes,
    passphrase: str,
    iterations: int = PBKDF2_ITERATIONS,
) -> bytes:
    min_len = 4 + 1 + SALT_LEN + NONCE_LEN + TAG_LEN
    if len(blob) < min_len:
        raise VaultCryptoError("Vault blob too short")
    if blob[:4] != MAGIC_VAULT:
        raise VaultCryptoError("Invalid vault magic bytes")
    if blob[4] != VERSION_V1:
        raise VaultCryptoError(f"Unsupported vault version: {blob[4]}")
    salt = blob[5 : 5 + SALT_LEN]
    nonce = blob[5 + SALT_LEN : 5 + SALT_LEN + NONCE_LEN]
    ct_and_tag = blob[5 + SALT_LEN + NONCE_LEN :]
    aad = blob[: 5 + SALT_LEN]
    key = derive_vault_key(passphrase, salt, iterations=iterations)
    return _aes_gcm_decrypt(key, nonce, aad, ct_and_tag)


def encrypt_index_envelope(plaintext: bytes, data_key: bytes, nonce: bytes | None = None) -> bytes:
    if len(data_key) != KEY_LEN:
        raise ValueError("data_key must be 32 bytes")
    nonce_b = nonce if nonce is not None else os.urandom(NONCE_LEN)
    header_prefix = MAGIC_INDEX + bytes([VERSION_V1])
    return header_prefix + nonce_b + _aes_gcm_encrypt(data_key, nonce_b, header_prefix, plaintext)


def decrypt_index_envelope(blob: bytes, data_key: bytes) -> bytes:
    min_len = 4 + 1 + NONCE_LEN + TAG_LEN
    if len(blob) < min_len:
        raise VaultCryptoError("HFNI envelope too short")
    if blob[:4] != MAGIC_INDEX:
        raise VaultCryptoError("Invalid HFNI magic bytes")
    if blob[4] != VERSION_V1:
        raise VaultCryptoError(f"Unsupported HFNI version: {blob[4]}")
    aad = blob[:5]
    nonce = blob[5 : 5 + NONCE_LEN]
    ct_and_tag = blob[5 + NONCE_LEN :]
    return _aes_gcm_decrypt(data_key, nonce, aad, ct_and_tag)


def encrypt_snapshot_json(payload: dict[str, Any], data_key: bytes) -> bytes:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    compressed = gzip.compress(raw, compresslevel=6)
    return encrypt_index_envelope(compressed, data_key)


def decrypt_snapshot_json(blob: bytes, data_key: bytes) -> dict[str, Any]:
    compressed = decrypt_index_envelope(blob, data_key)
    raw = gzip.decompress(compressed)
    return json.loads(raw.decode("utf-8"))


def _chunk_nonce(file_id: bytes, chunk_index: int) -> bytes:
    return hashlib.sha256(file_id + struct.pack(">Q", chunk_index)).digest()[:NONCE_LEN]


def _chunk_aad(file_id: bytes, chunk_index: int, is_final: bool) -> bytes:
    return file_id + struct.pack(">Q", chunk_index) + (b"\x01" if is_final else b"\x00")


def encrypt_cse_blob(
    plaintext: bytes,
    data_key: bytes,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    file_id: bytes | None = None,
) -> bytes:
    """Encrypt a media blob using HFNC v1 chunked AES-256-GCM."""
    fid = file_id if file_id is not None else os.urandom(16)
    if len(fid) != 16:
        raise ValueError("file_id must be 16 bytes")
    header = MAGIC_CHUNKED + bytes([VERSION_V1]) + struct.pack(">I", chunk_size) + fid
    parts = [header]
    total = len(plaintext)
    if total == 0:
        nonce = _chunk_nonce(fid, 0)
        aad = _chunk_aad(fid, 0, True)
        parts.append(_aes_gcm_encrypt(data_key, nonce, aad, b""))
        return b"".join(parts)

    num_chunks = (total + chunk_size - 1) // chunk_size
    for idx in range(num_chunks):
        start = idx * chunk_size
        end = min(total, start + chunk_size)
        is_final = idx == (num_chunks - 1)
        nonce = _chunk_nonce(fid, idx)
        aad = _chunk_aad(fid, idx, is_final)
        parts.append(_aes_gcm_encrypt(data_key, nonce, aad, plaintext[start:end]))
    return b"".join(parts)


def decrypt_cse_blob(blob: bytes, data_key: bytes) -> bytes:
    """Decrypt an entire HFNC v1 chunked AES-256-GCM blob."""
    if len(blob) < 25 + TAG_LEN:
        raise VaultCryptoError("HFNC blob too short")
    if blob[:4] != MAGIC_CHUNKED or blob[4] != VERSION_V1:
        raise VaultCryptoError("Invalid HFNC header")
    chunk_size = struct.unpack(">I", blob[5:9])[0]
    if chunk_size <= 0:
        raise VaultCryptoError("Invalid HFNC chunk_size")
    fid = blob[9:25]
    enc_chunk_size = chunk_size + TAG_LEN
    payload = blob[25:]
    num_chunks = (len(payload) + enc_chunk_size - 1) // enc_chunk_size
    out = bytearray()
    for idx in range(num_chunks):
        start = idx * enc_chunk_size
        end = min(len(payload), start + enc_chunk_size)
        is_final = idx == (num_chunks - 1)
        nonce = _chunk_nonce(fid, idx)
        aad = _chunk_aad(fid, idx, is_final)
        out.extend(_aes_gcm_decrypt(data_key, nonce, aad, payload[start:end]))
    return bytes(out)


def cse_range_ciphertext_span(
    enc_total_size: int,
    chunk_size: int,
    plain_start: int,
    plain_end: int,
) -> tuple[int, int, int, int]:
    """Compute (enc_start, enc_end, first_chunk_idx, last_chunk_idx) for HTTP Range reads."""
    enc_chunk_size = chunk_size + TAG_LEN
    first_idx = plain_start // chunk_size
    last_idx = plain_end // chunk_size
    enc_start = 25 + first_idx * enc_chunk_size
    enc_end = min(enc_total_size - 1, 25 + (last_idx + 1) * enc_chunk_size - 1)
    return enc_start, enc_end, first_idx, last_idx
