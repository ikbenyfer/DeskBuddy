package com.deskbuddy.app.update

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Update-knop: zoekt de nieuwste release op GitHub, downloadt de APK in de app (met voortgang)
 * en opent daarna het Android-installatiescherm. Dezelfde ondertekening, dus het is een gewone update.
 */
object Updater {
    sealed interface State {
        data object Idle : State
        data object Checking : State
        data class UpToDate(val version: String) : State
        data class Available(val info: UpdateInfo) : State
        data class Downloading(val info: UpdateInfo, val percent: Int) : State
        data class Ready(val info: UpdateInfo, val file: File) : State
        data class Failed(val message: String, val info: UpdateInfo?) : State
    }

    private val _state = MutableStateFlow<State>(State.Idle)
    val state: StateFlow<State> = _state

    /** Of het update-venster open is (de knop op het hoofdscherm en in Instellingen zet dit aan). */
    val dialogOpen = MutableStateFlow(false)

    private val http = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS).build()
    private var job: Job? = null

    val hasUpdate: Boolean
        get() = when (_state.value) {
            is State.Available, is State.Downloading, is State.Ready -> true
            is State.Failed -> (_state.value as State.Failed).info != null
            else -> false
        }

    suspend fun check(currentVersion: String): State {
        val busy = _state.value
        if (busy is State.Downloading || busy is State.Ready) return busy
        _state.value = State.Checking
        val s = UpdateChecker.check().fold(
            onSuccess = { u -> if (u == null) State.UpToDate(currentVersion) else State.Available(u) },
            onFailure = { e -> State.Failed("Kon niet op updates controleren: ${e.message}", null) },
        )
        _state.value = s
        return s
    }

    fun download(activity: Activity, scope: CoroutineScope, info: UpdateInfo) {
        if (!info.apkUrl.endsWith(".apk")) {
            // Geen APK in de release: dan maar de releasepagina openen.
            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(info.pageUrl)))
            return
        }
        job?.cancel()
        val dir = File(activity.cacheDir, "updates").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }   // oude downloads opruimen
        val target = File(dir, "DeskBuddy-${info.version}.apk")
        _state.value = State.Downloading(info, 0)
        job = scope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching {
                    val req = Request.Builder().url(info.apkUrl).header("User-Agent", "DeskBuddy-Android").build()
                    http.newCall(req).execute().use { r ->
                        if (!r.isSuccessful) error("download mislukt (${r.code})")
                        val body = r.body ?: error("lege download")
                        val total = body.contentLength()
                        val tmp = File(dir, target.name + ".part")
                        body.byteStream().use { input ->
                            tmp.outputStream().use { out ->
                                val buf = ByteArray(64 * 1024)
                                var done = 0L
                                var lastPct = -1
                                while (isActive) {
                                    val n = input.read(buf)
                                    if (n < 0) break
                                    out.write(buf, 0, n)
                                    done += n
                                    if (total > 0) {
                                        val pct = (done * 100 / total).toInt()
                                        if (pct != lastPct) { lastPct = pct; _state.value = State.Downloading(info, pct) }
                                    }
                                }
                            }
                        }
                        if (total > 0 && tmp.length() != total) error("download onvolledig")
                        if (!tmp.renameTo(target)) error("kon bestand niet opslaan")
                        target
                    }
                }
            }
            result.fold(
                onSuccess = { f ->
                    _state.value = State.Ready(info, f)
                    install(activity)
                },
                onFailure = { e -> _state.value = State.Failed("Downloaden mislukt: ${e.message}", info) },
            )
        }
    }

    /** Opent het installatiescherm. Vraagt eerst toestemming om apps te installeren als dat nodig is. */
    fun install(activity: Activity) {
        val s = _state.value as? State.Ready ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !activity.packageManager.canRequestPackageInstalls()) {
            activity.startActivity(
                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${activity.packageName}"))
            )
            return   // daarna opnieuw op "Installeren" tikken
        }
        val uri = FileProvider.getUriForFile(activity, "${activity.packageName}.updates", s.file)
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        activity.startActivity(intent)
    }

    fun canInstall(activity: Activity): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.O || activity.packageManager.canRequestPackageInstalls()
}
