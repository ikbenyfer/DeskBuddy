package com.deskbuddy.app.net

import android.content.Context
import android.net.wifi.WifiManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.NetworkInterface
import java.net.SocketTimeoutException

data class FoundPc(val name: String, val id: String, val host: String, val port: Int, val fingerprint: String, val version: String)

/** Zoekt DeskBuddy-agents op het lokale wifi-netwerk via een UDP-broadcast (poort 47810). */
object Discovery {
    const val PORT = 47810

    suspend fun scan(context: Context, timeoutMs: Int = 2500): List<FoundPc> = withContext(Dispatchers.IO) {
        val wifi = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
        val lock = wifi.createMulticastLock("deskbuddy-discovery").apply { setReferenceCounted(false) }
        val found = LinkedHashMap<String, FoundPc>()
        try {
            lock.acquire()
            DatagramSocket().use { sock ->
                sock.broadcast = true
                sock.soTimeout = 400
                val payload = "DESKBUDDY_DISCOVER".toByteArray()
                val targets = broadcastAddresses() + InetAddress.getByName("255.255.255.255")
                val end = System.currentTimeMillis() + timeoutMs
                var nextSend = 0L
                val buf = ByteArray(2048)
                while (System.currentTimeMillis() < end) {
                    if (System.currentTimeMillis() >= nextSend) {
                        targets.forEach { runCatching { sock.send(DatagramPacket(payload, payload.size, it, PORT)) } }
                        nextSend = System.currentTimeMillis() + 800
                    }
                    try {
                        val p = DatagramPacket(buf, buf.size)
                        sock.receive(p)
                        val o = JSONObject(String(p.data, 0, p.length))
                        if (o.has("deskbuddy")) {
                            val id = o.optString("pc_id")
                            found[id] = FoundPc(o.optString("pc_name", "PC"), id, p.address.hostAddress ?: "",
                                o.optInt("port", 47811), o.optString("fp"), o.optString("version"))
                        }
                    } catch (_: SocketTimeoutException) {
                    } catch (_: Exception) {
                    }
                }
            }
        } finally {
            runCatching { lock.release() }
        }
        found.values.toList()
    }

    private fun broadcastAddresses(): List<InetAddress> = try {
        NetworkInterface.getNetworkInterfaces().toList()
            .filter { it.isUp && !it.isLoopback }
            .flatMap { it.interfaceAddresses }
            .mapNotNull { it.broadcast }
    } catch (e: Exception) { emptyList() }
}
