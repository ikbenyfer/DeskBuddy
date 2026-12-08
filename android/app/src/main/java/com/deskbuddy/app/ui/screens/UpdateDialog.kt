package com.deskbuddy.app.ui.screens

import android.app.Activity
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.deskbuddy.app.BuildConfig
import com.deskbuddy.app.update.Updater

/** Het update-venster: nieuwe versie → "Nu updaten" → downloaden met voortgang → installeren. */
@Composable
fun UpdateDialog() {
    val ctx = LocalContext.current
    val activity = ctx as? Activity ?: return
    val scope = rememberCoroutineScope()
    val st by Updater.state.collectAsState()
    val close = { Updater.dialogOpen.value = false }

    AlertDialog(
        onDismissRequest = close,
        icon = { Icon(Icons.Outlined.SystemUpdate, null) },
        title = {
            Text(
                when (val s = st) {
                    is Updater.State.Available -> "Update beschikbaar: v${s.info.version}"
                    is Updater.State.Downloading -> "Downloaden… ${s.percent}%"
                    is Updater.State.Ready -> "Klaar om te installeren"
                    is Updater.State.Failed -> "Update mislukt"
                    is Updater.State.UpToDate -> "Helemaal bijgewerkt"
                    else -> "Updates zoeken…"
                }
            )
        },
        text = {
            Column {
                when (val s = st) {
                    is Updater.State.Available ->
                        Text(s.info.notes.ifBlank { "Er is een nieuwe versie van DeskBuddy." } +
                            "\n\nJe hebt nu v${BuildConfig.VERSION_NAME}.")
                    is Updater.State.Downloading ->
                        LinearProgressIndicator(progress = { s.percent / 100f }, modifier = Modifier.fillMaxWidth().padding(top = 8.dp))
                    is Updater.State.Ready ->
                        Text(
                            if (Updater.canInstall(activity)) "Tik op Installeren en daarna op Bijwerken in het Android-scherm."
                            else "Android vraagt eenmalig toestemming: zet 'Toestaan uit deze bron' aan voor DeskBuddy, " +
                                "ga terug en tik nog een keer op Installeren."
                        )
                    is Updater.State.Failed -> Text(s.message)
                    is Updater.State.UpToDate -> Text("Je hebt de nieuwste versie (v${s.version}).")
                    else -> LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 8.dp))
                }
            }
        },
        confirmButton = {
            when (val s = st) {
                is Updater.State.Available -> Button(onClick = { Updater.download(activity, scope, s.info) }) { Text("Nu updaten") }
                is Updater.State.Ready -> Button(onClick = { Updater.install(activity) }) { Text("Installeren") }
                is Updater.State.Failed -> if (s.info != null) {
                    Button(onClick = { Updater.download(activity, scope, s.info) }) { Text("Opnieuw") }
                } else {
                    Button(onClick = close) { Text("Ok") }
                }
                is Updater.State.Downloading -> {}
                else -> Button(onClick = close) { Text("Ok") }
            }
        },
        dismissButton = {
            if (st !is Updater.State.UpToDate && st !is Updater.State.Checking) {
                TextButton(onClick = close) { Text(if (st is Updater.State.Downloading) "Op achtergrond" else "Later") }
            }
        },
    )
}

/** Kleine knop op het hoofdscherm die verschijnt zodra er een update is. */
@Composable
fun UpdateChip(modifier: Modifier = Modifier, accent: Color) {
    val st by Updater.state.collectAsState()
    val label = when (val s = st) {
        is Updater.State.Available -> "Update v${s.info.version}"
        is Updater.State.Downloading -> "Update ${s.percent}%"
        is Updater.State.Ready -> "Installeer update"
        is Updater.State.Failed -> if (s.info != null) "Update" else return
        else -> return
    }
    Row(
        modifier
            .background(accent.copy(alpha = 0.18f), RoundedCornerShape(50))
            .clickable { Updater.dialogOpen.value = true }
            .padding(horizontal = 12.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Outlined.SystemUpdate, null, Modifier.size(16.dp), tint = accent)
        Text("  $label", color = accent, style = MaterialTheme.typography.labelLarge)
    }
}
