package com.hfnas.immich

import com.hfnas.immich.core.IndexEntry
import com.hfnas.immich.core.InsufficientPoolCapacityException
import com.hfnas.immich.core.PoolPaths
import com.hfnas.immich.core.QuotaLevel
import com.hfnas.immich.core.ShardAllocator
import com.hfnas.immich.core.ShardConfig
import com.hfnas.immich.crypto.VaultCrypto
import com.hfnas.immich.crypto.VaultCryptoException
import com.hfnas.immich.webdav.WebDavProtocol
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File
import java.util.Base64

@RunWith(RobolectricTestRunner::class)
class HfNasProtocolTest {

    @Test
    fun crossPlatformCryptoVectorMatchesPython() {
        val vecFile = listOf(File("../spec/crypto_test_vector.json"), File("spec/crypto_test_vector.json"))
            .first { it.isFile }
        val json = JSONObject(vecFile.readText())
        val v = json.getJSONObject("vault")
        val blob = Base64.getDecoder().decode(v.getString("vault_enc_b64"))
        val plain = VaultCrypto.decryptVaultBytes(blob, v.getString("passphrase"), v.getInt("iterations"))
        assertEquals(v.getString("plaintext_utf8"), plain.decodeToString())

        val tampered = blob.copyOf().apply { this[lastIndex] = (this[lastIndex].toInt() xor 0xFF).toByte() }
        try {
            VaultCrypto.decryptVaultBytes(tampered, v.getString("passphrase"), v.getInt("iterations"))
            fail("Expected VaultCryptoException on tampered GCM tag")
        } catch (_: VaultCryptoException) {
            // expected
        }
    }

    @Test
    fun chunkedCseRoundtrip() {
        val key = ByteArray(32) { 0x33 }
        val data = "HF-NAS-IMMICH-VIDEO-".repeat(8000).encodeToByteArray()
        val enc = VaultCrypto.encryptCseBlob(data, key, chunkSize = 32768)
        assertTrue(enc.copyOfRange(0, 5).contentEquals("HFNC\u0001".encodeToByteArray()))
        assertTrue(data.contentEquals(VaultCrypto.decryptCseBlob(enc, key)))
    }

    @Test
    fun virtualAndPhysicalPathsAreImmutableAndSharded() {
        val sha = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
        val vp = PoolPaths.buildVirtualPath(sha, "../DCIM/My Trip (2026)!.JPG", 1767101850L, 1767101900L)
        val pp = PoolPaths.buildPhysicalPath(sha, "photo.jpg", 1767101850L, 1767101900L, encrypted = true)
        assertEquals("/2025/12/9f86d081884c7d65_My_Trip_2026.jpg", vp)
        assertEquals("blobs/2025/12/9f/9f86d081884c7d65.jpg.enc", pp)
    }

    @Test
    fun shardAllocatorSpilloverAndQuotaWarnings() {
        val s1 = ShardConfig("s1", "S1", repoId = "u/b1", maxBytes = 1000, usedBytes = 810, priority = 1)
        val s2 = ShardConfig("s2", "S2", repoId = "u/b2", maxBytes = 1000, usedBytes = 920, priority = 2)
        val s3 = ShardConfig("s3", "S3", repoId = "u/b3", maxBytes = 1000, usedBytes = 100, priority = 3)
        val alloc = ShardAllocator(listOf(s3, s1, s2))

        assertEquals("s3", alloc.allocate(250).shardId)
        val warnings = alloc.checkQuotas().associateBy { it.shardId }
        assertEquals(QuotaLevel.WARN_80, warnings["s1"]?.level)
        assertEquals(QuotaLevel.CRITICAL_90, warnings["s2"]?.level)
        try {
            alloc.allocate(9999)
            fail("Expected InsufficientPoolCapacityException")
        } catch (_: InsufficientPoolCapacityException) {
            // expected
        }
    }

    @Test
    fun webDavPropfindXmlAndConstantTimeBasicAuth() {
        val entry = IndexEntry(
            id = "id1",
            sha256 = "aa".repeat(32),
            virtualPath = "/2026/12/id1_cat.jpg",
            shardId = "s1",
            physicalPath = "blobs/2026/12/aa/id1.jpg",
            sizeBytes = 1234L,
            mtime = 1767105600L,
            mimeType = "image/jpeg"
        )
        val xml0 = WebDavProtocol.buildPropfindXml("/", "0", true, null, listOf("2026"), emptyList())
        assertTrue(xml0.contains("<D:collection/>"))
        assertFalse(xml0.contains("2026/"))

        val xml1 = WebDavProtocol.buildPropfindXml("/2026/12", "1", true, null, emptyList(), listOf(entry))
        assertTrue(xml1.contains("id1_cat.jpg"))
        assertTrue(xml1.contains("<D:getcontentlength>1234</D:getcontentlength>"))

        val auth = "Basic " + Base64.getEncoder().encodeToString("immich:pw123".encodeToByteArray())
        assertTrue(WebDavProtocol.verifyBasicAuth(auth, "immich", "pw123"))
        assertFalse(WebDavProtocol.verifyBasicAuth(auth, "immich", "wrong"))
    }
}
