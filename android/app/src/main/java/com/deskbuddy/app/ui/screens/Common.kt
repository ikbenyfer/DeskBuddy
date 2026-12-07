@file:OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)

package com.deskbuddy.app.ui.screens

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.deskbuddy.app.net.ConnState
import com.deskbuddy.app.ui.Bad
import com.deskbuddy.app.ui.Cyan
import com.deskbuddy.app.ui.NeonBlue
import com.deskbuddy.app.ui.Ok
import com.deskbuddy.app.ui.Warn

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SubTopBar(title: String, onBack: () -> Unit, actions: @Composable () -> Unit = {}) {
    TopAppBar(
        title = {
            Text(title, fontWeight = FontWeight.ExtraBold,
                style = MaterialTheme.typography.titleLarge.copy(brush = Brush.horizontalGradient(listOf(Cyan, NeonBlue))))
        },
        navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Terug") } },
        actions = { actions() },
        colors = TopAppBarDefaults.topAppBarColors(containerColor = Color.Transparent),
    )
}

@Composable
fun Section(title: String, modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    val shape = RoundedCornerShape(24.dp)
    val dark = MaterialTheme.colorScheme.background.luminance() < 0.3f
    Column(
        modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 7.dp).clip(shape)
            .background(if (dark) Color(0xCC0F1830) else Color.White)
            .border(1.dp, Brush.linearGradient(listOf(Cyan.copy(alpha = 0.35f), Color.Transparent, NeonBlue.copy(alpha = 0.2f))), shape)
            .padding(18.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(width = 4.dp, height = 16.dp).clip(RoundedCornerShape(2.dp))
                .background(Brush.verticalGradient(listOf(Cyan, NeonBlue))))
            Spacer(Modifier.width(10.dp))
            Text(title, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.size(10.dp))
        content()
    }
}

@Composable
fun StatusDot(state: ConnState, size: Int = 10) {
    val c = when (state) {
        ConnState.CONNECTED -> Ok
        ConnState.CONNECTING -> Warn
        else -> Bad
    }
    Box(Modifier.size(size.dp).background(c, CircleShape))
}

fun connLabel(state: ConnState, pc: String): String = when (state) {
    ConnState.CONNECTED -> pc.ifBlank { "Verbonden" }
    ConnState.CONNECTING -> "Verbinden…"
    ConnState.OFFLINE -> "${pc.ifBlank { "Pc" }} offline"
    ConnState.NO_PC -> "Geen pc gekoppeld"
    ConnState.UNPAIRED -> "Opnieuw koppelen"
    ConnState.CERT_CHANGED -> "Pc veranderd — scan QR opnieuw"
}

@Composable
fun rememberB64Image(b64: String?): ImageBitmap? = remember(b64) {
    if (b64 == null) null else runCatching {
        val bytes = Base64.decode(b64, Base64.DEFAULT)
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
    }.getOrNull()
}

@Composable
fun LabeledRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.width(130.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, fontWeight = FontWeight.Medium)
    }
}
