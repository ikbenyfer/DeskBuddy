package com.deskbuddy.app.brain

import com.deskbuddy.app.data.Memory
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Antwoorden die de telefoon zelf kan geven als de pc niet bereikbaar is. */
object LocalBrain {
    data class LocalReply(val say: String, val mood: String, val memoryUpdates: List<JSONObject> = emptyList())

    fun handle(text: String, mem: Memory, pcName: String): LocalReply {
        val low = text.lowercase().trim().trimEnd('.', '!', '?')
            .replace(Regex("^(hey|hé|hee|oké|ok)?\\s*,?\\s*desk\\s?buddy\\s*,?\\s*"), "")
        Regex("(?:noem jezelf|je heet|jouw naam is|your name is|call yourself)\\s+(.+)").find(low)?.let {
            val n = it.groupValues[1].trim().replaceFirstChar { c -> c.uppercase() }
            return LocalReply("Ooh, $n! Die naam onthoud ik.", "love", listOf(JSONObject().put("kind", "buddy_name").put("value", n)))
        }
        Regex("(?:^ik heet|mijn naam is|noem me|noem mij|my name is|call me)\\s+(.+)").find(low)?.let {
            val n = it.groupValues[1].trim().replaceFirstChar { c -> c.uppercase() }
            return LocalReply("Leuk je te ontmoeten, $n!", "happy", listOf(JSONObject().put("kind", "user_name").put("value", n)))
        }
        Regex("^(?:onthoud(?: dat)?|remember(?: that)?)\\s+(.+)").find(low)?.let {
            return LocalReply("Oké, dat onthoud ik.", "happy", listOf(JSONObject().put("kind", "fact").put("value", it.groupValues[1])))
        }
        val name = if (mem.userName.isNotBlank()) " ${mem.userName}" else ""
        return when {
            low.matches(Regex("(hoi|hallo|hey|hi|hello|goedemorgen|goedemiddag|goedenavond)( .*)?")) ->
                LocalReply("Hoi$name! Ik kan je pc nu even niet bereiken, maar ik ben er wel.", "happy")
            low.contains("hoe heet je") || low.contains("wie ben jij") || low.contains("your name") ->
                LocalReply("Ik ben ${mem.buddyName}, jouw desktoprobot!", "proud")
            low.contains("hoe laat") || low.contains("what time") ->
                LocalReply("Het is " + SimpleDateFormat("HH:mm", Locale.getDefault()).format(Date()) + ".", "happy")
            low.contains("hoe gaat het") || low.contains("how are you") ->
                LocalReply("Prima! Alleen mis ik je pc een beetje.", "sad")
            low.contains("bedankt") || low.contains("dank je") || low.contains("thanks") -> LocalReply("Graag gedaan!", "love")
            else -> LocalReply(
                if (pcName.isBlank()) "Ik ben nog niet aan een pc gekoppeld. Ga naar instellingen en scan de QR-code van de DeskBuddy-agent."
                else "Ik kan $pcName nu niet bereiken. Staat de pc aan, draait de DeskBuddy-agent en zitten we op hetzelfde wifi?",
                "sad",
            )
        }
    }
}
