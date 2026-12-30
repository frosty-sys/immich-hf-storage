package com.hfnas.immich.data

import android.content.Context
import androidx.datastore.core.CorruptionException
import androidx.datastore.core.DataStore
import androidx.datastore.core.DataStoreFactory
import androidx.datastore.core.Serializer
import androidx.datastore.dataStoreFile
import com.google.crypto.tink.Aead
import com.google.crypto.tink.KeyTemplates
import com.google.crypto.tink.RegistryConfiguration
import com.google.crypto.tink.aead.AeadConfig
import com.google.crypto.tink.integration.android.AndroidKeysetManager
import com.hfnas.immich.core.VaultPayload
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import java.io.InputStream
import java.io.OutputStream
import java.util.UUID

@Serializable
data class LocalAppState(
    val onboarded: Boolean = false,
    val vault: VaultPayload? = null,
    val masterPassphrase: String = "",
    val webdavUser: String = "immich",
    val webdavPass: String = "",
    val webdavPort: Int = 8080,
    val webdavEnabled: Boolean = false,
    val lastSyncEpoch: Long = 0L
)

private val jsonCodec = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
}

/**
 * Jetpack DataStore + Google Tink Aead backed by Android Keystore (AndroidKeysetManager).
 * Replaces deprecated EncryptedSharedPreferences; runs strictly off the main thread.
 */
class SecureVaultStore(private val context: Context) {

    private val aead: Aead by lazy {
        AeadConfig.register()
        val keysetHandle = AndroidKeysetManager.Builder()
            .withSharedPref(context, KEYSET_NAME, KEYSET_PREFS)
            .withKeyTemplate(KeyTemplates.get("AES256_GCM"))
            .withMasterKeyUri(MASTER_KEY_URI)
            .build()
            .keysetHandle
        keysetHandle.getPrimitive(RegistryConfiguration.get(), Aead::class.java)
    }

    private val serializer = object : Serializer<LocalAppState> {
        override val defaultValue: LocalAppState = LocalAppState()

        override suspend fun readFrom(input: InputStream): LocalAppState {
            val bytes = input.readBytes()
            if (bytes.isEmpty()) return defaultValue
            return try {
                val plain = aead.decrypt(bytes, AAD)
                jsonCodec.decodeFromString(LocalAppState.serializer(), plain.decodeToString())
            } catch (e: Exception) {
                throw CorruptionException("Unable to decrypt SecureVaultStore", e)
            }
        }

        override suspend fun writeTo(t: LocalAppState, output: OutputStream) {
            val raw = jsonCodec.encodeToString(LocalAppState.serializer(), t).encodeToByteArray()
            val enc = aead.encrypt(raw, AAD)
            output.write(enc)
        }
    }

    private val dataStore: DataStore<LocalAppState> = DataStoreFactory.create(
        serializer = serializer,
        produceFile = { context.dataStoreFile("hfnas_secure_vault.bin") }
    )

    val stateFlow: Flow<LocalAppState> = dataStore.data

    suspend fun current(): LocalAppState = dataStore.data.first()

    suspend fun update(transform: (LocalAppState) -> LocalAppState) {
        dataStore.updateData { current ->
            val next = transform(current)
            if (next.webdavPass.isBlank()) {
                next.copy(webdavPass = UUID.randomUUID().toString().replace("-", "").take(16))
            } else {
                next
            }
        }
    }

    suspend fun saveVault(vault: VaultPayload, passphrase: String) {
        update {
            it.copy(
                onboarded = true,
                vault = vault,
                masterPassphrase = passphrase,
                webdavPass = it.webdavPass.ifBlank { UUID.randomUUID().toString().replace("-", "").take(16) }
            )
        }
    }

    companion object {
        private const val KEYSET_NAME = "hfnas_tink_keyset"
        private const val KEYSET_PREFS = "hfnas_tink_prefs"
        private const val MASTER_KEY_URI = "android-keystore://hfnas_master_key"
        private val AAD = "HF-NAS-SECURE-STORE-V1".encodeToByteArray()
    }
}
