package com.deskbuddy.app.voice

import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import com.deskbuddy.app.data.VoiceLang
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

enum class ListenMode { OFF, WAKE, COMMAND }

/**
 * Spraakherkenning met één SpeechRecognizer voor twee modi:
 *  - WAKE: luistert stil naar "Hey DeskBuddy" (herstart steeds opnieuw)
 *  - COMMAND: neemt een (lange) opdracht op, met tussentijdse tekst en volume-niveau.
 */
class VoiceInput(private val context: Context) {
    interface Callback {
        fun onCommand(text: String, detectedLang: String?)
        fun onWake(rest: String)
        fun onCommandError(code: Int)
    }

    var callback: Callback? = null
    private val main = Handler(Looper.getMainLooper())
    private var recognizer: SpeechRecognizer? = null
    private val _mode = MutableStateFlow(ListenMode.OFF)
    val mode: StateFlow<ListenMode> = _mode
    private val _partial = MutableStateFlow("")
    val partial: StateFlow<String> = _partial
    private val _level = MutableStateFlow(0f)
    val level: StateFlow<Float> = _level
    private var wakeEnabled = false
    private var lang: VoiceLang = VoiceLang.AUTO
    private var mutedBeeps = false

    val available: Boolean get() = SpeechRecognizer.isRecognitionAvailable(context)

    fun setLanguage(l: VoiceLang) { lang = l }

    fun setWakeEnabled(on: Boolean) {
        wakeEnabled = on
        if (on && _mode.value == ListenMode.OFF) main.postDelayed({ startWake() }, 400)
        if (!on && _mode.value == ListenMode.WAKE) stop()
    }

    private fun ensureRecognizer(): SpeechRecognizer? {
        if (!available) return null
        if (recognizer == null) {
            recognizer = SpeechRecognizer.createSpeechRecognizer(context).also { it.setRecognitionListener(listener) }
        }
        return recognizer
    }

    private fun intent(forWake: Boolean): Intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
        putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
        val tag = when (lang) { VoiceLang.EN -> "en-US"; else -> "nl-NL" }
        putExtra(RecognizerIntent.EXTRA_LANGUAGE, tag)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, tag)
        if (lang == VoiceLang.AUTO && Build.VERSION.SDK_INT >= 34) {
            putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_DETECTION, true)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_DETECTION_ALLOWED_LANGUAGES, arrayListOf("nl-NL", "en-US"))
            putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_SWITCH, RecognizerIntent.LANGUAGE_SWITCH_BALANCED)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_SWITCH_ALLOWED_LANGUAGES, arrayListOf("nl-NL", "en-US"))
        }
        if (forWake) {
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        } else {
            // Lange opdrachten: langer wachten op stilte voordat we stoppen.
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1800L)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1500L)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 2500L)
        }
    }

    fun startCommand() {
        main.removeCallbacksAndMessages(null)
        val r = ensureRecognizer() ?: run { callback?.onCommandError(-1); return }
        setBeepsMuted(false)
        if (_mode.value != ListenMode.OFF) r.cancel()
        _partial.value = ""
        _mode.value = ListenMode.COMMAND
        r.startListening(intent(false))
    }

    fun startWake() {
        if (!wakeEnabled || _mode.value == ListenMode.COMMAND) return
        val r = ensureRecognizer() ?: return
        setBeepsMuted(true)
        _mode.value = ListenMode.WAKE
        runCatching { r.startListening(intent(true)) }
    }

    /** Stopt opname; bij COMMAND wordt wat er al gezegd is nog verwerkt. */
    fun finishCommand() {
        if (_mode.value == ListenMode.COMMAND) recognizer?.stopListening()
    }

    fun stop() {
        main.removeCallbacksAndMessages(null)
        recognizer?.cancel()
        _mode.value = ListenMode.OFF
        _partial.value = ""
        _level.value = 0f
        setBeepsMuted(false)
    }

    /** Na een opdracht/antwoord weer in wake-word-modus gaan (als dat aan staat). */
    fun resumeWake(delayMs: Long = 600) {
        if (!wakeEnabled) return
        main.removeCallbacksAndMessages(null)
        main.postDelayed({ if (_mode.value != ListenMode.COMMAND) startWake() }, delayMs)
    }

    fun destroy() {
        stop()
        recognizer?.destroy()
        recognizer = null
    }

    private fun setBeepsMuted(mute: Boolean) {
        if (mute == mutedBeeps) return
        val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val dir = if (mute) AudioManager.ADJUST_MUTE else AudioManager.ADJUST_UNMUTE
        runCatching {
            am.adjustStreamVolume(AudioManager.STREAM_NOTIFICATION, dir, 0)
            am.adjustStreamVolume(AudioManager.STREAM_SYSTEM, dir, 0)
        }
        mutedBeeps = mute
    }

    private val listener = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {
            if (_mode.value == ListenMode.COMMAND) _level.value = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)
        }
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() { _level.value = 0f }
        override fun onEvent(eventType: Int, params: Bundle?) {}

        override fun onPartialResults(partialResults: Bundle?) {
            val texts = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION) ?: return
            val t = texts.firstOrNull().orEmpty()
            if (_mode.value == ListenMode.COMMAND) _partial.value = t
            else if (_mode.value == ListenMode.WAKE && WakeWord.matches(t) != null) {
                // Snel reageren: wake word al gehoord in de tussentijdse tekst.
            }
        }

        override fun onResults(results: Bundle?) {
            val texts = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
            val detected = if (Build.VERSION.SDK_INT >= 34) results?.getString(SpeechRecognizer.DETECTED_LANGUAGE) else null
            when (_mode.value) {
                ListenMode.COMMAND -> {
                    _mode.value = ListenMode.OFF
                    _level.value = 0f
                    val t = texts.firstOrNull().orEmpty()
                    _partial.value = ""
                    if (t.isBlank()) callback?.onCommandError(SpeechRecognizer.ERROR_NO_MATCH) else callback?.onCommand(t, detected)
                }
                ListenMode.WAKE -> {
                    val hit = texts.firstNotNullOfOrNull { WakeWord.matches(it) }
                    _mode.value = ListenMode.OFF
                    if (hit != null) {
                        setBeepsMuted(false)
                        callback?.onWake(hit)
                    } else resumeWake(250)
                }
                ListenMode.OFF -> {}
            }
        }

        override fun onError(error: Int) {
            when (_mode.value) {
                ListenMode.COMMAND -> {
                    _mode.value = ListenMode.OFF
                    _level.value = 0f
                    val p = _partial.value
                    _partial.value = ""
                    if (p.isNotBlank()) callback?.onCommand(p, null) else callback?.onCommandError(error)
                }
                ListenMode.WAKE -> {
                    _mode.value = ListenMode.OFF
                    if (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || error == SpeechRecognizer.ERROR_CLIENT) {
                        recognizer?.destroy(); recognizer = null
                        resumeWake(1500)
                    } else if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                        wakeEnabled = false
                        setBeepsMuted(false)
                    } else resumeWake(if (error == SpeechRecognizer.ERROR_NETWORK || error == SpeechRecognizer.ERROR_SERVER) 4000 else 200)
                }
                ListenMode.OFF -> {}
            }
        }
    }
}

object WakeWord {
    private val rx = Regex(
        "\\b(?:hey|hee|hé|hi|hoi|ok|oké|okay|he)?\\s*,?\\s*(?:desk\\s?bud+(?:y|ie|i)|desk\\s?body|desk\\s?buddie|dex\\s?buddy|desk\\s?butty|deskbuddy|des buddy|that's buddy)\\b[,.!]?\\s*",
        RegexOption.IGNORE_CASE,
    )

    /** Geeft de rest van de zin na het wake word terug ("" als alleen het wake word gezegd is), of null. */
    fun matches(text: String): String? {
        val m = rx.find(text) ?: return null
        return text.substring(m.range.last + 1).trim()
    }
}
