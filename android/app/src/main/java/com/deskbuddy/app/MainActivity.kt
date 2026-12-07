package com.deskbuddy.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.deskbuddy.app.net.PairRequest
import com.deskbuddy.app.net.PairUri
import com.deskbuddy.app.overlay.FloatingBuddyService
import com.deskbuddy.app.ui.AuroraBackground
import com.deskbuddy.app.ui.Cyan
import com.deskbuddy.app.ui.DeskBuddyTheme
import com.deskbuddy.app.ui.isDark
import com.deskbuddy.app.ui.screens.AiSettingsScreen
import com.deskbuddy.app.ui.screens.DashboardScreen
import com.deskbuddy.app.ui.screens.HistoryScreen
import com.deskbuddy.app.ui.screens.MainScreen
import com.deskbuddy.app.ui.screens.MemoryScreen
import com.deskbuddy.app.ui.screens.SettingsScreen
import com.deskbuddy.app.update.UpdateChecker
import com.deskbuddy.app.update.UpdateInfo
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlinx.coroutines.launch

enum class Screen { MAIN, SETTINGS, AI, MEMORY, HISTORY, DASHBOARD }

class MainActivity : ComponentActivity() {
    private val vm: BuddyViewModel by viewModels()
    private val pendingPair = mutableStateOf<PairRequest?>(null)
    private val screenRequest = mutableStateOf<Screen?>(null)
    private val update = mutableStateOf<UpdateInfo?>(null)

    private val micPerm = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        vm.onMicPermission(ok)
        if (!ok) vm.showToast("Zonder microfoon kun je alleen typen.")
    }
    private val notifPerm = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }
    private val scan = registerForActivityResult(ScanContract()) { r ->
        val text = r.contents ?: return@registerForActivityResult
        val req = PairUri.parse(text)
        if (req == null) vm.showToast("Dit is geen DeskBuddy-koppelcode.")
        else { pendingPair.value = req; screenRequest.value = Screen.SETTINGS }
    }
    private val overlayPerm = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (Settings.canDrawOverlays(this)) { vm.prefs.update { it.copy(floating = true) }; FloatingBuddyService.start(this) }
        else vm.showToast("Zonder toestemming kan het zwevende icoon niet getoond worden.")
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        handleIntent(intent)

        val hasMic = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        if (hasMic) vm.onMicPermission(true) else micPerm.launch(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= 33 && vm.prefs.settings.value.floating &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
        if (vm.prefs.settings.value.floating) FloatingBuddyService.start(this)
        if (vm.prefs.settings.value.autoUpdate) checkUpdate(silent = true)

        lifecycleScope.launch {
            vm.toast.collect { t -> if (t != null) { Toast.makeText(this@MainActivity, t, Toast.LENGTH_LONG).show(); vm.clearToast() } }
        }

        setContent {
            val settings by vm.prefs.settings.collectAsState()
            val dark = isDark(settings.theme)
            var screen by rememberSaveable { mutableStateOf(Screen.MAIN) }
            val req by screenRequest
            LaunchedEffect(req) { req?.let { screen = it; screenRequest.value = null } }
            BackHandler(enabled = screen != Screen.MAIN) {
                screen = if (screen in listOf(Screen.AI, Screen.MEMORY)) Screen.SETTINGS else Screen.MAIN
            }
            DeskBuddyTheme(dark) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    val back = { screen = Screen.MAIN }
                    if (screen != Screen.MAIN) AuroraBackground(Cyan.copy(alpha = 0.6f), dark)
                    when (screen) {
                        Screen.MAIN -> MainScreen(vm, dark,
                            onSettings = { screen = Screen.SETTINGS },
                            onHistory = { screen = Screen.HISTORY },
                            onDashboard = { screen = Screen.DASHBOARD })
                        Screen.SETTINGS -> SettingsScreen(vm,
                            onBack = back,
                            onScanQr = { startScan() },
                            onOpen = { key ->
                                screen = when (key) {
                                    "ai" -> Screen.AI; "memory" -> Screen.MEMORY
                                    "history" -> Screen.HISTORY; "dashboard" -> Screen.DASHBOARD; else -> Screen.SETTINGS
                                }
                            },
                            onFloatingToggle = { on -> setFloating(on) },
                            onCheckUpdate = { checkUpdate(silent = false) },
                            pendingPair = pendingPair.value,
                            onPairHandled = { pendingPair.value = null })
                        Screen.AI -> AiSettingsScreen(vm) { screen = Screen.SETTINGS }
                        Screen.MEMORY -> MemoryScreen(vm) { screen = Screen.SETTINGS }
                        Screen.HISTORY -> HistoryScreen(vm, back)
                        Screen.DASHBOARD -> DashboardScreen(vm, back)
                    }
                    update.value?.let { u ->
                        AlertDialog(
                            onDismissRequest = { update.value = null },
                            title = { Text("Update beschikbaar: v${u.version}") },
                            text = { Text(u.notes.ifBlank { "Er is een nieuwe versie van DeskBuddy." }) },
                            confirmButton = {
                                Button(onClick = {
                                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u.apkUrl)))
                                    update.value = null
                                }) { Text("Downloaden") }
                            },
                            dismissButton = { TextButton(onClick = { update.value = null }) { Text("Later") } },
                        )
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    override fun onStart() { super.onStart(); vm.onForeground(true) }
    override fun onStop() { vm.onForeground(false); super.onStop() }

    private fun handleIntent(i: Intent?) {
        if (i == null) return
        i.data?.let { uri ->
            PairUri.parse(uri.toString())?.let { pendingPair.value = it; screenRequest.value = Screen.SETTINGS }
        }
        if (i.getBooleanExtra(EXTRA_LISTEN, false)) {
            i.removeExtra(EXTRA_LISTEN)
            screenRequest.value = Screen.MAIN
            window.decorView.postDelayed({ vm.startListening() }, 400)
        }
    }

    private fun startScan() {
        scan.launch(ScanOptions().setPrompt("Scan de QR-code in het DeskBuddy-venster op je pc")
            .setDesiredBarcodeFormats(ScanOptions.QR_CODE).setBeepEnabled(false).setOrientationLocked(false))
    }

    private fun setFloating(on: Boolean) {
        if (!on) { vm.prefs.update { it.copy(floating = false) }; FloatingBuddyService.stop(this); return }
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
        if (Settings.canDrawOverlays(this)) { vm.prefs.update { it.copy(floating = true) }; FloatingBuddyService.start(this) }
        else {
            vm.showToast("Sta 'Weergeven over andere apps' toe voor DeskBuddy.")
            overlayPerm.launch(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
        }
    }

    private fun checkUpdate(silent: Boolean) {
        lifecycleScope.launch {
            UpdateChecker.check().fold(
                onSuccess = { u -> if (u != null) update.value = u else if (!silent) vm.showToast("Je hebt de nieuwste versie (${BuildConfig.VERSION_NAME}).") },
                onFailure = { e -> if (!silent) vm.showToast("Kon niet op updates controleren: ${e.message}") },
            )
        }
    }

    companion object { const val EXTRA_LISTEN = "listen" }
}
