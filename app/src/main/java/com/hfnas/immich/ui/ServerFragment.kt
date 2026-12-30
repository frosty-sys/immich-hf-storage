package com.hfnas.immich.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Toast
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.hfnas.immich.HfNasApp
import com.hfnas.immich.R
import com.hfnas.immich.databinding.FragmentServerBinding
import com.hfnas.immich.webdav.WebDavForegroundService
import kotlinx.coroutines.launch

class ServerFragment : Fragment() {

    private var _binding: FragmentServerBinding? = null
    private val binding get() = _binding!!

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        _binding = FragmentServerBinding.inflate(inflater, container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val app = requireActivity().application as HfNasApp
        viewLifecycleOwner.lifecycleScope.launch {
            val st = app.vaultStore.current()
            val ip = NetworkUiUtil.localLanIp()
            val url = "http://$ip:${st.webdavPort}/"
            binding.tvWebDavUrl.text = url
            binding.tvWebDavAuth.text = "User: ${st.webdavUser}  •  Pass: ${st.webdavPass}"

            binding.swWebDavServer.isChecked = WebDavForegroundService.isServerActive
            binding.tvServerStatus.text = getString(
                if (WebDavForegroundService.isServerActive) R.string.server_running else R.string.server_stopped
            )

            binding.ivServerQr.setImageBitmap(
                NetworkUiUtil.generateQrBitmap("""{"url":"$url","user":"${st.webdavUser}"}""")
            )

            binding.swWebDavServer.setOnCheckedChangeListener { _, checked ->
                if (checked) {
                    WebDavForegroundService.start(requireContext())
                    binding.tvServerStatus.text = getString(R.string.server_running)
                } else {
                    WebDavForegroundService.stop(requireContext())
                    binding.tvServerStatus.text = getString(R.string.server_stopped)
                }
            }

            binding.btnCopyRclone.setOnClickListener {
                val cmd = "rclone mount :webdav: /mnt/immich-pool --webdav-url $url --webdav-user ${st.webdavUser} --webdav-pass ${st.webdavPass} --read-only"
                copy("rclone", cmd)
            }
            binding.btnCopyCompose.setOnClickListener {
                val yaml = """
                    services:
                      rclone-hfnas:
                        image: rclone/rclone:latest
                        command: mount :webdav: /data --webdav-url $url --webdav-user ${st.webdavUser} --read-only --allow-other
                        cap_add: [SYS_ADMIN]
                        devices: [/dev/fuse:/dev/fuse]
                """.trimIndent()
                copy("docker-compose", yaml)
            }
        }
    }

    private fun copy(label: String, text: String) {
        val cb = requireContext().getSystemService(ClipboardManager::class.java)
        cb?.setPrimaryClip(ClipData.newPlainText(label, text))
        Toast.makeText(requireContext(), "Copied $label", Toast.LENGTH_SHORT).show()
    }

    override fun onDestroyView() {
        super.onDestroyView()
        _binding = null
    }
}
