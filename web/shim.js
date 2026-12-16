/* Hamkelasi web app (iPhone, or any browser): stands in for the Android app's native bridge (window.Android),
   so the phone UI runs unchanged. Data comes from Moodle's mobile-app web service, which VC sites open to
   browsers (Access-Control-Allow-Origin: *). The password is only used once to get a key from login/token.php;
   only that key is stored, in this browser. Everything stays on the device: there is no Hamkelasi server. */
(function () {
  'use strict';
  const VERSION = 'web-2.1';
  const ONLINE = new Set(['adobeconnect', 'bigbluebuttonbn', 'skyroom', 'zoom', 'jitsi', 'webinar']);
  const LS = { cfg: 'hk_cfg', st: 'hk_state', login: 'hk_login' };
  const DEF = { lang: 'fa', site_url: '', login: 'auto', course_names: {}, classes: {}, remind_hours: 24, class_early_min: 2 };

  const rd = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } };
  const wr = (k, v) => localStorage.setItem(k, JSON.stringify(v));
  const cfg = () => Object.assign({}, DEF, rd(LS.cfg, {}));
  const st = () => rd(LS.st, {});
  const login = () => rd(LS.login, null);
  const now = () => Math.floor(Date.now() / 1000);
  const emit = (ev, data) => setTimeout(() => window.onNative && window.onNative(ev, data), 0);
  const tidy = s => String(s || '').replace(/\s*\[[^\]]*]/g, '').replace(/ي/g, 'ی').replace(/ك/g, 'ک').trim();
  const strip = h => { const d = document.createElement('div'); d.innerHTML = h || ''; return (d.textContent || '').replace(/\s+/g, ' ').trim(); };
  const courseName = (c, id, full) => ((c.course_names || {})[String(id)] || '').trim() || tidy(full);
  const siteOf = u => { u = String(u || '').trim(); if (!u) return ''; if (!/^https?:\/\//.test(u)) u = 'https://' + u; return u.replace(/\/(login|my)(\/.*)?$/, '').replace(/\/+$/, ''); };

  /* ---- Jalali, same output as the Android app's Jalali.format */
  const MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور', 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند'];
  const WFA = ['یکشنبه', 'دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنجشنبه', 'جمعه', 'شنبه'], WEN = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  function g2j(gy, gm, gd) {
    const g = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]; let jy = gy <= 1600 ? 0 : 979; gy -= gy <= 1600 ? 621 : 1600;
    const gy2 = gm > 2 ? gy + 1 : gy; let days = 365 * gy + Math.floor((gy2 + 3) / 4) - Math.floor((gy2 + 99) / 100) + Math.floor((gy2 + 399) / 400) - 80 + gd + g[gm - 1];
    jy += 33 * Math.floor(days / 12053); days %= 12053; jy += 4 * Math.floor(days / 1461); days %= 1461;
    if (days > 365) { jy += Math.floor((days - 1) / 365); days = (days - 1) % 365; }
    const jm = days < 186 ? 1 + Math.floor(days / 31) : 7 + Math.floor((days - 186) / 30); const jd = 1 + (days < 186 ? days % 31 : (days - 186) % 30);
    return [jy, jm, jd];
  }
  function fmt(ts, lang) {
    if (!ts || ts <= 0) return '';
    const t = new Date(ts * 1000), [, jm, jd] = g2j(t.getFullYear(), t.getMonth() + 1, t.getDate());
    const hm = String(t.getHours()).padStart(2, '0') + ':' + String(t.getMinutes()).padStart(2, '0');
    if (lang === 'fa') return `${WFA[t.getDay()]} ${jd} ${MONTHS[jm - 1]} ${hm}`.replace(/\d/g, d => '۰۱۲۳۴۵۶۷۸۹'[d]);
    return `${WEN[t.getDay()]} ${jd} ${MONTHS[jm - 1]} ${hm}`;
  }

  /* ---- Moodle web service. Plain form posts, so the browser sends no preflight. */
  function flat(p, prefix, out) {
    for (const [k, v] of Object.entries(p)) {
      const key = prefix ? `${prefix}[${k}]` : k;
      if (v !== null && typeof v === 'object') flat(v, key, out);
      else if (v !== undefined) out.append(key, typeof v === 'boolean' ? (v ? 1 : 0) : v);
    }
    return out;
  }
  async function post(url, params) {
    let r;
    try { r = await fetch(url, { method: 'POST', body: flat(params, '', new URLSearchParams()) }); }
    catch (e) { throw new Error('network: could not reach ' + new URL(url).host); }
    const txt = await r.text();
    try { return JSON.parse(txt); } catch (e) { throw new Error('VC answered with something that is not data (HTTP ' + r.status + ')'); }
  }
  async function ws(fn, params, L) {
    L = L || login(); if (!L || !L.token) throw new Error(cfg().lang === 'fa' ? 'اول وارد VC شو' : 'Sign in to VC first');
    const d = await post(`${L.site}/webservice/rest/server.php?moodlewsrestformat=json&wsfunction=${fn}`, Object.assign({ wstoken: L.token, wsfunction: fn }, params || {}));
    if (d && d.exception) { const e = new Error(`${fn}: ${d.errorcode || d.message}`); e.code = d.errorcode; throw e; }
    return d;
  }
  const tryWs = async (fn, p, d) => { try { return await ws(fn, p); } catch (e) { if (/network/.test(e.message)) throw e; return d; } };
  async function pool(list, n, f) { const out = []; let i = 0; await Promise.all(Array.from({ length: Math.min(n, list.length) }, async () => { while (i < list.length) { const k = i++; out[k] = await f(list[k]); } })); return out; }

  /* ---- sign in: username + password → key (token.php), or a key pasted from the desktop/Android app */
  let pending = null;
  async function signIn() {
    const c = cfg(), site = siteOf(c.site_url);
    if (!site) throw new Error(c.lang === 'fa' ? 'اول آدرس VC را وارد کن' : 'Set your VC address first');
    if (!pending) { const L = login(); if (L && L.token) return L; throw new Error(c.lang === 'fa' ? 'نام کاربری و رمز را وارد کن' : 'Enter your username and password'); }
    const { user, pw } = pending; let L;
    const asKey = c.login === 'sso' || (!user && /^[a-f0-9]{32}(:\S+)?$/i.test(pw.trim()));
    if (asKey) {                                       // "token" or "token:privatetoken" from Link iPhone
      const [tok, priv] = pw.trim().split(':');
      if (!/^[a-f0-9]{32}$/i.test(tok)) throw new Error(c.lang === 'fa' ? 'این کلید درست نیست. دوباره از «اتصال آیفون» کپی کن.' : 'That key is not right. Copy it again from Link iPhone.');
      L = { site, user: '', token: tok, privatetoken: priv || '' };
    }
    else {
      const d = await post(`${site}/login/token.php`, { username: user, password: pw, service: 'moodle_mobile_app' });
      if (!d.token) {
        const code = d.errorcode || '';
        if (code === 'invalidlogin') throw new Error('VC login failed: Moodle form rejected the username/password');
        if (code === 'enablewsdescription' || code === 'servicenotavailable') throw new Error('this VC has the mobile app switched off, so the web version cannot sign in');
        throw new Error('VC login failed: ' + (d.error || code || 'no key'));
      }
      L = { site, user, token: d.token, privatetoken: d.privatetoken || '' };
    }
    let info;
    try { info = await ws('core_webservice_get_site_info', {}, L); }
    catch (e) {
      if (e.code === 'invalidtoken' || e.code === 'accessexception')
        throw new Error(c.lang === 'fa' ? 'این کلید کار نمی‌کنه (شاید باطل شده). از «اتصال آیفون» یک کلید تازه بساز.' : 'That key does not work (it may have been revoked). Make a new one with Link iPhone.');
      throw e;
    }
    L.userid = info.userid; L.user = L.user || info.username || info.fullname || ''; L.fullname = info.fullname || '';
    wr(LS.login, L); pending = null;
    return L;
  }

  /* ---- sync: the web-service version of the Android app's Sync.run */
  let running = false, progress = '{}';
  const prog = (pct, step, name) => { progress = JSON.stringify({ pct: Math.round(pct), step, name: name || '', at: now() }); };

  async function sync() {
    const c = cfg(), S = st(), fa = c.lang === 'fa', t0 = now();
    prog(3, 'login');
    const L = await signIn();
    prog(8, 'courses');
    let courses = [];
    const tl = await tryWs('core_course_get_enrolled_courses_by_timeline_classification', { classification: 'all', limit: 0, offset: 0, sort: 'fullname' }, null);
    if (tl && tl.courses) courses = tl.courses;
    else courses = (await ws('core_enrol_get_users_courses', { userid: L.userid })) || [];
    const latest = Math.max(0, ...courses.map(x => x.startdate || 0));
    courses = courses.filter(x => (x.startdate || 0) === latest);                       // current semester only
    const ids = courses.map(x => x.id);
    const cidx = Object.fromEntries(ids.map((id, i) => [id, i]));

    // due dates straight from the activity modules
    const assigns = {}, quizzes = {};
    const A = await tryWs('mod_assign_get_assignments', { courseids: ids }, { courses: [] });
    for (const co of A.courses || []) for (const a of co.assignments || []) assigns[a.cmid] = a;
    const Q = await tryWs('mod_quiz_get_quizzes_by_courses', { courseids: ids }, { quizzes: [] });
    for (const q of Q.quizzes || []) quizzes[q.coursemodule] = q;
    const ev = await tryWs('core_calendar_get_action_events_by_timesort', { timesortfrom: latest || t0 - 200 * 86400, limitnum: 50 }, { events: [] });
    const dueEv = {}; for (const e of ev.events || []) { const m = /[?&]id=(\d+)/.exec(e.url || ''); if (m) dueEv[+m[1]] = e.timesort; }

    const old = S.items || {}, firstRun = !S.synced_once, items = {}, names = [], rooms = [], news = [];
    for (const [ci, co] of courses.entries()) {
      const cname = courseName(c, co.id, co.fullname);
      prog(10 + 55 * ci / Math.max(courses.length, 1), 'course', cname);
      names.push({ course_id: co.id, course: cname, full: tidy(co.fullname) });
      const secs = await tryWs('core_course_get_contents', { courseid: co.id, options: [{ name: 'excludecontents', value: 1 }] }, []);
      for (const sec of secs || []) for (const m of sec.modules || []) {
        if (m.modname === 'label' || m.uservisible === false) continue;
        const cmid = m.id, name = strip(m.name);
        if (ONLINE.has(m.modname)) { rooms.push({ course_id: co.id, cmid, mod: m.modname, name, course: cname }); continue; }
        const dates = Object.fromEntries((m.dates || []).map(d => [d.dataid, d.timestamp]));
        const a = assigns[cmid], q = quizzes[cmid];
        const due = (a && a.duedate) || (q && q.timeclose) || dates.duedate || dates.timeclose || dueEv[cmid] || 0;
        const opens = (a && a.allowsubmissionsfromdate) || (q && q.timeopen) || dates.allowsubmissionsfromdate || dates.timeopen || 0;
        const prev = old[cmid];
        items[cmid] = { cmid, mod: m.modname, name, url: m.url || `${L.site}/mod/${m.modname}/view.php?id=${cmid}`, opens, due,
          course_id: co.id, course: cname, assign_id: a ? a.id : 0, submitted: prev ? !!prev.submitted : false, grade: prev ? prev.grade || '' : '',
          late_ok: false, first_seen: prev ? prev.first_seen || t0 : t0, my_status: prev ? prev.my_status || '' : '', note: prev ? prev.note || '' : '' };
        if (!prev && !firstRun) news.push([(fa ? 'جدید در VC: ' : 'New on VC: ') + cname, name]);
        if (prev && prev.due > 0 && due > 0 && prev.due !== due) news.push([(fa ? 'مهلت تغییر کرد: ' : 'Deadline changed: ') + cname, name + ' → ' + fmt(due, c.lang)]);
      }
    }

    // submission status and grade of every assignment (a few at a time)
    const todo = Object.values(items).filter(x => x.mod === 'assign' && x.assign_id);
    let done = 0;
    await pool(todo, 4, async it => {
      const s = await tryWs('mod_assign_get_submission_status', { assignid: it.assign_id }, null);
      prog(66 + 16 * (++done) / Math.max(todo.length, 1), 'course', it.course);
      if (!s) return;
      const sub = (s.lastattempt && (s.lastattempt.submission || s.lastattempt.teamsubmission)) || {};
      it.submitted = sub.status === 'submitted';
      const g = s.feedback && strip(s.feedback.gradefordisplay);
      const prev = old[it.cmid];
      if (g) { if (prev && g !== prev.grade) news.push([(fa ? 'نمره آمد: ' : 'Grade posted: ') + it.course, it.name + ': ' + g]); it.grade = g; }
      it.late_ok = !it.submitted && !!(s.lastattempt && (s.lastattempt.cansubmit || s.lastattempt.canedit));
      if (it.submitted && it.my_status === 'doing') it.my_status = 'done';
    });

    prog(84, 'notifs');
    const N = await tryWs('message_popup_get_popup_notifications', { useridto: L.userid, newestfirst: 1, limit: 30, offset: 0 }, null);
    const notifs = N && N.notifications ? N.notifications.map(n => ({ subject: n.subject, ts: n.timecreated, url: n.contexturl || '' })) : (S.notifs || []);

    prog(92, 'calendar');
    const cmOf = {}; for (const a of Object.values(assigns)) cmOf['assign:' + a.id] = a.cmid; for (const q of Object.values(quizzes)) cmOf['quiz:' + q.id] = q.coursemodule;
    const E = await tryWs('core_calendar_get_calendar_events', { events: { courseids: ids }, options: { userevents: 1, siteevents: 1, timestart: t0 - 35 * 86400, timeend: t0 + 120 * 86400 } }, null);
    const byId = Object.fromEntries(names.map(n => [n.course_id, n.course]));
    const vcEvents = E && E.events ? E.events.map(e => {
      const cm = cmOf[e.modulename + ':' + e.instance] || 0;
      return { id: e.id, name: strip(e.name), type: e.eventtype, mod: e.modulename || '', start: e.timestart, dur: e.timeduration || 0, course_id: e.courseid || 0,
        course: byId[e.courseid] || '', url: cm ? `${L.site}/mod/${e.modulename}/view.php?id=${cm}` : `${L.site}/calendar/view.php?view=day&time=${e.timestart}`, cmid: cm };
    }).sort((a, b) => a.start - b.start) : (S.vc_events || []);

    Object.assign(S, { items, rooms, courses: names, notifs, vc_events: vcEvents, synced_once: true, last_sync: t0, error: '' });
    wr(LS.st, S);
    prog(100, 'done');
    for (const [title, body] of news.slice(0, 5)) notifyLocal(title, body);
    void cidx;
  }

  /* notifications while the app is open (iPhone web apps get no background time without a push server) */
  function notifyLocal(title, body) {
    try { if ('Notification' in window && Notification.permission === 'granted') new Notification(title, { body, icon: 'icon-192.png' }); } catch (e) { }
  }

  /* open VC pages already signed in (Moodle's auto-login key, same as the official app) */
  async function openVc(url) {
    const L = login(), w = window.open('about:blank', '_blank');
    let target = url;
    try {
      if (L && L.privatetoken && new URL(url).host === new URL(L.site).host) {
        const k = await ws('tool_mobile_get_autologin_key', { privatetoken: L.privatetoken });
        if (k && k.key) target = `${k.autologinurl}?userid=${L.userid}&key=${k.key}&urltogo=${encodeURIComponent(url)}`;
      }
    } catch (e) { }
    if (w) w.location = target; else location.href = target;
  }

  /* ---- the bridge the phone UI talks to */
  window.Android = {
    ready() { },
    setLightBars(light) { const m = document.querySelector('meta[name=theme-color]'); if (m) m.content = light ? '#f5f6fb' : '#0b0e1d'; },
    state() {
      const c = cfg(), S = st(), L = login();
      const items = Object.values(S.items || {}).map(x => Object.assign({}, x, { due_fa: fmt(x.due, c.lang) }));
      return JSON.stringify({ config: c, items, rooms: S.rooms || [], courses: S.courses || [], vc_events: S.vc_events || [], gcal: [], notifs: S.notifs || [],
        last_sync: S.last_sync || 0, last_sync_fa: fmt(S.last_sync, c.lang), error: S.error || '', syncing: running, now: now(),
        user: L ? L.user : '', version: VERSION, repo: 'avestaabd/vc-tracker', device: 'Web · ' + (navigator.userAgent.match(/iPhone|iPad|Android|Mac|Windows|Linux/) || ['browser'])[0],
        update: null, night: matchMedia('(prefers-color-scheme: dark)').matches, summary: null, summarizing: false,
        setup_needed: !L || !L.token || !c.site_url, web: true, standalone: !!(navigator.standalone || matchMedia('(display-mode: standalone)').matches) });
    },
    saveSettings(patch) {
      const c = cfg(), p = JSON.parse(patch);
      Object.assign(c, p);
      if (c.site_url) c.site_url = siteOf(c.site_url);
      if (p.site_url !== undefined) { const L = login(); if (L && L.site !== c.site_url) localStorage.removeItem(LS.login); }
      wr(LS.cfg, c);
      if (p.course_names) {
        const S = st(); const full = Object.fromEntries((S.courses || []).map(x => [x.course_id, x.full]));
        for (const it of Object.values(S.items || {})) it.course = courseName(c, it.course_id, full[it.course_id] || it.course);
        for (const x of S.courses || []) x.course = courseName(c, x.course_id, x.full);
        wr(LS.st, S);
      }
    },
    setLogin(user, pw) { pending = { user: String(user || '').trim(), pw: String(pw || '') }; },
    probeLogin(site) { emit('probe', JSON.stringify({ moodle: true, sso: true, sso_label: cfg().lang === 'fa' ? 'حساب دانشگاهی' : 'University account', web: true })); },
    testLogin() {
      signIn().then(async () => { const tl = await tryWs('core_course_get_enrolled_courses_by_timeline_classification', { classification: 'inprogress', limit: 0, offset: 0 }, { courses: [] }); emit('login', 'ok:' + (tl.courses || []).length); })
        .catch(e => emit('login', e.message || String(e)));
    },
    progress() { return progress; },
    sync() {
      if (running) return; running = true;
      sync().then(() => emit('synced', 'ok')).catch(e => { const S = st(); S.error = e.message || String(e); wr(LS.st, S); emit('synced', S.error); })
        .finally(() => { running = false; });
    },
    setItem(cmid, field, value) { if (!['my_status', 'note'].includes(field)) return; const S = st(); if (S.items && S.items[cmid]) { S.items[cmid][field] = value; wr(LS.st, S); } },
    open(url) { const L = login(); if (L && L.site && String(url).startsWith(L.site)) openVc(url); else window.open(url, '_blank'); },
    joinClass(key) { const c = cfg().classes[key]; if (!c) return; const L = login(); openVc(`${(L && L.site) || cfg().site_url}/mod/${c.mod || 'adobeconnect'}/view.php?id=${c.cmid}`); },
    copy(text) { (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).catch(() => prompt('', text)); },
    aiInfo() { return JSON.stringify({ providers: [], has_key: {} }); },
    aiSave() { }, aiModels() { emit('ai_error', 'not available in the web version'); }, aiTest() { emit('ai_test', 'not available in the web version'); },
    summarize() { emit('summary', 'not available in the web version'); },
    gcalCalendars() { return '[]'; }, gcalAsk() { emit('gcal', 'denied'); }, gcalSet() { },
    signOut() { localStorage.removeItem(LS.login); localStorage.removeItem(LS.st); }
  };

  // iPhone safe areas (the Android app sets these from native insets)
  const css = document.createElement('style');
  css.textContent = ':root{--sat:env(safe-area-inset-top,0px)!important;--sab:env(safe-area-inset-bottom,0px)!important;--sal:env(safe-area-inset-left,0px)!important;--sar:env(safe-area-inset-right,0px)!important}';
  document.head.appendChild(css);
  // a quiet refresh when the app comes back to the screen, at most every 30 minutes
  document.addEventListener('visibilitychange', () => {
    const S = st(), L = login();
    if (document.visibilityState === 'visible' && L && L.token && now() - (S.last_sync || 0) > 1800) window.Android.sync();
  });
  if ('serviceWorker' in navigator) addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => { }));
})();
