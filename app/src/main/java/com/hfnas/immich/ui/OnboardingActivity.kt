package com.hfnas.immich.ui

import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import com.hfnas.immich.HfNasApp
import com.hfnas.immich.core.PoolConstants
import com.hfnas.immich.core.ShardConfig
import com.hfnas.immich.core.VaultPayload
import com.hfnas.immich.crypto.VaultCrypto
import com.hfnas.immich.databinding.ActivityOnboardingBinding
import com.hfnas.immich.storage.AutoDiscoveryBootstrapper
import com.hfnas.immich.sync.MediaBackupWorker
import com.hfnas.immich.webdav.WebDavForegroundService
import kotlinx.coroutines.launch
import java.util.UUID

class OnboardingActivity : AppCompatActivity() {

    private lateinit var binding: ActivityOnboardingBinding
    private var restoreMode = false
    private var discoveredVault: VaultPayload? = null
    private var enteredPassphrase = ""

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        binding = ActivityOnboardingBinding.inflate(layoutInflater)
        setContentView(binding.root)

        ViewCompat.setOnApplyWindowInsetsListener(binding.onboardingRoot) { v, insets ->
            val sys = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(sys.left, sys.top, sys.right, sys.bottom)
            insets
        }

        binding.cardCreateVault.setOnClickListener {
            restoreMode = false
            showStep2()
        }
        binding.cardRestoreVault.setOnClickListener {
            restoreMode = true
            showStep2()
        }

        binding.chipPasteToken.setOnClickListener {
            val cb = getSystemService(ClipboardManager::class.java)
            val txt = cb?.primaryClip?.getItemAt(0)?.coerceToText(this)?.toString().orEmpty()
            if (txt.isNotBlank()) binding.etHfToken.setText(txt.trim())
        }
        binding.chipOpenHfPage.setOnClickListener {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://huggingface.co/settings/tokens")))
        }

        binding.btnConnectContinue.setOnClickListener { handleStep2Continue() }
        binding.btnFinishSetup.setOnClickListener { finishWizard() }
    }

    private fun showStep2() {
        binding.tvStepIndicator.text = "2 / 3"
        binding.stepMode.visibility = View.GONE
        binding.stepConnect.visibility = View.VISIBLE
        binding.tilRepoId.visibility = if (restoreMode) View.GONE else View.VISIBLE
    }

    private fun handleStep2Continue() {
        val token = binding.etHfToken.text?.toString()?.trim().orEmpty()
        val pass = binding.etPassphrase.text?.toString().orEmpty()
        if (token.isBlank() || pass.isBlank()) {
            Toast.makeText(this, "Enter token and passphrase", Toast.LENGTH_SHORT).show()
            return
        }
        enteredPassphrase = pass
        val app = application as HfNasApp
        binding.btnConnectContinue.isEnabled = false
        binding.cardDiscoveryProgress.visibility = View.VISIBLE

        if (restoreMode) {
            binding.tvDiscoveryStatus.text = "Connecting..."
            lifecycleScope.launch {
                runCatching {
                    AutoDiscoveryBootstrapper.discoverAndRestore(
                        hfToken = token,
                        masterPassphrase = pass,
                        indexDb = app.indexDb,
                        onProgress = { msg -> runOnUiThread { binding.tvDiscoveryStatus.text = msg } }
                    )
                }.onSuccess { result ->
                    discoveredVault = result.vault
                    showStep3()
                }.onFailure { err ->
                    binding.btnConnectContinue.isEnabled = true
                    binding.tvDiscoveryStatus.text = err.message ?: "Restore failed"
                }
            }
        } else {
            val repoId = binding.etRepoId.text?.toString()?.trim().orEmpty()
            if (!repoId.contains('/')) {
                binding.btnConnectContinue.isEnabled = true
                binding.cardDiscoveryProgress.visibility = View.GONE
                Toast.makeText(this, "Use owner/bucket-name format", Toast.LENGTH_SHORT).show()
                return
            }
            val vault = VaultPayload(
                poolId = UUID.randomUUID().toString(),
                poolName = "HF-NAS Pool",
                revision = 1,
                cseKeyB64 = VaultCrypto.generateDataKeyB64(),
                shards = listOf(
                    ShardConfig(
                        shardId = "shard_01",
                        label = "Primary HF Account",
                        backend = "hf_bucket",
                        repoId = repoId,
                        hfToken = token,
                        maxBytes = PoolConstants.DEFAULT_MAX_BYTES,
                        priority = 1,
                        isMetadataMirror = true
                    )
                )
            )
            discoveredVault = vault
            binding.tvDiscoveryStatus.text = "Vault initialized"
            showStep3()
        }
    }

    private fun showStep3() {
        binding.tvStepIndicator.text = "3 / 3"
        binding.stepConnect.visibility = View.GONE
        binding.stepDone.visibility = View.VISIBLE
    }

    private fun finishWizard() {
        val vault = discoveredVault ?: return
        val app = application as HfNasApp
        lifecycleScope.launch {
            app.vaultStore.saveVault(vault, enteredPassphrase)
            if (binding.swAutoBackup.isChecked) {
                MediaBackupWorker.schedulePeriodic(this@OnboardingActivity, wifiOnly = true, chargingOnly = true)
            }
            if (binding.swPhoneNas.isChecked) {
                WebDavForegroundService.start(this@OnboardingActivity)
            }
            startActivity(Intent(this@OnboardingActivity, MainActivity::class.java))
            finish()
        }
    }
}
