package com.nx.android.feature.updates

import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Environment
import android.provider.Settings
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import com.nx.android.domain.UpdateVersion
import kotlinx.coroutines.*
import java.io.File

/** Android installer still asks the user; no silent installs. */
@Composable
fun PortUpdateButton(version: String) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var progress by remember(version) { mutableStateOf<Float?>(null) }
    var busy by remember(version) { mutableStateOf(false) }
    var verified by remember(version) { mutableStateOf(false) }
    var status by remember(version) { mutableStateOf("") }
    var job by remember(version) { mutableStateOf<Job?>(null) }
    Column {
        TextButton(enabled = !busy, onClick = {
            if (UpdateVersion.parse(version) == null) return@TextButton
            busy = true
            verified = false
            progress = null
            status = "Загрузка обновления"
            job = scope.launch {
                val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                var id: Long? = null
                try {
                    val dir = File(context.getExternalFilesDir(null) ?: error("Storage unavailable"), "port-updates")
                    check(dir.isDirectory || dir.mkdirs())
                    val dest = File(dir, "PORT-$version.apk")
                    if (dest.exists()) check(dest.delete())
                    val request = DownloadManager.Request(Uri.parse("${UpdateVersion.REPO_URL}/releases/download/v$version/PORT.apk"))
                        .setTitle("PORT $version")
                        .setMimeType("application/vnd.android.package-archive")
                        .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                        .setDestinationInExternalFilesDir(context, null, "port-updates/${dest.name}")
                    val downloadId = manager.enqueue(request)
                    id = downloadId
                    while (true) {
                        val row = withContext(Dispatchers.IO) {
                            manager.query(DownloadManager.Query().setFilterById(downloadId)).use { c ->
                                check(c.moveToFirst()) { "Download missing" }
                                Triple(c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS)),
                                    c.getLong(c.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR)),
                                    c.getLong(c.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES)))
                            }
                        }
                        progress = if (row.third > 0) (row.second.toDouble()/row.third).toFloat().coerceIn(0f,1f) else null
                        if (row.first == DownloadManager.STATUS_FAILED) error("Download failed")
                        if (row.first == DownloadManager.STATUS_SUCCESSFUL) break
                        delay(400)
                    }
                    withContext(Dispatchers.IO) {
                        val pm = context.packageManager
                        val flags = PackageManager.GET_SIGNING_CERTIFICATES
                        val installed = pm.getPackageInfo(context.packageName, flags)
                        val downloaded = pm.getPackageArchiveInfo(dest.absolutePath, flags) ?: error("Invalid APK")
                        check(downloaded.packageName == installed.packageName) { "Wrong package" }
                        check(downloaded.longVersionCode > installed.longVersionCode) { "Not a newer build" }
                        val old = installed.signingInfo?.apkContentsSigners?.toSet() ?: error("Missing signature")
                        val new = downloaded.signingInfo?.apkContentsSigners?.toSet() ?: error("Missing signature")
                        check(old == new) { "Signature mismatch" }
                    }
                    verified = true
                    progress = 1f
                    if (!context.packageManager.canRequestPackageInstalls()) {
                        status = "Разрешите установку из этого источника и нажмите «Установить»"
                        context.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${context.packageName}")))
                    } else {
                        installPortUpdate(context, dest)
                        status = "Подтвердите установку"
                    }
                } catch (e: CancellationException) {
                    verified = false
                    id?.let { manager.remove(it) }; throw e
                } catch (e: Exception) {
                    verified = false
                    progress = null
                    id?.let { manager.remove(it) }
                    status = e.message ?: "Ошибка обновления"
                } finally { busy = false }
            }
        }) { Text("Обновить") }
        if (busy) {
            val p = progress
            if (p == null) LinearProgressIndicator(Modifier.fillMaxWidth())
            else {
                LinearProgressIndicator(progress = { p }, modifier = Modifier.fillMaxWidth())
                Text("${(p * 100).toInt()}%")
            }
            TextButton(onClick = { job?.cancel(); status = "Отменено" }) { Text("Отмена") }
        }
        if (status.isNotBlank()) Text(status)
        if (!busy && verified) TextButton(onClick = {
            runCatching {
                val dest = File(context.getExternalFilesDir(null), "port-updates/PORT-$version.apk")
                check(context.packageManager.canRequestPackageInstalls()) { "Разрешите установку APK" }
                installPortUpdate(context, dest)
            }.onFailure { status = it.message ?: "Ошибка установки" }
        }) { Text("Установить") }
    }
}

private fun installPortUpdate(context: Context, file: File) {
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
    context.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
}
