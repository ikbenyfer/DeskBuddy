package com.deskbuddy.app.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import com.deskbuddy.app.data.ThemeMode

val Cyan = Color(0xFF22D3EE)
val NeonBlue = Color(0xFF3B82F6)
val Ok = Color(0xFF34D399)
val Bad = Color(0xFFF87171)
val Warn = Color(0xFFFBBF24)

private val Dark = darkColorScheme(
    primary = Cyan, onPrimary = Color(0xFF00141A), secondary = NeonBlue, onSecondary = Color.White,
    background = Color(0xFF070B16), onBackground = Color(0xFFE6F4FF), surface = Color(0xFF0F1729),
    onSurface = Color(0xFFE6F4FF), surfaceVariant = Color(0xFF16213A), onSurfaceVariant = Color(0xFF9FB3D6),
    outline = Color(0xFF26355A), error = Bad,
)
private val Light = lightColorScheme(
    primary = Color(0xFF0891B2), onPrimary = Color.White, secondary = NeonBlue, onSecondary = Color.White,
    background = Color(0xFFEFF5FB), onBackground = Color(0xFF0B1324), surface = Color.White,
    onSurface = Color(0xFF0B1324), surfaceVariant = Color(0xFFE2EBF6), onSurfaceVariant = Color(0xFF475A7A),
    outline = Color(0xFFC3D1E4), error = Color(0xFFDC2626),
)

@Composable
fun isDark(mode: ThemeMode): Boolean = when (mode) {
    ThemeMode.SYSTEM -> isSystemInDarkTheme()
    ThemeMode.DARK -> true
    ThemeMode.LIGHT -> false
}

@Composable
fun DeskBuddyTheme(dark: Boolean, content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (dark) Dark else Light, content = content)
}
