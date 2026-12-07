package com.deskbuddy.app.data

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Wat DeskBuddy (optioneel) onthoudt. Staat alleen op de telefoon; relevante delen gaan mee als context. */
data class Memory(
    val enabled: Boolean = true,
    val buddyName: String = "DeskBuddy",
    val userName: String = "",
    val favorites: Map<String, String> = emptyMap(),
    val preferences: Map<String, String> = emptyMap(),
    val facts: List<String> = emptyList(),
    val commandCounts: Map<String, Int> = emptyMap(),
)

class MemoryStore(context: Context) {
    private val file = File(context.filesDir, "memory.json")
    private val _memory = MutableStateFlow(load())
    val memory: StateFlow<Memory> = _memory

    private fun load(): Memory = try {
        val o = JSONObject(file.readText())
        Memory(
            enabled = o.optBoolean("enabled", true),
            buddyName = o.optString("buddy_name", "DeskBuddy").ifBlank { "DeskBuddy" },
            userName = o.optString("user_name", ""),
            favorites = o.optJSONObject("favorites").toStringMap(),
            preferences = o.optJSONObject("preferences").toStringMap(),
            facts = o.optJSONArray("facts").toStringList(),
            commandCounts = o.optJSONObject("commands")?.let { c -> c.keys().asSequence().associateWith { c.optInt(it) } } ?: emptyMap(),
        )
    } catch (e: Exception) { Memory() }

    private fun save(m: Memory) {
        _memory.value = m
        val o = JSONObject()
            .put("enabled", m.enabled).put("buddy_name", m.buddyName).put("user_name", m.userName)
            .put("favorites", JSONObject(m.favorites as Map<*, *>)).put("preferences", JSONObject(m.preferences as Map<*, *>))
            .put("facts", JSONArray(m.facts)).put("commands", JSONObject(m.commandCounts as Map<*, *>))
        file.writeText(o.toString())
    }

    fun update(transform: (Memory) -> Memory) = save(transform(_memory.value))

    fun clearAll() = save(Memory(enabled = _memory.value.enabled))

    /** Past een geheugen-update van het brein toe (kind/key/value). Geeft een korte beschrijving terug. */
    fun apply(update: JSONObject): String? {
        if (!_memory.value.enabled) return null
        val kind = update.optString("kind")
        val key = update.optString("key").trim()
        val value = update.optString("value").trim()
        when (kind) {
            "buddy_name" -> if (value.isNotEmpty()) { update { it.copy(buddyName = value.take(30)) }; return "Mijn naam: $value" }
            "user_name" -> if (value.isNotEmpty()) { update { it.copy(userName = value.take(40)) }; return "Jouw naam: $value" }
            "favorite" -> if (key.isNotEmpty() && value.isNotEmpty()) { update { it.copy(favorites = it.favorites + (key.lowercase() to value)) }; return "Favoriet $key: $value" }
            "preference" -> if (key.isNotEmpty()) { update { it.copy(preferences = it.preferences + (key to value)) }; return "Voorkeur $key" }
            "fact" -> if (value.isNotEmpty()) { update { it.copy(facts = (it.facts + value).takeLast(50)) }; return "Onthouden: $value" }
            "forget" -> {
                val k = (key.ifEmpty { value }).lowercase()
                update { m -> m.copy(favorites = m.favorites.filterKeys { it.lowercase() != k },
                    preferences = m.preferences.filterKeys { it.lowercase() != k },
                    facts = m.facts.filterNot { it.lowercase().contains(k) }) }
                return "Vergeten: $k"
            }
        }
        return null
    }

    fun recordCommand(text: String) {
        if (!_memory.value.enabled) return
        val key = text.lowercase().trim().trimEnd('.', '!', '?').take(60)
        if (key.split(" ").size > 8) return
        update { m ->
            val counts = (m.commandCounts + (key to ((m.commandCounts[key] ?: 0) + 1)))
            m.copy(commandCounts = counts.entries.sortedByDescending { it.value }.take(40).associate { it.toPair() })
        }
    }

    /** Context die met elk bericht naar het brein op de pc gaat. */
    fun context(): JSONObject {
        val m = _memory.value
        val o = JSONObject().put("buddy_name", m.buddyName)
        if (!m.enabled) return o
        return o.put("user_name", m.userName)
            .put("favorites", JSONObject(m.favorites as Map<*, *>))
            .put("preferences", JSONObject(m.preferences as Map<*, *>))
            .put("facts", JSONArray(m.facts))
            .put("top_commands", JSONArray(m.commandCounts.entries.sortedByDescending { it.value }.take(8).map { it.key }))
    }
}

private fun JSONObject?.toStringMap(): Map<String, String> =
    this?.keys()?.asSequence()?.associateWith { optString(it) } ?: emptyMap()

private fun JSONArray?.toStringList(): List<String> =
    this?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList()
