package com.deskbuddy.app.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.unit.dp
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.ui.robot.Expression
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin
import kotlin.random.Random

val Violet = Color(0xFFA78BFA)
val Pink = Color(0xFFF472B6)

/** Sfeerkleur die meebeweegt met wat DeskBuddy doet. */
fun moodColor(e: Expression, conn: ConnState, listening: Boolean): Color = when {
    listening -> NeonBlue
    conn == ConnState.OFFLINE || e == Expression.OFFLINE -> Color(0xFF64748B)
    conn == ConnState.CERT_CHANGED || conn == ConnState.UNPAIRED -> Warn
    else -> when (e) {
        Expression.THINKING, Expression.CURIOUS, Expression.CONFUSED -> Violet
        Expression.WORKING -> Color(0xFF38BDF8)
        Expression.HAPPY, Expression.PROUD, Expression.EXCITED -> Ok
        Expression.LOVE, Expression.WINK -> Pink
        Expression.SAD, Expression.SCARED, Expression.DIZZY -> Warn
        Expression.SLEEPING, Expression.SLEEPY, Expression.BORED -> Color(0xFF6366F1)
        else -> Cyan
    }
}

private class Particle(val x: Float, val y: Float, val r: Float, val speed: Float, val phase: Float)

/** Bewegende neon-achtergrond: twee zachte gloedwolken en zwevende lichtpuntjes. */
@Composable
fun AuroraBackground(accent: Color, dark: Boolean, modifier: Modifier = Modifier.fillMaxSize()) {
    val a by animateColorAsState(accent, tween(900), label = "accent")
    val inf = rememberInfiniteTransition(label = "aurora")
    val t by inf.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(24000, easing = LinearEasing)), label = "t")
    val drift by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(16000, easing = LinearEasing)), label = "drift")
    val particles = remember {
        val rnd = Random(7)
        List(46) { Particle(rnd.nextFloat(), rnd.nextFloat(), 0.6f + rnd.nextFloat() * 1.8f, 0.3f + rnd.nextFloat(), rnd.nextFloat() * 6.28f) }
    }
    val base = if (dark) listOf(Color(0xFF0A1328), Color(0xFF050912)) else listOf(Color(0xFFF5F9FE), Color(0xFFE1EAF6))
    Canvas(modifier) {
        drawRect(Brush.verticalGradient(base))
        val w = size.width
        val h = size.height
        val glow = if (dark) 0.34f else 0.22f
        val c1 = Offset(w * (0.5f + 0.28f * cos(t)), h * (0.32f + 0.08f * sin(t * 2)))
        drawCircle(Brush.radialGradient(listOf(a.copy(alpha = glow), Color.Transparent), c1, w * 0.85f), w * 0.85f, c1)
        val c2 = Offset(w * (0.5f - 0.32f * sin(t)), h * (0.78f + 0.06f * cos(t)))
        drawCircle(Brush.radialGradient(listOf(NeonBlue.copy(alpha = glow * 0.55f), Color.Transparent), c2, w * 0.7f), w * 0.7f, c2)
        if (dark) {
            for (p in particles) {
                val y = ((p.y - drift * p.speed) % 1f + 1f) % 1f
                val tw = 0.25f + 0.35f * (0.5f + 0.5f * sin(t * 6 + p.phase))
                drawCircle(Color.White.copy(alpha = tw * 0.5f), p.r * density * 0.6f, Offset(p.x * w, y * h))
            }
        }
    }
}

/** Gloeiende halo achter de robot met een draaiende ring tijdens denken/werken/luisteren. */
@Composable
fun RobotHalo(accent: Color, spinning: Boolean, level: Float, modifier: Modifier = Modifier.fillMaxSize()) {
    val a by animateColorAsState(accent, tween(700), label = "halo")
    val inf = rememberInfiniteTransition(label = "halo")
    val rot by inf.animateFloat(0f, 360f, infiniteRepeatable(tween(2600, easing = LinearEasing)), label = "rot")
    val breathe by inf.animateFloat(0.92f, 1.04f, infiniteRepeatable(tween(2800), RepeatMode.Reverse), label = "b")
    Canvas(modifier) {
        val c = Offset(size.width / 2, size.height * 0.47f)
        val r = minOf(size.width, size.height) * 0.42f * (breathe + level * 0.12f)
        drawCircle(Brush.radialGradient(listOf(a.copy(alpha = 0.32f), a.copy(alpha = 0.08f), Color.Transparent), c, r * 1.25f), r * 1.25f, c)
        // vloerreflectie
        val floorC = Offset(size.width / 2, size.height * 0.93f)
        drawOval(
            Brush.radialGradient(listOf(a.copy(alpha = 0.28f), Color.Transparent), floorC, size.width * 0.32f),
            topLeft = Offset(floorC.x - size.width * 0.32f, floorC.y - size.height * 0.035f),
            size = Size(size.width * 0.64f, size.height * 0.07f),
        )
        if (spinning) {
            val ringR = r * 1.06f
            rotate(rot, c) {
                drawArc(
                    Brush.sweepGradient(listOf(Color.Transparent, a.copy(alpha = 0.9f), Color.Transparent), c),
                    0f, 300f, false, Offset(c.x - ringR, c.y - ringR), Size(ringR * 2, ringR * 2),
                    style = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round),
                )
            }
            rotate(-rot * 0.6f, c) {
                val r2 = ringR * 1.08f
                drawArc(a.copy(alpha = 0.35f), 40f, 80f, false, Offset(c.x - r2, c.y - r2), Size(r2 * 2, r2 * 2),
                    style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round))
                drawArc(a.copy(alpha = 0.35f), 220f, 60f, false, Offset(c.x - r2, c.y - r2), Size(r2 * 2, r2 * 2),
                    style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round))
            }
        }
    }
}

