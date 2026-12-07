package com.deskbuddy.app.net

import android.net.Uri

data class PairRequest(
    val hosts: List<String>,
    val port: Int,
    val code: String,
    val fingerprint: String?,
    val pcName: String?,
    val pcId: String?,
)

object PairUri {
    /** deskbuddy://pair?h=ip1,ip2&p=47811&c=123456&fp=...&n=naam&id=... */
    fun parse(text: String): PairRequest? = try {
        val u = Uri.parse(text.trim())
        if (u.scheme != "deskbuddy") null else {
            val hosts = (u.getQueryParameter("h") ?: "").split(",").map { it.trim() }.filter { it.isNotEmpty() }
            val code = u.getQueryParameter("c") ?: ""
            if (hosts.isEmpty() || code.isEmpty()) null else PairRequest(
                hosts, u.getQueryParameter("p")?.toIntOrNull() ?: 47811, code,
                u.getQueryParameter("fp"), u.getQueryParameter("n"), u.getQueryParameter("id"),
            )
        }
    } catch (e: Exception) { null }
}
