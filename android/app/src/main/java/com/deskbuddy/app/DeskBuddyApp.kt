package com.deskbuddy.app

import android.app.Application
import com.deskbuddy.app.data.ChatHistory
import com.deskbuddy.app.data.MemoryStore
import com.deskbuddy.app.data.Prefs
import com.deskbuddy.app.net.AgentConnection
import com.deskbuddy.app.voice.Speaker

class DeskBuddyApp : Application() {
    lateinit var prefs: Prefs
    lateinit var memory: MemoryStore
    lateinit var history: ChatHistory
    lateinit var connection: AgentConnection
    lateinit var speaker: Speaker

    override fun onCreate() {
        super.onCreate()
        instance = this
        prefs = Prefs(this)
        memory = MemoryStore(this)
        history = ChatHistory(this)
        connection = AgentConnection(this, prefs)
        speaker = Speaker(this)
        connection.connect()
    }

    companion object {
        lateinit var instance: DeskBuddyApp
            private set
    }
}
