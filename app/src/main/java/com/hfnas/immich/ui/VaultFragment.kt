package com.hfnas.immich.ui

import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import androidx.fragment.app.Fragment
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.hfnas.immich.HfNasApp
import com.hfnas.immich.core.IndexEntry
import com.hfnas.immich.databinding.FragmentVaultBinding
import com.hfnas.immich.databinding.ItemVaultTileBinding

class VaultFragment : Fragment() {

    private var _binding: FragmentVaultBinding? = null
    private val binding get() = _binding!!
    private lateinit var adapter: VaultGridAdapter

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        _binding = FragmentVaultBinding.inflate(inflater, container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        adapter = VaultGridAdapter { entry -> showEntrySheet(entry) }
        binding.rvVault.layoutManager = GridLayoutManager(requireContext(), 3)
        binding.rvVault.adapter = adapter

        binding.etSearchVault.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit
            override fun afterTextChanged(s: Editable?) = loadEntries(s?.toString().orEmpty())
        })
        loadEntries("")
    }

    private fun loadEntries(query: String) {
        val app = requireActivity().application as HfNasApp
        val list = app.indexDb.searchEntries(query)
        binding.tvEmptyVault.visibility = if (list.isEmpty()) View.VISIBLE else View.GONE
        adapter.submit(list)
    }

    private fun showEntrySheet(e: IndexEntry) {
        val msg = buildString {
            append("Virtual: ").append(e.virtualPath).append('\n')
            append("Physical: ").append(e.physicalPath).append('\n')
            append("Shard: ").append(e.shardId).append('\n')
            append("Size: ").append("%.2f MB".format(e.sizeBytes / 1_048_576.0)).append('\n')
            append("Encrypted: ").append(if (e.isEncrypted) "AES-256-GCM" else "No")
        }
        MaterialAlertDialogBuilder(requireContext())
            .setTitle(e.virtualPath.substringAfterLast('/'))
            .setMessage(msg)
            .setPositiveButton("Close", null)
            .show()
    }

    override fun onDestroyView() {
        super.onDestroyView()
        _binding = null
    }
}

private class VaultGridAdapter(private val onClick: (IndexEntry) -> Unit) :
    RecyclerView.Adapter<VaultGridAdapter.VH>() {

    private var items: List<IndexEntry> = emptyList()

    fun submit(list: List<IndexEntry>) {
        items = list
        notifyDataSetChanged()
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
        VH(ItemVaultTileBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun getItemCount(): Int = items.size

    override fun onBindViewHolder(holder: VH, position: Int) {
        val e = items[position]
        holder.binding.tvTileName.text = e.virtualPath.substringAfterLast('/')
        holder.binding.tvTileShard.text = e.shardId
        holder.binding.root.setOnClickListener { onClick(e) }
    }

    class VH(val binding: ItemVaultTileBinding) : RecyclerView.ViewHolder(binding.root)
}
