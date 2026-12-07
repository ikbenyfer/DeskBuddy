@file:OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)

package com.deskbuddy.app.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.deskbuddy.app.BuddyViewModel
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.ui.AuroraBackground
import com.deskbuddy.app.ui.Bad
import com.deskbuddy.app.ui.Cyan
import com.deskbuddy.app.ui.NeonBlue
import com.deskbuddy.app.ui.Ok
import com.deskbuddy.app.ui.RobotHalo
import com.deskbuddy.app.ui.Violet
import com.deskbuddy.app.ui.Warn
import com.deskbuddy.app.ui.moodColor
import com.deskbuddy.app.ui.robot.Expression
import com.deskbuddy.app.ui.robot.RobotFace
import com.deskbuddy.app.voice.ListenMode
import kotlinx.coroutines.delay

private val DEFAULT_SUGGESTIONS = listOf(
    "Ik wil gamen", "Hoeveel RAM gebruik ik?", "Maak een screenshot", "Zet het volume op 30",
    "Open Spotify", "Wat voor weer is het?", "Alles minimaliseren", "Vergrendel de pc",
)

/** Glazen kaart: halfdoorzichtig met een zachte verlooprand. */
@Composable
fun Glass(
    modifier: Modifier = Modifier,
    dark: Boolean = true,
    accent: Color = Cyan,
    radius: Int = 22,
    content: @Composable () -> Unit,
) {
    val shape = RoundedCornerShape(radius.dp)
    Box(
        modifier
            .clip(shape)
            .background(if (dark) Color(0xCC0D1528) else Color(0xE6FFFFFF))
            .border(1.dp, Brush.linearGradient(listOf(accent.copy(alpha = 0.55f), Color.Transparent, accent.copy(alpha = 0.25f))), shape),
    ) { content() }
}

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
    val latency by vm.connection.latencyMs.collectAsState()
    val settings by vm.prefs.settings.collectAsState()
    val memory by vm.memory.memory.collectAsState()
    var input by remember { mutableStateOf("") }
    var showImage by remember { mutableStateOf(false) }

    val listening = mode == ListenMode.COMMAND
    val accent = moodColor(expression, conn, listening)
    val accentAnim by animateColorAsState(accent, tween(700), label = "acc")
    val onSurf = MaterialTheme.colorScheme.onSurface
    val muted = MaterialTheme.colorScheme.onSurfaceVariant

    Box(Modifier.fillMaxSize()) {
        AuroraBackground(accent, dark)
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding()) {
            // ---------- Bovenbalk ----------
            Row(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Glass(
                    Modifier.clickable { if (conn == ConnState.OFFLINE) vm.connection.reconnectNow() else onSettings() },
                    dark, if (conn == ConnState.CONNECTED) Ok else Warn, radius = 50,
                ) {
                    Row(Modifier.padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        StatusDot(conn)
                        Spacer(Modifier.width(8.dp))
                        Column {
                            Text(connLabel(conn, pcName), style = MaterialTheme.typography.labelLarge, maxLines = 1,
                                overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 170.dp))
                            if (conn == ConnState.CONNECTED && latency != null) {
                                Text("${latency} ms · versleuteld", style = MaterialTheme.typography.labelSmall, color = muted)
                            } else if (conn == ConnState.OFFLINE) {
                                Text("tik om opnieuw te proberen", style = MaterialTheme.typography.labelSmall, color = muted)
                            } else if (conn == ConnState.CERT_CHANGED || conn == ConnState.UNPAIRED) {
                                Text("tik om te koppelen", style = MaterialTheme.typography.labelSmall, color = Warn)
                            }
                        }
                    }
                }
                Spacer(Modifier.weight(1f))
                RoundIcon(dark, accentAnim, onDashboard) { Icon(Icons.Filled.Dashboard, "Pc-dashboard", tint = onSurf) }
                Spacer(Modifier.width(8.dp))
                RoundIcon(dark, accentAnim, onHistory) { Icon(Icons.Filled.History, "Geschiedenis", tint = onSurf) }
            }

            // ---------- Naam + status ----------
            Column(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                    memory.buddyName, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, letterSpacing = 1.sp,
                    style = TextStyle(brush = Brush.horizontalGradient(listOf(Cyan, accentAnim, NeonBlue))),
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(6.dp).background(accentAnim, CircleShape))
                    Spacer(Modifier.width(6.dp))
                    Text(
                        when {
                            listening -> "Ik luister…"
                            speaking -> "Aan het praten"
                            busy -> "Bezig op ${pcName.ifBlank { "je pc" }}"
                            else -> expression.label
                        },
                        style = MaterialTheme.typography.labelMedium, color = muted,
                    )
                }
            }

            // ---------- Robot ----------
            Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                RobotHalo(
                    accentAnim,
                    spinning = busy || listening || expression == Expression.THINKING || expression == Expression.WORKING,
                    level = if (listening) level else 0f,
                )
                RobotFace(
                    expression = expression, speaking = speaking, micLevel = level, wordPulse = pulse,
                    style = settings.face, dark = dark,
                    modifier = Modifier.fillMaxSize().padding(horizontal = 18.dp, vertical = 10.dp)
                        .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null) { vm.faceTapped() },
                )
            }

            // ---------- Lopende acties ----------
            AnimatedVisibility(running.isNotEmpty(), enter = expandVertically() + fadeIn(), exit = shrinkVertically() + fadeOut()) {
                LazyRow(
                    Modifier.fillMaxWidth(), contentPadding = PaddingValues(horizontal = 16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(running, key = { it.id }) { a ->
                        val col = when { !a.done -> accentAnim; a.ok == true -> Ok; else -> Bad }
                        Glass(dark = dark, accent = col, radius = 50) {
                            Row(Modifier.padding(horizontal = 12.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                                when {
                                    !a.done -> CircularProgressIndicator(Modifier.size(13.dp), color = col, strokeWidth = 2.dp)
                                    a.ok == true -> Icon(Icons.Filled.Check, null, Modifier.size(15.dp), tint = Ok)
                                    else -> Icon(Icons.Filled.Close, null, Modifier.size(15.dp), tint = Bad)
                                }
                                Spacer(Modifier.width(7.dp))
                                Text(a.label, style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }

            // ---------- Tekstballon (met typemachine-effect) ----------
            val shown = if (listening) partial.ifBlank { "Ik luister…" } else bubble
            var reveal by remember { mutableIntStateOf(0) }
            LaunchedEffect(shown, listening) {
                if (listening || shown.length < 3) { reveal = shown.length; return@LaunchedEffect }
                val start = if (reveal > shown.length) 0 else minOf(reveal, shown.length)
                for (i in start..shown.length) { reveal = i; delay(14) }
            }
            Glass(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp).heightIn(min = 62.dp), dark, accentAnim) {
                Row(Modifier.padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (speaking) {
                        Icon(Icons.AutoMirrored.Filled.VolumeUp, null, Modifier.size(18.dp), tint = accentAnim)
                        Spacer(Modifier.width(10.dp))
                    }
                    if (listening) {
                        LevelBars(level, accentAnim)
                        Spacer(Modifier.width(10.dp))
                    }
                    Text(
                        shown.take(reveal.coerceAtMost(shown.length)), Modifier.weight(1f),
                        style = MaterialTheme.typography.bodyLarge.copy(lineHeight = 22.sp),
                        color = if (listening) accentAnim else onSurf,
                        maxLines = 6, overflow = TextOverflow.Ellipsis,
                    )
                    val bmp = rememberB64Image(image)
                    if (bmp != null) {
                        Spacer(Modifier.width(10.dp))
                        Image(bmp, "Screenshot", Modifier.size(72.dp, 44.dp).clip(RoundedCornerShape(10.dp))
                            .border(1.dp, accentAnim.copy(alpha = 0.6f), RoundedCornerShape(10.dp)).clickable { showImage = true },
                            contentScale = ContentScale.Crop)
                    }
                }
            }

            // ---------- Bevestiging ----------
            AnimatedVisibility(confirm != null, enter = slideInVertically { it } + fadeIn(), exit = slideOutVertically { it } + fadeOut()) {
                val c = confirm
                Glass(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp), dark, Warn) {
                    Column(Modifier.padding(16.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Filled.Warning, null, tint = Warn, modifier = Modifier.size(20.dp))
                            Spacer(Modifier.width(8.dp))
                            Text("Even checken", fontWeight = FontWeight.Bold, color = Warn)
                        }
                        Text(c?.question ?: "", Modifier.padding(vertical = 8.dp), color = onSurf)
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            PillButton("Ja, doe maar", Brush.horizontalGradient(listOf(Ok, Color(0xFF10B981))), Color(0xFF04140D),
                                Modifier.weight(1f)) { vm.answerConfirm(true) }
                            PillButton("Nee, niet doen", SolidColor(if (dark) Color(0xFF1B2540) else Color(0xFFE2E8F0)), onSurf,
                                Modifier.weight(1f)) { vm.answerConfirm(false) }
                        }
                    }
                }
            }

            // ---------- Suggesties ----------
            val suggestions = remember(memory.commandCounts) {
                (memory.commandCounts.entries.sortedByDescending { it.value }.take(3).map { it.key.replaceFirstChar { c -> c.uppercase() } } +
                    DEFAULT_SUGGESTIONS).distinctBy { it.lowercase() }.take(9)
            }
            AnimatedVisibility(
                confirm == null && !listening && !busy && input.isBlank() && conn == ConnState.CONNECTED,
                enter = fadeIn() + expandVertically(), exit = fadeOut() + shrinkVertically(),
            ) {
                LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(suggestions) { s ->
                        Glass(Modifier.clickable { vm.submit(s) }, dark, accentAnim.copy(alpha = 0.6f), radius = 50) {
                            Text(s, Modifier.padding(horizontal = 14.dp, vertical = 8.dp), style = MaterialTheme.typography.labelLarge, color = onSurf)
                        }
                    }
                }
            }

            // ---------- Dock ----------
            Glass(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp), dark, accentAnim, radius = 34) {
                Row(Modifier.padding(start = 6.dp, end = 6.dp, top = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onSettings) { Icon(Icons.Filled.Settings, "Instellingen", tint = muted) }
                    Box(Modifier.weight(1f).padding(horizontal = 4.dp), contentAlignment = Alignment.CenterStart) {
                        if (input.isEmpty()) {
                            Text(if (conn == ConnState.CONNECTED) "Vraag of typ iets…" else "Typ een bericht…", color = muted.copy(alpha = 0.7f))
                        }
                        BasicTextField(
                            value = input, onValueChange = { input = it }, singleLine = true,
                            textStyle = MaterialTheme.typography.bodyLarge.copy(color = onSurf),
                            cursorBrush = SolidColor(accentAnim),
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                            keyboardActions = KeyboardActions(onSend = { if (input.isNotBlank()) { vm.submit(input); input = "" } }),
                            modifier = Modifier.fillMaxWidth().padding(vertical = 12.dp),
                        )
                    }
                    AnimatedVisibility(input.isNotBlank()) {
                        IconButton(onClick = { vm.submit(input); input = "" }) {
                            Icon(Icons.AutoMirrored.Filled.Send, "Versturen", tint = accentAnim)
                        }
                    }
                    MicButton(listening = listening, active = speaking || busy, level = level) { vm.micPressed() }
                }
            }
        }

        if (showImage) {
            val bmp = rememberB64Image(image)
            Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.9f)).clickable { showImage = false },
                contentAlignment = Alignment.Center) {
                if (bmp != null) Image(bmp, "Screenshot", Modifier.fillMaxWidth().padding(12.dp).clip(RoundedCornerShape(12.dp)),
                    contentScale = ContentScale.Fit)
                Text("Tik om te sluiten", Modifier.align(Alignment.BottomCenter).padding(28.dp), color = Color.White.copy(alpha = 0.8f))
            }
        }
    }
}

@Composable
private fun RoundIcon(dark: Boolean, accent: Color, onClick: () -> Unit, icon: @Composable () -> Unit) {
    Glass(Modifier.size(44.dp).clickable(onClick = onClick), dark, accent.copy(alpha = 0.5f), radius = 50) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { icon() }
    }
}

@Composable
private fun PillButton(text: String, bg: Brush, fg: Color, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Box(
        modifier.clip(RoundedCornerShape(50)).background(bg).clickable(onClick = onClick).padding(vertical = 12.dp),
        contentAlignment = Alignment.Center,
    ) { Text(text, color = fg, fontWeight = FontWeight.SemiBold) }
}

/** Kleine geluidsniveau-balkjes tijdens het luisteren. */
@Composable
fun LevelBars(level: Float, color: Color) {
    val inf = rememberInfiniteTransition(label = "bars")
    val t by inf.animateFloat(0f, 6.28f, infiniteRepeatable(tween(900, easing = LinearEasing)), label = "t")
    Canvas(Modifier.size(26.dp, 20.dp)) {
        val n = 4
        val gap = size.width / (n * 2f)
        for (i in 0 until n) {
            val wobble = 0.35f + 0.25f * kotlin.math.sin(t + i * 1.3f)
            val h = size.height * (0.2f + (wobble + level * 0.9f).coerceIn(0f, 0.8f))
            val x = gap + i * gap * 2
            drawLine(color, Offset(x, size.height / 2 - h / 2), Offset(x, size.height / 2 + h / 2), strokeWidth = gap * 1.1f, cap = StrokeCap.Round)
        }
    }
}

@Composable
fun MicButton(listening: Boolean, active: Boolean, level: Float, onClick: () -> Unit) {
    val inf = rememberInfiniteTransition(label = "mic")
    val ring by inf.animateFloat(1f, 1.45f, infiniteRepeatable(tween(1100), RepeatMode.Restart), label = "ring")
    val ringAlpha by inf.animateFloat(0.45f, 0f, infiniteRepeatable(tween(1100), RepeatMode.Restart), label = "ra")
    val colors = when {
        listening -> listOf(NeonBlue, Violet)
        active -> listOf(Bad, Color(0xFFE11D48))
        else -> listOf(Cyan, NeonBlue)
    }
    Box(contentAlignment = Alignment.Center, modifier = Modifier.size(62.dp)) {
        if (listening || active) {
            Box(Modifier.size(52.dp).scale(ring + level * 0.3f).background(colors[0].copy(alpha = ringAlpha), CircleShape))
        }
        Box(
            Modifier.size(52.dp).clip(CircleShape).background(Brush.linearGradient(colors)).clickable(onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                if (active && !listening) Icons.Filled.Stop else Icons.Filled.Mic,
                if (active) "Stop" else "Praat met DeskBuddy", Modifier.size(26.dp), tint = Color.White,
            )
        }
    }
}

@Composable
fun EmptyHint(text: String) {
    Text(text, Modifier.fillMaxWidth().padding(24.dp), textAlign = TextAlign.Center, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
fun VSpace(h: Int) = Spacer(Modifier.height(h.dp))
