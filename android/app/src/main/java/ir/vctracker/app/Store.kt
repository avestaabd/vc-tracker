package ir.vctracker.app

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** config.json (settings + class schedule) and state.json (synced items) in app storage; login encrypted with the Android Keystore. */
object Store {
    private fun f(ctx: Context, n: String) = File(ctx.filesDir, n)

    private fun read(ctx: Context, n: String) = try { JSONObject(f(ctx, n).readText()) } catch (e: Exception) { JSONObject() }
    private fun write(ctx: Context, n: String, o: JSONObject) {
        val tmp = f(ctx, "$n.tmp"); tmp.writeText(o.toString()); tmp.renameTo(f(ctx, n))
    }

    @Synchronized fun config(ctx: Context): JSONObject {
        val c = read(ctx, "config.json")
        val d = JSONObject().put("lang", "fa").put("site_url", "").put("login", "auto").put("course_names", JSONObject())
            .put("classes", JSONObject()).put("remind_hours", 24).put("class_early_min", 2)
        for (k in d.keys()) if (!c.has(k)) c.put(k, d.get(k))
        return c
    }
    @Synchronized fun saveConfig(ctx: Context, c: JSONObject) = write(ctx, "config.json", c)
    @Synchronized fun state(ctx: Context) = read(ctx, "state.json")
    @Synchronized fun saveState(ctx: Context, s: JSONObject) = write(ctx, "state.json", s)

    // ---- login
    private const val ALIAS = "vctracker_login"
    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        g.init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return g.generateKey()
    }
    private fun enc(s: String): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(Cipher.ENCRYPT_MODE, key())
        return Base64.encodeToString(c.iv, Base64.NO_WRAP) + ":" + Base64.encodeToString(c.doFinal(s.toByteArray()), Base64.NO_WRAP)
    }
    private fun dec(s: String): String {
        val (iv, ct) = s.split(":")
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, Base64.decode(iv, Base64.NO_WRAP)))
        return String(c.doFinal(Base64.decode(ct, Base64.NO_WRAP)))
    }
    fun encrypt(s: String) = enc(s)
    fun decrypt(s: String) = dec(s)
    fun setLogin(ctx: Context, user: String, pw: String) {
        java.io.File(ctx.filesDir, "vc_session.json").delete()   // a saved sign-in belongs to the old account: never reuse it
        ctx.getSharedPreferences("login", 0).edit().putString("u", enc(user)).putString("p", enc(pw)).apply()
    }
    fun login(ctx: Context): Pair<String, String>? {
        val p = ctx.getSharedPreferences("login", 0)
        val u = p.getString("u", null) ?: return null; val pw = p.getString("p", null) ?: return null
        return try { dec(u) to dec(pw) } catch (e: Exception) { null }
    }
}

/** One logged-in VC session shared by sync, "open on VC" and class joining (reused for 20 minutes). */
object Session {
    private var vc: Vc? = null
    private var at = 0L

    @Synchronized fun get(ctx: Context, fresh: Boolean = false): Vc {
        val cfg = Store.config(ctx)
        val site = cfg.optString("site_url")
        if (site.isEmpty()) throw IllegalStateException(if (cfg.optString("lang") == "fa") "اول آدرس VC را در تنظیمات وارد کن" else "Set your VC address in Settings first")
        val (u, p) = Store.login(ctx) ?: throw IllegalStateException(if (cfg.optString("lang") == "fa") "نام کاربری و رمز را در تنظیمات وارد کن" else "Enter your username and password in Settings")
        val now = System.currentTimeMillis()
        vc?.let { if (!fresh && it.base == site.trimEnd('/') && now - at < 20 * 60_000) return it }
        val v = Vc(site, ctx)
        if (v.trySavedSession(ctx)) { vc = v; at = now; return v }   // saved cookies still alive: skip the full login
        v.login(u, p, cfg.optString("login", "auto"), cfg.optString("login_way").ifEmpty { null })
        v.saveSession(ctx)                                            // so the next sync can try them first
        if (v.way != null && v.way != cfg.optString("login_way")) Store.saveConfig(ctx, cfg.put("login_way", v.way))
        vc = v; at = now
        return v
    }
    @Synchronized fun reset() { vc = null }
}
