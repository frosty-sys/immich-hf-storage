package com.hfnas.immich.crypto

import android.util.Base64
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.zip.GZIPInputStream
import java.util.zip.GZIPOutputStream
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

class VaultCryptoException(message: String, cause: Throwable? = null) : RuntimeException(message, cause)

/**
 * Byte-for-byte cross-platform crypto matching /spec/POOL_PROTOCOL.md §4 and /docker-nas/hfnas/crypto.py.
 * Works natively on Android 6.0 (API 23) through Android 16 (API 36) using JCE (no NDK/C deps).
 */
object VaultCrypto {
    private val MAGIC_VAULT = byteArrayOf('H'.code.toByte(), 'F'.code.toByte(), 'N'.code.toByte(), 'V'.code.toByte())
    private val MAGIC_INDEX = byteArrayOf('H'.code.toByte(), 'F'.code.toByte(), 'N'.code.toByte(), 'I'.code.toByte())
    private val MAGIC_CHUNKED = byteArrayOf('H'.code.toByte(), 'F'.code.toByte(), 'N'.code.toByte(), 'C'.code.toByte())
    private const val VERSION_V1: Byte = 0x01
    const val PBKDF2_ITERATIONS = 600_000
    private const val SALT_LEN = 16
    private const val NONCE_LEN = 12
    private const val TAG_BITS = 128
    private const val TAG_LEN = 16
    private const val KEY_BITS = 256
    const val DEFAULT_CHUNK_SIZE = 1024 * 1024

    private val rng = SecureRandom()

    fun generateDataKeyBytes(): ByteArray = ByteArray(32).also { rng.nextBytes(it) }

    fun generateDataKeyB64(): String = Base64.encodeToString(generateDataKeyBytes(), Base64.NO_WRAP)

    fun deriveVaultKey(passphrase: String, salt: ByteArray, iterations: Int = PBKDF2_ITERATIONS): ByteArray {
        require(salt.size == SALT_LEN) { "Expected $SALT_LEN-byte salt" }
        val spec = PBEKeySpec(passphrase.toCharArray(), salt, iterations, KEY_BITS)
        return try {
            SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
        } finally {
            spec.clearPassword()
        }
    }

    private fun gcmEncrypt(key: ByteArray, nonce: ByteArray, aad: ByteArray, plaintext: ByteArray): ByteArray {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(TAG_BITS, nonce))
        if (aad.isNotEmpty()) cipher.updateAAD(aad)
        return cipher.doFinal(plaintext)
    }

    private fun gcmDecrypt(key: ByteArray, nonce: ByteArray, aad: ByteArray, ctAndTag: ByteArray): ByteArray {
        return try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(TAG_BITS, nonce))
            if (aad.isNotEmpty()) cipher.updateAAD(aad)
            cipher.doFinal(ctAndTag)
        } catch (e: Exception) {
            throw VaultCryptoException("AES-256-GCM authentication failed", e)
        }
    }

    fun encryptVaultBytes(
        plaintext: ByteArray,
        passphrase: String,
        salt: ByteArray = ByteArray(SALT_LEN).also { rng.nextBytes(it) },
        nonce: ByteArray = ByteArray(NONCE_LEN).also { rng.nextBytes(it) },
        iterations: Int = PBKDF2_ITERATIONS
    ): ByteArray {
        val headerPrefix = MAGIC_VAULT + byteArrayOf(VERSION_V1) + salt
        val key = deriveVaultKey(passphrase, salt, iterations)
        val ctAndTag = gcmEncrypt(key, nonce, headerPrefix, plaintext)
        return headerPrefix + nonce + ctAndTag
    }

    fun decryptVaultBytes(
        blob: ByteArray,
        passphrase: String,
        iterations: Int = PBKDF2_ITERATIONS
    ): ByteArray {
        val minLen = 4 + 1 + SALT_LEN + NONCE_LEN + TAG_LEN
        if (blob.size < minLen) throw VaultCryptoException("Vault blob too short")
        if (!blob.copyOfRange(0, 4).contentEquals(MAGIC_VAULT)) throw VaultCryptoException("Invalid vault magic bytes")
        if (blob[4] != VERSION_V1) throw VaultCryptoException("Unsupported vault version: ${blob[4]}")
        val salt = blob.copyOfRange(5, 5 + SALT_LEN)
        val nonce = blob.copyOfRange(5 + SALT_LEN, 5 + SALT_LEN + NONCE_LEN)
        val ctAndTag = blob.copyOfRange(5 + SALT_LEN + NONCE_LEN, blob.size)
        val aad = blob.copyOfRange(0, 5 + SALT_LEN)
        val key = deriveVaultKey(passphrase, salt, iterations)
        return gcmDecrypt(key, nonce, aad, ctAndTag)
    }

    fun encryptIndexEnvelope(
        plaintext: ByteArray,
        dataKey: ByteArray,
        nonce: ByteArray = ByteArray(NONCE_LEN).also { rng.nextBytes(it) }
    ): ByteArray {
        require(dataKey.size == 32) { "dataKey must be 32 bytes" }
        val headerPrefix = MAGIC_INDEX + byteArrayOf(VERSION_V1)
        return headerPrefix + nonce + gcmEncrypt(dataKey, nonce, headerPrefix, plaintext)
    }

    fun decryptIndexEnvelope(blob: ByteArray, dataKey: ByteArray): ByteArray {
        val minLen = 4 + 1 + NONCE_LEN + TAG_LEN
        if (blob.size < minLen) throw VaultCryptoException("HFNI envelope too short")
        if (!blob.copyOfRange(0, 4).contentEquals(MAGIC_INDEX)) throw VaultCryptoException("Invalid HFNI magic")
        if (blob[4] != VERSION_V1) throw VaultCryptoException("Unsupported HFNI version: ${blob[4]}")
        val aad = blob.copyOfRange(0, 5)
        val nonce = blob.copyOfRange(5, 5 + NONCE_LEN)
        val ctAndTag = blob.copyOfRange(5 + NONCE_LEN, blob.size)
        return gcmDecrypt(dataKey, nonce, aad, ctAndTag)
    }

    fun encryptSnapshotBytes(jsonBytes: ByteArray, dataKey: ByteArray): ByteArray {
        val baos = ByteArrayOutputStream()
        GZIPOutputStream(baos).use { it.write(jsonBytes) }
        return encryptIndexEnvelope(baos.toByteArray(), dataKey)
    }

    fun decryptSnapshotBytes(blob: ByteArray, dataKey: ByteArray): ByteArray {
        val gz = decryptIndexEnvelope(blob, dataKey)
        return GZIPInputStream(ByteArrayInputStream(gz)).use { it.readBytes() }
    }

    private fun chunkNonce(fileId: ByteArray, chunkIndex: Long): ByteArray {
        val buf = ByteBuffer.allocate(fileId.size + 8).put(fileId).putLong(chunkIndex).array()
        return MessageDigest.getInstance("SHA-256").digest(buf).copyOfRange(0, NONCE_LEN)
    }

    private fun chunkAad(fileId: ByteArray, chunkIndex: Long, isFinal: Boolean): ByteArray {
        return ByteBuffer.allocate(fileId.size + 9)
            .put(fileId)
            .putLong(chunkIndex)
            .put(if (isFinal) 1 else 0)
            .array()
    }

    fun encryptCseBlob(
        plaintext: ByteArray,
        dataKey: ByteArray,
        chunkSize: Int = DEFAULT_CHUNK_SIZE,
        fileId: ByteArray = ByteArray(16).also { rng.nextBytes(it) }
    ): ByteArray {
        require(fileId.size == 16) { "fileId must be 16 bytes" }
        val out = ByteArrayOutputStream()
        out.write(MAGIC_CHUNKED)
        out.write(VERSION_V1.toInt())
        out.write(ByteBuffer.allocate(4).putInt(chunkSize).array())
        out.write(fileId)
        if (plaintext.isEmpty()) {
            out.write(gcmEncrypt(dataKey, chunkNonce(fileId, 0L), chunkAad(fileId, 0L, true), ByteArray(0)))
            return out.toByteArray()
        }
        val numChunks = (plaintext.size + chunkSize - 1) / chunkSize
        for (idx in 0 until numChunks) {
            val start = idx * chunkSize
            val end = minOf(plaintext.size, start + chunkSize)
            val isFinal = idx == numChunks - 1
            val slice = plaintext.copyOfRange(start, end)
            out.write(gcmEncrypt(dataKey, chunkNonce(fileId, idx.toLong()), chunkAad(fileId, idx.toLong(), isFinal), slice))
        }
        return out.toByteArray()
    }

    fun decryptCseBlob(blob: ByteArray, dataKey: ByteArray): ByteArray {
        if (blob.size < 25 + TAG_LEN) throw VaultCryptoException("HFNC blob too short")
        if (!blob.copyOfRange(0, 4).contentEquals(MAGIC_CHUNKED) || blob[4] != VERSION_V1) {
            throw VaultCryptoException("Invalid HFNC header")
        }
        val chunkSize = ByteBuffer.wrap(blob, 5, 4).int
        if (chunkSize <= 0) throw VaultCryptoException("Invalid HFNC chunkSize")
        val fileId = blob.copyOfRange(9, 25)
        val encChunkSize = chunkSize + TAG_LEN
        val payloadLen = blob.size - 25
        val numChunks = (payloadLen + encChunkSize - 1) / encChunkSize
        val out = ByteArrayOutputStream()
        for (idx in 0 until numChunks) {
            val start = 25 + idx * encChunkSize
            val end = minOf(blob.size, start + encChunkSize)
            val isFinal = idx == numChunks - 1
            out.write(
                gcmDecrypt(
                    dataKey,
                    chunkNonce(fileId, idx.toLong()),
                    chunkAad(fileId, idx.toLong(), isFinal),
                    blob.copyOfRange(start, end)
                )
            )
        }
        return out.toByteArray()
    }
}
