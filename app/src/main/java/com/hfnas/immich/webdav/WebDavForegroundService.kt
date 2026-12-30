package com.hfnas.immich.webdav

import android.app.Notification
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.hfnas.immich.HfNasApp
import com.hfnas.immich.R
import com.hfnas.immich.ui.MainActivity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * Persistent user-initiated local WebDAV NAS foreground service (specialUse on API 34+).
 */
class WebDavForegroundService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var webDavServer: KtorWebDavServer? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }

        val notif = buildNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIF_ID, notif)
        }

        val app = application as HfNasApp
        scope.launch {
            val state = app.vaultStore.current()
            if (webDavServer == null) {
                webDavServer = KtorWebDavServer(app.indexDb, app.vaultStore, state.webdavPort).also {
                    it.start()
                }
            }
            app.vaultStore.update { it.copy(webdavEnabled = true) }
            isServerActive = true
        }
        return START_STICKY
    }

    override fun onDestroy() {
        webDavServer?.stop()
        webDavServer = null
        isServerActive = false
        val app = application as HfNasApp
        scope.launch { app.vaultStore.update { it.copy(webdavEnabled = false) } }
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun buildNotification(): Notification {
        val pending = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        return NotificationCompat.Builder(this, HfNasApp.CHANNEL_WEBDAV)
            .setSmallIcon(R.drawable.ic_server)
            .setContentTitle(getString(R.string.app_name))
            .setContentText("WebDAV :8080")
            .setOngoing(true)
            .setContentIntent(pending)
            .build()
    }

    companion object {
        const val ACTION_STOP = "com.hfnas.immich.ACTION_STOP_WEBDAV"
        private const val NOTIF_ID = 4918

        @Volatile
        var isServerActive: Boolean = false
            private set

        fun start(context: Context) {
            val intent = Intent(context, WebDavForegroundService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) context.startForegroundService(intent)
            else context.startService(intent)
        }

        fun stop(context: Context) {
            context.startService(Intent(context, WebDavForegroundService::class.java).setAction(ACTION_STOP))
        }
    }
}
