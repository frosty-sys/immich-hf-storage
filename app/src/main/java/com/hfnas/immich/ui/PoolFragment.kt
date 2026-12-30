package com.hfnas.immich.ui

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Toast
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.hfnas.immich.HfNasApp
import com.hfnas.immich.core.PoolConstants
import com.hfnas.immich.core.ShardAllocator
import com.hfnas.immich.core.ShardConfig
import com.hfnas.immich.databinding.FragmentPoolBinding
import com.hfnas.immich.databinding.ItemShardCardBinding
import com.hfnas.immich.sync.MediaBackupWorker
import kotlinx.coroutines.launch

class PoolFragment : Fragment() {

    private var _binding: FragmentPoolBinding? = null
    private val binding get() = _binding!!
    private val adapter = ShardAdapter()

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        _binding = FragmentPoolBinding.inflate(inflater, container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        binding.rvShards.layoutManager = LinearLayoutManager(requireContext())
        binding.rvShards.adapter = adapter

        binding.btnSyncNow.setOnClickListener {
            MediaBackupWorker.enqueueNow(requireContext())
            binding.tvSyncPill.text = "Syncing"
            Toast.makeText(requireContext(), "Sync queued", Toast.LENGTH_SHORT).show()
        }

        binding.btnAddShard.setOnClickListener { showAddShardDialog() }
        refreshPool()
    }

    private fun refreshPool() {
        val app = requireActivity().application as HfNasApp
        viewLifecycleOwner.lifecycleScope.launch {
            val state = app.vaultStore.current()
            val vault = state.vault ?: return@launch
            val usageMap = app.indexDb.usageByShard()
            val hydrated = vault.shards.map { s ->
                s.copy(usedBytes = maxOf(s.usedBytes, usageMap[s.shardId] ?: 0L))
            }
            val alloc = ShardAllocator(hydrated)
            val usedGb = alloc.totalUsedBytes() / 1_000_000_000.0
            val maxGb = alloc.totalMaxBytes() / 1_000_000_000.0
            val pct = if (maxGb > 0) ((usedGb / maxGb) * 100.0).toInt().coerceIn(0, 100) else 0
            binding.tvPoolTitle.text = vault.poolName
            binding.tvHeroCapacity.text = "%.1f / %.1f GB".format(usedGb, maxGb)
            binding.progressHero.setProgressCompat(pct, true)
            binding.tvSyncPill.text = "${hydrated.size} shards"
            adapter.submit(hydrated)
        }
    }

    private fun showAddShardDialog() {
        val ctx = requireContext()
        val layout = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 24, 48, 8)
        }
        val etLabel = EditText(ctx).apply { hint = "Label (e.g. Account 2)" }
        val etRepo = EditText(ctx).apply { hint = "owner/bucket-name" }
        val etToken = EditText(ctx).apply { hint = "hf_... token" }
        layout.addView(etLabel)
        layout.addView(etRepo)
        layout.addView(etToken)

        MaterialAlertDialogBuilder(ctx)
            .setTitle("Add Shard")
            .setView(layout)
            .setPositiveButton("Add") { _, _ ->
                val repo = etRepo.text.toString().trim()
                if (!repo.contains('/')) return@setPositiveButton
                val app = requireActivity().application as HfNasApp
                viewLifecycleOwner.lifecycleScope.launch {
                    app.vaultStore.update { st ->
                        val v = st.vault ?: return@update st
                        val nextIdx = v.shards.size + 1
                        val newShard = ShardConfig(
                            shardId = "shard_%02d".format(nextIdx),
                            label = etLabel.text.toString().trim().ifEmpty { "Shard $nextIdx" },
                            backend = "hf_bucket",
                            repoId = repo,
                            hfToken = etToken.text.toString().trim(),
                            maxBytes = PoolConstants.DEFAULT_MAX_BYTES,
                            priority = nextIdx,
                            isMetadataMirror = nextIdx <= 2
                        )
                        st.copy(vault = v.copy(shards = v.shards + newShard))
                    }
                    refreshPool()
                }
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    override fun onDestroyView() {
        super.onDestroyView()
        _binding = null
    }
}

private class ShardAdapter : RecyclerView.Adapter<ShardAdapter.VH>() {
    private var items: List<ShardConfig> = emptyList()

    fun submit(list: List<ShardConfig>) {
        items = list
        notifyDataSetChanged()
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
        VH(ItemShardCardBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun getItemCount(): Int = items.size

    override fun onBindViewHolder(holder: VH, position: Int) {
        val s = items[position]
        val pct = s.usagePct().toInt().coerceIn(0, 100)
        holder.binding.tvShardLabel.text = s.label
        holder.binding.tvShardRepo.text = "${s.backend} • ${s.repoId}"
        holder.binding.progressShard.setProgressCompat(pct, true)
        holder.binding.tvShardUsage.text = "%.1f / %.1f GB (%d%%)".format(
            s.usedBytes / 1_000_000_000.0,
            s.maxBytes / 1_000_000_000.0,
            pct
        )
        holder.binding.tvShardBadge.text = when {
            pct >= 90 -> "90%+"
            pct >= 80 -> "80%+"
            s.isMetadataMirror -> "Mirror"
            else -> "P${s.priority}"
        }
    }

    class VH(val binding: ItemShardCardBinding) : RecyclerView.ViewHolder(binding.root)
}
