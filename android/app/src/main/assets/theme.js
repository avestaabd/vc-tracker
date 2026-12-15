/* ---- Theme picker (shared by phone and desktop).
   Host provides: S, LANG, TP_set(theme) which saves {theme} and reloads.
   Host CSS vars: --tp-card (raised surface), --tp-line, --tp-acc (accent), --tp-ink, --tp-muted. */
const TPT={fa:{q:'ظاهر برنامه را انتخاب کن',s:'بعداً هم از تنظیمات می‌توانی عوضش کنی.',dark:'تیره',black:'مشکی',light:'روشن',ok:'ادامه',sw:'حالت تیره',sw_s:'مناسب شب و نور کم',sw2:'پس‌زمینه کاملاً مشکی',sw2_s:'تیره‌تر از حالت تیره معمولی'},
 en:{q:'Pick a look',s:'You can change it any time in Settings.',dark:'Dark',black:'Black',light:'Light',ok:'Continue',sw:'Dark mode',sw_s:'Easy on the eyes at night',sw2:'Pure black background',sw2_s:'Darker than the regular dark mode'}};
const tpt=k=>(TPT[LANG]||TPT.en)[k];
const tpCur=()=>({light:'light',black:'black'})[document.documentElement.dataset.theme]||'dark';

(function(){ const st=document.createElement('style'); st.textContent=`
.tp-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.tp-card{all:unset;cursor:pointer;box-sizing:border-box;min-width:0;border-radius:16px;padding:6px 6px 10px;border:2px solid var(--tp-line);background:var(--tp-card);display:flex;flex-direction:column;gap:10px;text-align:center;transition:border-color .15s,transform .15s}
.tp-card:active{transform:scale(.98)}
.tp-card.on{border-color:var(--tp-acc);box-shadow:0 0 0 4px color-mix(in srgb,var(--tp-acc) 18%,transparent)}
.tp-card b{font-size:13.5px;font-weight:800;color:var(--tp-ink);display:flex;align-items:center;justify-content:center;gap:6px}
.tp-card b i{width:18px;height:18px;border-radius:50%;border:2px solid var(--tp-line);display:inline-grid;place-items:center;box-sizing:border-box}
.tp-card.on b i{border-color:var(--tp-acc);background:var(--tp-acc)}
.tp-card.on b i::after{content:'';width:6px;height:6px;border-radius:50%;background:var(--tp-card)}
.tp-mock{border-radius:12px;padding:9px;display:flex;flex-direction:column;gap:6px;aspect-ratio:4/3.4;box-sizing:border-box;overflow:hidden}
.tp-mock .tp-h{height:7px;width:45%;border-radius:4px}
.tp-mock .tp-hero{flex:1;border-radius:9px;padding:7px;display:flex;flex-direction:column;justify-content:flex-end;gap:4px}
.tp-mock .tp-big{height:12px;width:60%;border-radius:4px}
.tp-mock .tp-l{height:6px;border-radius:3px}
.tp-mock .tp-row{display:flex;gap:5px}.tp-mock .tp-row span{flex:1;height:16px;border-radius:6px}
.tp-mock.dark{background:radial-gradient(120% 60% at 85% -10%,#1d2560,transparent 60%),#0b0e1d}.tp-mock.dark .tp-h{background:#343b6b}.tp-mock.dark .tp-hero{background:linear-gradient(160deg,#1b2252,#121638);border:1px solid #343b6b}
.tp-mock.dark .tp-big{background:#ff6b6b}.tp-mock.dark .tp-l{background:#343b6b}.tp-mock.dark .tp-row span{background:#141936;border:1px solid #262c52}.tp-mock.dark .tp-row span:first-child{background:#2fd3c4;border:0}
.tp-mock.black{background:#040509}.tp-mock.black .tp-h{background:#2a2f4d}.tp-mock.black .tp-hero{background:linear-gradient(160deg,#121633,#0a0c1a);border:1px solid #1c2036}
.tp-mock.black .tp-big{background:#ff6b6b}.tp-mock.black .tp-l{background:#2a2f4d}.tp-mock.black .tp-row span{background:#0c0e1a;border:1px solid #1c2036}.tp-mock.black .tp-row span:first-child{background:#2fd3c4;border:0}
.tp-mock.light{background:#f3f4f9;border:1px solid #e3e6f0}.tp-mock.light .tp-h{background:#c9cee0}.tp-mock.light .tp-hero{background:#fff;border:1px solid #e3e6f0}
.tp-mock.light .tp-big{background:#cf3434}.tp-mock.light .tp-l{background:#dde1ee}.tp-mock.light .tp-row span{background:#fff;border:1px solid #e3e6f0}.tp-mock.light .tp-row span:first-child{background:#0b8177;border:0}
#tpask{position:fixed;inset:0;z-index:70;display:grid;place-items:end center;background:rgba(0,0,0,.55);backdrop-filter:blur(4px);animation:tpfade .2s}
#tpask .box{width:min(440px,100%);background:var(--tp-card);border:1px solid var(--tp-line);border-radius:26px 26px 0 0;padding:22px 18px calc(18px + var(--sab,0px));box-sizing:border-box;animation:tpup .28s cubic-bezier(.2,.8,.2,1)}
@media (min-width:700px){#tpask{place-items:center}#tpask .box{border-radius:24px;padding:26px}}
#tpask h3{margin:0 0 4px;font-size:19px;font-weight:800;color:var(--tp-ink)}#tpask p{margin:0 0 16px;font-size:13.5px;color:var(--tp-muted)}
#tpask .go{all:unset;cursor:pointer;box-sizing:border-box;display:block;width:100%;text-align:center;margin-top:16px;padding:13px;border-radius:14px;background:var(--tp-acc);color:var(--tp-acc-ink,#04211e);font-weight:800}
.tp-sw{position:relative;width:46px;height:28px;flex:none;display:inline-block}
.tp-sw input{opacity:0;width:0;height:0;position:absolute}
.tp-sw span{position:absolute;inset:0;border-radius:99px;background:var(--tp-line);transition:background .2s;cursor:pointer}
.tp-sw span::after{content:'';position:absolute;top:3px;inset-inline-start:3px;width:22px;height:22px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.3);transition:transform .2s}
.tp-sw input:checked+span{background:var(--tp-acc)}
[dir=ltr] .tp-sw input:checked+span::after{transform:translateX(18px)}[dir=rtl] .tp-sw input:checked+span::after{transform:translateX(-18px)}
#wiz .tp-mock{aspect-ratio:auto;height:92px}#wiz .tp-card{gap:6px;padding-bottom:9px}
@keyframes tpfade{from{opacity:0}}@keyframes tpup{from{transform:translateY(30px);opacity:0}}
@media (prefers-reduced-motion:reduce){#tpask,#tpask .box{animation:none}}`; document.head.appendChild(st); })();

function themeCards(after){ const cur=tpCur();
  const mock=k=>`<div class="tp-mock ${k}"><div class="tp-h"></div><div class="tp-hero"><div class="tp-l" style="width:40%"></div><div class="tp-big"></div></div><div class="tp-row"><span></span><span></span></div><div class="tp-l" style="width:70%"></div></div>`;
  return `<div class="tp-cards">${['dark','black','light'].map(k=>`<button type="button" class="tp-card ${cur===k?'on':''}" onclick="tpPick('${k}',${after?`'${after}'`:'null'})">${mock(k)}<b><i></i>${tpt(k)}</b></button>`).join('')}</div>`; }
function tpPick(k, after){ if(typeof themeFade==='function') themeFade(); document.documentElement.dataset.theme=k; TP_set(k);
  if(after==='ask'){ const b=document.getElementById('tpask'); if(b) b.querySelector('.tp-slot').innerHTML=themeCards('ask'); }
  else if(after==='wiz' && typeof drawWiz==='function') drawWiz(); }
function themeSwitch(){ return `<label class="tp-sw"><input type="checkbox" ${tpCur()!=='light'?'checked':''} onchange="tpPick(this.checked?'dark':'light')"><span></span></label>`; }
function blackSwitch(){ return `<label class="tp-sw"><input type="checkbox" ${tpCur()==='black'?'checked':''} onchange="tpPick(this.checked?'black':'dark')"><span></span></label>`; }
/* asked once: when the student has never chosen (new installs choose in the first-run wizard) */
function themeAsk(){ if(S.config.theme||document.getElementById('tpask')) return;
  const d=document.createElement('div'); d.id='tpask';
  d.innerHTML=`<div class="box" role="dialog" aria-modal="true"><h3>${tpt('q')}</h3><p>${tpt('s')}</p><div class="tp-slot">${themeCards('ask')}</div><button class="go" onclick="themeAskDone()">${tpt('ok')}</button></div>`;
  document.body.appendChild(d); }
function themeAskDone(){ if(!S.config.theme) TP_set(tpCur()); const d=document.getElementById('tpask'); if(d) d.remove(); }
