package com.deskbuddy.app.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.foundation.layout.offset
import androidx.compose.ui.layout.boundsInParent
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.deskbuddy.app.BuddyViewModel
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.ui.robot.RobotFace
import com.deskbuddy.app.voice.ListenMode
import kotlinx.coroutines.delay

/**
 * Minimalistisch hoofdscherm: effen achtergrond, groot gezicht, één regel tekst en een rustige invoerbalk.
 */
@Composable
fun MainScreen(vm: BuddyViewModel, dark: Boolean, onSettings: () -> Unit, onHistory: () -> Unit, onDashboard: () -> Unit) {
    val settings by vm.prefs.settings.collectAsState()
    if (settings.liveVoice) VoiceFaceScreen(vm, dark, onSettings)
    else ClassicMainScreen(vm, dark, onSettings)
}

/**
 * Stemmodus: de tablet is alleen het gezicht, de microfoon en de luidspreker.
 * Zwart scherm met het robotgezicht; tik op het gezicht = dempen / onderbreken.
 */
@Composable
private fun VoiceFaceScreen(vm: BuddyViewModel, dark: Boolean, onSettings: () -> Unit) {
    val expression by vm.expression.collectAsState()
    val playing by vm.live.playing.collectAsState()
    val outLevel by vm.live.outLevel.collectAsState()
    val micLevel by vm.live.micLevel.collectAsState()
    val vState by vm.voiceState.collectAsState()
    val vMsg by vm.voiceMsg.collectAsState()
    val isMuted by vm.muted.collectAsState()
    val confirm by vm.confirm.collectAsState()
    val conn by vm.connection.state.collectAsState()
    val pcName by vm.connection.pcName.collectAsState()
    val settings by vm.prefs.settings.collectAsState()
    val accent by animateColorAsState(Color(settings.accent.argb), tween(400), label = "accent")
    val dim = Color(0xFF6B7280)
    val card by vm.card.collectAsState()
    var cardBounds by remember { mutableStateOf<androidx.compose.ui.geometry.Rect?>(null) }
    // Kaartje erbij: gezicht schuift opzij (liggend) of omhoog (staand).
    val split by animateFloatAsState(if (card != null) 1f else 0f, spring(dampingRatio = 0.8f, stiffness = 260f), label = "split")

    val status = when {
        conn != ConnState.CONNECTED -> connLabel(conn, pcName)
        !vm.micPermission -> "Geef DeskBuddy toegang tot de microfoon"
        vState == "error" -> vMsg.ifBlank { "Stemgesprek werkt niet" }
        vState == "connecting" || vState == "off" -> vMsg.ifBlank { "Verbinden…" }
        isMuted -> "Gedempt — tik op mij om te praten"
        else -> ""
    }

    BoxWithConstraints(Modifier.fillMaxSize().background(Color.Black)) {
        val landscape = maxWidth > maxHeight
        val faceMod = Modifier
            .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null) {
                if (conn == ConnState.OFFLINE) vm.connection.reconnectNow()
                else if (conn == ConnState.UNPAIRED || conn == ConnState.CERT_CHANGED || conn == ConnState.NO_PC) onSettings()
                else vm.faceTapped()
            }
        val big = card?.big ?: false
        val cardFrac = if (big) 0.6f else 0.48f
        val faceW = if (landscape) maxWidth * (1f - cardFrac * split) else maxWidth
        val faceH = if (landscape) maxHeight else maxHeight * (1f - (if (big) 0.6f else 0.5f) * split)
        RobotFace(
            expression = expression, speaking = playing, micLevel = if (playing) outLevel else micLevel, wordPulse = 0,
            style = settings.face, dark = true, accent = accent, background = Color.Black,
            modifier = faceMod.size(faceW, faceH).statusBarsPadding().navigationBarsPadding().padding(16.dp),
        )
        val shownCard = card
        if (shownCard != null || split > 0.01f) {
            val cardMod = if (landscape)
                Modifier.align(Alignment.CenterEnd).width(maxWidth * cardFrac).heightIn(max = maxHeight - 40.dp)
                    .padding(end = 64.dp, start = 40.dp)
            else Modifier.align(Alignment.BottomCenter).fillMaxWidth().heightIn(max = maxHeight * 0.62f)
                .padding(start = 56.dp, end = 56.dp, bottom = 40.dp)
            var lastCard by remember { mutableStateOf<com.deskbuddy.app.ui.robot.InfoCard?>(null) }
            if (shownCard != null) lastCard = shownCard
            lastCard?.let { c ->
                com.deskbuddy.app.ui.robot.PixelCard(
                    c, accent,
                    cardMod.onGloballyPositioned { cardBounds = it.boundsInParent() }
                        .graphicsLayer { alpha = split; scaleX = 0.85f + 0.15f * split; scaleY = 0.85f + 0.15f * split }
                        .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null) { vm.dismissCard() },
                )
            }
        }
        // ---- Handen: rusten onder het gezicht en pakken het kaartje vast ----
        val density = androidx.compose.ui.platform.LocalDensity.current
        val handSize = if (big) 76.dp else 60.dp
        val hs = with(density) { handSize.toPx() }
        val wPx = with(density) { maxWidth.toPx() }
        val hPx = with(density) { maxHeight.toPx() }
        val fw = with(density) { faceW.toPx() }
        val fh = with(density) { faceH.toPx() }
        val inf = rememberInfiniteTransition(label = "hands")
        val bob by inf.animateFloat(0f, (2 * Math.PI).toFloat(), infiniteRepeatable(tween(2600)), label = "bob")
        val talkBob = if (playing) outLevel * hs * 0.15f else 0f
        val b = cardBounds
        for (side in listOf(-1, 1)) {
            val restX = fw / 2f + side * fw * 0.3f - hs / 2f
            val restY = minOf(fh * 0.86f, hPx - hs * 1.1f) + kotlin.math.sin(bob + side) * hs * 0.06f - talkBob
            val holdX = if (b == null) restX else (if (side < 0) b.left - hs * 0.55f else b.right - hs * 0.45f)
            val holdY = if (b == null) restY else b.center.y - hs / 2f + kotlin.math.sin(bob * 2 + side) * hs * 0.04f
            val x = restX + (holdX - restX) * split
            val y = restY + (holdY - restY) * split
            com.deskbuddy.app.ui.robot.PixelHand(
                accent, mirror = side > 0,
                Modifier.offset { androidx.compose.ui.unit.IntOffset(x.toInt().coerceIn(0, (wPx - hs).toInt()), y.toInt()) }
                    .size(handSize).graphicsLayer { rotationZ = side * (8f - 18f * split) },
            )
        }
        IconButton(onClick = onSettings, modifier = Modifier.align(Alignment.TopEnd).statusBarsPadding().padding(6.dp)) {
            Icon(Icons.Outlined.Settings, "Instellingen", tint = dim.copy(alpha = 0.45f))
        }
        UpdateChip(Modifier.align(Alignment.TopStart).statusBarsPadding().padding(12.dp), accent)
        val watching by vm.watching.collectAsState()
        AnimatedVisibility(watching && conn == ConnState.CONNECTED, enter = fadeIn(), exit = fadeOut(),
            modifier = Modifier.align(Alignment.TopCenter).statusBarsPadding().padding(top = 14.dp)) {
            val blink = rememberInfiniteTransition(label = "watch")
            val a by blink.animateFloat(0.35f, 1f, infiniteRepeatable(tween(700), RepeatMode.Reverse), label = "watchDot")
            Row(verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.background(accent.copy(alpha = 0.15f), RoundedCornerShape(50)).padding(horizontal = 12.dp, vertical = 5.dp)) {
                Box(Modifier.size(8.dp).graphicsLayer { alpha = a }.background(Color(0xFFEF4444), CircleShape))
                Text("  Kijkt mee met je scherm", color = accent, style = MaterialTheme.typography.labelLarge)
            }
        }
        Column(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().padding(bottom = 18.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            AnimatedVisibility(confirm != null, enter = fadeIn(), exit = fadeOut()) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(horizontal = 32.dp)) {
                    Text(confirm?.question ?: "", textAlign = TextAlign.Center, color = Color.White, fontSize = 18.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(32.dp), modifier = Modifier.padding(top = 6.dp)) {
                        TextButton(onClick = { vm.answerConfirm(false) }) { Text("Nee", color = dim, fontSize = 18.sp) }
                        TextButton(onClick = { vm.answerConfirm(true) }) { Text("Ja", color = accent, fontSize = 18.sp, fontWeight = FontWeight.SemiBold) }
                    }
                }
            }
            AnimatedVisibility(status.isNotEmpty() && confirm == null, enter = fadeIn(), exit = fadeOut()) {
                Text(status, color = dim, style = MaterialTheme.typography.labelLarge, textAlign = TextAlign.Center,
                    modifier = Modifier.padding(horizontal = 32.dp))
            }
        }
    }
}

@Composable
private fun ClassicMainScreen(vm: BuddyViewModel, dark: Boolean, onSettings: () -> Unit) {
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
    var input by remember { mutableStateOf("") }
    var showImage by remember { mutableStateOf(false) }

    val bg = MaterialTheme.colorScheme.background
    val fg = MaterialTheme.colorScheme.onBackground
    val muted = MaterialTheme.colorScheme.onSurfaceVariant
    val accent by animateColorAsState(Color(settings.accent.argb), tween(400), label = "accent")
    val listening = mode == ListenMode.COMMAND

    Box(Modifier.fillMaxSize().background(bg)) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding()) {
            // ---- Bovenaan: alleen status en instellingen ----
            Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 8.dp, top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Row(
                    Modifier.clip(RoundedCornerShape(50))
                        .clickable { if (conn == ConnState.OFFLINE) vm.connection.reconnectNow() else onSettings() }
                        .padding(vertical = 6.dp, horizontal = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    StatusDot(conn, size = 7)
                    Spacer(Modifier.width(8.dp))
                    Text(connLabel(conn, pcName), style = MaterialTheme.typography.labelLarge, color = muted,
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Spacer(Modifier.weight(1f))
                UpdateChip(Modifier.padding(end = 4.dp), accent)
                IconButton(onClick = onSettings) { Icon(Icons.Outlined.Settings, "Instellingen", tint = muted) }
            }

            // ---- Gezicht ----
            Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                RobotFace(
                    expression = expression, speaking = speaking, micLevel = level, wordPulse = pulse,
                    style = settings.face, dark = dark, accent = accent, background = bg,
                    modifier = Modifier.fillMaxSize().padding(horizontal = 24.dp)
                        .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null) { vm.faceTapped() },
                )
            }

            // ---- Eén regel tekst ----
            val shown = if (listening) partial.ifBlank { "…" } else bubble
            var reveal by remember { mutableIntStateOf(0) }
            LaunchedEffect(shown, listening) {
                if (listening || shown.length < 3) { reveal = shown.length; return@LaunchedEffect }
                for (i in 0..shown.length) { reveal = i; delay(12) }
            }
            Text(
                shown.take(reveal.coerceAtMost(shown.length)),
                Modifier.fillMaxWidth().padding(horizontal = 32.dp).heightIn(min = 48.dp),
                textAlign = TextAlign.Center, fontSize = 18.sp, lineHeight = 26.sp,
                color = if (listening) accent else fg.copy(alpha = 0.88f),
                maxLines = 4, overflow = TextOverflow.Ellipsis,
            )

            // ---- Wat er gebeurt (klein, één regel) ----
            val current = running.lastOrNull()
            AnimatedVisibility(current != null, enter = fadeIn(), exit = fadeOut()) {
                val mark = when { current == null -> ""; !current.done -> "…"; current.ok == true -> "✓"; else -> "✕" }
                Text("$mark  ${current?.label ?: ""}", Modifier.fillMaxWidth().padding(top = 6.dp), textAlign = TextAlign.Center,
                    style = MaterialTheme.typography.labelMedium, color = muted)
            }

            // ---- Screenshot (klein) ----
            val bmp = rememberB64Image(image)
            if (bmp != null) {
                Box(Modifier.fillMaxWidth().padding(top = 10.dp), contentAlignment = Alignment.Center) {
                    Image(bmp, "Screenshot", Modifier.size(120.dp, 72.dp).clip(RoundedCornerShape(10.dp)).clickable { showImage = true },
                        contentScale = ContentScale.Crop)
                }
            }

            // ---- Bevestigen ----
            AnimatedVisibility(confirm != null, enter = fadeIn(), exit = fadeOut()) {
                Column(Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(confirm?.question ?: "", textAlign = TextAlign.Center, color = fg)
                    Row(horizontalArrangement = Arrangement.spacedBy(24.dp), modifier = Modifier.padding(top = 4.dp)) {
                        TextButton(onClick = { vm.answerConfirm(false) }) { Text("Nee", color = muted) }
                        TextButton(onClick = { vm.answerConfirm(true) }) { Text("Ja", color = accent, fontWeight = FontWeight.SemiBold) }
                    }
                }
            }

            // ---- Invoer ----
            Row(
                Modifier.fillMaxWidth().padding(start = 20.dp, end = 14.dp, top = 10.dp, bottom = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier.weight(1f).clip(RoundedCornerShape(50))
                        .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f))
                        .padding(horizontal = 18.dp, vertical = 13.dp),
                    contentAlignment = Alignment.CenterStart,
                ) {
                    if (input.isEmpty()) Text("Typ iets…", color = muted.copy(alpha = 0.6f))
                    BasicTextField(
                        value = input, onValueChange = { input = it }, singleLine = true,
                        textStyle = MaterialTheme.typography.bodyLarge.copy(color = fg),
                        cursorBrush = SolidColor(accent),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                        keyboardActions = KeyboardActions(onSend = { if (input.isNotBlank()) { vm.submit(input); input = "" } }),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                Spacer(Modifier.width(10.dp))
                if (input.isNotBlank()) {
                    RoundButton(accent, filled = true, onClick = { vm.submit(input); input = "" }) {
                        Icon(Icons.AutoMirrored.Filled.Send, "Versturen", tint = bg, modifier = Modifier.size(22.dp))
                    }
                } else {
                    MicButton(listening = listening, active = speaking || busy, level = level, accent = accent, bg = bg) { vm.micPressed() }
                }
            }
        }

        if (showImage) {
            Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.92f)).clickable { showImage = false },
                contentAlignment = Alignment.Center) {
                rememberB64Image(image)?.let { Image(it, "Screenshot", Modifier.fillMaxWidth().padding(12.dp), contentScale = ContentScale.Fit) }
            }
        }
    }
}

@Composable
private fun RoundButton(accent: Color, filled: Boolean, onClick: () -> Unit, content: @Composable () -> Unit) {
    Box(
        Modifier.size(52.dp).clip(CircleShape)
            .then(if (filled) Modifier.background(accent) else Modifier.border(1.5.dp, accent, CircleShape))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { content() }
}

@Composable
fun MicButton(
    listening: Boolean, active: Boolean, level: Float,
    accent: Color = MaterialTheme.colorScheme.primary, bg: Color = MaterialTheme.colorScheme.background,
    onClick: () -> Unit,
) {
    val inf = rememberInfiniteTransition(label = "mic")
    val pulse by inf.animateFloat(1f, 1.12f, infiniteRepeatable(tween(700), RepeatMode.Reverse), label = "p")
    Box(Modifier.size(56.dp), contentAlignment = Alignment.Center) {
        Box(Modifier.scale(if (listening) pulse + level * 0.15f else 1f)) {
            RoundButton(accent, filled = listening || active, onClick = onClick) {
                Icon(
                    if (active && !listening) Icons.Filled.Stop else Icons.Filled.Mic,
                    if (active) "Stop" else "Praat met DeskBuddy",
                    tint = if (listening || active) bg else accent, modifier = Modifier.size(24.dp),
                )
            }
        }
    }
}

@Composable
fun EmptyHint(text: String) {
    Text(text, Modifier.fillMaxWidth().padding(24.dp), textAlign = TextAlign.Center, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
fun VSpace(h: Int) = Spacer(Modifier.height(h.dp))
