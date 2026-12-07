package com.deskbuddy.app.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Wifi
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.deskbuddy.app.BuddyViewModel
import com.deskbuddy.app.BuildConfig
import com.deskbuddy.app.data.FaceStyle
import com.deskbuddy.app.data.ThemeMode
import com.deskbuddy.app.data.VoiceLang
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.net.Discovery
import com.deskbuddy.app.net.FoundPc
import com.deskbuddy.app.net.PairRequest
import com.deskbuddy.app.ui.Ok
import kotlinx.coroutines.launch
import org.json.JSONObject

/** Wat er nog gekoppeld moet worden na scannen/zoeken. */
data class PairDraft(val hosts: String = "", val port: String = "47811", val code: String = "", val fp: String? = null, val name: String? = null)

@Composable
fun SettingsScreen(
    vm: BuddyViewModel,
    onBack: () -> Unit,
    onScanQr: () -> Unit,
    onOpen: (String) -> Unit,
    onFloatingToggle: (Boolean) -> Unit,
    onCheckUpdate: () -> Unit,
    pendingPair: PairRequest?,
    onPairHandled: () -> Unit,
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val s by vm.prefs.settings.collectAsState()
    val pcs by vm.prefs.pcs.collectAsState()
    val activeId by vm.prefs.activePcId.collectAsState()
    val conn by vm.connection.state.collectAsState()
    val latency by vm.connection.latencyMs.collectAsState()
    var draft by remember { mutableStateOf<PairDraft?>(null) }
    var pairing by remember { mutableStateOf(false) }
    var pairError by remember { mutableStateOf<String?>(null) }
    var scanning by remember { mutableStateOf(false) }
    var found by remember { mutableStateOf<List<FoundPc>?>(null) }
    var testResult by remember { mutableStateOf<String?>(null) }

    fun doPair(req: PairRequest) {
        pairing = true
        pairError = null
        scope.launch {
            val r = vm.connection.pair(req)
            pairing = false
            r.onSuccess {
                draft = null
                vm.showToast("Gekoppeld met ${it.name}!")
                vm.say("Joepie! Ik ben nu verbonden met ${it.name}.", com.deskbuddy.app.ui.robot.Expression.EXCITED)
            }.onFailure { pairError = it.message }
        }
    }

    // QR-code of deeplink: direct koppelen
    if (pendingPair != null) {
        androidx.compose.runtime.LaunchedEffect(pendingPair) {
            doPair(pendingPair)
            onPairHandled()
        }
    }

    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
        SubTopBar("Instellingen", onBack)
        LazyColumn(Modifier.fillMaxSize()) {
            item {
                Section("Pc's koppelen") {
                    if (pcs.isEmpty()) Text("Nog geen pc gekoppeld. Start DeskBuddy Agent op je Windows-pc en scan de QR-code.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    pcs.forEach { pc ->
                        Row(Modifier.fillMaxWidth().clickable {
                            vm.prefs.setActivePc(pc.id); vm.connection.reconnectNow()
                        }.padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                            RadioButton(selected = pc.id == (activeId ?: pcs.first().id), onClick = {
                                vm.prefs.setActivePc(pc.id); vm.connection.reconnectNow()
                            })
                            Icon(Icons.Filled.Computer, null)
                            Spacer(Modifier.width(10.dp))
                            Column(Modifier.weight(1f)) {
                                Text(pc.name, fontWeight = FontWeight.SemiBold)
                                Text(pc.hosts.firstOrNull().orEmpty() + ":" + pc.port, style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                            if (pc.id == activeId || (activeId == null && pc == pcs.first())) StatusDot(conn)
                            IconButton(onClick = { vm.prefs.removePc(pc.id); vm.connection.reconnectNow() }) {
                                Icon(Icons.Filled.Delete, "Verwijderen")
                            }
                        }
                    }
                    if (pairing) Text("Bezig met koppelen…", color = MaterialTheme.colorScheme.primary)
                    pairError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                        Button(onClick = onScanQr) { Icon(Icons.Filled.QrCodeScanner, null); Spacer(Modifier.width(6.dp)); Text("Scan QR") }
                        OutlinedButton(onClick = {
                            scanning = true; found = null
                            scope.launch { found = Discovery.scan(ctx); scanning = false }
                        }) { Icon(Icons.Filled.Search, null); Spacer(Modifier.width(6.dp)); Text(if (scanning) "Zoeken…" else "Zoek pc") }
                    }
                    TextButton(onClick = { draft = PairDraft() }) { Text("Handmatig verbinden met IP-adres") }
                    found?.let { list ->
                        if (list.isEmpty()) Text("Geen pc gevonden. Draait de agent en zitten jullie op hetzelfde wifi?",
                            color = MaterialTheme.colorScheme.error)
                        list.forEach { f ->
                            Row(Modifier.fillMaxWidth().clickable { draft = PairDraft(f.host, f.port.toString(), "", f.fingerprint, f.name) }
                                .padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Filled.Wifi, null, tint = Ok)
                                Spacer(Modifier.width(10.dp))
                                Text("${f.name}  (${f.host})", Modifier.weight(1f))
                                Text("Koppel", color = MaterialTheme.colorScheme.primary)
                            }
                        }
                    }
                    HorizontalDivider(Modifier.padding(vertical = 8.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        OutlinedButton(enabled = conn == ConnState.CONNECTED, onClick = {
                            testResult = "Testen…"
                            scope.launch {
                                val ping = vm.connection.ping()
                                val r = vm.connection.request(JSONObject().put("type", "test"), 8000)
                                testResult = if (ping != null && r?.optBoolean("ok") == true)
                                    "✓ Verbinding werkt (${ping} ms). De pc zegt: ${r.optString("message")}"
                                else "✗ Geen antwoord van de pc."
                            }
                        }) { Text("Test verbinding") }
                        Spacer(Modifier.width(8.dp))
                        OutlinedButton(onClick = { vm.connection.reconnectNow() }) { Text("Opnieuw verbinden") }
                    }
                    (testResult ?: latency?.let { "Laatste ping: $it ms" })?.let {
                        Text(it, Modifier.padding(top = 6.dp), style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            item {
                Section("Stem & spraak") {
                    SwitchRow("Stemgesprek (Gemini Live)", "Praat via de microfoon van deze tablet; de pc denkt mee met Gemini en de stem komt uit de tablet. Tik op het gezicht om te dempen.", s.liveVoice) { v -> vm.prefs.update { it.copy(liveVoice = v) } }
                    SwitchRow("Wake word \"Hey DeskBuddy\"", "Luistert stil mee terwijl de app open is", s.wakeWord) { v -> vm.prefs.update { it.copy(wakeWord = v) } }
                    SwitchRow("Antwoorden uitspreken", null, s.speakReplies) { v -> vm.prefs.update { it.copy(speakReplies = v) } }
                    Text("Taal herkennen", Modifier.padding(top = 8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        VoiceLang.entries.forEach { l ->
                            FilterChip(selected = s.voiceLang == l, onClick = { vm.prefs.update { it.copy(voiceLang = l) } }, label = { Text(l.label) })
                        }
                    }
                    Text("Spreeksnelheid: %.1fx".format(s.ttsRate), Modifier.padding(top = 8.dp))
                    Slider(s.ttsRate, { v -> vm.prefs.update { it.copy(ttsRate = v) } }, valueRange = 0.6f..1.6f)
                    Text("Stemhoogte: %.2f".format(s.ttsPitch))
                    Slider(s.ttsPitch, { v -> vm.prefs.update { it.copy(ttsPitch = v) } }, valueRange = 0.7f..1.6f)
                    OutlinedButton(onClick = { vm.say("Hallo! Zo klink ik. Hello, I can speak English too!", com.deskbuddy.app.ui.robot.Expression.HAPPY, record = false) }) {
                        Text("Test stem")
                    }
                }
            }
            item {
                Section("Uiterlijk") {
                    Text("Thema")
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf(ThemeMode.SYSTEM to "Systeem", ThemeMode.DARK to "Donker", ThemeMode.LIGHT to "Licht").forEach { (m, l) ->
                            FilterChip(selected = s.theme == m, onClick = { vm.prefs.update { it.copy(theme = m) } }, label = { Text(l) })
                        }
                    }
                    Text("Robotgezicht", Modifier.padding(top = 8.dp))
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.horizontalScroll(androidx.compose.foundation.rememberScrollState()),
                    ) {
                        FaceStyle.entries.forEach { f ->
                            FilterChip(selected = s.face == f, onClick = { vm.prefs.update { it.copy(face = f) } }, label = { Text(f.label) })
                        }
                    }
                    Text("Kleur", Modifier.padding(top = 8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(vertical = 6.dp)) {
                        com.deskbuddy.app.data.Accent.entries.forEach { a ->
                            val c = androidx.compose.ui.graphics.Color(a.argb)
                            androidx.compose.foundation.layout.Box(
                                Modifier.size(if (s.accent == a) 34.dp else 28.dp)
                                    .clip(androidx.compose.foundation.shape.CircleShape)
                                    .background(c)
                                    .clickable { vm.prefs.update { it.copy(accent = a) } },
                            )
                        }
                    }
                    SwitchRow("Zwevend robot-icoontje", "Over andere apps; tik om te praten", s.floating) { onFloatingToggle(it) }
                    Text("Slaapmodus na: " + if (s.sleepAfterSec == 0) "nooit" else "${s.sleepAfterSec} s", Modifier.padding(top = 8.dp))
                    Slider(s.sleepAfterSec.toFloat(), { v -> vm.prefs.update { it.copy(sleepAfterSec = (v / 15).toInt() * 15) } }, valueRange = 0f..600f)
                }
            }
            item {
                Section("Meer") {
                    NavRow("AI-instellingen", "Kies offline, Claude of een lokaal model") { onOpen("ai") }
                    NavRow("Geheugen", "Bekijk, wijzig en wis wat DeskBuddy onthoudt") { onOpen("memory") }
                    NavRow("Gespreksgeschiedenis", null) { onOpen("history") }
                    NavRow("Pc-dashboard", "CPU, RAM, temperatuur en snelknoppen") { onOpen("dashboard") }
                }
            }
            item {
                Section("Updates") {
                    SwitchRow("Automatisch op updates controleren", null, s.autoUpdate) { v -> vm.prefs.update { it.copy(autoUpdate = v) } }
                    OutlinedButton(onClick = onCheckUpdate) { Text("Nu controleren") }
                    Text("DeskBuddy ${BuildConfig.VERSION_NAME}", Modifier.padding(top = 8.dp), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            item { VSpace(24) }
        }
    }

    draft?.let { d ->
        var hosts by remember(d) { mutableStateOf(d.hosts) }
        var port by remember(d) { mutableStateOf(d.port) }
        var code by remember(d) { mutableStateOf(d.code) }
        AlertDialog(
            onDismissRequest = { draft = null },
            title = { Text(d.name?.let { "Koppel met $it" } ?: "Handmatig verbinden") },
            text = {
                Column {
                    Text("Vul de 6-cijferige koppelcode in die in het DeskBuddy Agent-venster op je pc staat.",
                        style = MaterialTheme.typography.bodySmall)
                    if (d.name == null) {
                        OutlinedTextField(hosts, { hosts = it }, label = { Text("IP-adres van de pc") }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri))
                        OutlinedTextField(port, { port = it.filter(Char::isDigit) }, label = { Text("Poort") }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
                    }
                    OutlinedTextField(code, { code = it.filter(Char::isDigit).take(6) }, label = { Text("Koppelcode") }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
                    pairError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
            },
            confirmButton = {
                Button(enabled = !pairing && code.length == 6 && hosts.isNotBlank(), onClick = {
                    doPair(PairRequest(hosts.split(",").map { it.trim() }.filter { it.isNotEmpty() }, port.toIntOrNull() ?: 47811,
                        code, d.fp, d.name, null))
                }) { Text(if (pairing) "Koppelen…" else "Koppelen") }
            },
            dismissButton = { TextButton(onClick = { draft = null }) { Text("Annuleren") } },
        )
    }
}

@Composable
fun SwitchRow(title: String, subtitle: String?, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().clickable { onChange(!checked) }.padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title)
            subtitle?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
        Switch(checked, onChange)
    }
}

@Composable
fun NavRow(title: String, subtitle: String?, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.Medium)
            subtitle?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, Modifier.size(20.dp))
    }
}
