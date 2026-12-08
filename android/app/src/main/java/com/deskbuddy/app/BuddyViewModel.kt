package com.deskbuddy.app

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.deskbuddy.app.brain.LocalBrain
import com.deskbuddy.app.data.Sender
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.ui.robot.Expression
import com.deskbuddy.app.ui.robot.InfoCard
import com.deskbuddy.app.voice.ListenMode
import com.deskbuddy.app.voice.LiveAudio
import com.deskbuddy.app.voice.Speaker
import com.deskbuddy.app.voice.VoiceInput
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import org.json.JSONObject

data class ConfirmRequest(val confirmId: String, val question: String, val action: String)
data class RunningAction(val id: String, val label: String, val done: Boolean = false, val ok: Boolean? = null)

class BuddyViewModel(app: Application) : AndroidViewModel(app) {
    private val a = app as DeskBuddyApp
    val prefs = a.prefs
    val memory = a.memory
    val history = a.history
    val connection = a.connection
    val speaker = a.speaker
    val voice = VoiceInput(app)
    /** Stemgesprek: tablet-microfoon -> pc (Gemini Live) -> tablet-luidspreker. */
    val live = LiveAudio { pcm -> connection.sendAudio(pcm) }
    private val _voiceState = MutableStateFlow("off")
    val voiceState: StateFlow<String> = _voiceState
    private val _voiceMsg = MutableStateFlow("")
    val voiceMsg: StateFlow<String> = _voiceMsg
    /** De pc kijkt live mee met het scherm (Gemini krijgt schermbeelden). */
    val watching = MutableStateFlow(false)
    private val _muted = MutableStateFlow(false)
    val muted: StateFlow<Boolean> = _muted
    private var voiceOn = false
    private val _card = MutableStateFlow<InfoCard?>(null)
    val card: StateFlow<InfoCard?> = _card
    private var cardJob: Job? = null
    @Volatile private var dropAudio = false

    private val _expression = MutableStateFlow(Expression.IDLE)
    val expression: StateFlow<Expression> = _expression
    private val _bubble = MutableStateFlow("")
    val bubble: StateFlow<String> = _bubble
    private val _busy = MutableStateFlow(false)
    val busy: StateFlow<Boolean> = _busy
    private val _confirm = MutableStateFlow<ConfirmRequest?>(null)
    val confirm: StateFlow<ConfirmRequest?> = _confirm
    private val _running = MutableStateFlow<List<RunningAction>>(emptyList())
    val running: StateFlow<List<RunningAction>> = _running
    private val _image = MutableStateFlow<String?>(null)
    val image: StateFlow<String?> = _image
    private val _pulse = MutableStateFlow(0)
    val pulse: StateFlow<Int> = _pulse
    private val _toast = MutableStateFlow<String?>(null)
    val toast: StateFlow<String?> = _toast

    private var currentId: String? = null
    private var lastInteraction = System.currentTimeMillis()
    private var moodJob: Job? = null
    private var lastVoiceTurn = false
    private var awaitingVoiceConfirm = false
    var micPermission = false
    private var foreground = true

    init {
        connection.onAudio = { pcm -> if (!dropAudio) live.play(pcm) }
        viewModelScope.launch { connection.state.collect { updateVoice() } }
        // Kleine eigen animaties als er niets gebeurt: knipoog, nieuwsgierig kijken, blij…
        viewModelScope.launch {
            while (true) {
                delay(kotlin.random.Random.nextLong(9_000, 22_000))
                if (voiceOn && !live.playing.value && _confirm.value == null && !_muted.value &&
                    _expression.value == Expression.IDLE) {
                    val e = listOf(Expression.WINK, Expression.CURIOUS, Expression.HAPPY, Expression.EXCITED,
                        Expression.LOVE, Expression.PROUD, Expression.SURPRISED).random()
                    setExpression(e, revertMs = 1400)
                }
            }
        }
        viewModelScope.launch {
            live.micLevel.collect { lvl ->
                if (voiceOn && lvl > 0.18f) {
                    lastInteraction = System.currentTimeMillis()
                    if (_expression.value in listOf(Expression.IDLE, Expression.BORED, Expression.SLEEPY, Expression.SLEEPING, Expression.LISTENING)) {
                        setExpression(Expression.LISTENING, revertMs = 1200)
                    }
                }
            }
        }
        voice.callback = object : VoiceInput.Callback {
            override fun onCommand(text: String, detectedLang: String?) {
                if (awaitingVoiceConfirm && _confirm.value != null) {
                    handleSpokenConfirm(text)
                } else submit(text, fromVoice = true)
            }

            override fun onWake(rest: String) {
                touch()
                if (rest.length > 2) submit(rest, fromVoice = true) else {
                    speaker.stop()
                    say(listOf("Ja?", "Zeg het maar!", "Ik luister!").random(), Expression.EXCITED, record = false)
                    viewModelScope.launch { delay(700); startListening() }
                }
            }

            override fun onCommandError(code: Int) {
                if (_expression.value == Expression.LISTENING) setExpression(Expression.CONFUSED, revertMs = 1800)
                if (code == -1) _toast.value = "Spraakherkenning is niet beschikbaar op dit toestel."
                awaitingVoiceConfirm = false
                voice.resumeWake()
            }
        }
        viewModelScope.launch { voice.mode.collect { m -> if (m == ListenMode.COMMAND) setExpression(Expression.LISTENING) } }
        viewModelScope.launch { speaker.wordPulse.collect { _pulse.value++ } }
        viewModelScope.launch {
            speaker.done.collect {
                if (_confirm.value != null && lastVoiceTurn && micPermission) {
                    awaitingVoiceConfirm = true
                    delay(250)
                    voice.startCommand()
                } else voice.resumeWake()
            }
        }
        viewModelScope.launch { connection.events.collect { handleEvent(it) } }
        viewModelScope.launch {
            var prev: ConnState? = null
            connection.state.collect { s ->
                if (prev == ConnState.CONNECTED && s == ConnState.OFFLINE) {
                    setExpression(Expression.OFFLINE)
                    history.add(Sender.SYSTEM, "Verbinding met ${connection.pcName.value} verbroken", ok = false)
                    abortTurn()
                } else if (s == ConnState.CONNECTED && prev != null && prev != ConnState.CONNECTED) {
                    history.add(Sender.SYSTEM, "Verbonden met ${connection.pcName.value}", ok = true)
                    setExpression(Expression.HAPPY, revertMs = 1800)
                } else if (s == ConnState.UNPAIRED) {
                    setExpression(Expression.SAD)
                    _bubble.value = "Deze pc heeft me ontkoppeld. Koppel opnieuw via instellingen."
                } else if (s == ConnState.CERT_CHANGED && prev != ConnState.CERT_CHANGED) {
                    setExpression(Expression.CONFUSED)
                    _bubble.value = "Deze pc is veranderd: hij heeft een ander beveiligingscertificaat dan toen we koppelden. " +
                        "Waarschijnlijk is DeskBuddy op de pc opnieuw geïnstalleerd. Scan de QR-code opnieuw via het tandwiel."
                    history.add(Sender.SYSTEM, "Certificaat van ${connection.pcName.value} komt niet overeen — opnieuw koppelen nodig", ok = false)
                }
                prev = s
            }
        }
        viewModelScope.launch {
            prefs.settings.collectLatest { s ->
                speaker.configure(s.ttsRate, s.ttsPitch)
                voice.setLanguage(s.voiceLang)
                voice.setWakeEnabled(s.wakeWord && micPermission && foreground && !s.liveVoice)
                updateVoice()
            }
        }
        // Slaapmodus bij inactiviteit
        viewModelScope.launch {
            while (true) {
                delay(5000)
                val idleFor = (System.currentTimeMillis() - lastInteraction) / 1000
                val limit = prefs.settings.value.sleepAfterSec
                val e = _expression.value
                if (limit > 0 && idleFor > limit && !_busy.value && !speaker.speaking.value && !live.playing.value &&
                    voice.mode.value != ListenMode.COMMAND && e in listOf(Expression.IDLE, Expression.BORED, Expression.SLEEPY)) {
                    _expression.value = if (idleFor > limit + 20) Expression.SLEEPING else Expression.SLEEPY
                } else if (limit > 0 && idleFor > limit / 2 && e == Expression.IDLE && !_busy.value) {
                    _expression.value = Expression.BORED
                }
            }
        }
        val mem = memory.memory.value
        _bubble.value = if (prefs.activePc() == null) "Hoi! Ik ben ${mem.buddyName}. Koppel me aan je pc via instellingen (tandwiel)."
        else "Hoi${if (mem.userName.isNotBlank()) " " + mem.userName else ""}! Tik op de microfoon of zeg \"Hey DeskBuddy\"."
    }

    fun onMicPermission(granted: Boolean) {
        micPermission = granted
        voice.setWakeEnabled(prefs.settings.value.wakeWord && granted && foreground && !prefs.settings.value.liveVoice)
        updateVoice()
    }

    /** Stemgesprek aan zolang de app zichtbaar is, de pc verbonden is en we de microfoon mogen gebruiken. */
    private fun updateVoice() {
        val want = prefs.settings.value.liveVoice && foreground && micPermission &&
            connection.state.value == ConnState.CONNECTED
        if (want && !voiceOn) {
            voiceOn = true
            voice.stop(); voice.setWakeEnabled(false); speaker.stop()
            dropAudio = false
            live.muted = _muted.value
            live.start()
            _voiceState.value = "connecting"
            connection.send(JSONObject().put("type", "voice_start"))
        } else if (!want && voiceOn) {
            voiceOn = false
            live.stop()
            if (connection.state.value == ConnState.CONNECTED) connection.send(JSONObject().put("type", "voice_stop"))
            _voiceState.value = "off"
        }
    }

    val voiceActive: Boolean get() = voiceOn

    private fun showCard(c: InfoCard) {
        cardJob?.cancel()
        _card.value = c
        if (c.mood.isNotBlank()) setExpression(Expression.fromMood(c.mood), revertMs = 2600)
        else if (c.kind == "weather" && (c.temp ?: 10.0) >= 20) setExpression(Expression.EXCITED, revertMs = 1800)
        else if (c.kind == "weather" && c.code != null && c.code >= 51) setExpression(Expression.SAD, revertMs = 1600)
        cardJob = viewModelScope.launch {
            delay(c.lifetimeMs)
            while (live.playing.value) delay(500)
            if (_card.value === c) _card.value = null
        }
    }

    fun dismissCard() { cardJob?.cancel(); _card.value = null }

    fun toggleMute() {
        _muted.value = !_muted.value
        live.muted = _muted.value
        setExpression(if (_muted.value) Expression.SLEEPY else Expression.HAPPY, revertMs = if (_muted.value) 0 else 1200)
    }

    /** Wake word alleen luisteren terwijl de app zichtbaar is (Android staat geen achtergrond-microfoon toe zonder melding). */
    fun onForeground(visible: Boolean) {
        foreground = visible
        if (!visible) { voice.stop(); voice.setWakeEnabled(false) }
        else voice.setWakeEnabled(prefs.settings.value.wakeWord && micPermission && !prefs.settings.value.liveVoice)
        updateVoice()
    }

    fun touch() {
        lastInteraction = System.currentTimeMillis()
        if (_expression.value in listOf(Expression.SLEEPING, Expression.SLEEPY, Expression.BORED)) {
            setExpression(Expression.SURPRISED, revertMs = 900)
        }
    }

    private fun setExpression(e: Expression, revertMs: Long = 0) {
        moodJob?.cancel()
        _expression.value = e
        if (revertMs > 0) {
            moodJob = viewModelScope.launch {
                delay(revertMs)
                while (speaker.speaking.value) delay(200)
                if (_expression.value == e) _expression.value = if (connection.state.value == ConnState.OFFLINE) Expression.OFFLINE else Expression.IDLE
            }
        }
    }

    // ---------------- Invoer ----------------
    fun startListening() {
        touch()
        speaker.stop()
        if (!micPermission) { _toast.value = "Geef DeskBuddy toegang tot de microfoon."; return }
        awaitingVoiceConfirm = false
        voice.startCommand()
    }

    fun micPressed() {
        when {
            voice.mode.value == ListenMode.COMMAND -> voice.finishCommand()
            speaker.speaking.value || _busy.value -> stopEverything()
            else -> startListening()
        }
    }

    fun faceTapped() {
        touch()
        if (voiceOn) {
            if (live.playing.value) {
                // Onderbreken: stil en de rest van dit antwoord overslaan.
                dropAudio = true
                live.flush()
                setExpression(Expression.WINK, revertMs = 900)
            } else toggleMute()
            return
        }
        if (speaker.speaking.value) {
            speaker.stop() // onderbreken
            setExpression(Expression.WINK, revertMs = 1200)
        } else if (!_busy.value && voice.mode.value != ListenMode.COMMAND) {
            setExpression(listOf(Expression.LOVE, Expression.WINK, Expression.EXCITED, Expression.HAPPY).random(), revertMs = 1500)
        }
    }

    fun submit(raw: String, fromVoice: Boolean = false) {
        val text = raw.trim()
        if (text.isEmpty()) return
        touch()
        lastVoiceTurn = fromVoice
        speaker.stop()
        _image.value = null
        history.add(Sender.USER, text)
        memory.recordCommand(text)
        _bubble.value = "“$text”"
        if (Regex("^(stop|hou op|stil|ophouden|cancel|annuleer)[.!]?$", RegexOption.IGNORE_CASE).matches(text)) {
            stopEverything(); return
        }
        if (connection.state.value == ConnState.CONNECTED) {
            val id = connection.nextId()
            currentId = id
            _busy.value = true
            _running.value = emptyList()
            setExpression(Expression.THINKING)
            val ok = connection.send(JSONObject().put("type", "chat").put("id", id).put("text", text).put("context", memory.context()))
            if (!ok) localReply(text)
            else viewModelScope.launch {
                delay(120_000)
                if (currentId == id && _busy.value) {
                    abortTurn()
                    say("Dat duurt te lang; ik heb het afgebroken.", Expression.CONFUSED)
                }
            }
        } else localReply(text)
    }

    private fun localReply(text: String) {
        val r = LocalBrain.handle(text, memory.memory.value, if (prefs.activePc() == null) "" else connection.pcName.value)
        r.memoryUpdates.forEach { memory.apply(it) }
        say(r.say, Expression.fromMood(r.mood))
    }

    /** Laat DeskBuddy iets zeggen (tekstballon + stem + gezicht). */
    fun say(text: String, expr: Expression? = null, lang: String? = null, record: Boolean = true, imageB64: String? = null) {
        _bubble.value = text
        if (record) history.add(Sender.BUDDY, text, imageB64 = imageB64)
        expr?.let { setExpression(it, revertMs = 2600) }
        if (prefs.settings.value.speakReplies) speaker.speak(text, lang ?: Speaker.guessLang(text))
        else voice.resumeWake()
    }

    fun stopEverything() {
        speaker.stop()
        voice.stop()
        if (_busy.value || _confirm.value != null) {
            connection.send(JSONObject().put("type", "stop"))
            history.add(Sender.SYSTEM, "Gestopt door gebruiker", ok = false)
        }
        _confirm.value?.let { answerConfirm(false, silent = true) }
        abortTurn()
        _bubble.value = "Oké, ik stop."
        setExpression(Expression.SURPRISED, revertMs = 1200)
        voice.resumeWake(1200)
    }

    private fun abortTurn() {
        currentId = null
        _busy.value = false
        _confirm.value = null
        awaitingVoiceConfirm = false
        _running.value = _running.value.map { if (!it.done) it.copy(done = true, ok = false) else it }
    }

    // ---------------- Bevestiging ----------------
    fun answerConfirm(accept: Boolean, silent: Boolean = false) {
        val c = _confirm.value ?: return
        _confirm.value = null
        awaitingVoiceConfirm = false
        connection.send(JSONObject().put("type", "confirm").put("confirm_id", c.confirmId).put("accept", accept))
        history.add(Sender.USER, if (accept) "Ja, doe maar" else "Nee")
        if (!silent) setExpression(if (accept) Expression.WORKING else Expression.HAPPY)
    }

    private fun handleSpokenConfirm(text: String) {
        val low = text.lowercase()
        when {
            Regex("\\b(ja|jawel|doe maar|yes|yeah|zeker|graag|prima|oké|ok|go ahead)\\b").containsMatchIn(low) -> answerConfirm(true)
            Regex("\\b(nee|niet|no|nope|stop|annuleer|cancel|laat maar)\\b").containsMatchIn(low) -> answerConfirm(false)
            else -> say("Zeg ja of nee, alsjeblieft.", Expression.CURIOUS, record = false)
        }
    }

    // ---------------- Berichten van de pc ----------------
    private fun handleEvent(o: JSONObject) {
        val id = o.optString("id")
        val fromVoice = id == "voice"
        val mine = (id.isNotEmpty() && id == currentId) || fromVoice
        when (o.optString("type")) {
            "voice_state" -> {
                val st = o.optString("state")
                _voiceState.value = st
                _voiceMsg.value = o.optString("message")
                if (st == "off" || st == "error" || st == "connecting") watching.value = false
                when (st) {
                    "thinking" -> setExpression(Expression.THINKING)
                    "speaking" -> { if (_expression.value == Expression.THINKING || _expression.value == Expression.WORKING) setExpression(Expression.IDLE) }
                    "listening" -> { dropAudio = false; if (_expression.value == Expression.THINKING) setExpression(Expression.IDLE) }
                    "error" -> setExpression(Expression.CONFUSED)
                }
            }
            "voice_log" -> {
                touch()
                val who = if (o.optString("who") == "user") Sender.USER else Sender.BUDDY
                history.add(who, o.optString("text"))
                if (who == Sender.BUDDY) _bubble.value = o.optString("text")
            }
            "voice_interrupt" -> live.flush()
            "voice_card" -> o.optJSONObject("card")?.let { showCard(InfoCard.from(it)) }
            "voice_turn_done" -> dropAudio = false
            "voice_watch" -> watching.value = o.optBoolean("on")
            "thinking" -> if (mine) setExpression(Expression.THINKING)
            "say" -> if (mine) say(o.optString("text"), Expression.EXCITED)
            "action_started" -> if (mine) {
                setExpression(Expression.WORKING)
                _running.value = _running.value + RunningAction(id + o.optString("action") + _running.value.size, labelFor(o))
                history.add(Sender.ACTION, "▶ " + labelFor(o), persist = false)
            }
            "action_done" -> if (mine) {
                val ok = o.optBoolean("ok")
                if (fromVoice) setExpression(if (ok) Expression.HAPPY else Expression.CONFUSED, revertMs = 1600)
                val idx = _running.value.indexOfLast { !it.done }
                if (idx >= 0) _running.value = _running.value.toMutableList().also { it[idx] = it[idx].copy(done = true, ok = ok) }
                history.add(Sender.ACTION, (if (ok) "✓ " else "✗ ") + o.optString("message"), ok = ok)
                setExpression(if (ok) Expression.HAPPY else Expression.SURPRISED)
            }
            "confirm_required" -> if (mine) {
                _confirm.value = ConfirmRequest(o.optString("confirm_id"), o.optString("question"), o.optString("action"))
                if (!fromVoice) say(o.optString("question"), Expression.CURIOUS)
                _expression.value = Expression.CURIOUS
            }
            "reply" -> if (mine) {
                _busy.value = false
                _confirm.value = null
                currentId = null
                val arr = o.optJSONArray("memory_updates")
                if (arr != null) for (i in 0 until arr.length()) {
                    memory.apply(arr.getJSONObject(i))?.let { history.add(Sender.SYSTEM, "🧠 $it", persist = true) }
                }
                val img = o.optString("image_b64").ifEmpty { null }
                _image.value = img
                val text = o.optString("say")
                val mood = o.optString("mood")
                say(text, Expression.fromMood(mood), o.optString("lang").ifEmpty { null }, imageB64 = img)
                viewModelScope.launch { delay(4000); _running.value = emptyList() }
            }
            "result" -> {
                if (o.has("image_b64")) _image.value = o.optString("image_b64")
            }
            "stopped" -> abortTurn()
            "auth_fail" -> _bubble.value = o.optString("reason")
        }
    }

    private fun labelFor(o: JSONObject): String {
        val p = o.optJSONObject("params") ?: JSONObject()
        val n = p.optString("name")
        return when (o.optString("action")) {
            "open_app" -> "Open $n"
            "close_app" -> "Sluit $n"
            "force_close_app" -> "Forceer sluiten $n"
            "set_volume" -> "Volume ${p.optInt("percent")}%"
            "change_volume" -> if (p.optInt("delta") > 0) "Volume harder" else "Volume zachter"
            "mute" -> "Geluid " + (if (p.optBoolean("mute")) "uit" else "aan")
            "screenshot" -> "Screenshot"
            "lock_pc" -> "Pc vergrendelen"
            "sleep_pc" -> "Slaapstand"
            "shutdown_pc" -> "Afsluiten"
            "create_folder" -> "Map '$n' maken"
            "create_text_file" -> "Bestand '$n' maken"
            "search_files" -> "Zoeken: ${p.optString("query")}"
            "open_folder" -> "Map openen"
            "minimize_all" -> "Alles minimaliseren"
            "window_state" -> "Venster ${p.optString("state")}"
            "switch_window" -> "Venster wisselen"
            "move_window_to_monitor" -> "Naar ander scherm"
            "get_pc_status" -> "Pc-status"
            "get_storage" -> "Opslag"
            "list_running_programs" -> "Programma's"
            "web_search" -> "Zoeken op web"
            "open_website" -> "Website openen"
            else -> o.optString("action").replace('_', ' ')
        }
    }

    /** Directe actie vanuit het dashboard (snelknoppen). */
    fun quickAction(action: String, params: JSONObject = JSONObject(), label: String) {
        touch()
        if (connection.state.value != ConnState.CONNECTED) { _toast.value = "Pc is offline"; return }
        val id = connection.nextId()
        currentId = id
        _busy.value = true
        history.add(Sender.USER, label)
        setExpression(Expression.WORKING)
        viewModelScope.launch {
            val r = connection.request(JSONObject().put("type", "action").put("id", id).put("action", action).put("params", params), 95_000)
            if (currentId == id) {
                _busy.value = false
                currentId = null
            }
            if (r == null) say("Ik kreeg geen antwoord van de pc.", Expression.CONFUSED)
            else {
                val img = r.optString("image_b64").ifEmpty { null }
                if (img != null) _image.value = img
                say(r.optString("message"), if (r.optBoolean("ok")) Expression.HAPPY else Expression.CONFUSED, imageB64 = img)
            }
        }
    }

    fun clearToast() { _toast.value = null }
    fun showToast(t: String) { _toast.value = t }

    override fun onCleared() {
        live.stop()
        connection.onAudio = null
        voice.destroy()
        super.onCleared()
    }
}
