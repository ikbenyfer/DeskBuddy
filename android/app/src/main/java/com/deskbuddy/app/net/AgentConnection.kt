package com.deskbuddy.app.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.os.Build
import android.util.Log
import com.deskbuddy.app.data.PcInfo
import com.deskbuddy.app.data.Prefs
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

/** CERT_CHANGED: de pc antwoordt, maar met een ander certificaat dan bij het koppelen (andere installatie of nep-pc). */
enum class ConnState { NO_PC, CONNECTING, CONNECTED, OFFLINE, UNPAIRED, CERT_CHANGED }

data class PcStatus(
    val cpu: Double, val ram: Double, val ramUsed: Double, val ramTotal: Double,
    val temp: Double?, val diskFree: Double?, val diskTotal: Double?, val battery: Int?, val uptimeH: Double, val paused: Boolean,
) {
    companion object {
        fun from(o: JSONObject): PcStatus {
            val disk = o.optJSONObject("disk")
            return PcStatus(
                o.optDouble("cpu", 0.0), o.optDouble("ram", 0.0), o.optDouble("ram_used_gb", 0.0), o.optDouble("ram_total_gb", 0.0),
                if (o.isNull("temp")) null else o.optDouble("temp"), disk?.optDouble("free_gb"), disk?.optDouble("total_gb"),
                o.optJSONObject("battery")?.optInt("percent"), o.optDouble("uptime_h", 0.0), o.optBoolean("paused", false),
            )
        }
    }
}

/**
 * Realtime WebSocket-verbinding (wss://) met de Windows-agent: koppelen, inloggen met token,
 * automatisch opnieuw verbinden en berichten in beide richtingen.
 */
class AgentConnection(private val context: Context, private val prefs: Prefs) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val _state = MutableStateFlow(if (prefs.activePc() == null) ConnState.NO_PC else ConnState.CONNECTING)
    val state: StateFlow<ConnState> = _state
    private val _status = MutableStateFlow<PcStatus?>(null)
    val status: StateFlow<PcStatus?> = _status
    private val _pcName = MutableStateFlow(prefs.activePc()?.name ?: "")
    val pcName: StateFlow<String> = _pcName
    private val _events = MutableSharedFlow<JSONObject>(extraBufferCapacity = 64)
    val events: SharedFlow<JSONObject> = _events
    private val _latencyMs = MutableStateFlow<Long?>(null)
    val latencyMs: StateFlow<Long?> = _latencyMs
    val actions = MutableStateFlow<List<JSONObject>>(emptyList())
    /** Heeft de pc een Gemini-sleutel voor het stemgesprek? */
    val voiceAvailable = MutableStateFlow(false)
    /** Audio (PCM16, 24 kHz) van de pc voor de luidspreker. */
    @Volatile var onAudio: ((ByteArray) -> Unit)? = null

    @Volatile private var ws: WebSocket? = null
    @Volatile private var generation = 0
    private var reconnectJob: Job? = null
    private var attempt = 0
    @Volatile private var wanted = true
    private val ids = AtomicLong(1)
    private val waiting = java.util.concurrent.ConcurrentHashMap<String, CompletableDeferred<JSONObject>>()

    init {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        runCatching {
            cm.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    if (_state.value == ConnState.OFFLINE) reconnectNow()
                }
            })
        }
    }

    fun nextId(): String = ids.getAndIncrement().toString()

    companion object {
        /** Via de USB-kabel (adb reverse) is de pc bereikbaar op de tablet zelf. */
        const val USB_HOST = "127.0.0.1"
    }

    private fun client(pinned: String?): Pair<OkHttpClient, PinnedTrustManager> {
        val tm = PinnedTrustManager(pinned)
        val c = OkHttpClient.Builder()
            .sslSocketFactory(tm.socketFactory(), tm)
            .hostnameVerifier { _, _ -> true } // veilig: het certificaat zelf is vastgepind
            .connectTimeout(4, TimeUnit.SECONDS)
            .readTimeout(0, TimeUnit.MILLISECONDS)
            .pingInterval(10, TimeUnit.SECONDS)
            .build()
        return c to tm
    }

    /** Start/herstart de verbinding met de actieve pc. */
    fun connect() {
        wanted = true
        val pc = prefs.activePc()
        if (pc == null) {
            _state.value = ConnState.NO_PC
            return
        }
        _pcName.value = pc.name
        val gen = ++generation
        ws?.cancel()
        ws = null
        _state.value = ConnState.CONNECTING
        scope.launch { tryHosts(pc, gen) }
    }

    fun disconnect() {
        wanted = false
        generation++
        reconnectJob?.cancel()
        ws?.close(1000, "bye")
        ws = null
        _state.value = if (prefs.activePc() == null) ConnState.NO_PC else ConnState.OFFLINE
    }

    fun reconnectNow() {
        attempt = 0
        connect()
    }

    @Volatile private var certMismatch = false

    private suspend fun tryHosts(pc: PcInfo, gen: Int) {
        certMismatch = false
        var hosts = pc.hosts
        for (round in 0..1) {
            // Eerst de USB-kabel: de pc-agent zet met `adb reverse` een tunnel naar 127.0.0.1 op.
            // Zonder kabel wordt dat direct geweigerd, dus het kost geen tijd.
            for (h in listOf(USB_HOST) + hosts.filter { it != USB_HOST }) {
                if (gen != generation) return
                if (openSocket(pc, h, gen)) return
            }
            // IP-adres veranderd? Zoek de pc opnieuw via discovery.
            val found = runCatching { Discovery.scan(context, 1800) }.getOrDefault(emptyList()).firstOrNull { it.id == pc.id }
            if (found == null || found.host in hosts) break
            val updated = pc.copy(hosts = (listOf(found.host) + pc.hosts).distinct().take(4), port = found.port)
            prefs.savePc(updated)
            hosts = listOf(found.host)
        }
        if (gen != generation) return
        if (certMismatch) {
            // Niet blijven proberen: dit lost zich niet vanzelf op, de gebruiker moet opnieuw koppelen.
            Log.w("DeskBuddy", "certificaat van ${pc.name} komt niet overeen met de koppeling")
            _state.value = ConnState.CERT_CHANGED
            return
        }
        scheduleReconnect(gen)
    }

    /** Opent een socket en wacht tot auth_ok of een fout; true als we verbonden zijn. */
    private suspend fun openSocket(pc: PcInfo, host: String, gen: Int): Boolean {
        val result = CompletableDeferred<Boolean>()
        val (client, tm) = client(pc.fingerprint)
        val req = Request.Builder().url("wss://$host:${pc.port}/").build()
        val sock = client.newWebSocket(req, object : WebSocketListener() {
            override fun onMessage(webSocket: WebSocket, text: String) {
                val o = runCatching { JSONObject(text) }.getOrNull() ?: return
                when (o.optString("type")) {
                    "hello" -> webSocket.send(JSONObject().put("type", "auth").put("device_id", pc.deviceId).put("token", pc.token).toString())
                    "auth_ok" -> {
                        if (gen != generation) { webSocket.close(1000, null); return }
                        ws = webSocket
                        attempt = 0
                        val name = o.optString("pc_name", pc.name)
                        if (name != pc.name) prefs.savePc(pc.copy(name = name))
                        _pcName.value = if (host == USB_HOST) "$name · kabel" else name
                        o.optJSONObject("status")?.let { _status.value = PcStatus.from(it) }
                        val arr = o.optJSONArray("actions")
                        actions.value = if (arr == null) emptyList() else (0 until arr.length()).map { arr.getJSONObject(it) }
                        voiceAvailable.value = o.optBoolean("voice", false)
                        _state.value = ConnState.CONNECTED
                        result.complete(true)
                        _events.tryEmit(o)
                    }
                    "auth_fail" -> {
                        if (o.optBoolean("unpaired")) _state.value = ConnState.UNPAIRED
                        _events.tryEmit(o)
                        result.complete(false)
                        webSocket.close(1000, null)
                    }
                    else -> handleMessage(o)
                }
            }

            override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                if (webSocket === ws) onAudio?.invoke(bytes.toByteArray())
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                Log.w("DeskBuddy", "ws fout $host: ${t.message}")
                val seen = tm.seen
                if (!result.isCompleted && seen != null && !pc.fingerprint.isNullOrBlank() && !seen.equals(pc.fingerprint, ignoreCase = true)) {
                    certMismatch = true
                }
                if (!result.isCompleted) result.complete(false) else lost(webSocket, gen)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                if (!result.isCompleted) result.complete(false) else lost(webSocket, gen)
            }
        })
        val ok = withTimeoutOrNull(8000) { result.await() } ?: false
        if (!ok) sock.cancel()
        return ok
    }

    private fun lost(socket: WebSocket, gen: Int) {
        if (socket !== ws || gen != generation) return
        ws = null
        _status.value = null
        failWaiting()
        if (_state.value != ConnState.UNPAIRED && _state.value != ConnState.CERT_CHANGED) {
            _state.value = ConnState.OFFLINE
            _events.tryEmit(JSONObject().put("type", "_disconnected"))
            scheduleReconnect(gen)
        }
    }

    private fun scheduleReconnect(gen: Int) {
        if (!wanted || gen != generation) return
        if (_state.value == ConnState.UNPAIRED || _state.value == ConnState.CERT_CHANGED) return
        _state.value = ConnState.OFFLINE
        reconnectJob?.cancel()
        val delayMs = listOf(1000L, 2000L, 4000L, 8000L, 15000L)[attempt.coerceAtMost(4)]
        attempt++
        reconnectJob = scope.launch {
            delay(delayMs)
            if (gen == generation && wanted) connect()
        }
    }

    private fun handleMessage(o: JSONObject) {
        when (o.optString("type")) {
            "status" -> o.optJSONObject("status")?.let { _status.value = PcStatus.from(it) }
            "pong" -> o.optLong("t").takeIf { it > 0 }?.let { _latencyMs.value = System.currentTimeMillis() - it }
            "unpaired" -> _state.value = ConnState.UNPAIRED
        }
        val id = o.optString("id")
        if (id.isNotEmpty()) waiting.remove(id)?.complete(o)
        _events.tryEmit(o)
    }

    private fun failWaiting() {
        waiting.values.forEach { it.complete(JSONObject().put("type", "error").put("message", "Verbinding verbroken")) }
        waiting.clear()
    }

    fun send(o: JSONObject): Boolean = ws?.send(o.toString()) ?: false

    /** Microfoongeluid naar de pc. Bij een volle wachtrij (traag netwerk) laten we stukjes vallen. */
    fun sendAudio(pcm: ByteArray): Boolean {
        val s = ws ?: return false
        if (s.queueSize() > 256 * 1024) return false
        return s.send(pcm.toByteString())
    }

    /** Stuurt een bericht en wacht op het antwoord met hetzelfde id. */
    suspend fun request(o: JSONObject, timeoutMs: Long = 10000): JSONObject? {
        val id = o.optString("id").ifEmpty { nextId().also { o.put("id", it) } }
        val d = CompletableDeferred<JSONObject>()
        waiting[id] = d
        if (!send(o)) {
            waiting.remove(id)
            return null
        }
        return withTimeoutOrNull(timeoutMs) { d.await() }.also { waiting.remove(id) }
    }

    suspend fun ping(): Long? {
        val t = System.currentTimeMillis()
        val r = request(JSONObject().put("type", "ping").put("t", t), 5000) ?: return null
        return if (r.optString("type") == "pong") System.currentTimeMillis() - t else null
    }

    /** Koppelt een nieuwe pc met een koppelcode. Geeft de opgeslagen PcInfo of een foutmelding. */
    suspend fun pair(req: PairRequest): Result<PcInfo> {
        var lastError = "Pc niet bereikbaar. Zitten telefoon en pc op hetzelfde wifi-netwerk en draait de agent?"
        for (host in req.hosts) {
            val result = CompletableDeferred<Result<PcInfo>>()
            val (client, tm) = client(req.fingerprint)
            val sock = client.newWebSocket(Request.Builder().url("wss://$host:${req.port}/").build(), object : WebSocketListener() {
                override fun onMessage(webSocket: WebSocket, text: String) {
                    val o = runCatching { JSONObject(text) }.getOrNull() ?: return
                    when (o.optString("type")) {
                        "hello" -> webSocket.send(JSONObject().put("type", "pair").put("code", req.code)
                            .put("device_id", prefs.deviceId).put("device_name", "${Build.MANUFACTURER} ${Build.MODEL}").toString())
                        "paired" -> {
                            val fp = tm.seen ?: o.optString("fingerprint")
                            val pc = PcInfo(o.getString("pc_id"), o.optString("pc_name", req.pcName ?: "PC"),
                                (listOf(host) + req.hosts).distinct(), req.port, fp, o.getString("device_id"), o.getString("token"))
                            result.complete(Result.success(pc))
                            webSocket.close(1000, null)
                        }
                        "auth_fail" -> {
                            result.complete(Result.failure(Exception(o.optString("reason", "Koppelen mislukt"))))
                            webSocket.close(1000, null)
                        }
                    }
                }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                    if (t is javax.net.ssl.SSLHandshakeException) lastError = "Beveiligingscontrole mislukt: dit is niet de pc uit de QR-code."
                    result.complete(Result.failure(Exception(lastError)))
                }
            })
            val r = withTimeoutOrNull(10000) { result.await() } ?: Result.failure(Exception(lastError))
            sock.cancel()
            if (r.isSuccess) {
                val pc = r.getOrThrow()
                prefs.savePc(pc)
                prefs.setActivePc(pc.id)
                attempt = 0
                connect()
                return r
            }
            lastError = r.exceptionOrNull()?.message ?: lastError
            if (lastError.contains("koppelcode", true) || lastError.contains("pogingen", true)) return r
        }
        return Result.failure(Exception(lastError))
    }
}
