package com.deskbuddy.app.ui.robot

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.sp
import com.deskbuddy.app.data.FaceStyle
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin
import kotlin.random.Random

val HUES = listOf(
    Color(0xFF22D3EE), // cyaan
    Color(0xFF60A5FA), // blauw (luisteren)
    Color(0xFFF472B6), // roze
    Color(0xFFF87171), // rood
    Color(0xFF64748B), // grijs
    Color(0xFF34D399), // groen
)

private val VISOR = Color(0xFF050913)
val SCREEN_BG = Color(0xFF000000)

@Composable
fun RobotFace(
    expression: Expression,
    speaking: Boolean,
    micLevel: Float,
    wordPulse: Int,
    style: FaceStyle,
    dark: Boolean,
    modifier: Modifier = Modifier,
    accent: Color? = null,
    background: Color = VISOR,
) {
    val minimal = style == FaceStyle.MINIMAL
    val screen = style == FaceStyle.SCREEN
    val t = expression.target
    val sp = spring<Float>(dampingRatio = 0.62f, stiffness = Spring.StiffnessMediumLow)
    val eyeOpen by animateFloatAsState(t.eyeOpen, sp, label = "open")
    val eyeW by animateFloatAsState(t.eyeW, sp, label = "w")
    val eyeH by animateFloatAsState(t.eyeH, sp, label = "h")
    val lidAngle by animateFloatAsState(t.lidAngle, sp, label = "lid")
    val smileLids by animateFloatAsState(t.smileLids, sp, label = "smile")
    val mouthCurve by animateFloatAsState(if (speaking) maxOf(t.mouthCurve, 0.15f) else t.mouthCurve, sp, label = "curve")
    val mouthBase by animateFloatAsState(t.mouthOpen, sp, label = "mopen")
    val mouthW by animateFloatAsState(if (speaking) maxOf(t.mouthW, 0.75f) else t.mouthW, sp, label = "mw")
    val leftScale by animateFloatAsState(t.leftScale, sp, label = "ls")
    val rightScale by animateFloatAsState(t.rightScale, sp, label = "rs")
    val pupilSize by animateFloatAsState(t.pupilSize, sp, label = "ps")
    val level by animateFloatAsState(micLevel, tween(90), label = "lvl")
    val speakAmt by animateFloatAsState(if (speaking) 1f else 0f, tween(160), label = "speak")
    // Minimaal: één vaste accentkleur, alleen grijs als de pc offline is.
    val target = if (minimal && accent != null) (if (t.hue == 4) HUES[4] else accent) else HUES[t.hue.coerceIn(0, HUES.lastIndex)]
    val color by animateColorAsState(target, tween(450), label = "color")
    val lid = if (minimal) background else if (screen) SCREEN_BG else VISOR

    // Knipperen
    val blink = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(Random.nextLong(1800, 5200))
            blink.animateTo(1f, tween(70))
            blink.animateTo(0f, tween(110))
            if (Random.nextFloat() < 0.2f) {
                delay(120)
                blink.animateTo(1f, tween(60))
                blink.animateTo(0f, tween(100))
            }
        }
    }
    // Rondkijken (pupillen)
    val lookX = remember { Animatable(0f) }
    val lookY = remember { Animatable(0f) }
    LaunchedEffect(t.wander, expression) {
        if (!t.wander) {
            launch { lookX.animateTo(0f, spring(0.7f, Spring.StiffnessLow)) }
            lookY.animateTo(0f, spring(0.7f, Spring.StiffnessLow))
            return@LaunchedEffect
        }
        while (true) {
            val nx = if (Random.nextFloat() < 0.35f) 0f else Random.nextFloat() * 1.6f - 0.8f
            val ny = if (Random.nextFloat() < 0.4f) 0f else Random.nextFloat() * 1.0f - 0.5f
            launch { lookX.animateTo(nx, spring(0.75f, Spring.StiffnessMediumLow)) }
            lookY.animateTo(ny, spring(0.75f, Spring.StiffnessMediumLow))
            delay(Random.nextLong(900, 2800))
        }
    }
    val pupilX by animateFloatAsState(t.pupilX, sp, label = "px")
    val pupilY by animateFloatAsState(t.pupilY, sp, label = "py")
    // Woord-puls voor de mond
    val pulse = remember { Animatable(0f) }
    LaunchedEffect(wordPulse) {
        if (wordPulse > 0) {
            pulse.snapTo(1f)
            pulse.animateTo(0f, tween(220))
        }
    }

    val inf = rememberInfiniteTransition(label = "inf")
    val slow by inf.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(4200, easing = LinearEasing)), label = "slow")
    val fast by inf.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(260, easing = LinearEasing)), label = "fast")
    val mid by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(1400, easing = LinearEasing), RepeatMode.Restart), label = "mid")

    val measurer = rememberTextMeasurer()

    Canvas(modifier) {
        val breathe = sin(slow) * 0.012f
        val headW = min(size.width * 0.80f, size.height * 0.95f / 0.86f)
        val headH = headW * 0.80f
        val cx = size.width / 2f
        val cy = size.height * 0.55f + sin(slow) * headH * 0.012f
        val left = cx - headW / 2f
        val top = cy - headH / 2f
        val scale = 1f + breathe

        withTransform({ scale(scale, scale, Offset(cx, cy)) }) {
            if (!minimal && !screen) drawHead(left, top, headW, headH, color, dark, slow)
            val vInset = headW * 0.075f
            val vl = left + vInset
            val vt = top + vInset
            val vw = headW - vInset * 2
            val vh = headH - vInset * 2
            if (screen) {
                // Zwart scherm met dunne grijze rand, zoals een klein robot-display.
                drawRoundRect(SCREEN_BG, Offset(vl, vt), Size(vw, vh), CornerRadius(vh * 0.06f))
                drawRoundRect(Color(0xFF3A3F47), Offset(vl, vt), Size(vw, vh), CornerRadius(vh * 0.06f), style = Stroke(vw * 0.012f))
                // Langzaam lopende scanlijn over het display.
                val sweepY = vt + vh * 0.04f + mid * vh * 0.92f
                drawRect(color.copy(alpha = 0.06f), Offset(vl + vw * 0.02f, sweepY), Size(vw * 0.96f, vh * 0.025f))
            } else if (!minimal) {
                drawRoundRect(VISOR, Offset(vl, vt), Size(vw, vh), CornerRadius(vh * 0.28f))
                // subtiele scanline-glans
                drawRoundRect(
                    Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.06f), Color.Transparent), vt, vt + vh * 0.5f),
                    Offset(vl, vt), Size(vw, vh * 0.5f), CornerRadius(vh * 0.28f),
                )
            }

            val openNow = (eyeOpen * (1f - blink.value)).coerceIn(0f, 1.3f)
            val eyeBaseW = vw * 0.2f * eyeW
            val eyeBaseH = vh * 0.44f * eyeH
            val eyeY = vt + vh * 0.42f
            val lookPx = ((lookX.value + pupilX).coerceIn(-1f, 1f))
            val lookPy = ((lookY.value + pupilY).coerceIn(-1f, 1f))
            val thinkingSpin = expression == Expression.THINKING
            val pxOff = if (thinkingSpin) cos(slow * 2) * 0.6f else lookPx
            val pyOff = if (thinkingSpin) -0.55f + sin(slow * 2) * 0.25f else lookPy

            for (side in listOf(-1, 1)) {
                val ex = cx + side * vw * 0.22f + lookPx * vw * 0.025f
                val sideScale = if (side < 0) leftScale else rightScale
                val w = eyeBaseW * (0.85f + 0.15f * sideScale)
                // Scherm-stijl: ogen veren mee op het volume van de stem.
                val bounce = if (screen) level * speakAmt else 0f
                val h = eyeBaseH * sideScale * (1f + bounce * 0.16f)
                when (expression.extra) {
                    Extra.HEARTS -> drawHeart(Offset(ex, eyeY), w * (1.05f + 0.08f * sin(slow * 4)), color)
                    Extra.SPIRAL -> drawSpiral(Offset(ex, eyeY), w * 0.55f, color, slow * 3 * side)
                    else -> drawEye(
                        style, ex, eyeY - bounce * vh * 0.025f, w, h, openNow, lidAngle * side, smileLids, color,
                        pxOff, pyOff, pupilSize, side, lid,
                    )
                }
            }
            // Wangen
            if (!minimal && (expression == Expression.HAPPY || expression == Expression.LOVE || expression == Expression.EXCITED)) {
                for (side in listOf(-1, 1)) {
                    drawCircle(Color(0xFFF472B6).copy(alpha = 0.22f), vw * 0.05f, Offset(cx + side * vw * 0.36f, vt + vh * 0.66f))
                }
            }
            // Mond
            val talk = speakAmt * (0.22f + 0.33f * abs(sin(fast)) * (0.6f + 0.4f * sin(slow * 7)) + 0.35f * pulse.value)
            // Minimaal: mond alleen bij praten of een duidelijke lach/verbazing.
            val showMouth = !minimal || speakAmt > 0.05f || mouthCurve > 0.5f || mouthBase > 0.3f
            val mw = if (screen) vw * 0.075f * (0.6f + 0.4f * mouthW) + speakAmt * vw * 0.05f else vw * 0.26f * mouthW
            val my = if (screen) vt + vh * 0.74f else vt + vh * 0.77f
            if (showMouth) drawMouth(cx, my, mw, vh, mouthCurve * (if (screen) 0.5f else 1f), (mouthBase + talk).coerceIn(0f, 1f), color, lid)
        }
        drawExtras(expression.extra, cx, cy, left, top, headW, headH, color, slow, mid, level, measurer)
    }
}

private fun DrawScope.drawHead(left: Float, top: Float, w: Float, h: Float, accent: Color, dark: Boolean, slow: Float) {
    val shell = if (dark) listOf(Color(0xFF1E2A47), Color(0xFF0C1324)) else listOf(Color(0xFFF4F8FD), Color(0xFFC7D4E6))
    // Antenne
    val ax = left + w / 2f
    drawLine(if (dark) Color(0xFF2B3A5E) else Color(0xFF9FB1CB), Offset(ax, top), Offset(ax, top - h * 0.14f), w * 0.022f, StrokeCap.Round)
    val glow = 0.55f + 0.45f * sin(slow * 2)
    drawCircle(accent.copy(alpha = 0.25f * glow), w * 0.06f, Offset(ax, top - h * 0.17f))
    drawCircle(accent, w * 0.032f, Offset(ax, top - h * 0.17f))
    // Oren
    for (side in listOf(-1, 1)) {
        val ex = if (side < 0) left - w * 0.045f else left + w - w * 0.015f
        drawRoundRect(Brush.verticalGradient(shell), Offset(ex, top + h * 0.34f), Size(w * 0.06f, h * 0.3f), CornerRadius(w * 0.03f))
        drawRoundRect(accent.copy(alpha = 0.7f), Offset(ex + w * (if (side < 0) 0.008f else 0.03f), top + h * 0.42f), Size(w * 0.022f, h * 0.14f), CornerRadius(w * 0.011f))
    }
    // Schaduw + hoofd
    drawRoundRect(Color.Black.copy(alpha = if (dark) 0.35f else 0.12f), Offset(left, top + h * 0.04f), Size(w, h), CornerRadius(h * 0.3f))
    drawRoundRect(Brush.verticalGradient(shell, top, top + h), Offset(left, top), Size(w, h), CornerRadius(h * 0.3f))
    drawRoundRect(accent.copy(alpha = 0.55f), Offset(left, top), Size(w, h), CornerRadius(h * 0.3f), style = Stroke(w * 0.008f))
}

private fun DrawScope.drawEye(
    style: FaceStyle, cx: Float, cy: Float, w: Float, h: Float, open: Float, lidAngle: Float, smile: Float,
    color: Color, px: Float, py: Float, pupilSize: Float, side: Int, lid: Color = VISOR,
) {
    if (open < 0.09f) {
        // Gesloten oog: zacht boogje
        val p = Path().apply {
            moveTo(cx - w / 2, cy)
            quadraticBezierTo(cx, cy + h * 0.18f, cx + w / 2, cy)
        }
        drawPath(p, color, style = Stroke(w * 0.13f, cap = StrokeCap.Round))
        return
    }
    val eh = h * open
    val l = cx - w / 2
    val t = cy - eh / 2
    val corner = if (style == FaceStyle.CLASSIC || style == FaceStyle.MINIMAL) min(w, eh) / 2f
        else if (style == FaceStyle.SCREEN) min(w, eh) * 0.2f else min(w, eh) * 0.32f
    // Gloed (niet bij minimaal / scherm)
    if (style != FaceStyle.MINIMAL && style != FaceStyle.SCREEN) for (i in 3 downTo 1) {
        val g = w * 0.07f * i
        drawRoundRect(color.copy(alpha = 0.07f), Offset(l - g, t - g), Size(w + 2 * g, eh + 2 * g), CornerRadius(corner + g))
    }
    clipRect(l - w * 0.2f, t - h * 0.1f, l + w * 1.2f, t + eh + h * 0.1f) {
        when (style) {
            FaceStyle.CLASSIC -> {
                drawRoundRect(Color(0xFFF1F7FF), Offset(l, t), Size(w, eh), CornerRadius(corner))
                val r = w * 0.3f * pupilSize
                val pc = Offset(cx + px * (w / 2 - r) * 0.8f, cy + py * (eh / 2 - r).coerceAtLeast(0f) * 0.8f)
                drawCircle(color, r, pc)
                drawCircle(Color(0xFF0A1020), r * 0.5f, pc)
                drawCircle(Color.White, r * 0.22f, pc + Offset(-r * 0.35f, -r * 0.35f))
            }
            FaceStyle.MINIMAL -> drawRoundRect(color, Offset(l, t), Size(w, eh), CornerRadius(corner))
            FaceStyle.SCREEN -> {
                // Display-ogen: lichter bovenaan, horizontale scanlijnen en een wit glimlichtje rechtsboven.
                drawRoundRect(
                    Brush.verticalGradient(listOf(lerp(color, Color.White, 0.25f), color, lerp(color, Color.Black, 0.18f)), t, t + eh),
                    Offset(l, t), Size(w, eh), CornerRadius(corner),
                )
                val step = h / 9f
                var y = t + step * 0.9f
                while (y < t + eh - step * 0.3f) {
                    drawLine(SCREEN_BG.copy(alpha = 0.55f), Offset(l, y), Offset(l + w, y), step * 0.28f)
                    y += step
                }
                if (eh > h * 0.35f) {
                    val s = w * 0.13f
                    drawRoundRect(Color.White.copy(alpha = 0.9f), Offset(l + w * 0.7f, t + eh * 0.1f), Size(s, s), CornerRadius(s * 0.3f))
                    drawRoundRect(Color.White.copy(alpha = 0.6f), Offset(l + w * 0.62f, t + eh * 0.1f + s * 1.3f), Size(s * 0.5f, s * 0.5f), CornerRadius(s * 0.15f))
                }
            }
            else -> {
                drawRoundRect(color, Offset(l, t), Size(w, eh), CornerRadius(corner))
                val r = w * 0.2f * pupilSize
                val pc = Offset(cx + px * (w / 2 - r) * 0.75f, cy + py * (eh / 2 - r).coerceAtLeast(0f) * 0.75f)
                drawCircle(Color(0xFF07101F).copy(alpha = 0.85f), r, pc)
                drawCircle(Color.White.copy(alpha = 0.9f), r * 0.32f, pc + Offset(-r * 0.4f, -r * 0.4f))
                if (style == FaceStyle.PIXEL) {
                    val step = w / 7f
                    var x = l
                    while (x <= l + w) { drawLine(VISOR, Offset(x, t), Offset(x, t + eh), step * 0.22f); x += step }
                    var y = t
                    while (y <= t + eh) { drawLine(VISOR, Offset(l, y), Offset(l + w, y), step * 0.22f); y += step }
                }
            }
        }
        // Bovenste ooglid (boos / verdrietig)
        if (abs(lidAngle) > 0.01f) {
            rotate(lidAngle * 32f, Offset(cx, t)) {
                drawRect(lid, Offset(l - w, t - h * 2), Size(w * 3, h * 2 + eh * abs(lidAngle) * 0.55f))
            }
        }
        // Onderste ooglid (blije ^^-ogen)
        if (smile > 0.01f) {
            val r = w * 0.95f
            drawCircle(lid, r, Offset(cx, t + eh + r * (1f - smile * 0.75f)))
        }
    }
}

private fun DrawScope.drawMouth(cx: Float, cy: Float, w: Float, vh: Float, curve: Float, open: Float, color: Color, fill: Color = Color(0xFF0B1426)) {
    val l = cx - w / 2
    val r = cx + w / 2
    val c = curve * vh * 0.11f
    val stroke = vh * 0.035f
    if (open < 0.04f) {
        val p = Path().apply { moveTo(l, cy); quadraticBezierTo(cx, cy + c, r, cy) }
        drawPath(p, color, style = Stroke(stroke, cap = StrokeCap.Round))
        return
    }
    val depth = open * vh * 0.2f
    val p = Path().apply {
        moveTo(l, cy)
        quadraticBezierTo(cx, cy + c - depth * 0.15f, r, cy)
        quadraticBezierTo(cx, cy + c + depth * 1.6f, l, cy)
        close()
    }
    drawPath(p, fill)
    drawPath(p, color.copy(alpha = 0.28f))
    drawPath(p, color, style = Stroke(stroke * 0.85f, cap = StrokeCap.Round))
}

private fun heartPath(c: Offset, s: Float): Path = Path().apply {
    moveTo(c.x, c.y + s * 0.38f)
    cubicTo(c.x - s * 0.9f, c.y - s * 0.15f, c.x - s * 0.45f, c.y - s * 0.75f, c.x, c.y - s * 0.3f)
    cubicTo(c.x + s * 0.45f, c.y - s * 0.75f, c.x + s * 0.9f, c.y - s * 0.15f, c.x, c.y + s * 0.38f)
    close()
}

private fun DrawScope.drawHeart(c: Offset, s: Float, color: Color) {
    drawPath(heartPath(c, s * 1.15f), color.copy(alpha = 0.15f))
    drawPath(heartPath(c, s), color)
}

private fun DrawScope.drawSpiral(c: Offset, r: Float, color: Color, angle: Float) {
    val p = Path()
    val turns = 2.6f
    val steps = 60
    for (i in 0..steps) {
        val f = i / steps.toFloat()
        val a = angle + f * turns * 2 * PI.toFloat()
        val rr = r * f
        val x = c.x + cos(a) * rr
        val y = c.y + sin(a) * rr
        if (i == 0) p.moveTo(x, y) else p.lineTo(x, y)
    }
    drawPath(p, color, style = Stroke(r * 0.16f, cap = StrokeCap.Round))
}

private fun DrawScope.drawExtras(
    extra: Extra, cx: Float, cy: Float, left: Float, top: Float, w: Float, h: Float, color: Color,
    slow: Float, mid: Float, level: Float, measurer: TextMeasurer,
) {
    val right = left + w
    fun text(s: String, at: Offset, sizeSp: Float, c: Color, alpha: Float = 1f) {
        val layout = measurer.measure(s, TextStyle(fontSize = sizeSp.sp, fontWeight = FontWeight.Bold, color = c.copy(alpha = alpha)))
        drawText(layout, topLeft = at - Offset(layout.size.width / 2f, layout.size.height / 2f))
    }
    when (extra) {
        Extra.ZZZ -> for (i in 0..2) {
            val f = (mid + i / 3f) % 1f
            text("Z", Offset(right - w * 0.02f + f * w * 0.12f, top + h * 0.05f - f * h * 0.45f), 16f + i * 6f, color, 1f - f)
        }
        Extra.QUESTION -> text("?", Offset(right + w * 0.02f, top - h * 0.02f + sin(slow * 2) * h * 0.03f), 34f, color)
        Extra.EXCLAIM -> text("!", Offset(right + w * 0.02f, top - h * 0.02f), 38f, Color(0xFFFBBF24))
        Extra.SWEAT -> {
            val dy = (mid * h * 0.12f)
            val c = Offset(left + w * 0.1f, top + h * 0.08f + dy)
            val p = Path().apply {
                moveTo(c.x, c.y - w * 0.04f)
                quadraticBezierTo(c.x + w * 0.03f, c.y + w * 0.01f, c.x, c.y + w * 0.025f)
                quadraticBezierTo(c.x - w * 0.03f, c.y + w * 0.01f, c.x, c.y - w * 0.04f)
            }
            drawPath(p, Color(0xFF93C5FD).copy(alpha = 1f - mid))
        }
        Extra.SPARKLES -> for (i in 0..3) {
            val a = i * PI.toFloat() / 2 + 0.6f
            val pos = Offset(cx + cos(a) * w * 0.62f, cy + sin(a) * h * 0.66f)
            val tw = (0.5f + 0.5f * sin(slow * 3 + i * 1.7f))
            val s = w * 0.035f * (0.5f + tw)
            drawLine(Color(0xFFFDE68A).copy(alpha = tw), pos - Offset(s, 0f), pos + Offset(s, 0f), s * 0.35f, StrokeCap.Round)
            drawLine(Color(0xFFFDE68A).copy(alpha = tw), pos - Offset(0f, s), pos + Offset(0f, s), s * 0.35f, StrokeCap.Round)
        }
        Extra.THINK_DOTS -> for (i in 0..2) {
            val phase = ((mid * 3f - i) % 3f + 3f) % 3f
            val a = if (phase < 1f) 0.35f + 0.65f * sin(phase * PI.toFloat()) else 0.35f
            drawCircle(color.copy(alpha = a), w * (0.02f + i * 0.008f), Offset(right - w * 0.02f + i * w * 0.06f, top - h * 0.05f - i * h * 0.06f))
        }
        Extra.WAVES -> for (side in listOf(-1, 1)) for (i in 0..2) {
            val f = ((mid + i / 3f) % 1f)
            val r = w * (0.1f + f * 0.12f) * (0.7f + level * 0.8f)
            val center = Offset(if (side < 0) left - w * 0.02f else right + w * 0.02f, cy)
            drawArc(
                color.copy(alpha = (1f - f) * (0.35f + level * 0.65f)),
                startAngle = if (side < 0) 140f else -40f, sweepAngle = 80f, useCenter = false,
                topLeft = center - Offset(r, r), size = Size(r * 2, r * 2), style = Stroke(w * 0.012f, cap = StrokeCap.Round),
            )
        }
        Extra.TEAR -> {
            val c = Offset(cx - w * 0.2f, top + h * 0.62f + mid * h * 0.18f)
            drawCircle(Color(0xFF93C5FD).copy(alpha = 1f - mid), w * 0.018f, c)
        }
        Extra.GEAR -> {
            val c = Offset(right + w * 0.0f, top + h * 0.02f)
            val r = w * 0.045f
            rotate(slow * 57.3f * 2, c) {
                for (i in 0 until 8) {
                    val a = i * PI.toFloat() / 4
                    drawLine(color, c + Offset(cos(a) * r * 0.8f, sin(a) * r * 0.8f), c + Offset(cos(a) * r * 1.35f, sin(a) * r * 1.35f), r * 0.35f, StrokeCap.Round)
                }
                drawCircle(color, r, c, style = Stroke(r * 0.45f))
            }
        }
        else -> {}
    }
}
