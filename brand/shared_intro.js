/* ---- Launch intro + view motion (shared by phone and desktop).
   The overlay is built as soon as this file runs, so it covers the first paint.
   Host calls introPlay(full, name, tagline) once state is loaded (full = first launch),
   and viewEnter(el) after a view change to stagger its blocks in.
   Host CSS vars: --intro-bg, --tp-ink, --tp-muted. */
(function(){
  const st=document.createElement('style'); st.textContent=`
#intro{position:fixed;inset:0;z-index:100;display:grid;place-items:center;background:var(--intro-bg);transition:opacity .45s ease,transform .45s ease,filter .45s ease;cursor:default}
#intro.out{opacity:0;transform:scale(1.04);filter:blur(4px);pointer-events:none}
#intro .stage{display:flex;flex-direction:column;align-items:center;gap:14px}
#intro .lock{display:flex;align-items:center}
#intro .tile{position:relative;width:118px;height:118px;flex:none;z-index:2;filter:drop-shadow(0 18px 36px rgba(0,0,0,.4))}
#intro .tile svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
#intro .word{max-width:0;overflow:hidden;z-index:1}
#intro .word span{display:block;white-space:nowrap;font-size:46px;font-weight:800;color:var(--tp-ink);padding-inline-start:20px;letter-spacing:-.5px;line-height:1.3}
#intro .tag{font-size:14px;color:var(--tp-muted);opacity:0;min-height:1.6em}
#intro .glow{position:absolute;width:420px;height:420px;border-radius:50%;background:radial-gradient(circle,rgba(47,211,196,.22),transparent 65%);opacity:0;pointer-events:none}
#intro .cap{transform-box:fill-box;transform-origin:50% 60%}
#intro .tassel{transform-box:fill-box;transform-origin:0% 0%}
#intro .check{stroke-dasharray:140;stroke-dashoffset:140}
/* full: tile pops, cap is tossed with a spin and lands, check draws, name slides out from behind the tile */
#intro.full .glow{animation:inGlow 1.6s .3s ease-out both}
#intro.full .cap{animation:inToss 1s .5s cubic-bezier(.45,0,.3,1) both}
#intro.full .tassel{animation:inSwing 1.1s 1.35s ease-out both}
#intro.full .tile{animation:inPop .55s cubic-bezier(.2,1.5,.4,1) both,inLand .35s 1.38s ease-out}
#intro.full .check{animation:inDraw .45s 1.45s cubic-bezier(.6,0,.2,1) forwards}
#intro.full .word{animation:inWide .7s 1.7s cubic-bezier(.7,0,.2,1) forwards}
#intro.full .word span{animation:inSlide .8s 1.7s cubic-bezier(.2,.8,.2,1) both}
#intro.full .tag{animation:inTag .5s 2.25s ease-out forwards}
/* short: everything already there, the cap gives a little hop */
#intro.short .word{max-width:420px}
#intro.short .check{stroke-dashoffset:0}
#intro.short .tile,#intro.short .word span{animation:inFade .35s ease-out both}
#intro.short .cap{animation:inHop .55s .15s cubic-bezier(.3,0,.3,1) both}
@keyframes inPop{from{opacity:0;transform:scale(.4) rotate(-8deg)}}
@keyframes inGlow{0%{opacity:0;transform:scale(.5)}40%{opacity:1}100%{opacity:.55;transform:scale(1)}}
@keyframes inToss{0%{transform:translateY(0) rotate(0)}12%{transform:translateY(6%) rotate(0) scale(1.02,.96)}50%{transform:translateY(-150%) rotate(-200deg)}82%{transform:translateY(4%) rotate(-360deg)}91%{transform:translateY(-3%) rotate(-360deg)}100%{transform:translateY(0) rotate(-360deg)}}
@keyframes inHop{0%,100%{transform:translateY(0) rotate(0)}45%{transform:translateY(-28%) rotate(-10deg)}75%{transform:translateY(2%) rotate(2deg)}}
@keyframes inSwing{0%{transform:rotate(18deg)}35%{transform:rotate(-12deg)}65%{transform:rotate(6deg)}100%{transform:rotate(0)}}
@keyframes inLand{50%{transform:scale(1.05,.94)}}
@keyframes inDraw{to{stroke-dashoffset:0}}
@keyframes inWide{to{max-width:420px}}
@keyframes inSlide{from{opacity:0;transform:translateX(var(--from,60%))}}
@keyframes inTag{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@keyframes inFade{from{opacity:0;transform:scale(.96)}}
[dir=ltr] #intro .word span{--from:-60%}
/* view motion */
.btn,.chip,.cal-c,.tp-card,.gc-cal,.set{transition:transform .14s ease,background-color .2s ease,border-color .2s ease}
.btn:active:not(:disabled),.chip:active,.cal-c:active,.gc-cal:active,.set:active{transform:scale(.96)}
.gr-bar i{animation:barGrow .9s cubic-bezier(.2,.8,.2,1) both;transform-origin:var(--bar-origin,right)}
[dir=ltr] .gr-bar i{--bar-origin:left}
@keyframes barGrow{from{transform:scaleX(0)}}
.tab-pop svg{animation:tabPop .4s cubic-bezier(.3,1.6,.5,1)}
@keyframes tabPop{40%{transform:scale(1.22) translateY(-2px)}}
.cal-grid.slide-n{animation:calN .32s cubic-bezier(.2,.8,.2,1)}.cal-grid.slide-p{animation:calP .32s cubic-bezier(.2,.8,.2,1)}
@keyframes calN{from{opacity:0;transform:translateX(-18px)}}@keyframes calP{from{opacity:0;transform:translateX(18px)}}
.cal-ev,.sumi{animation:vRise .4s cubic-bezier(.2,.8,.2,1) both}
.v-enter>*{animation:vRise .5s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--i,0)*45ms)}
@keyframes vRise{from{opacity:0;transform:translateY(14px)}}
html.theming,html.theming *{transition:background-color .35s ease,border-color .35s ease,color .35s ease,box-shadow .35s ease!important}
@media (prefers-reduced-motion:reduce){#intro *,.gr-bar i,.tab-pop svg,.cal-grid,.cal-ev,.sumi{animation:none!important}#intro .word{max-width:420px}#intro .check{stroke-dashoffset:0}#intro .tag{opacity:1}.v-enter>*{animation:none}}`;
  document.head.appendChild(st);
  const d=document.createElement('div'); d.id='intro';
  d.innerHTML=`<div class="glow"></div><div class="stage"><div class="lock"><div class="tile"><svg viewBox="0 0 512 512" aria-hidden="true">
    <defs><linearGradient id="ib" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1b2150"/><stop offset="1" stop-color="#0a0d1f"/></linearGradient>
    <linearGradient id="it" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5ff2e2"/><stop offset="1" stop-color="#1fb8aa"/></linearGradient></defs>
    <rect width="512" height="512" rx="116" fill="url(#ib)"/>
    <g transform="translate(256 262) scale(1.24) translate(-256 -238)">
      <path d="M150 238v62c0 34 48 58 106 58s106-24 106-58v-62l-106 46z" fill="#13786f"/>
      <path class="check" d="M344 318l22 24 44-52" fill="none" stroke="#ffb020" stroke-width="20" stroke-linecap="round" stroke-linejoin="round"/>
      <g class="cap"><path d="M256 118 436 196 256 274 76 196Z" fill="url(#it)"/><circle cx="256" cy="196" r="11" fill="#ffb020"/>
        <path class="tassel" d="M256 196 372 246v54" fill="none" stroke="#ffb020" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/></g>
    </g></svg></div><div class="word"><span></span></div></div><div class="tag"></div></div>`;
  (document.body||document.documentElement).appendChild(d);
  d.addEventListener('click',()=>introEnd());
})();
let _introT=null;
function introPlay(full, name, tag){ const d=document.getElementById('intro'); if(!d) return;
  d.querySelector('.word span').textContent=name; d.querySelector('.tag').textContent=tag||'';
  d.classList.add(full?'full':'short');
  const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
  _introT=setTimeout(introEnd, reduce?500:full?3000:1050); }
function introEnd(){ clearTimeout(_introT); const d=document.getElementById('intro'); if(!d||d.classList.contains('out')) return;
  d.classList.add('out'); const m=document.getElementById('main'); if(m) viewEnter(m);
  setTimeout(()=>d.remove(),500); }
function viewEnter(el){ if(!el) return; while(el.children.length===1&&el.firstElementChild.children.length>1) el=el.firstElementChild; let i=0; for(const c of el.children){ c.style.setProperty('--i',Math.min(i++,10)); }
  el.classList.remove('v-enter'); void el.offsetWidth; el.classList.add('v-enter'); setTimeout(()=>el.classList.remove('v-enter'),1100); }
function themeFade(){ const h=document.documentElement; h.classList.add('theming'); setTimeout(()=>h.classList.remove('theming'),450); }
