/* Hamkelasi first-sync loading screen: a hopping graduation cap, a progress bar and the current step.
   Shared by the desktop (ui/loader.js) and phone (assets/loader.js) apps; brand/shared_loader.js is the source. */
(function () {
  const CSS = `
.hl{display:flex;flex-direction:column;align-items:center;text-align:center;padding-top:6px}
.hl-stage{position:relative;width:190px;height:160px;margin:6px auto 8px}
.hl-stage svg{width:100%;height:100%;overflow:visible}
.hl-hop{transform-box:view-box;transform-origin:256px 330px;animation:hl-hop 1.5s cubic-bezier(.3,.7,.4,1) infinite}
.hl-tassel{transform-box:view-box;transform-origin:256px 196px;animation:hl-swing 1.5s ease-in-out infinite}
.hl-shadow{transform-box:view-box;transform-origin:256px 404px;animation:hl-shadow 1.5s cubic-bezier(.3,.7,.4,1) infinite;fill:var(--accent,#2fd3c4);opacity:.22}
@keyframes hl-hop{0%,100%{transform:translateY(0) scale(1.06,.9)}18%{transform:translateY(0) scale(1,1)}50%{transform:translateY(-58px) rotate(-7deg)}68%{transform:translateY(-30px) rotate(5deg)}88%{transform:translateY(0) scale(1.03,.96)}}
@keyframes hl-swing{0%,100%{transform:rotate(-10deg)}50%{transform:rotate(18deg)}75%{transform:rotate(-4deg)}}
@keyframes hl-shadow{0%,100%{transform:scale(1.1);opacity:.28}50%{transform:scale(.55);opacity:.1}}
.hl-spark{position:absolute;font-size:15px;color:#ffb020;opacity:0;animation:hl-spark 2.4s ease-out infinite}
.hl-spark:nth-child(2){left:14%;top:44%;animation-delay:.3s}
.hl-spark:nth-child(3){right:12%;top:30%;animation-delay:1.1s;color:var(--accent,#2fd3c4)}
.hl-spark:nth-child(4){left:28%;top:12%;animation-delay:1.8s;font-size:11px;color:var(--violet,#a78bfa)}
@keyframes hl-spark{0%{opacity:0;transform:translateY(8px) scale(.4)}25%{opacity:1}100%{opacity:0;transform:translateY(-34px) scale(1.1) rotate(40deg)}}
.hl h2{margin:4px 0 6px}
.hl-bar{width:100%;max-width:420px;height:12px;border-radius:99px;background:color-mix(in srgb,var(--text,#fff) 9%,transparent);overflow:hidden;margin:14px auto 8px;position:relative}
.hl-fill{height:100%;width:2%;border-radius:inherit;background:linear-gradient(90deg,#1fb8aa,#5ff2e2);transition:width .7s cubic-bezier(.2,.8,.2,1);position:relative;overflow:hidden}
.hl-fill::after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,transparent,rgba(255,255,255,.45),transparent);transform:translateX(-100%);animation:hl-shine 1.6s linear infinite}
@keyframes hl-shine{to{transform:translateX(100%)}}
.hl-row{display:flex;justify-content:space-between;gap:12px;width:100%;max-width:420px;font-size:13px;color:var(--muted,#9aa3c7)}
.hl-pct{font-variant-numeric:tabular-nums;font-weight:700;color:var(--text,#fff)}
.hl-step{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hl-note{margin:18px auto 0;max-width:420px;padding:12px 14px;border-radius:14px;font-size:13px;line-height:1.9;
  background:color-mix(in srgb,#ffb020 10%,transparent);color:var(--text,#fff);border:1px solid color-mix(in srgb,#ffb020 25%,transparent)}
.hl.done .hl-hop{animation:hl-cheer .9s cubic-bezier(.3,1.6,.5,1) 1 both}
.hl.done .hl-fill::after{animation:none}
@keyframes hl-cheer{0%{transform:translateY(0)}40%{transform:translateY(-70px) rotate(-360deg)}100%{transform:translateY(0) rotate(-360deg)}}
@media (prefers-reduced-motion:reduce){.hl-hop,.hl-tassel,.hl-shadow,.hl-spark,.hl-fill::after{animation:none!important}}`;

  const HAT = `<svg viewBox="56 90 400 330" aria-hidden="true">
<defs><linearGradient id="hl-t" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5ff2e2"/><stop offset="1" stop-color="#1fb8aa"/></linearGradient></defs>
<ellipse class="hl-shadow" cx="256" cy="404" rx="112" ry="13"/>
<g class="hl-hop">
 <path d="M150 238v62c0 34 48 58 106 58s106-24 106-58v-62l-106 46z" fill="#13786f"/>
 <path d="M256 118 436 196 256 274 76 196Z" fill="url(#hl-t)"/>
 <g class="hl-tassel"><path d="M256 196 372 246v62" fill="none" stroke="#ffb020" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M372 300l-14 42h28z" fill="#ffb020"/></g>
 <circle cx="256" cy="196" r="12" fill="#ffb020"/>
</g></svg>`;

  const T = {
    fa: { title: 'داریم درس‌ها و تکالیفت رو میاریم', done: 'همه‌چی آماده‌ست!', start: 'شروع…', login: 'ورود به VC', courses: 'پیدا کردن درس‌ها',
      course: 'خوندن درس', notifs: 'اعلان‌های VC', classes: 'پیدا کردن ساعت کلاس‌ها', calendar: 'تقویم', groups: 'پیام گروه‌ها', fin: 'تموم شد',
      note: 'فقط همین بار اول طول می‌کشه (معمولاً یکی دو دقیقه) چون همه درس‌ها رو یکی‌یکی می‌خونیم. از این به بعد همگام‌سازی توی پس‌زمینه و سریع انجام می‌شه.' },
    en: { title: 'Fetching your courses and assignments', done: 'All set!', start: 'Starting…', login: 'Signing in to VC', courses: 'Finding your courses',
      course: 'Reading', notifs: 'VC notifications', classes: 'Working out class times', calendar: 'Calendar', groups: 'Group messages', fin: 'Done',
      note: 'This is slow only the first time (usually a minute or two) because every course is read one by one. After this, syncing runs quietly in the background and is quick.' }
  };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const tr = l => T[l] || T.en;
  function stepText(p, l) {
    const L = tr(l); if (!p || !p.step) return L.start;
    if (p.step === 'done') return L.fin;
    return (L[p.step] || p.step) + (p.name ? ' · ' + p.name : '');
  }
  function inject() { if (document.getElementById('hl-css')) return; const s = document.createElement('style'); s.id = 'hl-css'; s.textContent = CSS; document.head.appendChild(s); }

  window.HL = {
    /* Markup for the loading screen; call HL.update() afterwards so the animation is never restarted. */
    html(lang) {
      inject(); const L = tr(lang);
      return `<div class="hl" id="hl"><div class="hl-stage">${HAT}<span class="hl-spark">✦</span><span class="hl-spark">✦</span><span class="hl-spark">✦</span></div>
        <h2 id="hl-title">${L.title}</h2>
        <div class="hl-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100"><div class="hl-fill" id="hl-fill"></div></div>
        <div class="hl-row"><span class="hl-step" id="hl-step" dir="auto">${L.start}</span><span class="hl-pct" id="hl-pct">0٪</span></div>
        <div class="hl-note">${L.note}</div></div>`;
    },
    update(p, lang) {
      const el = document.getElementById('hl'); if (!el) return;
      const pct = Math.max(2, Math.min(100, Math.round((p && p.pct) || 0)));
      document.getElementById('hl-fill').style.width = pct + '%';
      el.querySelector('.hl-bar').setAttribute('aria-valuenow', pct);
      const n = lang === 'fa' ? String(pct).replace(/\d/g, d => '۰۱۲۳۴۵۶۷۸۹'[d]) + '٪' : pct + '%';
      document.getElementById('hl-pct').textContent = n;
      document.getElementById('hl-step').textContent = stepText(p, lang);
      if (pct >= 100 && !el.classList.contains('done')) { el.classList.add('done'); document.getElementById('hl-title').textContent = tr(lang).done; }
    },
    esc
  };
})();
