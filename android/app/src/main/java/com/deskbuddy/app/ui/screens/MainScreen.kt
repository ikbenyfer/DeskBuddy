package com.deskbuddy.app.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.deskbuddy.app.BuddyViewModel
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.ui.Bad
import com.deskbuddy.app.ui.Cyan
import com.deskbuddy.app.ui.Ok
import com.deskbuddy.app.ui.robot.RobotFace
import com.deskbuddy.app.voice.ListenMode

@Composable
fun MainScreen(vm: BuddyViewModel, dark: Boolean, onSettings: () -> Unit, onHistory: () -> Unit, onDashboard: () -> Unit) {
    val expression by vm.expression.collectAsState()
    val speaking by vm.speaker.speaking.collectAsState()
    val level by vm.voice.level.collectAsState()
    val mode by vm.voice.mode.collectAsState()
    val partial by vm.voice.partial.collectAsState()
    val pulse by vm.pulse.collectAsState()
    val bubble by vm.bubble.collectAsState()
    val busy by vm.busy.collectAsState()
    val confirm by vm.confirm.collectAsState()
    val running by vm.running.collectAsState()
    val image by vm.image.collectAsState()
    val conn by vm.connection.state.collectAsState()
    val pcName by vm.connection.pcName.collectAsState()
    val settings by vm.prefs.settings.collectAsState()
    val memory by vm.memory.memory.collectAsState()
    var input by remember { mutableStateOf("") }
    var showImage by remember { mutableStateOf(false) }

    val bg = if (dark) Brush.verticalGradient(listOf(Color(0xFF0A1226), Color(0xFF060A14)))
    else Brush.verticalGradient(listOf(Color(0xFFF4F8FD), Color(0xFFE3ECF7)))

    Box(Modifier.fillMaxSize().background(bg)) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding()) {
            // ---------- Bovenbalk ----------
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                Surface(
                    shape = RoundedCornerShape(50), color = MaterialTheme.colorScheme.surface.copy(alpha = 0.8f),
                    modifier = Modifier.clickable { if (conn == ConnState.OFFLINE) vm.connection.reconnectNow() else onSettings() },
                ) {
                    Row(Modifier.padding(horizontal = 12.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                        StatusDot(conn)
                        Spacer(Modifier.width(8.dp))
                        Text(connLabel(conn, pcName), style = MaterialTheme.typography.labelLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                Spacer(Modifier.weight(1f))
                Text(memory.buddyName, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.weight(1f))
                IconButton(onClick = onDashboard) { Icon(Icons.Filled.Dashboard, "Pc-dashboard") }
                IconButton(onClick = onHistory) { Icon(Icons.Filled.History, "Geschiedenis") }
            }

            // ---------- Robot ----------
            Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                RobotFace(
                    expression = expression, speaking = speaking, micLevel = level, wordPulse = pulse,
                    style = settings.face, dark = dark,
                    modifier = Modifier.fillMaxSize().padding(8.dp)
                        .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null) { vm.faceTapped() },
                )
                Text(expression.label, Modifier.align(Alignment.BottomCenter).padding(bottom = 4.dp),
                    style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.6f))
            }

            // ---------- Lopende acties ----------
            AnimatedVisibility(running.isNotEmpty()) {
                LazyRow(Modifier.fillMaxWidth().padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(running, key = { it.id }) { a ->
                        Surface(shape = RoundedCornerShape(50), color = MaterialTheme.colorScheme.surfaceVariant) {
                            Row(Modifier.padding(horizontal = 10.dp, vertical = 5.dp), verticalAlignment = Alignment.CenterVertically) {
                                when {
                                    !a.done -> CircularProgressIndicator(Modifier.size(12.dp), strokeWidth = 2.dp)
                                    a.ok == true -> Icon(Icons.Filled.Check, null, Modifier.size(14.dp), tint = Ok)
                                    else -> Icon(Icons.Filled.Close, null, Modifier.size(14.dp), tint = Bad)
                                }
                                Spacer(Modifier.width(6.dp))
                                Text(a.label, style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }

            // ---------- Tekstballon ----------
            val shown = if (mode == ListenMode.COMMAND) (partial.ifBlank { "Ik luister…" }) else bubble
            Surface(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp).heightIn(min = 56.dp),
                shape = RoundedCornerShape(20.dp), color = MaterialTheme.colorScheme.surface.copy(alpha = 0.9f), tonalElevation = 2.dp,
            ) {
                Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        shown, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge,
                        color = if (mode == ListenMode.COMMAND) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                        maxLines = 5, overflow = TextOverflow.Ellipsis,
                    )
                    val bmp = rememberB64Image(image)
                    if (bmp != null) {
                        Spacer(Modifier.width(8.dp))
                        Image(bmp, "Screenshot", Modifier.size(64.dp, 40.dp).clip(RoundedCornerShape(8.dp)).clickable { showImage = true },
                            contentScale = ContentScale.Crop)
                    }
                }
            }

            // ---------- Bevestiging ----------
            AnimatedVisibility(confirm != null, enter = slideInVertically { it } + fadeIn(), exit = slideOutVertically { it } + fadeOut()) {
                val c = confirm
                Surface(
                    Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp)
                        .border(1.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(20.dp)),
                    shape = RoundedCornerShape(20.dp), color = MaterialTheme.colorScheme.surfaceVariant,
                ) {
                    Column(Modifier.padding(14.dp)) {
                        Text("⚠ Bevestiging nodig", fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                        Text(c?.question ?: "", Modifier.padding(vertical = 6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Button(onClick = { vm.answerConfirm(true) }, modifier = Modifier.weight(1f)) { Text("Ja, doe maar") }
                            OutlinedButton(onClick = { vm.answerConfirm(false) }, modifier = Modifier.weight(1f)) { Text("Nee") }
                        }
                    }
                }
            }

            // ---------- Onderbalk ----------
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onSettings) { Icon(Icons.Filled.Settings, "Instellingen") }
                TextField(
                    value = input, onValueChange = { input = it },
                    modifier = Modifier.weight(1f).clip(RoundedCornerShape(26.dp)),
                    placeholder = { Text("Typ een opdracht…") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                    keyboardActions = KeyboardActions(onSend = { vm.submit(input); input = "" }),
                    trailingIcon = {
                        if (input.isNotBlank()) IconButton(onClick = { vm.submit(input); input = "" }) {
                            Icon(Icons.AutoMirrored.Filled.Send, "Versturen", tint = MaterialTheme.colorScheme.primary)
                        }
                    },
                    colors = TextFieldDefaults.colors(
                        focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent,
                        focusedContainerColor = MaterialTheme.colorScheme.surface, unfocusedContainerColor = MaterialTheme.colorScheme.surface,
                    ),
                )
                Spacer(Modifier.width(10.dp))
                MicButton(listening = mode == ListenMode.COMMAND, active = speaking || busy, level = level) { vm.micPressed() }
            }
        }

        if (showImage) {
            val bmp = rememberB64Image(image)
            Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.85f)).clickable { showImage = false },
                contentAlignment = Alignment.Center) {
                if (bmp != null) Image(bmp, "Screenshot", Modifier.fillMaxWidth().padding(12.dp), contentScale = ContentScale.Fit)
                Text("Tik om te sluiten", Modifier.align(Alignment.BottomCenter).padding(24.dp), color = Color.White)
            }
        }
    }
}

@Composable
fun MicButton(listening: Boolean, active: Boolean, level: Float, onClick: () -> Unit) {
    val inf = rememberInfiniteTransition(label = "mic")
    val ring by inf.animateFloat(1f, 1.25f, infiniteRepeatable(tween(900), RepeatMode.Reverse), label = "ring")
    val color = when {
        listening -> Color(0xFF3B82F6)
        active -> Bad
        else -> Cyan
    }
    Box(contentAlignment = Alignment.Center, modifier = Modifier.size(68.dp)) {
        if (listening) {
            Box(Modifier.size(64.dp).scale(ring + level * 0.35f).background(color.copy(alpha = 0.25f), CircleShape))
        }
        Button(
            onClick = onClick, shape = CircleShape, modifier = Modifier.size(58.dp),
            colors = ButtonDefaults.buttonColors(containerColor = color, contentColor = Color(0xFF041018)),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(0.dp),
        ) {
            Icon(if (active && !listening) Icons.Filled.Stop else Icons.Filled.Mic,
                if (active) "Stop" else "Praat met DeskBuddy", Modifier.size(28.dp))
        }
    }
}

@Composable
fun EmptyHint(text: String) {
    Text(text, Modifier.fillMaxWidth().padding(24.dp), textAlign = TextAlign.Center, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
fun VSpace(h: Int) = Spacer(Modifier.height(h.dp))
