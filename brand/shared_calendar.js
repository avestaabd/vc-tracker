/* ---- Calendar (shared by phone and desktop). Jalali month grid + day agenda.
   Sources: VC calendar (S.vc_events), weekly classes, the student's own exams, assignments, and Google Calendar (S.gcal).
   Host page provides: S, LANG, esc, render, CAL_open(ev), CAL_connect() -> html for the Google panel. */
function g2j(gy,gm,gd){ const g=[0,31,59,90,120,151,181,212,243,273,304,334]; let jy=gy<=1600?0:979; gy-=gy<=1600?621:1600;
  const gy2=gm>2?gy+1:gy; let days=365*gy+Math.floor((gy2+3)/4)-Math.floor((gy2+99)/100)+Math.floor((gy2+399)/400)-80+gd+g[gm-1];
  jy+=33*Math.floor(days/12053); days%=12053; jy+=4*Math.floor(days/1461); days%=1461;
  if(days>365){ jy+=Math.floor((days-1)/365); days=(days-1)%365; }
  const jm=days<186?1+Math.floor(days/31):7+Math.floor((days-186)/30), jd=1+(days<186?days%31:(days-186)%30); return [jy,jm,jd]; }
function j2g(jy,jm,jd){ let gy=jy<=979?621:1600; jy-=jy<=979?0:979;
  let days=365*jy+Math.floor(jy/33)*8+Math.floor((jy%33+3)/4)+78+jd+(jm<7?(jm-1)*31:(jm-7)*30+186);
  gy+=400*Math.floor(days/146097); days%=146097;
  if(days>36524){ gy+=100*Math.floor(--days/36524); days%=36524; if(days>=365) days++; }
  gy+=4*Math.floor(days/1461); days%=1461; if(days>365){ gy+=Math.floor((days-1)/365); days=(days-1)%365; }
  let gd=days+1; const sal=[0,31,(gy%4===0&&gy%100!==0)||gy%400===0?29:28,31,30,31,30,31,31,30,31,30,31]; let gm=0;
  for(gm=1;gm<=12&&gd>sal[gm];gm++) gd-=sal[gm]; return [gy,gm,gd]; }
const jMonthLen=(jy,jm)=>{ if(jm<=6) return 31; if(jm<=11) return 30; const a=j2g(jy,12,1), b=j2g(jy+1,1,1); return Math.round((new Date(b[0],b[1]-1,b[2])-new Date(a[0],a[1]-1,a[2]))/864e5); };
const JM_FA=['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند'];
const JM_EN=['Farvardin','Ordibehesht','Khordad','Tir','Mordad','Shahrivar','Mehr','Aban','Azar','Dey','Bahman','Esfand'];
const CALT={fa:{cal:'تقویم',today:'امروز',wk:['ش','ی','د','س','چ','پ','ج'],none:'این روز برنامه‌ای نداری.',due:'مهلت',exam:'امتحان',cls:'کلاس',opens:'شروع',closes:'پایان',google:'گوگل',vc:'VC',
  legend_due:'مهلت تکلیف',legend_exam:'امتحان',legend_cls:'کلاس',legend_g:'تقویم گوگل',legend_vc:'رویداد VC',min:'دقیقه',allday:'تمام روز'},
 en:{cal:'Calendar',today:'Today',wk:['Sa','Su','Mo','Tu','We','Th','Fr'],none:'Nothing planned this day.',due:'Due',exam:'Exam',cls:'Class',opens:'Opens',closes:'Closes',google:'Google',vc:'VC',
  legend_due:'Deadline',legend_exam:'Exam',legend_cls:'Class',legend_g:'Google Calendar',legend_vc:'VC event',min:'min',allday:'All day'}};
const ct=k=>(CALT[LANG]||CALT.en)[k];
const cDig=s=>LANG==='fa'?String(s).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[d]):String(s);
const cHM=ts=>{ const d=new Date(ts*1000); return cDig(String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0')); };
const dKey=d=>d.getFullYear()+'-'+(d.getMonth()+1)+'-'+d.getDate();
const WEEK_EN=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
let calView=null, calSel=null;

function vcClean(n){ return String(n||'').replace(/^موعد\s+/,'').replace(/\s+سر رسیده است\s*$/,'').replace(/\s+is due\s*$/i,'').replace(/\s+باز می‌شود\s*$/,'').replace(/^بسته می‌شود\s+/,'').replace(/\s+opens\s*$/i,'').replace(/\s+closes\s*$/i,'').trim(); }

/* All events in [t0,t1), each {start,end,title,sub,kind,color,src,ref} */
function calEvents(t0,t1){
  const out=[], seenCm=new Set();
  for(const e of (S.vc_events||[])){ if(e.start<t0||e.start>=t1) continue;
    const quiz=e.mod==='quiz', kind=e.type==='due'?'due':quiz?'exam':'vc';
    if(quiz&&e.type==='close') continue;
    if(e.cmid&&e.type==='due') seenCm.add(e.cmid);
    out.push({start:e.start,end:e.start+(e.dur||0),title:vcClean(e.name),sub:(e.course||'')+(e.type==='open'&&!quiz?' · '+ct('opens'):e.type==='close'?' · '+ct('closes'):''),kind,src:'vc',ref:e}); }
  for(const it of S.items){ if(it.mod!=='assign'||!it.due||seenCm.has(it.cmid)||it.due<t0||it.due>=t1) continue;
    out.push({start:it.due,end:it.due,title:it.name,sub:it.course,kind:'due',src:'vc',ref:{url:it.url,cmid:it.cmid}}); }
  // collapse quiz parts at the same time into one exam
  const ex={}; for(let i=out.length-1;i>=0;i--){ const e=out[i]; if(e.kind!=='exam') continue; const base=e.title.replace(/\s*[-–]\s*.*$/,'').replace(/\(.*?\)/g,'').trim();
    const k=e.start+'|'+e.sub+'|'+base; if(ex[k]){ ex[k].n++; out.splice(i,1); } else { ex[k]=e; e.title=base||e.title; e.n=1; } }
  for(const e of (S.config.exams||[])) if(e.at>=t0&&e.at<t1) out.push({start:e.at,end:e.at+5400,title:e.title,sub:e.course,kind:'exam',src:'me'});
  for(const g of (S.gcal||[])) if(g.start<t1&&g.end>t0) out.push({start:g.start,end:g.end,title:g.title,sub:g.cal||ct('google'),kind:'g',src:'g',allday:g.allday,color:g.color});
  // weekly classes
  const classes=Object.entries(S.config.classes||S.schedule||{});
  for(let d=new Date(t0*1000);d.getTime()/1000<t1;d.setDate(d.getDate()+1)){
    const wd=WEEK_EN[d.getDay()];
    for(const [k,c] of classes){ if(!(c.days||[]).includes(wd)) continue; const [h,m]=(c.start||'08:00').split(':').map(Number);
      const s=new Date(d.getFullYear(),d.getMonth(),d.getDate(),h,m).getTime()/1000; out.push({start:s,end:s+(c.minutes||90)*60,title:c.name,sub:cDig(c.minutes||90)+' '+ct('min'),kind:'cls',src:'cls',ref:{key:k,c}}); } }
  return out.sort((a,b)=>a.start-b.start);
}
const KCOL={due:'var(--cal-due)',exam:'var(--cal-exam)',cls:'var(--cal-cls)',g:'var(--cal-g)',vc:'var(--cal-vc)'};

function vCalendar(){
  const now=new Date(), [ty,tm,td]=g2j(now.getFullYear(),now.getMonth()+1,now.getDate());
  if(!calView) calView={jy:ty,jm:tm};
  if(!calSel) calSel=dKey(now);
  const {jy,jm}=calView, len=jMonthLen(jy,jm), g1=j2g(jy,jm,1), first=new Date(g1[0],g1[1]-1,g1[2]);
  const lead=(first.getDay()+1)%7;                       // Saturday-first week
  const t0=first.getTime()/1000, t1=new Date(g1[0],g1[1]-1,g1[2]+len).getTime()/1000;
  const evs=calEvents(t0,t1), byDay={};
  for(const e of evs){ const k=dKey(new Date(e.start*1000)); (byDay[k] ||= []).push(e); }
  let cells=''; for(let i=0;i<lead;i++) cells+='<div class="cal-c cal-x"></div>';
  for(let d=1;d<=len;d++){ const g=j2g(jy,jm,d), dt=new Date(g[0],g[1]-1,g[2]), k=dKey(dt), list=byDay[k]||[];
    const kinds=[...new Set(list.filter(e=>e.kind!=='cls').map(e=>e.kind))].slice(0,3), hasCls=list.some(e=>e.kind==='cls');
    cells+=`<button class="cal-c ${k===dKey(now)?'cal-today':''} ${k===calSel?'cal-sel':''} ${dt.getDay()===5?'cal-fri':''}" onclick="calSel='${k}';render()">
      <b>${cDig(d)}</b><span class="cal-dots">${kinds.map(x=>`<i style="background:${KCOL[x]}"></i>`).join('')}${hasCls?'<i class="cal-cls-dot"></i>':''}</span></button>`; }
  const sel=calSel.split('-').map(Number), sd=new Date(sel[0],sel[1]-1,sel[2]), sj=g2j(sel[0],sel[1],sel[2]);
  const dayEv=calEvents(sd.getTime()/1000, new Date(sel[0],sel[1]-1,sel[2]+1).getTime()/1000);
  const names=LANG==='fa'?JM_FA:JM_EN;
  const label={due:ct('due'),exam:ct('exam'),cls:ct('cls'),g:ct('google'),vc:ct('vc')};
  const agenda=dayEv.length?dayEv.map(e=>`<div class="cal-ev" ${e.src==='vc'&&e.ref&&e.ref.url?`onclick='CAL_open(${JSON.stringify(e.ref.url)})'`:''}>
      <div class="cal-time">${e.allday?ct('allday'):cHM(e.start)}</div><i class="cal-bar" style="background:${e.kind==='g'&&e.color?e.color:KCOL[e.kind]}"></i>
      <div class="cal-main"><div class="cal-t" dir="auto">${esc(e.title)}${e.n>1?` <small>(${cDig(e.n)})</small>`:''}</div><div class="cal-s"><span class="cal-k" style="color:${KCOL[e.kind]}">${label[e.kind]}</span><span dir="auto">${esc(e.sub||'')}</span></div></div></div>`).join('')
    :`<div class="cal-none">${ct('none')}</div>`;
  return `<div class="cal-wrap"><div class="cal-card">
    <div class="cal-head"><button class="cal-nav" onclick="calMove(-1)" aria-label="prev">${LANG==='fa'?'›':'‹'}</button>
      <div class="cal-title">${names[jm-1]} ${cDig(jy)}</div>
      <button class="cal-nav" onclick="calMove(1)" aria-label="next">${LANG==='fa'?'‹':'›'}</button>
      <button class="cal-todaybtn" onclick="calView=null;calSel=null;render()">${ct('today')}</button></div>
    <div class="cal-grid cal-wk">${ct('wk').map(w=>`<span>${w}</span>`).join('')}</div>
    <div class="cal-grid">${cells}</div>
    <div class="cal-legend">${[['due','legend_due'],['exam','legend_exam'],['vc','legend_vc'],['g','legend_g']].map(([k,l])=>`<span><i style="background:${KCOL[k]}"></i>${ct(l)}</span>`).join('')}<span><i class="cal-cls-dot"></i>${ct('legend_cls')}</span></div>
  </div>
  <div class="cal-side"><div class="cal-dayh">${new Date(sel[0],sel[1]-1,sel[2]).toLocaleDateString(LANG==='fa'?'fa-IR':'en-GB',{weekday:'long'})} ${cDig(sj[2])} ${names[sj[1]-1]}</div>
    <div class="cal-card cal-agenda">${agenda}</div>
    ${CAL_connect()}</div></div>`;
}
function calMove(n){ let {jy,jm}=calView; jm+=n; if(jm<1){jm=12;jy--;} if(jm>12){jm=1;jy++;} calView={jy,jm}; render(); const g=document.querySelectorAll('.cal-grid')[1]; if(g) g.classList.add(n>0?'slide-n':'slide-p'); }

/* Jalali date picker for forms: returns html; reads back with jPickRead(prefix) -> unix seconds */
function jPick(prefix, ts){ const d=ts?new Date(ts*1000):new Date(Date.now()+86400000); const [y,m,dd]=g2j(d.getFullYear(),d.getMonth()+1,d.getDate());
  const hm=String(d.getHours()).padStart(2,'0')+':'+String(ts?d.getMinutes():0).padStart(2,'0'); const names=LANG==='fa'?JM_FA:JM_EN;
  return `<div class="jpick"><select id="${prefix}-d">${Array.from({length:31},(_,i)=>`<option value="${i+1}" ${i+1===dd?'selected':''}>${cDig(i+1)}</option>`).join('')}</select>
    <select id="${prefix}-m">${names.map((n,i)=>`<option value="${i+1}" ${i+1===m?'selected':''}>${n}</option>`).join('')}</select>
    <select id="${prefix}-y">${[y-1,y,y+1].map(v=>`<option value="${v}" ${v===y?'selected':''}>${cDig(v)}</option>`).join('')}</select>
    <input id="${prefix}-t" type="time" value="${hm}"></div>`; }
function jPickRead(prefix){ const q=id=>document.getElementById(prefix+'-'+id).value; const [h,mi]=(q('t')||'09:00').split(':').map(Number);
  const g=j2g(+q('y'),+q('m'),Math.min(+q('d'),jMonthLen(+q('y'),+q('m')))); return Math.floor(new Date(g[0],g[1]-1,g[2],h,mi).getTime()/1000); }
