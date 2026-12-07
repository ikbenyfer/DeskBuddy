package com.deskbuddy.app.ui.robot

import android.util.Base64
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PointMode
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlinx.coroutines.launch

/**
 * Wereldbol in pixelstijl: land als blokjes (Natural Earth 1:110m, publiek domein, 2 graden raster),
 * orthografische 3D-projectie, draait naar een plek en markeert die.
 */
private const val LAND_MASK_B64 =
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAfAP8DAAAAAAAAAAAAAAAA" +
    "AAAAAADo//z//wcAAAAAAAACAAAAAAAAAAAAhvvw//8PAPABAAAAwAMAAAAAAAAAwADkw////wEABAAAAABgAAAAAAAAAADAUT8A/v8PAAAAAAwA/j8AuAEA" +
    "AAAAcBHtDcD/fwAAAAAwAPz/fwMAABCAAQD5w/wD8P8FAAAMAIL7//9//xOAAP/ff0668QD/HwAA+A8At///////v3/w/////x8++B8AAOD/1//7////////" +
    "jP////+/+AE/gAcAn9f//////////w/w/////wEs4AEAAHz+////////////gL////8HeAAcAADg5///////////9ADgAf7/f4AnAAAAAH78////////H0QA" +
    "AAiA//8f8AcAAIBB4////////38ADwAQAOD//5//AQAAHAT/////////A3AAAAAA/v//+T8AAGDz//////////8DAQAAAMD/////AwAAsP//////////LwAA" +
    "AAAA6P///2IAAAD+//////////8CAAAAAAD///8/CAAA4P//////////JwAAAAAA8P///wYAAAD+/un//////z8AAAAAAAD///8HAAAA/pgP/P//////MQAA" +
    "AAAA8P//PwAAAMBD9v7//////wcBAAAAAAD///8AAAAAPkD7//////8hEAAAAAAA4P//DwAAAIDhAv//////f8YAAAAAAAD8//8AAAAA+AdE//////8jDwAA" +
    "AAAAgP//AwAAAMD/APD/////PxgAAAAAAADw/x8AAAAA/n/v//////8HAAAAAAAAAPwDAgAAAOD////7////fwAAAAAAAACgHyAAAACA//9/f/7///8DAAAA" +
    "AAAAAPQBAAAAAPj//+cv+P//PwAAAAAAAAAAHjAAAADA/////g/+//8EAAAAAAAAAOBhCAAAAP7//99/4D//AAAAAAAAAAAAPAMEAADA////+Qf84BcAAAAA" +
    "AAAAAAA/AAAAAPz//58fgAf+QAAAAAAAAAAAAA8AAADg////ewA4gA8EAAAAAAAAAADAAAAAAPz//38BgAP4QQAAAAAAAAAAAAgPAADA////zwAwgAwQAAAA" +
    "AAAAAAAA9Q8AAPj///8HAAVIAAAAAAAAAAAAAID/AQAA////fwBAAAAQAAAAAAAAAAAA+P8AAGDh//8DAAA0GAAAAAAAAAAAAID/HwAAAPj/HwAAgMIBAAAA" +
    "AAAAAAAA/P8BAACA//8AAAAYXgAAAAAAAAAAAMD/fwAAAPz/BwAAAOOBAQAAAAAAAAAA/P8/AACA/z8AAABgbtQBAAAAAAAAAOD//w8AAPD/AwAAAAQIeAAA" +
    "AAAAAAAA/P//AQAA/z8AAACAA4APAQAAAAAAAID//w8AAPD/AwAAAAARsEAAAAAAAAAA+P9/AAAA/j8AAAAAAAAAAAAAAAAAAAD//wcAAPD/QwAAAACAIwAA" +
    "AAAAAAAA8P9/AAAA/z8EAAAAAD8GIAAAAAAAAAD8/wMAAPD/cQAAAAD4ZwAAAAAAAAAAgP8/AAAA/w8HAAAAgP8HAAAAAAAAAAD4/wMAAOD/MAAAAAD//wEB" +
    "AAAAAAAAgP8PAAAA/g8DAAAA+P8fAAAAAAAAAAD4PwAAAOB/EAAAAID//wMAAAAAAAAAgP8DAAAA/AMAAAAA+P9/AAAAAAAAAAD8HwAAAMA/AAAAAID//wcA" +
    "AAAAAAAAwP8BAAAA+AEAAAAA8P9/AAAAAAAAAAD8DwAAAIAPAAAAAAAP/gMAAAAAAAAAwB8AAAAAAAAAAAAAEIAfAAEAAAAAAAD+AwAAAAAAAAAAAAAA8AEg" +
    "AAAAAAAA4AcAAAAAAAAAAAAAAAAAAAYAAAAAAABeAAAAAAAAAAAAAAAAwAAwAAAAAAAAwAMAAAAAAAAAAAAAAAAIgAEAAAAAAAAeAAAAAAAAAAAAAAAAAAAM" +
    "AAAAAAAA4AEAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAABAAAAAAAAAAAAAAAAcAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAA" +
    "AAAAAAAAwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMAAAAAAAB4AEDwn/8HAAAAAAAAAAAwAAAAAACA/P/h/////w8A" +
    "AAAAAAAAwAcAAAD4////z///////PwAAAAAAHALwAACA//////////////8HAADw/y///wMAAP7/////////////HwAA+P///38AAID///////////////8A" +
    "APL/////BwAO////////////////DwAA8P////8HEPD//////////////z8AAOD/////////////////////////H/AfwP//////////////////////////" +
    "////////////////////////////////////////////////////////////"

private class GlobePoints(val sinLat: FloatArray, val cosLat: FloatArray, val lon: FloatArray)

private val GLOBE: GlobePoints by lazy {
    val bits = Base64.decode(LAND_MASK_B64, Base64.DEFAULT)
    val sl = ArrayList<Float>(); val cl = ArrayList<Float>(); val lo = ArrayList<Float>()
    for (row in 0 until 90) {
        val lat = (90.0 - (row + 0.5) * 2.0) * PI / 180.0
        // Minder punten richting de polen, zodat de blokjes gelijkmatig verdeeld zijn.
        val step = max(1, (1.0 / max(cos(lat), 0.08)).roundToInt())
        var col = 0
        while (col < 180) {
            val i = row * 180 + col
            if ((bits[i shr 3].toInt() shr (i and 7)) and 1 == 1) {
                sl.add(sin(lat).toFloat()); cl.add(cos(lat).toFloat())
                lo.add(((-180.0 + (col + 0.5) * 2.0) * PI / 180.0).toFloat())
            }
            col += step
        }
    }
    GlobePoints(sl.toFloatArray(), cl.toFloatArray(), lo.toFloatArray())
}

@Composable
fun PixelGlobe(lat: Double, lon: Double, accent: Color, modifier: Modifier = Modifier, key: Any = Unit) {
    val targetLon = (lon * PI / 180.0).toFloat()
    val targetLat = (lat.coerceIn(-55.0, 55.0) * PI / 180.0).toFloat()
    val rotLon = remember(key) { Animatable(targetLon - 2.6f) }
    val rotLat = remember(key) { Animatable(0f) }
    LaunchedEffect(key) {
        kotlinx.coroutines.coroutineScope {
            launch { rotLon.animateTo(targetLon, tween(2400, easing = FastOutSlowInEasing)) }
            launch { rotLat.animateTo(targetLat, tween(2400, easing = FastOutSlowInEasing)) }
        }
    }
    val inf = rememberInfiniteTransition(label = "globe")
    val t by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(1400, easing = LinearEasing)), label = "pulse")
    val sway by inf.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(9000, easing = LinearEasing)), label = "sway")
    val marker = Color(0xFFFBBF24)
    val g = GLOBE
    Canvas(modifier) {
        val r = min(size.width, size.height) * 0.46f
        val c = Offset(size.width / 2f, size.height / 2f)
        val dot = max(2f, r / 46f)
        // Na het draaien wiegt de bol heel zacht heen en weer.
        val l0 = rotLon.value + if (!rotLon.isRunning) sin(sway) * 0.06f else 0f
        val p0 = rotLat.value
        val sp0 = sin(p0); val cp0 = cos(p0)
        drawCircle(accent.copy(alpha = 0.10f), r, c)
        drawCircle(accent.copy(alpha = 0.55f), r, c, style = Stroke(dot * 0.8f))
        drawCircle(accent.copy(alpha = 0.12f), r * 1.06f, c, style = Stroke(dot * 0.6f))
        // Vier diepte-lagen: verder naar achteren = donkerder (3D-effect).
        val layers = Array(4) { ArrayList<Offset>(1200) }
        for (i in g.lon.indices) {
            val dl = g.lon[i] - l0
            val cosC = sp0 * g.sinLat[i] + cp0 * g.cosLat[i] * cos(dl)
            if (cosC <= 0f) continue
            val x = g.cosLat[i] * sin(dl)
            val y = cp0 * g.sinLat[i] - sp0 * g.cosLat[i] * cos(dl)
            val layer = min(3, (cosC * 4f).toInt())
            layers[layer].add(Offset(c.x + r * x, c.y - r * y))
        }
        for (k in 0..3) {
            drawPoints(layers[k], PointMode.Points, accent.copy(alpha = 0.35f + 0.65f * (k + 1) / 4f), strokeWidth = dot, cap = StrokeCap.Square)
        }
        // Markering
        val tl = (lat * PI / 180.0).toFloat(); val dl = targetLon - l0
        val cosC = sp0 * sin(tl) + cp0 * cos(tl) * cos(dl)
        if (cosC > 0f) {
            val mx = c.x + r * cos(tl) * sin(dl)
            val my = c.y - r * (cp0 * sin(tl) - sp0 * cos(tl) * cos(dl))
            val ring = dot * (2f + t * 7f)
            drawCircle(marker.copy(alpha = 1f - t), ring, Offset(mx, my), style = Stroke(dot * 0.8f))
            drawRect(marker, Offset(mx - dot * 1.5f, my - dot * 1.5f), Size(dot * 3f, dot * 3f))
            drawRect(Color.White, Offset(mx - dot * 0.5f, my - dot * 0.5f), Size(dot, dot))
        }
    }
}
