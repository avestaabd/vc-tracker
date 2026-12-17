package ir.vctracker.app

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.time.DayOfWeek
import java.time.LocalTime
import java.time.ZonedDateTime
import java.util.concurrent.TimeUnit

object Notify {
    fun channels(ctx: Context) {
        if (Build.VERSION.SDK_INT < 26) return
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("vc", "VC", NotificationManager.IMPORTANCE_DEFAULT))
        nm.createNotificationChannel(NotificationChannel("class", "Classes", NotificationManager.IMPORTANCE_HIGH))
    }

    fun show(ctx: Context, id: Int, title: String, body: String, channel: String = "vc", join: String? = null, url: String? = null) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        channels(ctx)
        val open = (if (url.isNullOrEmpty()) Intent(ctx, MainActivity::class.java) else Intent(Intent.ACTION_VIEW, android.net.Uri.parse(url)))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (join != null) open.putExtra("join", join)
        val pi = PendingIntent.getActivity(ctx, id, open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, channel).setSmallIcon(R.drawable.ic_note)
            .setContentTitle(title).setContentText(body).setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setContentIntent(pi).setAutoCancel(true)
            .setPriority(if (channel == "class") NotificationCompat.PRIORITY_HIGH else NotificationCompat.PRIORITY_DEFAULT)
        NotificationManagerCompat.from(ctx).notify(id, n.build())
    }
}

class SyncWorker(ctx: Context, p: WorkerParameters) : Worker(ctx, p) {
    override fun doWork(): Result {
        val ctx = applicationContext
        try {
            Sync.run(ctx).forEachIndexed { i, (t, b) -> Notify.show(ctx, 1000 + (t + b).hashCode() % 100000 + i, t, b) }
        } catch (e: Exception) { /* error is stored in state and shown in the app */ }
        Sync.reminders(ctx).forEach { (t, b) -> Notify.show(ctx, 2000 + (t + b).hashCode() % 100000, t, b) }
        Update.ping(ctx)
        Summary.maybeAuto(ctx)
        return Result.success()
    }

    companion object {
        // Exactly one scheduled sync, ever: KEEP ignores a repeat enqueue while one is pending, and
        // Sync.run/@Synchronized together with Sync.reminders keep this worker from overlapping a
        // manual tap — the same idea as the desktop sync lock file.
        fun schedule(ctx: Context) {
            val req = PeriodicWorkRequestBuilder<SyncWorker>(1, TimeUnit.HOURS)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
            WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("vc-sync", ExistingPeriodicWorkPolicy.KEEP, req)
        }
    }
}

/** Class reminders: one alarm per class at its next start, with a "join" tap action. */
class ClassAlarm : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val key = intent.getStringExtra("key") ?: return
        val cfg = Store.config(ctx)
        val c = cfg.optJSONObject("classes")?.optJSONObject(key) ?: return
        val fa = cfg.optString("lang") == "fa"
        Notify.show(ctx, 3000 + key.hashCode() % 10000,
            if (fa) "کلاس ${c.optString("name")} شروع می‌شود" else "${c.optString("name")} is starting",
            if (fa) "برای ورود به کلاس بزن" else "Tap to join the class", "class", join = key)
        schedule(ctx)
    }

    companion object {
        private val DAYS = mapOf("Saturday" to DayOfWeek.SATURDAY, "Sunday" to DayOfWeek.SUNDAY, "Monday" to DayOfWeek.MONDAY,
            "Tuesday" to DayOfWeek.TUESDAY, "Wednesday" to DayOfWeek.WEDNESDAY, "Thursday" to DayOfWeek.THURSDAY, "Friday" to DayOfWeek.FRIDAY)

        fun schedule(ctx: Context) {
            val am = ctx.getSystemService(AlarmManager::class.java)
            val cfg = Store.config(ctx)
            val early = cfg.optLong("class_early_min", 2)
            val classes = cfg.optJSONObject("classes") ?: return
            val now = ZonedDateTime.now()
            for (key in classes.keys()) {
                val c = classes.getJSONObject(key)
                val pi = PendingIntent.getBroadcast(ctx, key.hashCode(), Intent(ctx, ClassAlarm::class.java).putExtra("key", key),
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
                am.cancel(pi)
                if (!c.optBoolean("remind", true)) continue
                val start = try { LocalTime.parse(c.optString("start", "08:00")) } catch (e: Exception) { continue }
                val days = c.optJSONArray("days") ?: continue
                val wanted = (0 until days.length()).mapNotNull { DAYS[days.getString(it)] }.toSet()
                val next = (0..7).map { now.toLocalDate().plusDays(it.toLong()) }.filter { it.dayOfWeek in wanted }
                    .map { it.atTime(start).atZone(now.zone).minusMinutes(early) }.firstOrNull { it.isAfter(now.plusSeconds(30)) } ?: continue
                am.setWindow(AlarmManager.RTC_WAKEUP, next.toInstant().toEpochMilli(), 3 * 60_000L, pi)
            }
        }
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) { ClassAlarm.schedule(ctx); SyncWorker.schedule(ctx) }
    }
}
