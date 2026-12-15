/* ---- Exams, grades and GPA (shared by phone and desktop; the build step pastes this into both UIs).
   Needs from the host page: S, LANG, esc, t, render, and the hooks EX_save(patch), EX_open(item), EX_num(str). */
const EXT={fa:{ex_tab:'امتحان‌ها',ex_up:'امتحان‌های پیش رو',ex_none:'امتحانی در پیش نیست.',ex_add:'افزودن امتحان',ex_course:'درس',ex_title:'عنوان',ex_title_ph:'مثلاً میان‌ترم',ex_when:'تاریخ و ساعت',
  ex_parts:'بخش',ex_vc:'از VC',ex_mine:'خودم اضافه کردم',ex_del:'حذف',ex_days:'روز',ex_hours:'ساعت',ex_min:'دقیقه',ex_now:'الان',ex_save:'ذخیره',ex_cancel:'انصراف',
  gr_title:'نمره‌ها',gr_none:'هنوز نمره‌ای در VC ثبت نشده.',gpa:'معدل',gpa_term:'معدل این ترم',gpa_all:'معدل کل',gpa_units:'واحد',gpa_grade:'نمره (از ۲۰)',
  gpa_hint:'واحد و نمره هر درس رو وارد کن؛ معدل خودش حساب می‌شه. درسی که نمره نداره حساب نمی‌شه.',gpa_prev:'معدل ترم‌های قبل',gpa_prev_u:'واحدهای گذرانده قبلی',gpa_add:'افزودن درس',
  gpa_none:'—',gpa_pass:'مشروط نیستی',gpa_warn:'زیر ۱۲؛ مراقب مشروطی باش',gpa_units_n:'واحد'},
 en:{ex_tab:'Exams',ex_up:'Upcoming exams',ex_none:'No exams coming up.',ex_add:'Add exam',ex_course:'Course',ex_title:'Title',ex_title_ph:'e.g. Midterm',ex_when:'Date and time',
  ex_parts:'parts',ex_vc:'from VC',ex_mine:'added by you',ex_del:'Delete',ex_days:'days',ex_hours:'hours',ex_min:'min',ex_now:'now',ex_save:'Save',ex_cancel:'Cancel',
  gr_title:'Grades',gr_none:'No grades posted on VC yet.',gpa:'GPA',gpa_term:'This term',gpa_all:'Overall',gpa_units:'Units',gpa_grade:'Grade (of 20)',
  gpa_hint:'Enter each course\'s units and grade; the average updates by itself. Courses without a grade are left out.',gpa_prev:'Previous average',gpa_prev_u:'Units passed before',gpa_add:'Add course',
  gpa_none:'—',gpa_pass:'Good standing',gpa_warn:'Below 12: academic probation risk',gpa_units_n:'units'}};
function EX_num(s){ const v=parseFloat(String(s??'').replace(/[۰-۹]/g,d=>'۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).replace(/[٫,]/,'.')); return isNaN(v)?-1:v; }
const ex=k=>(EXT[LANG]||EXT.en)[k];
const exNow=()=>Math.floor(Date.now()/1000);
const exDigits=s=>LANG==='fa'?String(s).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[d]):String(s);
const exDate=ts=>new Date(ts*1000).toLocaleString(LANG==='fa'?'fa-IR-u-ca-persian':'en-GB',{weekday:'long',day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'});
let exForm=null;

function examList(){
  const out={};
  for(const it of S.items){ if(it.mod!=='quiz') continue; const at=it.opens||it.due; if(!at||at<exNow()-3*3600) continue;
    const base=it.name.replace(/\s*[-–]\s*.*$/,'').replace(/\(.*?\)/g,'').trim()||it.name;
    const k=it.course+'|'+at+'|'+base; (out[k] ||= {course:it.course,title:base,at,parts:[],src:'vc'}).parts.push(it); }
  for(const e of (S.config.exams||[])) if(e.at>=exNow()-3*3600) out['m'+e.id]={...e,parts:[],src:'me'};
  return Object.values(out).sort((a,b)=>a.at-b.at);
}
function exLeft(at){ const d=at-exNow(); if(d<=0) return {n:ex('ex_now'),u:''};
  if(d>=86400) return {n:exDigits(Math.floor(d/86400)),u:ex('ex_days')};
  if(d>=3600) return {n:exDigits(Math.floor(d/3600)),u:ex('ex_hours')}; return {n:exDigits(Math.max(1,Math.floor(d/60))),u:ex('ex_min')}; }
function exTone(at){ const d=at-exNow(); return d<86400?'var(--ex-hot)':d<4*86400?'var(--ex-warm)':'var(--ex-calm)'; }
function nextExam(){ return examList().find(e=>e.at>exNow()); }

function gradeParse(g){ const m=String(g||'').replace(/ /g,' ').replace(/[۰-۹]/g,d=>'۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).match(/([\d.]+)\s*\/\s*([\d.]+)/);
  return m?{got:+m[1],of:+m[2]}:null; }
function gpaRows(){ const saved=S.config.gpa||[]; const names=[...new Set(S.items.map(i=>i.course))].sort();
  const rows=saved.map(r=>({...r})); for(const n of names) if(!rows.find(r=>r.name===n)) rows.push({name:n,units:'',grade:''}); return rows; }
function gpaCalc(rows){ let w=0,u=0; for(const r of rows){ const g=EX_num(r.grade), n=EX_num(r.units); if(g>=0&&g<=20&&n>0&&String(r.grade).trim()!==''){ w+=g*n; u+=n; } }
  return u?{avg:w/u,units:u}:null; }

function vExams(){
  const L=examList();
  let h=`<div class="ex-head"><h3 class="ex-h">${ex('ex_up')}</h3><button class="btn sm small" onclick="exForm={course:'',title:'',when:''};render()">+ ${ex('ex_add')}</button></div>`;
  if(exForm){ const courses=[...new Set(S.items.map(i=>i.course))].sort();
    h+=`<div class="ex-card ex-form"><label class="ex-f"><span>${ex('ex_course')}</span><input list="ex-courses" dir="auto" value="${esc(exForm.course)}" oninput="exForm.course=this.value"><datalist id="ex-courses">${courses.map(c=>`<option value="${esc(c)}">`).join('')}</datalist></label>
      <label class="ex-f"><span>${ex('ex_title')}</span><input dir="auto" placeholder="${ex('ex_title_ph')}" value="${esc(exForm.title)}" oninput="exForm.title=this.value"></label>
      <div class="ex-f"><span>${ex('ex_when')}</span>${jPick('exw')}</div>
      <div class="ex-row2"><button class="btn go primary" onclick="exAdd()">${ex('ex_save')}</button><button class="btn" onclick="exForm=null;render()">${ex('ex_cancel')}</button></div></div>`; }
  h+=L.length?`<div class="ex-card">${L.map(e=>{ const l=exLeft(e.at); return `<div class="ex-item">
      <div class="ex-count" style="color:${exTone(e.at)}"><b>${l.n}</b><span>${l.u}</span></div>
      <div class="ex-main"><div class="ex-t" dir="auto">${esc(e.title)}</div><div class="ex-m"><span class="ex-course">${esc(e.course)}</span><span>${exDate(e.at)}</span>
        ${e.parts.length>1?`<span class="ex-tag">${exDigits(e.parts.length)} ${ex('ex_parts')}</span>`:''}<span class="ex-tag">${e.src==='vc'?ex('ex_vc'):ex('ex_mine')}</span></div></div>
      ${e.src==='vc'?`<button class="btn sm small" onclick='EX_open(${JSON.stringify(e.parts[0].cmid)})'>VC</button>`:`<button class="btn sm small ghost" onclick="exDel(${e.id})">${ex('ex_del')}</button>`}</div>`; }).join('')}</div>`
    :`<div class="ex-card ex-empty">${ex('ex_none')}</div>`;

  // grades by course
  const G={}; for(const it of S.items){ const g=gradeParse(it.grade); if(g) (G[it.course] ||= []).push({it,g}); }
  h+=`<h3 class="ex-h">${ex('gr_title')}</h3>`;
  const cs=Object.keys(G).sort();
  h+=cs.length?cs.map(c=>{ const got=G[c].reduce((a,x)=>a+x.g.got,0), of=G[c].reduce((a,x)=>a+x.g.of,0);
    return `<div class="ex-card"><div class="gr-top"><b dir="auto">${esc(c)}</b><span class="gr-sum">${exDigits(+got.toFixed(2))} / ${exDigits(+of.toFixed(2))}</span></div>
      ${G[c].map(({it,g})=>{ const p=Math.max(0,Math.min(100,g.of?g.got/g.of*100:0)); return `<div class="gr-row"><div class="gr-name" dir="auto">${esc(it.name)}</div>
        <div class="gr-bar"><i style="width:${p}%;background:${p>=70?'var(--ex-good)':p>=50?'var(--ex-warm)':'var(--ex-hot)'}"></i></div><div class="gr-val">${exDigits(+g.got.toFixed(2))}<small>/${exDigits(+g.of)}</small></div></div>`; }).join('')}</div>`; }).join('')
    :`<div class="ex-card ex-empty">${ex('gr_none')}</div>`;

  // GPA
  const rows=gpaRows(), term=gpaCalc(rows), prev=S.config.gpa_prev||{};
  const pa=EX_num(prev.avg), pu=EX_num(prev.units);
  const all=term&&pa>0&&pu>0?{avg:(term.avg*term.units+pa*pu)/(term.units+pu),units:term.units+pu}:null;
  const tone=v=>v>=17?'var(--ex-good)':v>=12?'var(--ex-calm)':'var(--ex-hot)';
  h+=`<h3 class="ex-h">${ex('gpa')}</h3><div class="ex-card">
    <div class="gpa-big"><div><span>${ex('gpa_term')}</span><b style="color:${term?tone(term.avg):'inherit'}">${term?exDigits(term.avg.toFixed(2)):ex('gpa_none')}</b><small>${term?exDigits(term.units)+' '+ex('gpa_units_n'):''}</small></div>
      <div><span>${ex('gpa_all')}</span><b style="color:${all?tone(all.avg):'inherit'}">${all?exDigits(all.avg.toFixed(2)):ex('gpa_none')}</b><small>${all?exDigits(all.units)+' '+ex('gpa_units_n'):''}</small></div></div>
    ${term&&term.avg<12?`<div class="gpa-warn">${ex('gpa_warn')}</div>`:''}
    <div class="gpa-hint">${ex('gpa_hint')}</div>
    <div class="gpa-tbl"><div class="gpa-r gpa-hd"><span>${ex('ex_course')}</span><span>${ex('gpa_units')}</span><span>${ex('gpa_grade')}</span></div>
    ${rows.map((r,i)=>`<div class="gpa-r"><input dir="auto" value="${esc(r.name)}" onchange="gpaSet(${i},'name',this.value)"><input inputmode="decimal" value="${esc(r.units)}" placeholder="3" onchange="gpaSet(${i},'units',this.value)"><input inputmode="decimal" value="${esc(r.grade)}" placeholder="—" onchange="gpaSet(${i},'grade',this.value)"></div>`).join('')}</div>
    <button class="btn sm small" style="margin-top:10px" onclick="gpaSet(${rows.length},'name','')">+ ${ex('gpa_add')}</button>
    <div class="gpa-prev"><label class="ex-f"><span>${ex('gpa_prev')}</span><input inputmode="decimal" value="${esc(prev.avg||'')}" placeholder="17.25" onchange="gpaPrev('avg',this.value)"></label>
      <label class="ex-f"><span>${ex('gpa_prev_u')}</span><input inputmode="decimal" value="${esc(prev.units||'')}" placeholder="40" onchange="gpaPrev('units',this.value)"></label></div></div>`;
  return h;
}
function exAdd(){ if(!exForm.course.trim()) return; const at=jPickRead('exw');
  const list=[...(S.config.exams||[]),{id:Date.now(),course:exForm.course.trim(),title:exForm.title.trim()||ex('ex_title_ph').replace(/^.*?\s/,''),at}];
  S.config.exams=list; exForm=null; EX_save({exams:list}); render(); }
function exDel(id){ const list=(S.config.exams||[]).filter(e=>e.id!==id); S.config.exams=list; EX_save({exams:list}); render(); }
function gpaSet(i,k,v){ const rows=gpaRows(); rows[i] ||= {name:'',units:'',grade:''}; rows[i][k]=v.trim();
  const keep=rows.filter(r=>r.name||r.units||r.grade); S.config.gpa=keep; EX_save({gpa:keep}); render(); }
function gpaPrev(k,v){ const p={...(S.config.gpa_prev||{}),[k]:v.trim()}; S.config.gpa_prev=p; EX_save({gpa_prev:p}); render(); }
