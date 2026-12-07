package com.deskbuddy.app.update

import com.deskbuddy.app.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class UpdateInfo(val version: String, val apkUrl: String, val pageUrl: String, val notes: String)

/** Kijkt op GitHub Releases of er een nieuwere APK is. */
object UpdateChecker {
    const val REPO = "ikbenyfer/DeskBuddy"
    private val http = OkHttpClient.Builder().callTimeout(15, TimeUnit.SECONDS).build()

    fun newer(remote: String, local: String): Boolean {
        fun parts(v: String) = v.trimStart('v', 'V').split('.', '-').map { it.toIntOrNull() ?: 0 }
        val a = parts(remote); val b = parts(local)
        for (i in 0 until maxOf(a.size, b.size)) {
            val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }
            if (x != y) return x > y
        }
        return false
    }

    /** null = geen update; Result.failure = kon niet checken. */
    suspend fun check(): Result<UpdateInfo?> = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder().url("https://api.github.com/repos/$REPO/releases/latest")
                .header("Accept", "application/vnd.github+json").header("User-Agent", "DeskBuddy-Android").build()
            http.newCall(req).execute().use { r ->
                if (!r.isSuccessful) error("GitHub antwoordde ${r.code}")
                val o = JSONObject(r.body!!.string())
                val tag = o.optString("tag_name")
                if (!newer(tag, BuildConfig.VERSION_NAME)) return@use null
                val assets = o.optJSONArray("assets")
                var apk: String? = null
                if (assets != null) for (i in 0 until assets.length()) {
                    val a = assets.getJSONObject(i)
                    if (a.optString("name").endsWith(".apk")) { apk = a.optString("browser_download_url"); break }
                }
                UpdateInfo(tag.trimStart('v'), apk ?: o.optString("html_url"), o.optString("html_url"), o.optString("body").take(600))
            }
        }
    }
}
