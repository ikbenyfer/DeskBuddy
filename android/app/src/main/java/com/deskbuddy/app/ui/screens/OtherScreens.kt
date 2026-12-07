package com.deskbuddy.app.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.deskbuddy.app.BuddyViewModel
import com.deskbuddy.app.data.Sender
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.ui.Bad
import com.deskbuddy.app.ui.Cyan
import com.deskbuddy.app.ui.NeonBlue
import com.deskbuddy.app.ui.Ok
import com.deskbuddy.app.ui.Warn
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

// ======================================================= AI-instellingen
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AiSettingsScreen(vm: BuddyViewModel, onBack: () -> Unit) {
    val conn by vm.connection.state.collectAsState()
    val scope = rememberCoroutineScope()
    var cfg by remember { mutableStateOf<JSONObject?>(null) }
    var provider by remember { mutableStateOf("offline") }
    var aKey by remember { mutableStateOf("") }
    var aModel by remember { mutableStateOf("claude-opus-5-5") }
    var aEffort by remember { mutableStateOf("low") }
    var oUrl by remember { mutableStateOf("http://localhost:11434/v1") }
    var oKey by remember { mutableStateOf("") }
    var oModel by remember { mutableStateOf("llama3.1") }
    var gKey by remember { mutableStateOf("") }
    var gModel by remember { mutableStateOf("gemini-3.1-flash-live-preview") }
    var gModels by remember { mutableStateOf<List<Pair<String, Boolean>>>(emptyList()) }
    var testing by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf<String?>(null) }

    fun load(o: JSONObject) {
        cfg = o
        provider = o.optString("provider", "offline")
        aModel = o.optString("anthropic_model", aModel)
        aEffort = o.optString("anthropic_effort", aEffort)
        oUrl = o.optString("openai_base_url", oUrl)
        oModel = o.optString("openai_model", oModel)
        gModel = o.optString("gemini_model", gModel)
    }
    LaunchedEffect(conn) {
        if (conn == ConnState.CONNECTED) {
            vm.connection.request(JSONObject().put("type", "get_ai_config"))?.optJSONObject("config")?.let { load(it) }
        }
    }

    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
        SubTopBar("AI-instellingen", onBack)
        if (conn != ConnState.CONNECTED) {
            EmptyHint("Verbind eerst met je pc. Het AI-brein draait op de pc; API-sleutels worden alleen daar opgeslagen.")
            return@Column
        }
        LazyColumn {
            item {
                Section("AI-provider") {
                    Text("Het brein dat jouw zinnen begrijpt en acties plant. Vaste opdrachten werken altijd, ook offline.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 8.dp)) {
                        listOf("offline" to "Offline", "gemini" to "Gemini", "anthropic" to "Claude", "openai" to "Lokaal").forEach { (k, l) ->
                            FilterChip(selected = provider == k, onClick = { provider = k }, label = { Text(l) })
                        }
                    }
                }
            }
            if (provider == "anthropic") item {
                Section("Claude (Anthropic)") {
                    OutlinedTextField(aKey, { aKey = it.trim() }, label = {
                        Text(if (cfg?.optBoolean("has_anthropic_api_key") == true) "API-key (opgeslagen — leeg laten om te houden)" else "API-key")
                    }, singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(aModel, { aModel = it.trim() }, label = { Text("Model") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Text("Denkdiepte (effort)", Modifier.padding(top = 8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("low" to "Snel", "medium" to "Normaal", "high" to "Grondig").forEach { (k, l) ->
                            FilterChip(selected = aEffort == k, onClick = { aEffort = k }, label = { Text(l) })
                        }
                    }
                    Text("Een API-key maak je op console.anthropic.com. Kosten worden per gebruik berekend.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            if (provider == "gemini") item {
                Section("Google Gemini") {
                    OutlinedTextField(gKey, { gKey = it.trim() }, label = {
                        Text(if (cfg?.optBoolean("has_gemini_api_key") == true) "API-key (opgeslagen — leeg laten om te houden)" else "Gemini API-key")
                    }, singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(gModel, { gModel = it.trim() }, label = { Text("Model") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 6.dp)) {
                        OutlinedButton(onClick = {
                            status = "Modellen ophalen…"
                            scope.launch {
                                if (gKey.isNotBlank()) vm.connection.request(JSONObject().put("type", "set_ai_config")
                                    .put("config", JSONObject().put("gemini_api_key", gKey)))
                                val r = vm.connection.request(JSONObject().put("type", "list_ai_models").put("provider", "gemini"), 20000)
                                val arr = r?.optJSONArray("models")
                                if (r?.optBoolean("ok") == true && arr != null) {
                                    gModels = (0 until arr.length()).map { arr.getJSONObject(it) }.map { it.optString("name") to it.optBoolean("live") }
                                    status = "${gModels.size} modellen, ${gModels.count { it.second }} Live. Tik er een aan."
                                } else status = "✗ " + (r?.optString("message")?.ifBlank { null } ?: "Ophalen mislukt")
                            }
                        }) { Text("Modellen ophalen") }
                    }
                    if (gModels.isNotEmpty()) {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 6.dp)) {
                            gModels.take(24).forEach { (name, live) ->
                                FilterChip(selected = gModel == name, onClick = { gModel = name },
                                    label = { Text(if (live) "$name ⚡" else name, style = MaterialTheme.typography.labelSmall) })
                            }
                        }
                    }
                    Text("⚡ = Gemini Live API (realtime). DeskBuddy gebruikt de tekst van het antwoord; je telefoon spreekt het zelf uit. " +
                        "Een sleutel maak je gratis op aistudio.google.com.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(top = 6.dp))
                }
            }
            if (provider == "openai") item {
                Section("OpenAI-compatibel / lokaal model") {
                    Text("Bijv. Ollama (http://localhost:11434/v1), LM Studio (http://localhost:1234/v1) of een andere API.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    OutlinedTextField(oUrl, { oUrl = it.trim() }, label = { Text("Basis-URL") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(oModel, { oModel = it.trim() }, label = { Text("Model (met tool-ondersteuning)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(oKey, { oKey = it.trim() }, label = { Text("API-key (optioneel)") }, singleLine = true,
                        visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
                }
            }
            item {
                Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Button(onClick = {
                        status = "Opslaan…"
                        val c = JSONObject().put("provider", provider).put("anthropic_model", aModel).put("anthropic_effort", aEffort)
                            .put("openai_base_url", oUrl).put("openai_model", oModel).put("gemini_model", gModel)
                        if (aKey.isNotBlank()) c.put("anthropic_api_key", aKey)
                        if (gKey.isNotBlank()) c.put("gemini_api_key", gKey)
                        if (oKey.isNotBlank()) c.put("openai_api_key", oKey)
                        scope.launch {
                            val r = vm.connection.request(JSONObject().put("type", "set_ai_config").put("config", c))
                            status = if (r?.optJSONObject("config") != null) { load(r.getJSONObject("config")); aKey = ""; oKey = ""; gKey = ""; "✓ Opgeslagen op de pc" } else "✗ Opslaan mislukt"
                        }
                    }) { Text("Opslaan") }
                    Spacer(Modifier.width(12.dp))
                    OutlinedButton(enabled = !testing, onClick = {
                        testing = true; status = "Testen…"
                        scope.launch {
                            val r = vm.connection.request(JSONObject().put("type", "test_ai"), 25000)
                            status = if (r == null) "✗ Geen antwoord van de pc" else (if (r.optBoolean("ok")) "✓ " else "✗ ") + r.optString("message")
                            testing = false
                        }
                    }) { Text("Testen") }
                    Spacer(Modifier.width(8.dp))
                    TextButton(onClick = {
                        scope.launch { vm.connection.request(JSONObject().put("type", "reset_conversation")); status = "Gesprek gewist" }
                    }) { Text("Nieuw gesprek") }
                }
                status?.let { Text(it, Modifier.padding(horizontal = 16.dp)) }
            }
        }
    }
}

// ======================================================= Geheugen
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MemoryScreen(vm: BuddyViewModel, onBack: () -> Unit) {
    val m by vm.memory.memory.collectAsState()
    var edit by remember { mutableStateOf<Pair<String, String>?>(null) } // (veld, waarde)
    var confirmClear by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
        SubTopBar("Geheugen", onBack) {
            IconButton(onClick = { confirmClear = true }) { Icon(Icons.Filled.Delete, "Alles wissen") }
        }
        LazyColumn {
            item {
                Section("Algemeen") {
                    SwitchRow("Geheugen gebruiken", "Uit = DeskBuddy onthoudt niets nieuws en stuurt geen persoonlijke context mee", m.enabled) { v ->
                        vm.memory.update { it.copy(enabled = v) }
                    }
                    MemRow("Naam van je robot", m.buddyName) { edit = "buddy" to m.buddyName }
                    MemRow("Jouw naam", m.userName.ifBlank { "—" }) { edit = "user" to m.userName }
                }
            }
            item {
                Section("Voorkeursprogramma's") {
                    if (m.favorites.isEmpty()) Text("Nog niets. Zeg bijv. \"mijn favoriete game is Minecraft\".", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    m.favorites.forEach { (k, v) ->
                        DeletableRow("$k: $v") { vm.memory.update { it.copy(favorites = it.favorites - k) } }
                    }
                    TextButton(onClick = { edit = "fav" to "" }) { Text("+ Toevoegen (categorie=programma)") }
                }
            }
            item {
                Section("Voorkeuren") {
                    m.preferences.forEach { (k, v) -> DeletableRow("$k: $v") { vm.memory.update { it.copy(preferences = it.preferences - k) } } }
                    TextButton(onClick = { edit = "pref" to "" }) { Text("+ Toevoegen (naam=waarde)") }
                }
            }
            item {
                Section("Onthouden feiten") {
                    if (m.facts.isEmpty()) Text("Zeg \"onthoud dat …\" om iets te laten onthouden.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    m.facts.forEach { f -> DeletableRow(f) { vm.memory.update { it.copy(facts = it.facts - f) } } }
                    TextButton(onClick = { edit = "fact" to "" }) { Text("+ Toevoegen") }
                }
            }
            item {
                Section("Veelgebruikte opdrachten") {
                    if (m.commandCounts.isEmpty()) Text("Nog geen.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        m.commandCounts.entries.sortedByDescending { it.value }.take(20).forEach { (k, n) ->
                            AssistChip(onClick = { vm.submit(k); onBack() }, label = { Text("$k ($n×)") })
                        }
                    }
                    TextButton(onClick = { vm.memory.update { it.copy(commandCounts = emptyMap()) } }) { Text("Wis lijst") }
                }
            }
            item {
                Section("Recente gesprekken") {
                    Text("Bekijk of wis je gesprekken via Geschiedenis.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    TextButton(onClick = { vm.history.clear() }) { Text("Gespreksgeschiedenis wissen") }
                }
            }
            item { VSpace(24) }
        }
    }
    edit?.let { (field, value) ->
        var text by remember(field) { mutableStateOf(value) }
        AlertDialog(
            onDismissRequest = { edit = null },
            title = { Text("Bewerken") },
            text = { OutlinedTextField(text, { text = it }, singleLine = true, modifier = Modifier.fillMaxWidth()) },
            confirmButton = {
                Button(onClick = {
                    val t = text.trim()
                    when (field) {
                        "buddy" -> vm.memory.update { it.copy(buddyName = t.ifBlank { "DeskBuddy" }) }
                        "user" -> vm.memory.update { it.copy(userName = t) }
                        "fact" -> if (t.isNotEmpty()) vm.memory.update { it.copy(facts = it.facts + t) }
                        "fav", "pref" -> {
                            val parts = t.split("=", ":", limit = 2).map { it.trim() }
                            if (parts.size == 2 && parts.all { it.isNotEmpty() }) {
                                if (field == "fav") vm.memory.update { it.copy(favorites = it.favorites + (parts[0].lowercase() to parts[1])) }
                                else vm.memory.update { it.copy(preferences = it.preferences + (parts[0] to parts[1])) }
                            }
                        }
                    }
                    edit = null
                }) { Text("Opslaan") }
            },
            dismissButton = { TextButton(onClick = { edit = null }) { Text("Annuleren") } },
        )
    }
    if (confirmClear) AlertDialog(
        onDismissRequest = { confirmClear = false },
        title = { Text("Alles vergeten?") },
        text = { Text("DeskBuddy vergeet zijn naam, jouw naam, voorkeuren, feiten en veelgebruikte opdrachten.") },
        confirmButton = { Button(onClick = { vm.memory.clearAll(); confirmClear = false }) { Text("Wissen") } },
        dismissButton = { TextButton(onClick = { confirmClear = false }) { Text("Annuleren") } },
    )
}

@Composable
private fun MemRow(label: String, value: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(value, fontWeight = FontWeight.Medium)
        }
        TextButton(onClick = onClick) { Text("Wijzig") }
    }
}

@Composable
private fun DeletableRow(text: String, onDelete: () -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(text, Modifier.weight(1f))
        IconButton(onClick = onDelete) { Icon(Icons.Filled.Delete, "Verwijderen") }
    }
}

// ======================================================= Geschiedenis
@Composable
fun HistoryScreen(vm: BuddyViewModel, onBack: () -> Unit) {
    val msgs by vm.history.messages.collectAsState()
    val state = rememberLazyListState()
    LaunchedEffect(msgs.size) { if (msgs.isNotEmpty()) state.scrollToItem(msgs.lastIndex) }
    val fmt = remember { SimpleDateFormat("d MMM HH:mm", Locale("nl", "NL")) }
    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
        SubTopBar("Gespreksgeschiedenis", onBack) {
            IconButton(onClick = { vm.history.clear() }) { Icon(Icons.Filled.Delete, "Wissen") }
        }
        if (msgs.isEmpty()) EmptyHint("Nog geen gesprekken.")
        LazyColumn(state = state, modifier = Modifier.fillMaxSize().padding(horizontal = 12.dp)) {
            items(msgs, key = { it.id }) { m ->
                val mine = m.sender == Sender.USER
                Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), horizontalArrangement = if (mine) Arrangement.End else Arrangement.Start) {
                    when (m.sender) {
                        Sender.SYSTEM, Sender.ACTION -> Text(
                            m.text, Modifier.fillMaxWidth().padding(vertical = 2.dp), style = MaterialTheme.typography.bodySmall,
                            color = when (m.ok) { true -> Ok; false -> Bad; null -> MaterialTheme.colorScheme.onSurfaceVariant },
                        )
                        else -> Surface(
                            shape = RoundedCornerShape(18.dp),
                            color = if (mine) MaterialTheme.colorScheme.primary.copy(alpha = 0.18f) else MaterialTheme.colorScheme.surface,
                            modifier = Modifier.widthIn(max = 300.dp),
                        ) {
                            Column(Modifier.padding(12.dp)) {
                                Text(m.text)
                                rememberB64Image(m.imageB64)?.let {
                                    Image(it, null, Modifier.fillMaxWidth().padding(top = 6.dp), contentScale = ContentScale.FillWidth)
                                }
                                Text(fmt.format(Date(m.time)), style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
        }
    }
}

// ======================================================= Pc-dashboard
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DashboardScreen(vm: BuddyViewModel, onBack: () -> Unit) {
    val st by vm.connection.status.collectAsState()
    val conn by vm.connection.state.collectAsState()
    val pc by vm.connection.pcName.collectAsState()
    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
        SubTopBar("Pc-dashboard", onBack)
        LazyColumn {
            item {
                Section(connLabel(conn, pc)) {
                    val s = st
                    if (conn != ConnState.CONNECTED || s == null) {
                        Text("De pc is offline. Zodra hij weer bereikbaar is verbind ik automatisch.", color = MaterialTheme.colorScheme.error)
                        OutlinedButton(onClick = { vm.connection.reconnectNow() }) { Text("Nu opnieuw proberen") }
                    } else {
                        if (s.paused) Text("⏸ DeskBuddy is gepauzeerd op de pc", color = Warn)
                        Meter("CPU", (s.cpu / 100).toFloat(), "%.0f%%".format(s.cpu), Cyan)
                        Meter("RAM", (s.ram / 100).toFloat(), "%.1f / %.0f GB".format(s.ramUsed, s.ramTotal), NeonBlue)
                        if (s.diskTotal != null && s.diskFree != null) {
                            Meter("Schijf C:", (1 - s.diskFree / s.diskTotal).toFloat(), "%.0f GB vrij".format(s.diskFree), Ok)
                        }
                        Meter("Temperatuur", ((s.temp ?: 0.0) / 100).toFloat(), s.temp?.let { "%.0f °C".format(it) } ?: "niet beschikbaar", Warn)
                        s.battery?.let { LabeledRow("Batterij", "$it%") }
                        LabeledRow("Aan sinds", "%.1f uur".format(s.uptimeH))
                    }
                }
            }
            item {
                Section("Snelknoppen") {
                    val quick = listOf(
                        Triple("Screenshot", "screenshot", JSONObject()),
                        Triple("Vergrendel", "lock_pc", JSONObject()),
                        Triple("Alles minimaliseren", "minimize_all", JSONObject()),
                        Triple("Bureaublad", "show_desktop", JSONObject()),
                        Triple("Volume 20%", "set_volume", JSONObject().put("percent", 20)),
                        Triple("Volume 50%", "set_volume", JSONObject().put("percent", 50)),
                        Triple("Dempen", "mute", JSONObject().put("mute", true)),
                        Triple("Play/pauze", "media", JSONObject().put("command", "play_pause")),
                        Triple("Volgende nummer", "media", JSONObject().put("command", "next")),
                        Triple("Downloads", "open_folder", JSONObject().put("location", "downloads")),
                        Triple("Wissel venster", "switch_window", JSONObject()),
                        Triple("Opslag", "get_storage", JSONObject()),
                        Triple("Wat draait er?", "list_running_programs", JSONObject()),
                        Triple("Slaapstand", "sleep_pc", JSONObject()),
                        Triple("Annuleer afsluiten", "cancel_shutdown", JSONObject()),
                    )
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        quick.forEach { (label, action, params) ->
                            AssistChip(enabled = conn == ConnState.CONNECTED, onClick = { vm.quickAction(action, params, label); onBack() }, label = { Text(label) })
                        }
                    }
                    Text("Acties met ⚠ (zoals slaapstand) vragen eerst om bevestiging.", style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            item {
                val acts by vm.connection.actions.collectAsState()
                Section("Toegestane acties op deze pc (${acts.size})") {
                    acts.forEach { a ->
                        Text((if (a.optString("risk") == "confirm") "⚠ " else "• ") + a.optString("name") + " — " + a.optString("description"),
                            style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(vertical = 2.dp))
                    }
                }
            }
            item { VSpace(24) }
        }
    }
}

@Composable
private fun Meter(label: String, frac: Float, value: String, color: Color) {
    Column(Modifier.padding(vertical = 6.dp)) {
        Row { Text(label, Modifier.weight(1f)); Text(value, fontWeight = FontWeight.SemiBold) }
        Box(Modifier.padding(top = 4.dp)) {
            LinearProgressIndicator(progress = { frac.coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth(), color = color,
                trackColor = MaterialTheme.colorScheme.surfaceVariant)
        }
    }
}
