package com.hfnas.immich

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.os.Build
import com.google.android.material.color.DynamicColors
import com.hfnas.immich.data.LocalIndexDb
import com.hfnas.immich.data.SecureVaultStore

class HfNasApp : Application() {

    lateinit var vaultStore: SecureVaultStore
        private set
    lateinit var indexDb: LocalIndexDb
        private set

    override fun onCreate() {
        super.onCreate()
        // Material 3 Expressive dynamic color on Android 12+ (API 31+); custom tonal palette on API 23-30
        DynamicColors.applyToActivitiesIfAvailable(this)
        vaultStore = SecureVaultStore(this)
        indexDb = LocalIndexDb(this)
        createNotificationChannels()
    }

    private fun createNotificationChannels() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java) ?: return
            val webdavChannel = NotificationChannel(
                CHANNEL_WEBDAV,
                getString(R.string.notif_channel_webdav),
                NotificationManager.IMPORTANCE_LOW
            ).apply { setShowBadge(false) }

            val syncChannel = NotificationChannel(
                CHANNEL_SYNC,
                getString(R.string.notif_channel_sync),
                NotificationManager.IMPORTANCE_LOW
            ).apply { setShowBadge(false) }

            nm.createNotificationChannel(webdavChannel)
            nm.createNotificationChannel(syncChannel)
        }
    }

    companion object {
        const val CHANNEL_WEBDAV = "hfnas_webdav"
        const val CHANNEL_SYNC = "hfnas_sync"
    }
}
