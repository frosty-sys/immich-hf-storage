package com.hfnas.immich.ui

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Toast
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.hfnas.immich.HfNasApp
import com.hfnas.immich.databinding.FragmentSettingsBinding
import com.hfnas.immich.storage.AutoDiscoveryBootstrapper
import com.hfnas.immich.sync.MediaBackupWorker
import kotlinx.coroutines.launch

class SettingsFragment : Fragment() {

    private var _binding: FragmentSettingsBinding? = null
    private val binding get() = _binding!!

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        _binding = FragmentSettingsBinding.inflate(inflater, container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val app = requireActivity().application as HfNasApp
        viewLifecycleOwner.lifecycleScope.launch {
            val st = app.vaultStore.current()
            val v = st.vault ?: return@launch
            binding.swCse.isChecked = v.cseEnabled
            binding.swWifiOnly.isChecked = v.settings.autoBackupWifiOnly
            binding.swChargingOnly.isChecked = v.settings.autoBackupChargingOnly

            binding.swCse.setOnCheckedChangeListener { _, checked ->
                viewLifecycleOwner.lifecycleScope.launch {
                    app.vaultStore.update { cur ->
                        cur.vault?.let { cur.copy(vault = it.copy(cseEnabled = checked)) } ?: cur
                    }
                }
            }
            val reschedule = {
                val wifi = binding.swWifiOnly.isChecked
                val chg = binding.swChargingOnly.isChecked
                viewLifecycleOwner.lifecycleScope.launch {
                    app.vaultStore.update { cur ->
                        cur.vault?.let {
                            cur.copy(
                                vault = it.copy(
                                    settings = it.settings.copy(
                                        autoBackupWifiOnly = wifi,
                                        autoBackupChargingOnly = chg
                                    )
                                )
                            )
                        } ?: cur
                    }
                    MediaBackupWorker.schedulePeriodic(requireContext(), wifi, chg)
                }
            }
            binding.swWifiOnly.setOnCheckedChangeListener { _, _ -> reschedule() }
            binding.swChargingOnly.setOnCheckedChangeListener { _, _ -> reschedule() }
        }

        binding.btnCompactIndex.setOnClickListener {
            viewLifecycleOwner.lifecycleScope.launch {
                val v = app.vaultStore.current().vault ?: return@launch
                runCatching { AutoDiscoveryBootstrapper.compactIndex(v, app.indexDb) }
                    .onSuccess { Toast.makeText(requireContext(), "Index compacted", Toast.LENGTH_SHORT).show() }
                    .onFailure { Toast.makeText(requireContext(), it.message, Toast.LENGTH_SHORT).show() }
            }
        }

        binding.btnDeepRebuild.setOnClickListener {
            viewLifecycleOwner.lifecycleScope.launch {
                val v = app.vaultStore.current().vault ?: return@launch
                runCatching { AutoDiscoveryBootstrapper.deepRebuildFromBlobs(v, app.indexDb) }
                    .onSuccess { n -> Toast.makeText(requireContext(), "Rebuilt $n files", Toast.LENGTH_SHORT).show() }
                    .onFailure { Toast.makeText(requireContext(), it.message, Toast.LENGTH_SHORT).show() }
            }
        }
    }

    override fun onDestroyView() {
        super.onDestroyView()
        _binding = null
    }
}
