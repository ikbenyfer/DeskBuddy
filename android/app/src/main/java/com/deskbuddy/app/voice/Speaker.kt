package com.deskbuddy.app.voice

import android.content.Context
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import java.util.Locale
import java.util.concurrent.atomic.AtomicInteger

/** Text-to-speech met de best klinkende Nederlandse/Engelse stem en events voor de mondanimatie. */
class Speaker(context: Context) {
    private val _speaking = MutableStateFlow(false)
    val speaking: StateFlow<Boolean> = _speaking
    private val _wordPulse = MutableSharedFlow<Int>(extraBufferCapacity = 32)
    val wordPulse: SharedFlow<Int> = _wordPulse
    private val _done = MutableSharedFlow<Unit>(extraBufferCapacity = 8)
    val done: SharedFlow<Unit> = _done
    private var ready = false
    private val pendingQueue = ArrayList<Pair<String, String>>()
    private val outstanding = AtomicInteger(0)
    private var rate = 1.0f
    private var pitch = 1.15f
    private var voices: Map<String, Voice> = emptyMap()
    private val tts: TextToSpeech = TextToSpeech(context.applicationContext) { status ->
        ready = status == TextToSpeech.SUCCESS
        if (ready) {
            pickVoices()
            synchronized(pendingQueue) {
                pendingQueue.forEach { (t, l) -> speakNow(t, l, false) }
                pendingQueue.clear()
            }
        }
    }

    init {
        tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) { _speaking.value = true }
            override fun onDone(utteranceId: String?) = finished()
            @Deprecated("Deprecated in Java")
            override fun onError(utteranceId: String?) = finished()
            override fun onError(utteranceId: String?, errorCode: Int) = finished()
            override fun onStop(utteranceId: String?, interrupted: Boolean) = finished()
            override fun onRangeStart(utteranceId: String?, start: Int, end: Int, frame: Int) {
                _wordPulse.tryEmit(end - start)
            }
        })
    }

    private fun finished() {
        if (outstanding.decrementAndGet() <= 0) {
            outstanding.set(0)
            _speaking.value = false
            _done.tryEmit(Unit)
        }
    }

    private fun pickVoices() {
        val all = runCatching { tts.voices }.getOrNull().orEmpty()
        fun best(lang: String, country: String): Voice? = all
            .filter { it.locale.language == lang && !it.features.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) }
            .sortedWith(compareByDescending<Voice> { it.locale.country == country }
                .thenByDescending { !it.isNetworkConnectionRequired }
                .thenByDescending { it.quality }
                .thenBy { it.latency })
            .firstOrNull()
        voices = listOfNotNull(best("nl", "NL")?.let { "nl" to it }, best("en", "US")?.let { "en" to it }).toMap()
    }

    fun configure(rate: Float, pitch: Float) {
        this.rate = rate
        this.pitch = pitch
    }

    fun hasLanguage(lang: String): Boolean = voices.containsKey(lang)

    fun speak(text: String, lang: String = "nl", flush: Boolean = false) {
        val clean = text.replace(Regex("[*_#`>]"), "").trim()
        if (clean.isEmpty()) return
        if (!ready) {
            synchronized(pendingQueue) { pendingQueue += clean to lang }
            return
        }
        speakNow(clean, lang, flush)
    }

    private fun speakNow(text: String, lang: String, flush: Boolean) {
        val v = voices[lang] ?: voices["nl"]
        if (v != null) tts.voice = v else tts.language = if (lang == "en") Locale.US else Locale("nl", "NL")
        tts.setSpeechRate(rate)
        tts.setPitch(pitch)
        if (flush) outstanding.set(0)
        outstanding.incrementAndGet()
        _speaking.value = true
        tts.speak(text, if (flush) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, Bundle(), "u" + System.nanoTime())
    }

    /** Onderbreekt DeskBuddy direct. */
    fun stop() {
        outstanding.set(0)
        tts.stop()
        _speaking.value = false
    }

    fun shutdown() = tts.shutdown()

    companion object {
        private val EN = setOf("the", "you", "your", "is", "are", "it", "to", "and", "i", "have", "opened", "what", "can", "do", "sure", "okay")
        private val NL = setOf("de", "het", "je", "jij", "is", "een", "en", "ik", "heb", "geopend", "wat", "kan", "doen", "zeker", "oké", "op", "van")
        fun guessLang(text: String): String {
            val w = text.lowercase().split(Regex("[^a-zà-ÿ']+"))
            val en = w.count { it in EN && it !in NL }
            val nl = w.count { it in NL && it !in EN }
            return if (en > nl) "en" else "nl"
        }
    }
}
