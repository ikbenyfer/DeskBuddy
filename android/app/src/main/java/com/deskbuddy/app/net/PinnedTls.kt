package com.deskbuddy.app.net

import android.annotation.SuppressLint
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.X509TrustManager

/**
 * Accepteert uitsluitend het certificaat van de gekoppelde pc (SHA-256 van het DER-certificaat).
 * Als er nog geen vingerafdruk bekend is (handmatig koppelen) wordt de eerste gezien (trust-on-first-use)
 * en daarna vastgezet; de koppelcode bewijst dan dat het de juiste pc is.
 */
@SuppressLint("CustomX509TrustManager")
class PinnedTrustManager(private val expected: String?) : X509TrustManager {
    @Volatile var seen: String? = null
        private set

    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
        throw CertificateException("Geen client-certificaten")

    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        val cert = chain?.firstOrNull() ?: throw CertificateException("Geen certificaat")
        val fp = sha256(cert.encoded)
        seen = fp
        if (!expected.isNullOrBlank() && !fp.equals(expected, ignoreCase = true)) {
            throw CertificateException("Certificaat van de pc komt niet overeen met de koppeling")
        }
    }

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()

    fun socketFactory(): SSLSocketFactory {
        val ctx = SSLContext.getInstance("TLS")
        ctx.init(null, arrayOf(this), null)
        return ctx.socketFactory
    }

    companion object {
        fun sha256(b: ByteArray): String =
            MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02X".format(it) }
    }
}
