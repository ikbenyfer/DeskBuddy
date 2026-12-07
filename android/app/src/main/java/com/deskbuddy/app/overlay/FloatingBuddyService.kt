package com.deskbuddy.app.overlay

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import com.deskbuddy.app.DeskBuddyApp
import com.deskbuddy.app.MainActivity
import com.deskbuddy.app.R
import com.deskbuddy.app.net.ConnState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.sin

/** Zwevend robot-icoon boven andere apps. Tikken opent DeskBuddy en begint te luisteren. */
class FloatingBuddyService : Service() {
    private var view: MiniFace? = null
    private lateinit var wm: WindowManager
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        wm = getSystemService(WINDOW_SERVICE) as WindowManager
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP || !Settings.canDrawOverlays(this)) { stopSelf(); return START_NOT_STICKY }
        startForegroundCompat()
        if (view == null) addBubble()
        return START_STICKY
    }

    private fun startForegroundCompat() {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel(CH, "Zwevende DeskBuddy", NotificationManager.IMPORTANCE_MIN))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, FloatingBuddyService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE)
        val n: Notification = NotificationCompat.Builder(this, CH)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentTitle("DeskBuddy zweeft")
            .setContentText("Tik op de robot om te praten")
            .setContentIntent(open)
            .addAction(0, "Verbergen", stop)
            .setOngoing(true).setPriority(NotificationCompat.PRIORITY_MIN).build()
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0
        ServiceCompat.startForeground(this, 7, n, type)
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun addBubble() {
        val size = (64 * resources.displayMetrics.density).toInt()
        val lp = WindowManager.LayoutParams(
            size, size,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply { gravity = Gravity.TOP or Gravity.START; x = 24; y = 300 }
        val v = MiniFace(this)
        var downX = 0f; var downY = 0f; var startX = 0; var startY = 0; var moved = false
        v.setOnTouchListener { _, e ->
            when (e.action) {
                MotionEvent.ACTION_DOWN -> { downX = e.rawX; downY = e.rawY; startX = lp.x; startY = lp.y; moved = false; true }
                MotionEvent.ACTION_MOVE -> {
                    val dx = e.rawX - downX; val dy = e.rawY - downY
                    if (abs(dx) + abs(dy) > 12) moved = true
                    lp.x = startX + dx.toInt(); lp.y = startY + dy.toInt()
                    wm.updateViewLayout(v, lp); true
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved) startActivity(Intent(this, MainActivity::class.java)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP).putExtra(MainActivity.EXTRA_LISTEN, true))
                    true
                }
                else -> false
            }
        }
        wm.addView(v, lp)
        view = v
        scope.launch { DeskBuddyApp.instance.connection.state.collect { v.online = it == ConnState.CONNECTED; v.invalidate() } }
    }

    override fun onDestroy() {
        scope.cancel()
        view?.let { runCatching { wm.removeView(it) } }
        view = null
        super.onDestroy()
    }

    companion object {
        private const val CH = "floating"
        const val ACTION_STOP = "stop"
        fun start(ctx: Context) {
            if (!Settings.canDrawOverlays(ctx)) return
            val i = Intent(ctx, FloatingBuddyService::class.java)
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
        }
        fun stop(ctx: Context) { ctx.stopService(Intent(ctx, FloatingBuddyService::class.java)) }
    }
}

/** Kleine getekende robotkop met knipperende ogen. */
private class MiniFace(ctx: Context) : View(ctx) {
    var online = false
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)
    private val h = Handler(Looper.getMainLooper())
    private var t = 0f
    private val tick = object : Runnable { override fun run() { t += 0.05f; invalidate(); h.postDelayed(this, 50) } }

    override fun onAttachedToWindow() { super.onAttachedToWindow(); h.post(tick) }
    override fun onDetachedFromWindow() { h.removeCallbacks(tick); super.onDetachedFromWindow() }

    override fun onDraw(c: Canvas) {
        val w = width.toFloat(); val hh = height.toFloat(); val r = w * 0.46f
        val cx = w / 2; val cy = hh / 2 + sin(t) * w * 0.02f
        val accent = if (online) Color.rgb(0, 229, 255) else Color.rgb(120, 130, 150)
        p.style = Paint.Style.FILL
        p.shader = RadialGradient(cx, cy - r * 0.3f, r * 1.2f, Color.rgb(20, 34, 58), Color.rgb(6, 10, 20), Shader.TileMode.CLAMP)
        c.drawRoundRect(RectF(cx - r, cy - r * 0.85f, cx + r, cy + r * 0.85f), r * 0.45f, r * 0.45f, p)
        p.shader = null
        p.style = Paint.Style.STROKE; p.strokeWidth = w * 0.035f; p.color = accent
        c.drawRoundRect(RectF(cx - r, cy - r * 0.85f, cx + r, cy + r * 0.85f), r * 0.45f, r * 0.45f, p)
        // ogen (knipperen ca. elke 4 s)
        val blink = ((t * 20).toInt() % 80) < 3
        p.style = Paint.Style.FILL; p.color = accent
        val ey = cy - r * 0.08f; val ew = r * 0.22f; val eh = if (blink) r * 0.04f else r * 0.3f
        for (dx in listOf(-r * 0.38f, r * 0.38f)) c.drawRoundRect(RectF(cx + dx - ew / 2, ey - eh / 2, cx + dx + ew / 2, ey + eh / 2), ew / 2, ew / 2, p)
        // mondje
        p.style = Paint.Style.STROKE; p.strokeWidth = w * 0.03f; p.strokeCap = Paint.Cap.ROUND
        c.drawArc(RectF(cx - r * 0.25f, cy + r * 0.12f, cx + r * 0.25f, cy + r * 0.48f), 20f, 140f, false, p)
    }
}
