package ir.vctracker.app

import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId

object Jalali {
    val MONTHS = listOf("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")
    private val WEEK_FA = listOf("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه")
    private val WEEK_EN = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    val IRAN: ZoneId = ZoneId.of("Asia/Tehran")

    fun toGregorian(jy0: Int, jm: Int, jd: Int): Triple<Int, Int, Int> {
        val jy = jy0 + 1595
        var days = -355668 + 365 * jy + (jy / 33) * 8 + ((jy % 33) + 3) / 4 + jd + if (jm < 7) (jm - 1) * 31 else (jm - 7) * 30 + 186
        var gy = 400 * (days / 146097); days %= 146097
        if (days > 36524) {
            days -= 1; gy += 100 * (days / 36524); days %= 36524
            if (days >= 365) days += 1
        }
        gy += 4 * (days / 1461); days %= 1461
        if (days > 365) { gy += (days - 1) / 365; days = (days - 1) % 365 }
        var gd = days + 1
        val leap = (gy % 4 == 0 && gy % 100 != 0) || gy % 400 == 0
        val ml = intArrayOf(31, if (leap) 29 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
        var gm = 1
        for (i in 0 until 12) { gm = i + 1; if (gd <= ml[i]) break; gd -= ml[i] }
        return Triple(gy, gm, gd)
    }

    fun fromGregorian(gy: Int, gm: Int, gd: Int): Triple<Int, Int, Int> {
        val gdm = intArrayOf(0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
        val gy2 = if (gm > 2) gy + 1 else gy
        var days = 355666 + 365 * gy + (gy2 + 3) / 4 - (gy2 + 99) / 100 + (gy2 + 399) / 400 + gd + gdm[gm - 1]
        var jy = -1595 + 33 * (days / 12053); days %= 12053
        jy += 4 * (days / 1461); days %= 1461
        if (days > 365) { jy += (days - 1) / 365; days = (days - 1) % 365 }
        val jm = if (days < 186) 1 + days / 31 else 7 + (days - 186) / 30
        val jd = 1 + if (days < 186) days % 31 else (days - 186) % 30
        return Triple(jy, jm, jd)
    }

    /** Persian/Arabic digits -> Latin (shared with ScheduleGuess's text parser). */
    fun latin(s: String) = s.map { ch ->
        when (ch) { in '۰'..'۹' -> '0' + (ch - '۰'); in '٠'..'٩' -> '0' + (ch - '٠'); else -> ch }
    }.joinToString("")

    private val DATE_RE = Regex("(\\d{1,2})\\s+(" + MONTHS.joinToString("|") + ")\\s+(\\d{4})،?\\s*(\\d{1,2}):(\\d{2})\\s*(صبح|عصر)")

    /** '20 مهر 1405، 11:59 عصر' -> unix seconds (Iran time). */
    fun parse(s: String): Long? {
        val m = DATE_RE.find(latin(s)) ?: return null
        val (d, mon, y, hh, mm, ap) = m.destructured
        val h = hh.toInt() % 12 + if (ap == "عصر") 12 else 0
        val (gy, gm, gd) = toGregorian(y.toInt(), MONTHS.indexOf(mon) + 1, d.toInt())
        return LocalDateTime.of(gy, gm, gd, h, mm.toInt()).atZone(IRAN).toEpochSecond()
    }

    private val ACT_RE = Regex("(باز شده|باز می‌شود|مهلت|بسته شده|بسته می‌شود|موعد)\\s*:\\s*([^:]+?\\d{1,2}:\\d{2}\\s*(?:صبح|عصر))")

    fun activityDates(text: String): Pair<Long?, Long?> {
        var opens: Long? = null; var due: Long? = null
        for (m in ACT_RE.findAll(latin(text))) {
            val ts = parse(m.groupValues[2])
            if (m.groupValues[1].startsWith("باز")) opens = ts else due = ts
        }
        return opens to due
    }

    fun format(ts: Long, lang: String): String {
        if (ts <= 0) return ""
        val t = Instant.ofEpochSecond(ts).atZone(ZoneId.systemDefault())
        val (_, jm, jd) = fromGregorian(t.year, t.monthValue, t.dayOfMonth)
        val hm = "%02d:%02d".format(t.hour, t.minute)
        return if (lang == "fa") "${WEEK_FA[t.dayOfWeek.value - 1]} $jd ${MONTHS[jm - 1]} $hm".map { if (it in '0'..'9') '۰' + (it - '0') else it }.joinToString("")
        else "${WEEK_EN[t.dayOfWeek.value - 1]} $jd ${MONTHS[jm - 1]} $hm"
    }
}
