package com.deskbuddy.app.ui.robot

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale
import kotlin.math.roundToInt

/** Info-kaartje dat de pc meestuurt (weer, tijd, timer, volume, zoekresultaat, vrije tekst). */
data class InfoCard(
    val kind: String, val title: String, val text: String, val icon: String,
    val temp: Double?, val code: Int?, val min: Double?, val max: Double?, val rain: Int?, val wind: Double?,
    val days: List<Day>, val seconds: Int, val percent: Int?, val mood: String, val muted: Boolean,
    val lat: Double? = null, val lon: Double? = null, val image: String = "", val imgW: Int = 0, val imgH: Int = 0,
    val markerX: Float? = null, val markerY: Float? = null, val credit: String = "",
    val steps: List<String> = emptyList(), val layout: String = "flow",
    val shownAt: Long = System.currentTimeMillis(),
) {
    /** Grote kaartjes (plaatje, wereldbol, schema) krijgen meer ruimte en worden met de handen vastgehouden. */
    val big: Boolean get() = kind == "image" || kind == "globe" || kind == "diagram"

    data class Day(val date: String, val code: Int?, val min: Double?, val max: Double?)

    companion object {
        private fun JSONObject.dbl(k: String): Double? = if (has(k) && !isNull(k)) optDouble(k).takeIf { !it.isNaN() } else null
        private fun JSONObject.int(k: String): Int? = dbl(k)?.roundToInt()

        fun from(o: JSONObject): InfoCard {
            val arr = o.optJSONArray("days")
            val days = if (arr == null) emptyList() else (0 until arr.length()).map {
                val d = arr.getJSONObject(it)
                Day(d.optString("date"), d.int("code"), d.dbl("min"), d.dbl("max"))
            }
            val mk = o.optJSONArray("marker")
            val st = o.optJSONArray("steps")
            return InfoCard(
                o.optString("kind", "text"), o.optString("title"), o.optString("text"), o.optString("icon", "info"),
                o.dbl("temp"), o.int("code"), o.dbl("min"), o.dbl("max"), o.int("rain"), o.dbl("wind"),
                days, o.optInt("seconds", 0), o.int("percent"), o.optString("mood"), o.optBoolean("muted"),
                lat = o.dbl("lat"), lon = o.dbl("lon"), image = o.optString("image"), imgW = o.optInt("w"), imgH = o.optInt("h"),
                markerX = mk?.optDouble(0)?.toFloat(), markerY = mk?.optDouble(1)?.toFloat(), credit = o.optString("credit"),
                steps = if (st == null) emptyList() else (0 until st.length()).map { st.optString(it) },
                layout = o.optString("layout", "flow"),
            )
        }
    }

    /** Hoe lang het kaartje blijft staan. */
    val lifetimeMs: Long get() = when (kind) {
        "timer" -> seconds * 1000L + 8000L
        "weather" -> 25_000L
        "image", "globe" -> 40_000L
        "diagram" -> 35_000L
        "text" -> 20_000L + text.length * 40L
        else -> 9_000L
    }
}

// ---------------------------------------------------------------- pixel-iconen (12x12)
// '#' = kleur, 'o' = licht, '+' = gedimd
private val ICONS: Map<String, List<String>> = mapOf(
    "sun" to listOf(
        ".....#......", "..#..#..#...", "...#...#....", "....###.....", ".#.#ooo#.#..", "...#oooo#...",
        "##.#oooo#.##", "...#oooo#...", "....####....", "...#....#...", "..#..#...#..", ".....#......"),
    "partly" to listOf(
        "...#........", ".#.#.#......", "..###.......", "##ooo#......", "..#oo+++++..", ".#.#+ooooo+.",
        "...+ooooooo+", "..+ooooooooo", "..+ooooooooo", "...+++++++++", "............", "............"),
    "cloud" to listOf(
        "............", "............", ".....++++...", "....+oooo+..", "..+++oooooo+", ".+ooooooooo+",
        "+ooooooooooo", "+ooooooooooo", ".+++++++++++", "............", "............", "............"),
    "rain" to listOf(
        ".....++++...", "....+oooo+..", "..+++oooooo+", ".+ooooooooo+", "+ooooooooooo", ".+++++++++++",
        "............", "..#...#...#.", ".#...#...#..", "............", "...#...#...#", "..#...#...#."),
    "snow" to listOf(
        ".....++++...", "....+oooo+..", "..+++oooooo+", ".+ooooooooo+", "+ooooooooooo", ".+++++++++++",
        "............", "..o...o...o.", ".ooo.ooo.ooo", "..o...o...o.", "............", "............"),
    "storm" to listOf(
        ".....++++...", "....+oooo+..", "..+++oooooo+", ".+ooooooooo+", "+ooooooooooo", ".++++#++++++",
        ".....##.....", "....##......", "...#####....", ".....##.....", "....##......", "....#......."),
    "fog" to listOf(
        "............", "............", ".+++++++++..", "............", "...+++++++++", "............",
        ".+++++++++..", "............", "...+++++++++", "............", ".+++++++++..", "............"),
    "clock" to listOf(
        "....####....", "..##....##..", ".#...#....#.", ".#...#....#.", "#....#.....#", "#....###...#",
        "#..........#", "#..........#", ".#........#.", ".#........#.", "..##....##..", "....####...."),
    "info" to listOf(
        "....####....", "..########..", ".#####o#####", ".##########.", "#####oo#####", "######o#####",
        "######o#####", "######o#####", ".####ooo###.", ".##########.", "..########..", "....####...."),
    "star" to listOf(
        ".....##.....", ".....##.....", "....#oo#....", "....#oo#....", "############", ".##oooooo##.",
        "..##oooo##..", "...#oooo#...", "..##o##o##..", "..##....##..", ".##......##.", ".#........#."),
    "heart" to listOf(
        "............", ".###....###.", "#ooo#..#####", "#oo#########", "############", "############",
        ".##########.", "..########..", "...######...", "....####....", ".....##.....", "............"),
    "music" to listOf(
        "....########", "....########", "....#......#", "....#......#", "....#......#", "....#......#",
        "....#......#", "..###....###", ".####...####", ".####...####", "..##.....##.", "............"),
    "check" to listOf(
        "............", "...........#", "..........##", ".........##.", "........##..", "#......##...",
        "##....##....", ".##..##.....", "..####......", "...##.......", "............", "............"),
    "game" to listOf(
        "............", "............", "..########..", ".##########.", "##.#########", "#...####o#o#",
        "##.#####o#o#", "############", "###......###", "##........##", "............", "............"),
    "speaker" to listOf(
        "............", ".....#......", "....##...#..", "...###....#.", "#####...#..#", "#####....#.#",
        "#####....#.#", "#####...#..#", "...###....#.", "....##...#..", ".....#......", "............"),
    "muted" to listOf(
        "............", ".....#......", "....##......", "...###.#...#", "#####...#.#.", "#####....#..",
        "#####...#.#.", "#####..#...#", "...###......", "....##......", ".....#......", "............"),
)

fun weatherIcon(code: Int?): String = when (code) {
    null -> "cloud"
    0, 1 -> "sun"
    2 -> "partly"
    3 -> "cloud"
    45, 48 -> "fog"
    in 71..77, 85, 86 -> "snow"
    in 95..99 -> "storm"
    in 51..67, in 80..82 -> "rain"
    else -> "cloud"
}

@Composable
fun PixelIcon(name: String, color: Color, size: Dp, modifier: Modifier = Modifier, bob: Boolean = true) {
    val grid = ICONS[name] ?: ICONS.getValue("info")
    val inf = rememberInfiniteTransition(label = "icon")
    val t by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(1600, easing = LinearEasing)), label = "t")
    Canvas(modifier.size(size)) {
        val px = this.size.width / 12f
        // Kleine animaties: zon draait (stralen knipperen), regen/sneeuw valt, rest dobbert zachtjes.
        val shift = when {
            !bob -> 0f
            name == "rain" || name == "snow" -> 0f
            else -> (if (t < 0.5f) 0f else 1f) * px * 0.5f
        }
        for (y in grid.indices) for (x in grid[y].indices) {
            val ch = grid[y][x]
            if (ch == '.') continue
            var yy = y.toFloat()
            if ((name == "rain" || name == "snow") && y >= 6) yy = 6 + ((y - 6 + t * 6) % 6)
            val c = when (ch) {
                '#' -> if (name == "sun" && (y == 0 || y == 11 || x == 0 || x == 11) && t > 0.5f) color.copy(alpha = 0.35f) else color
                'o' -> lerpWhite(color)
                else -> color.copy(alpha = 0.45f)
            }
            drawRect(c, Offset(x * px, yy * px + shift), Size(px * 0.9f, px * 0.9f))
        }
    }
}

private fun lerpWhite(c: Color) = Color(
    red = c.red + (1f - c.red) * 0.55f, green = c.green + (1f - c.green) * 0.55f, blue = c.blue + (1f - c.blue) * 0.55f,
)

// ---------------------------------------------------------------- het kaartje
private val PixelFont = FontFamily.Monospace

@Composable
private fun PText(
    text: String, color: Color, size: TextUnit, modifier: Modifier = Modifier, bold: Boolean = true,
    maxLines: Int = 1, align: TextAlign = TextAlign.Start,
) = Text(
    text, modifier, maxLines = maxLines, overflow = TextOverflow.Ellipsis, textAlign = align,
    style = TextStyle(fontFamily = PixelFont, fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal,
        fontSize = size, color = color, letterSpacing = 0.5.sp, lineHeight = size * 1.25f),
)

/** Zwart kader met getrapte pixelhoeken en scanlijnen, net als het gezicht. */
private fun DrawScope.pixelFrame(color: Color, scan: Float) {
    val p = 4.dp.toPx()
    val w = size.width
    val h = size.height
    drawRect(Color.Black)
    // scanlijnen
    var y = 0f
    while (y < h) { drawRect(color.copy(alpha = 0.04f), Offset(0f, y), Size(w, p * 0.5f)); y += p * 1.5f }
    // lopende glans
    val sy = scan * (h + p * 8) - p * 4
    drawRect(color.copy(alpha = 0.07f), Offset(0f, sy), Size(w, p * 3))
    // rand met getrapte hoeken
    drawRect(color, Offset(p * 2, 0f), Size(w - p * 4, p))
    drawRect(color, Offset(p * 2, h - p), Size(w - p * 4, p))
    drawRect(color, Offset(0f, p * 2), Size(p, h - p * 4))
    drawRect(color, Offset(w - p, p * 2), Size(p, h - p * 4))
    for ((cx, cy) in listOf(p to p, w - p * 2 to p, p to h - p * 2, w - p * 2 to h - p * 2)) {
        drawRect(color, Offset(cx, cy), Size(p, p))
    }
}

@Composable
fun PixelCard(card: InfoCard, accent: Color, modifier: Modifier = Modifier) {
    val inf = rememberInfiniteTransition(label = "card")
    val scan by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(2600, easing = LinearEasing), RepeatMode.Restart), label = "scan")
    val dim = accent.copy(alpha = 0.6f)
    Box(modifier.drawBehind { pixelFrame(accent, scan) }.padding(horizontal = 26.dp, vertical = 22.dp)) {
        when (card.kind) {
            "weather" -> WeatherBody(card, accent, dim)
            "time" -> TimeBody(card, accent, dim)
            "timer" -> TimerBody(card, accent, dim)
            "volume" -> LevelBody(card, accent, dim)
            "globe" -> GlobeBody(card, accent, dim)
            "image" -> ImageBody(card, accent, dim)
            "diagram" -> DiagramBody(card, accent, dim)
            else -> TextBody(card, accent, dim)
        }
    }
}

@Composable
private fun WeatherBody(c: InfoCard, accent: Color, dim: Color) {
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            PixelIcon(weatherIcon(c.code), accent, 96.dp)
            Spacer(Modifier.width(22.dp))
            Column {
                PText("${c.temp?.roundToInt() ?: "?"}°", accent, 64.sp)
                PText(c.title.uppercase(), dim, 16.sp)
            }
        }
        Spacer(Modifier.height(10.dp))
        PText(c.text, accent, 18.sp, bold = false)
        val extra = listOfNotNull(
            if (c.min != null && c.max != null) "${c.min.roundToInt()}°/${c.max.roundToInt()}°" else null,
            c.rain?.let { "☂ $it%" }, c.wind?.let { "${it.roundToInt()} km/u" },
        ).joinToString("  ")
        if (extra.isNotEmpty()) PText(extra, dim, 15.sp, bold = false)
        if (c.days.size > 1) {
            Spacer(Modifier.height(16.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(18.dp)) {
                c.days.drop(1).take(3).forEach { d ->
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        PText(dayName(d.date), dim, 13.sp)
                        PixelIcon(weatherIcon(d.code), accent, 36.dp, Modifier.padding(vertical = 4.dp), bob = false)
                        PText("${d.max?.roundToInt() ?: "?"}°", accent, 14.sp)
                    }
                }
            }
        }
    }
}

private fun dayName(iso: String): String = runCatching {
    val d = SimpleDateFormat("yyyy-MM-dd", Locale.US).parse(iso)!!
    val cal = Calendar.getInstance().apply { time = d }
    listOf("ZO", "MA", "DI", "WO", "DO", "VR", "ZA")[cal.get(Calendar.DAY_OF_WEEK) - 1]
}.getOrDefault("--")

@Composable
private fun TimeBody(c: InfoCard, accent: Color, dim: Color) {
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) { while (true) { delay(500); now = System.currentTimeMillis() } }
    val blink = (now / 500) % 2 == 0L
    val cal = Calendar.getInstance().apply { timeInMillis = now }
    Row(verticalAlignment = Alignment.CenterVertically) {
        PixelIcon("clock", accent, 72.dp)
        Spacer(Modifier.width(22.dp))
        Column {
            PText("%02d%s%02d".format(cal.get(Calendar.HOUR_OF_DAY), if (blink) ":" else " ", cal.get(Calendar.MINUTE)), accent, 64.sp)
            PText(c.text.substringBefore(",").uppercase(), dim, 16.sp)
        }
    }
}

@Composable
private fun TimerBody(c: InfoCard, accent: Color, dim: Color) {
    var left by remember(c.shownAt) { mutableIntStateOf(c.seconds) }
    LaunchedEffect(c.shownAt) {
        while (true) {
            left = (c.seconds - ((System.currentTimeMillis() - c.shownAt) / 1000).toInt()).coerceAtLeast(0)
            if (left == 0) break
            delay(250)
        }
    }
    val frac = if (c.seconds > 0) left / c.seconds.toFloat() else 0f
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            PixelIcon("clock", accent, 64.dp)
            Spacer(Modifier.width(20.dp))
            Column {
                PText(if (left >= 3600) "%d:%02d:%02d".format(left / 3600, left / 60 % 60, left % 60) else "%02d:%02d".format(left / 60, left % 60),
                    accent, 58.sp)
                PText(if (left == 0) "KLAAR!" else c.title.uppercase(), dim, 16.sp)
            }
        }
        Spacer(Modifier.height(14.dp))
        PixelBar(frac, accent, 20)
    }
}

@Composable
private fun LevelBody(c: InfoCard, accent: Color, dim: Color) {
    val pct = c.percent
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            PixelIcon(if (c.muted) "muted" else if (c.icon == "sun") "sun" else "speaker", accent, 64.dp)
            Spacer(Modifier.width(20.dp))
            Column {
                PText(if (pct != null) "$pct%" else if (c.muted) "STIL" else "OK", accent, 52.sp)
                PText(c.title.uppercase(), dim, 16.sp)
            }
        }
        if (pct != null) {
            Spacer(Modifier.height(14.dp))
            PixelBar(pct / 100f, accent, 10)
        }
    }
}

@Composable
private fun PixelBar(frac: Float, accent: Color, blocks: Int) {
    Canvas(Modifier.fillMaxWidth().height(22.dp)) {
        val gap = 4.dp.toPx()
        val bw = (size.width - gap * (blocks - 1)) / blocks
        val on = (frac * blocks).roundToInt()
        for (i in 0 until blocks) {
            drawRect(if (i < on) accent else accent.copy(alpha = 0.15f), Offset(i * (bw + gap), 0f), Size(bw, size.height))
        }
    }
}

@Composable
private fun TextBody(c: InfoCard, accent: Color, dim: Color) {
    // Typemachine-effect, zoals een oud scherm.
    var shown by remember(c.shownAt) { mutableIntStateOf(0) }
    LaunchedEffect(c.shownAt) { for (i in 0..c.text.length) { shown = i; delay(14) } }
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            PixelIcon(c.icon.ifBlank { "info" }, accent, 44.dp)
            Spacer(Modifier.width(16.dp))
            PText(c.title.uppercase(), accent, 20.sp, maxLines = 2)
        }
        Spacer(Modifier.height(12.dp))
        PText(c.text.take(shown) + if (shown < c.text.length) "█" else "", accent.copy(alpha = 0.9f), 17.sp, bold = false, maxLines = 12)
    }
}


// ---------------------------------------------------------------- wereldbol, plaatje, schema
@Composable
private fun GlobeBody(c: InfoCard, accent: Color, dim: Color) {
    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
        PixelGlobe(c.lat ?: 0.0, c.lon ?: 0.0, accent, Modifier.fillMaxWidth().aspectRatio(1f).padding(4.dp), key = c.shownAt)
        Spacer(Modifier.height(10.dp))
        PText(c.title.uppercase(), accent, 24.sp, align = TextAlign.Center)
        if (c.text.isNotBlank()) PText(c.text, dim, 15.sp, bold = false, maxLines = 3, align = TextAlign.Center)
    }
}

/** Plaatje met een pixel-onthulling: eerst grove blokken, dan steeds scherper. */
@Composable
private fun ImageBody(c: InfoCard, accent: Color, dim: Color) {
    val frames = remember(c.shownAt) {
        runCatching {
            val bytes = android.util.Base64.decode(c.image, android.util.Base64.DEFAULT)
            val full = android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
            listOf(40, 20, 10, 5).map { f ->
                android.graphics.Bitmap.createScaledBitmap(full, maxOf(1, full.width / f), maxOf(1, full.height / f), true).asImageBitmap()
            } + full.asImageBitmap()
        }.getOrNull()
    }
    var step by remember(c.shownAt) { mutableIntStateOf(0) }
    LaunchedEffect(c.shownAt) { for (i in 0..4) { step = i; delay(110) } }
    val ratio = if (c.imgW > 0 && c.imgH > 0) c.imgW / c.imgH.toFloat() else 4f / 3f
    Column(Modifier.fillMaxWidth()) {
        if (c.title.isNotBlank()) {
            PText(c.title.uppercase(), accent, 18.sp, maxLines = 2)
            Spacer(Modifier.height(10.dp))
        }
        Box(Modifier.fillMaxWidth().aspectRatio(ratio.coerceIn(0.5f, 2.2f))) {
            if (frames != null) {
                androidx.compose.foundation.Image(
                    frames[step.coerceIn(0, frames.lastIndex)], c.title, Modifier.matchParentSize(),
                    contentScale = androidx.compose.ui.layout.ContentScale.Fit,
                    filterQuality = if (step < frames.lastIndex) androidx.compose.ui.graphics.FilterQuality.None
                    else androidx.compose.ui.graphics.FilterQuality.Medium,
                )
            } else PText("(plaatje kon niet laden)", dim, 14.sp)
            if (c.markerX != null && c.markerY != null && step >= 4) MapMarker(c.markerX, c.markerY)
        }
        if (c.credit.isNotBlank()) PText(c.credit, dim, 11.sp, bold = false, modifier = Modifier.padding(top = 6.dp))
    }
}

@Composable
private fun BoxScope.MapMarker(fx: Float, fy: Float) {
    val inf = rememberInfiniteTransition(label = "marker")
    val t by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(1300, easing = LinearEasing)), label = "t")
    Canvas(Modifier.matchParentSize()) {
        val p = Offset(size.width * fx, size.height * fy)
        val u = size.minDimension / 60f
        drawCircle(Color(0xFFEF4444).copy(alpha = 1f - t), u * (1.5f + t * 5f), p, style = androidx.compose.ui.graphics.drawscope.Stroke(u * 0.6f))
        // pixel-speld
        val pin = listOf(".###.", "#####", "##o##", "#####", ".###.", "..#..", "..#..")
        for (y in pin.indices) for (x in pin[y].indices) {
            val ch = pin[y][x]
            if (ch == '.') continue
            drawRect(if (ch == 'o') Color.White else Color(0xFFEF4444),
                Offset(p.x + (x - 2.5f) * u, p.y + (y - 7f) * u), Size(u, u))
        }
    }
}

@Composable
private fun DiagramBody(c: InfoCard, accent: Color, dim: Color) {
    var shown by remember(c.shownAt) { mutableIntStateOf(0) }
    LaunchedEffect(c.shownAt) { for (i in 1..c.steps.size) { shown = i; delay(450) } }
    Column(Modifier.fillMaxWidth()) {
        PText(c.title.uppercase(), accent, 20.sp, maxLines = 2)
        Spacer(Modifier.height(12.dp))
        if (c.layout == "cycle" && c.steps.size >= 3) {
            Box(Modifier.fillMaxWidth().aspectRatio(1.15f)) {
                val n = c.steps.size
                Canvas(Modifier.matchParentSize()) {
                    val cx = size.width / 2; val cy = size.height / 2
                    val r = minOf(cx, cy) * 0.62f
                    val u = 4.dp.toPx()
                    // gestippelde pixel-cirkel met pijlpunten
                    for (k in 0 until 72) {
                        val a = (k / 72f) * 2 * Math.PI
                        drawRect(accent.copy(alpha = 0.45f), Offset(cx + r * kotlin.math.cos(a).toFloat() - u / 2, cy + r * kotlin.math.sin(a).toFloat() - u / 2), Size(u * 0.8f, u * 0.8f))
                    }
                    for (i in 0 until n) {
                        val a = ((i + 0.5) / n) * 2 * Math.PI - Math.PI / 2
                        val ax = cx + r * kotlin.math.cos(a).toFloat(); val ay = cy + r * kotlin.math.sin(a).toFloat()
                        drawRect(accent, Offset(ax - u, ay - u), Size(u * 2, u * 2))
                    }
                }
                androidx.compose.ui.layout.Layout(content = {
                    c.steps.forEachIndexed { i, st -> StepBox(i + 1, st, accent, i < shown) }
                }, modifier = Modifier.matchParentSize()) { ms, cons ->
                    val placeables = ms.map { it.measure(cons.copy(minWidth = 0, minHeight = 0, maxWidth = (cons.maxWidth * 0.42f).toInt())) }
                    layout(cons.maxWidth, cons.maxHeight) {
                        val cx = cons.maxWidth / 2f; val cy = cons.maxHeight / 2f
                        val r = minOf(cx, cy) * 0.62f
                        placeables.forEachIndexed { i, pl ->
                            val a = (i.toDouble() / n) * 2 * Math.PI - Math.PI / 2
                            pl.place((cx + r * kotlin.math.cos(a) - pl.width / 2).toInt(), (cy + r * kotlin.math.sin(a) - pl.height / 2).toInt())
                        }
                    }
                }
            }
        } else {
            c.steps.forEachIndexed { i, st ->
                StepBox(i + 1, st, accent, i < shown)
                if (i < c.steps.lastIndex) PText("  ▼", if (i + 1 < shown) dim else Color.Transparent, 16.sp)
            }
        }
    }
}

@Composable
private fun StepBox(n: Int, text: String, accent: Color, visible: Boolean) {
    val a = if (visible) 1f else 0f
    Row(
        Modifier.drawBehind {
            val p = 3.dp.toPx()
            drawRect(Color.Black.copy(alpha = a))
            drawRect(accent.copy(alpha = a), Offset(p, 0f), Size(size.width - 2 * p, p))
            drawRect(accent.copy(alpha = a), Offset(p, size.height - p), Size(size.width - 2 * p, p))
            drawRect(accent.copy(alpha = a), Offset(0f, p), Size(p, size.height - 2 * p))
            drawRect(accent.copy(alpha = a), Offset(size.width - p, p), Size(p, size.height - 2 * p))
        }.padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        PText("$n", accent.copy(alpha = a), 18.sp)
        Spacer(Modifier.width(10.dp))
        PText(text, accent.copy(alpha = 0.9f * a), 16.sp, bold = false, maxLines = 2)
    }
}

// ---------------------------------------------------------------- handen
private val HAND = listOf(
    "..##.##.##..",
    ".#oo#oo#oo#.",
    ".#oo#oo#oo#.",
    ".#oo#oo#oo##",
    ".#oooooooo#o#",
    "##oooooooo#o#",
    "#o#ooooooo#o#",
    "#oo#ooooooo#.",
    ".#oo#oooooo#.",
    "..#ooooooo#..",
    "...#######...",
    "...#++++#....",
)

/** Pixelhand van de robot (rechterhand gespiegeld). */
@Composable
fun PixelHand(color: Color, mirror: Boolean, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val px = size.width / 13f
        for (y in HAND.indices) for (x in HAND[y].indices) {
            val ch = HAND[y][x]
            if (ch == '.') continue
            val c = when (ch) { '#' -> color; 'o' -> Color.Black; else -> color.copy(alpha = 0.5f) }
            val xx = if (mirror) 12 - x else x
            drawRect(c, Offset(xx * px, y * px), Size(px * 0.95f, px * 0.95f))
        }
    }
}
