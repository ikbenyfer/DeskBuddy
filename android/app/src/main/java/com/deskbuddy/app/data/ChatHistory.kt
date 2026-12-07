package com.deskbuddy.app.data

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

enum class Sender { USER, BUDDY, SYSTEM, ACTION }

data class ChatMessage(
    val id: Long,
    val sender: Sender,
    val text: String,
    val time: Long = System.currentTimeMillis(),
    val ok: Boolean? = null,
    val imageB64: String? = null,
)

/** Gespreksgeschiedenis (laatste 300 berichten, afbeeldingen alleen in het geheugen). */
class ChatHistory(context: Context) {
    private val file = File(context.filesDir, "history.json")
    private val _messages = MutableStateFlow(load())
    val messages: StateFlow<List<ChatMessage>> = _messages
    private var nextId = (_messages.value.maxOfOrNull { it.id } ?: 0) + 1

    private fun load(): List<ChatMessage> = try {
        val a = JSONArray(file.readText())
        (0 until a.length()).map {
            val o = a.getJSONObject(it)
            ChatMessage(o.getLong("id"), Sender.valueOf(o.getString("s")), o.getString("t"), o.getLong("time"),
                if (o.has("ok")) o.getBoolean("ok") else null)
        }
    } catch (e: Exception) { emptyList() }

    @Synchronized
    fun add(sender: Sender, text: String, ok: Boolean? = null, imageB64: String? = null, persist: Boolean = true): ChatMessage {
        val m = ChatMessage(nextId++, sender, text, ok = ok, imageB64 = imageB64)
        _messages.value = (_messages.value + m).takeLast(300)
        if (persist) save()
        return m
    }

    @Synchronized
    fun clear() {
        _messages.value = emptyList()
        save()
    }

    private fun save() {
        val a = JSONArray()
        _messages.value.forEach { m ->
            a.put(JSONObject().put("id", m.id).put("s", m.sender.name).put("t", m.text).put("time", m.time)
                .apply { m.ok?.let { put("ok", it) } })
        }
        runCatching { file.writeText(a.toString()) }
    }
}
