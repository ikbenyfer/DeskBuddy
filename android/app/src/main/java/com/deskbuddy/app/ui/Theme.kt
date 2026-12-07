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
    background = Color(0xFF0B0C10), onBackground = Color(0xFFECEEF2), surface = Color(0xFF14161C),
    onSurface = Color(0xFFECEEF2), surfaceVariant = Color(0xFF1B1E26), onSurfaceVariant = Color(0xFF8A90A0),
    outline = Color(0xFF2A2E39), error = Bad,
)
private val Light = lightColorScheme(
    primary = Color(0xFF0891B2), onPrimary = Color.White, secondary = NeonBlue, onSecondary = Color.White,
    background = Color(0xFFF6F6F4), onBackground = Color(0xFF16181D), surface = Color.White,
    onSurface = Color(0xFF16181D), surfaceVariant = Color(0xFFEBEBE8), onSurfaceVariant = Color(0xFF6B6F78),
    outline = Color(0xFFD9D9D5), error = Color(0xFFDC2626),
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
