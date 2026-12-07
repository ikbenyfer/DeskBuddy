package com.deskbuddy.app.voice

import android.annotation.SuppressLint
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.NoiseSuppressor
import android.os.Process
import android.util.Log
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.math.sqrt

/**
 * Tablet = microfoon + luidspreker voor het stemgesprek.
 * Microfoon: PCM16 mono 16 kHz in stukjes van 40 ms -> [onMic] (gaat naar de pc).
 * Luidspreker: PCM16 mono 24 kHz van de pc (Gemini Live) -> [play].
 * Half-duplex zoals Mark-XLVI: terwijl de robot praat sturen we geen microfoon, anders hoort hij zichzelf.
 */
class LiveAudio(private val onMic: (ByteArray) -> Unit) {
    private val _micLevel = MutableStateFlow(0f)
    val micLevel: StateFlow<Float> = _micLevel
    private val _outLevel = MutableStateFlow(0f)
    val outLevel: StateFlow<Float> = _outLevel
    private val _playing = MutableStateFlow(false)
    val playing: StateFlow<Boolean> = _playing

    @Volatile var muted = false
    @Volatile private var running = false
    @Volatile private var lastAudioEnd = 0L
    private val playQ = LinkedBlockingQueue<ByteArray>()
    @Volatile private var flushReq = false
    private var recThread: Thread? = null
    private var playThread: Thread? = null

    val active: Boolean get() = running

    fun start() {
        if (running) return
        running = true
        recThread = Thread(::recordLoop, "db-mic").also { it.start() }
        playThread = Thread(::playLoop, "db-speaker").also { it.start() }
    }

    fun stop() {
        running = false
        playQ.clear()
        recThread?.interrupt(); playThread?.interrupt()
        recThread = null; playThread = null
        _playing.value = false
        _micLevel.value = 0f
        _outLevel.value = 0f
    }

    /** Audio van de pc afspelen. */
    fun play(pcm: ByteArray) {
        if (running) playQ.offer(pcm)
    }

    /** De gebruiker of Gemini onderbreekt: direct stil. */
    fun flush() {
        playQ.clear()
        flushReq = true
    }

    private fun gated(): Boolean =
        muted || _playing.value || !playQ.isEmpty() || System.currentTimeMillis() - lastAudioEnd < 350

    @SuppressLint("MissingPermission") // de ViewModel start dit alleen met microfoon-toestemming
    private fun recordLoop() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
        val rate = 16000
        val chunk = 1280 // 40 ms
        val min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val rec = try {
            AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, rate, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(min, chunk * 4))
        } catch (e: Exception) {
            Log.w("DeskBuddy", "microfoon openen mislukt: ${e.message}"); return
        }
        if (rec.state != AudioRecord.STATE_INITIALIZED) { rec.release(); return }
        val aec = runCatching { if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(rec.audioSessionId)?.apply { enabled = true } else null }.getOrNull()
        val ns = runCatching { if (NoiseSuppressor.isAvailable()) NoiseSuppressor.create(rec.audioSessionId)?.apply { enabled = true } else null }.getOrNull()
        try {
            rec.startRecording()
            val buf = ByteArray(chunk)
            while (running) {
                var n = 0
                while (n < chunk && running) {
                    val r = rec.read(buf, n, chunk - n)
                    if (r <= 0) break
                    n += r
                }
                if (n < chunk) continue
                val lvl = level(buf, n)
                if (gated()) {
                    _micLevel.value = 0f
                } else {
                    _micLevel.value = lvl
                    onMic(buf.copyOf(n))
                }
            }
        } catch (e: Exception) {
            Log.w("DeskBuddy", "microfoon: ${e.message}")
        } finally {
            runCatching { rec.stop() }
            rec.release(); aec?.release(); ns?.release()
        }
    }

    private fun playLoop() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
        val rate = 24000
        val min = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val track = try {
            AudioTrack.Builder()
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(maxOf(min, 9600))
                .setTransferMode(AudioTrack.MODE_STREAM)
                .build()
        } catch (e: Exception) {
            Log.w("DeskBuddy", "luidspreker openen mislukt: ${e.message}"); return
        }
        var written = 0L // frames
        try {
            track.play()
            while (running) {
                if (flushReq) {
                    flushReq = false
                    track.pause(); track.flush(); track.play()
                    written = 0
                    _playing.value = false
                    _outLevel.value = 0f
                    lastAudioEnd = System.currentTimeMillis()
                }
                val chunk = try { playQ.poll(40, TimeUnit.MILLISECONDS) } catch (_: InterruptedException) { null }
                if (chunk == null) {
                    val head = track.playbackHeadPosition.toLong() and 0xFFFFFFFFL
                    if (_playing.value && head >= written) {
                        _playing.value = false
                        _outLevel.value = 0f
                        lastAudioEnd = System.currentTimeMillis()
                    }
                    continue
                }
                _playing.value = true
                // Schrijf in stukjes, zodat het mondje het volume per ~40 ms volgt en flush snel werkt.
                var off = 0
                while (off < chunk.size && running && !flushReq) {
                    val len = minOf(1920, chunk.size - off)
                    _outLevel.value = level(chunk, len, off)
                    val w = track.write(chunk, off, len)
                    if (w <= 0) break
                    off += w
                    written += w / 2
                }
            }
        } catch (e: Exception) {
            Log.w("DeskBuddy", "luidspreker: ${e.message}")
        } finally {
            runCatching { track.stop() }
            track.release()
            _playing.value = false
        }
    }

    private fun level(b: ByteArray, len: Int, off: Int = 0): Float {
        var sum = 0.0
        var i = off
        val end = off + len - 1
        while (i < end) {
            val s = (b[i].toInt() and 0xFF) or (b[i + 1].toInt() shl 8)
            sum += (s.toShort().toDouble()).let { it * it }
            i += 2
        }
        val rms = sqrt(sum / (len / 2).coerceAtLeast(1)) / 32768.0
        return (rms * 6).coerceIn(0.0, 1.0).toFloat()
    }
}
