package com.nx.android.feature.gamedetail

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build
import android.widget.Toast
import java.io.File
import java.io.InputStream
import java.util.zip.ZipFile

/** Install only a user-selected output, in one normal Android installation session. */
object PortPackageInstaller {
    private const val LIMIT = 1800L * 1024 * 1024

    fun install(context: Context, file: File, packageName: String) {
        require(file.isFile && file.canRead()) { "Файл установки недоступен" }
        require(packageName.matches(Regex("[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_]*)+"))) { "Некорректное имя пакета" }
        val installer = context.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setAppPackageName(packageName)
        if (Build.VERSION.SDK_INT >= 31) params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED)
        fun submit(total: Long, write: (PackageInstaller.Session) -> Unit) {
            params.setSize(total)
            val id = installer.createSession(params)
            var committed = false
            try {
                installer.openSession(id).use { session ->
                    write(session)
                    val callback = Intent(context, PortInstallReceiver::class.java).setAction("com.josywtf.port.INSTALL_RESULT")
                    val pending = PendingIntent.getBroadcast(context, id, callback,
                        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE)
                    session.commit(pending.intentSender)
                    committed = true
                }
            } finally {
                if (!committed) runCatching { installer.abandonSession(id) }
            }
        }
        fun copy(session: PackageInstaller.Session, name: String, size: Long, input: InputStream) {
            require(size in 1..LIMIT) { "Некорректный размер части APK" }
            input.use { src ->
                session.openWrite(name, 0, size).use { out ->
                    val copied = src.copyTo(out, 1024 * 1024)
                    require(copied == size) { "Файл установки повреждён" }
                    session.fsync(out)
                }
            }
        }
        when (file.extension.lowercase()) {
            "apk" -> submit(file.length()) { session -> copy(session, "base.apk", file.length(), file.inputStream()) }
            "apks" -> ZipFile(file).use { zip ->
                val entries = zip.entries().toList()
                require(entries.size in 2..65 && entries.map { it.name }.toSet().size == entries.size) { "Некорректный комплект APKS" }
                val names = listOf("base.apk") + (0 until entries.size - 1).map { String.format(java.util.Locale.ROOT, "port_cache_%04d.apk", it) }
                require(entries.map { it.name }.toSet() == names.toSet() && entries.all { !it.isDirectory && it.size in 1..LIMIT }) { "В APKS отсутствуют части или присутствуют лишние файлы" }
                submit(entries.sumOf { it.size }) { session ->
                    for (name in names) {
                        val entry = zip.getEntry(name)
                        copy(session, name, entry.size, zip.getInputStream(entry))
                    }
                }
            }
            else -> error("Неподдерживаемый формат установки")
        }
    }
}

class PortInstallReceiver : BroadcastReceiver() {
    @Suppress("DEPRECATION")
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != "com.josywtf.port.INSTALL_RESULT") return
        val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)
        when (status) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                if (confirm != null) {
                    runCatching { context.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
                        .onFailure { Toast.makeText(context, "Не удалось открыть подтверждение установки", Toast.LENGTH_LONG).show() }
                } else Toast.makeText(context, "Не получено подтверждение установки", Toast.LENGTH_LONG).show()
            }
            PackageInstaller.STATUS_SUCCESS -> Toast.makeText(context, "Игра установлена", Toast.LENGTH_LONG).show()
            else -> Toast.makeText(context, "Установка не завершена: " +
                (intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: status.toString()), Toast.LENGTH_LONG).show()
        }
    }
}
