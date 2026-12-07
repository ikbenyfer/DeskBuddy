package com.deskbuddy.app.data

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** Een gekoppelde pc. */
data class PcInfo(
    val id: String,
    val name: String,
    val hosts: List<String>,
    val port: Int,
    val fingerprint: String,
    val deviceId: String,
    val token: String,
) {
    fun toJson(): JSONObject = JSONObject()
        .put("id", id).put("name", name).put("hosts", JSONArray(hosts)).put("port", port)
        .put("fp", fingerprint).put("device_id", deviceId).put("token", token)

    companion object {
        fun fromJson(o: JSONObject): PcInfo {
            val h = o.optJSONArray("hosts") ?: JSONArray()
            return PcInfo(
                o.getString("id"), o.optString("name", "PC"),
                (0 until h.length()).map { h.getString(it) }, o.optInt("port", 47811),
                o.optString("fp"), o.optString("device_id"), o.optString("token"),
            )
        }
    }
}

enum class ThemeMode { SYSTEM, DARK, LIGHT }
enum class FaceStyle(val label: String) { SCREEN("Scherm"), MINIMAL("Minimaal"), NEON("Neon"), CLASSIC("Klassiek"), PIXEL("Pixel") }

/** Accentkleur van het gezicht (ARGB). */
enum class Accent(val label: String, val argb: Long) {
    CYAN("Cyaan", 0xFF22D3EE), BLUE("Blauw", 0xFF60A5FA), VIOLET("Violet", 0xFFA78BFA), ROSE("Roze", 0xFFFB7185),
    SAGE("Salie", 0xFF9BC4A0), AMBER("Amber", 0xFFFBBF24), WHITE("Wit", 0xFFE5E7EB),
}
enum class VoiceLang(val label: String) { AUTO("Automatisch"), NL("Nederlands"), EN("English") }

data class Settings(
    val theme: ThemeMode = ThemeMode.SYSTEM,
    val face: FaceStyle = FaceStyle.SCREEN,
    val accent: Accent = Accent.CYAN,
    val wakeWord: Boolean = false,
    val voiceLang: VoiceLang = VoiceLang.AUTO,
    val ttsRate: Float = 1.0f,
    val ttsPitch: Float = 1.15f,
    val speakReplies: Boolean = true,
    val floating: Boolean = false,
    val autoUpdate: Boolean = true,
    val sleepAfterSec: Int = 90,
    /** Stemmodus: praten via de tablet-microfoon, Gemini Live op de pc, stem uit de tablet. */
    val liveVoice: Boolean = true,
)

class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("deskbuddy", Context.MODE_PRIVATE)

    val deviceId: String = sp.getString("device_id", null) ?: UUID.randomUUID().toString().replace("-", "").also {
        sp.edit().putString("device_id", it).apply()
    }

    private val _pcs = MutableStateFlow(loadPcs())
    val pcs: StateFlow<List<PcInfo>> = _pcs
    private val _activePcId = MutableStateFlow(sp.getString("active_pc", null))
    val activePcId: StateFlow<String?> = _activePcId
    private val _settings = MutableStateFlow(loadSettings())
    val settings: StateFlow<Settings> = _settings

    fun activePc(): PcInfo? = _pcs.value.firstOrNull { it.id == _activePcId.value } ?: _pcs.value.firstOrNull()

    private fun loadPcs(): List<PcInfo> = try {
        val arr = JSONArray(sp.getString("pcs", "[]"))
        (0 until arr.length()).map { PcInfo.fromJson(arr.getJSONObject(it)) }
    } catch (e: Exception) { emptyList() }

    fun savePc(pc: PcInfo) {
        val list = _pcs.value.filterNot { it.id == pc.id } + pc
        _pcs.value = list
        sp.edit().putString("pcs", JSONArray(list.map { it.toJson() }).toString()).apply()
    }

    fun removePc(id: String) {
        val list = _pcs.value.filterNot { it.id == id }
        _pcs.value = list
        sp.edit().putString("pcs", JSONArray(list.map { it.toJson() }).toString()).apply()
        if (_activePcId.value == id) setActivePc(list.firstOrNull()?.id)
    }

    fun setActivePc(id: String?) {
        _activePcId.value = id
        sp.edit().putString("active_pc", id).apply()
    }

    private fun loadSettings(): Settings = Settings(
        theme = runCatching { ThemeMode.valueOf(sp.getString("theme", "SYSTEM")!!) }.getOrDefault(ThemeMode.SYSTEM),
        face = runCatching { FaceStyle.valueOf(sp.getString("face2", "SCREEN")!!) }.getOrDefault(FaceStyle.SCREEN),
        accent = runCatching { Accent.valueOf(sp.getString("accent", "CYAN")!!) }.getOrDefault(Accent.CYAN),
        wakeWord = sp.getBoolean("wake", false),
        voiceLang = runCatching { VoiceLang.valueOf(sp.getString("vlang", "AUTO")!!) }.getOrDefault(VoiceLang.AUTO),
        ttsRate = sp.getFloat("rate", 1.0f),
        ttsPitch = sp.getFloat("pitch", 1.15f),
        speakReplies = sp.getBoolean("speak", true),
        floating = sp.getBoolean("floating", false),
        autoUpdate = sp.getBoolean("autoupdate", true),
        sleepAfterSec = sp.getInt("sleep_after", 90),
        liveVoice = sp.getBoolean("live_voice", true),
    )

    fun update(transform: (Settings) -> Settings) {
        val s = transform(_settings.value)
        _settings.value = s
        sp.edit()
            .putString("theme", s.theme.name).putString("face2", s.face.name).putString("accent", s.accent.name).putBoolean("wake", s.wakeWord)
            .putString("vlang", s.voiceLang.name).putFloat("rate", s.ttsRate).putFloat("pitch", s.ttsPitch)
            .putBoolean("speak", s.speakReplies).putBoolean("floating", s.floating)
            .putBoolean("autoupdate", s.autoUpdate).putInt("sleep_after", s.sleepAfterSec).putBoolean("live_voice", s.liveVoice)
            .apply()
    }
}
