// Rapid Response live renderer: the approved HTML prototype charts and layout.
 // All data and changes are provided by the scoped authenticated Rapid Response API.
import {jsPDF} from 'jspdf';
import {fonts} from './caseReportFonts.mjs';

export function attachRapidResponse(root,{request,download,onFull,onPrepare,onCount,fullCount: initialCount}){
const e=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const $=s=>root.querySelector(s);
root.innerHTML='<div class="rr-system-content"></div><dialog class="rr-system-modal" aria-label="Rapid Response dialog"></dialog><div class="rr-system-toast" role="status" hidden></div>';
const content=$('.rr-system-content'),dialog=$('.rr-system-modal'),toast=$('.rr-system-toast');
let disposed=false,loading=true,busy=false,boardError='',fullCount=initialCount,catalogGeneration=0,toastTimer,requestSeq=0;
function tell(message){if(disposed)return;toast.textContent=message;toast.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>{toast.hidden=true},4500)}
function head(title,sub,action){return '<div class="pagehead"><div class="heading"><h1>'+e(title)+'</h1><p>'+e(sub)+'</p></div>'+action+'</div>'}
function showModal(title,body,foot='',wide=false,sub=''){if(disposed)return;dialog.innerHTML='<div class="modal-head row between"><div><h2>'+e(title)+'</h2>'+(sub?'<small>'+e(sub)+'</small>':'')+'</div><button type="button" data-rm="close" aria-label="Close">'+I('close')+'</button></div>'+body+(foot?'<div class="modal-foot">'+foot+'</div>':'');if(!dialog.open)dialog.showModal()}
function closeModal(){catalogGeneration++;if(dialog.open)dialog.close()}
const render=()=>{if(!disposed)renderRapid()};
async function refresh(force=false){
 if(disposed||(!force&&(busy||formMode||dialog.open)))return;
 const seq=++requestSeq;
 try{const data=await request('/board');if(disposed||seq!==requestSeq)return;state=data;boardError='';onCount?.(active().length)}
 catch(err){if(disposed||seq!==requestSeq)return;boardError=err.message;state.items=[];state.can_write=false;}
 finally{if(!disposed&&seq===requestSeq){loading=false;render()}}
}
const paths={shield:'<path d="M12 22s8-3.8 8-11V5l-8-3-8 3v6c0 7.2 8 11 8 11Z"/><path d="m9 12 2 2 4-4"/>',layers:'<path d="m12 3 10 5-10 5L2 8l10-5ZM2 12l10 5 10-5M2 16l10 5 10-5"/>',checkfile:'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6m-11 6 2 2 4-4"/>',brief:'<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V4h8v3M3 12a21 21 0 0 0 18 0M10 15h4"/>',refresh:'<path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.2 8a8 8 0 0 1 13.2-2L20 12M4 12l1.6 6A8 8 0 0 0 19 16"/>',plus:'<path d="M12 5v14M5 12h14"/>',arrow:'<path d="m9 18 6-6-6-6"/>',back:'<path d="m15 18-6-6 6-6"/>',search:'<circle cx="11" cy="11" r="7"/><path d="m16 16 4 4"/>',alert:'<circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 4h.01"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',user:'<circle cx="12" cy="8" r="3"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',check:'<path d="m5 12 4 4 10-10"/>',pin:'<path d="M20 10c0 6-8 11-8 11S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2"/>',file:'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8m-8 4h6"/>',list:'<path d="M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1"/>',link:'<path d="M10 13a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-2 2m3 5a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l2-2"/>',close:'<path d="m6 6 12 12M18 6 6 18"/>',download:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.01"/>'};
const ico=n=>'<svg viewBox="0 0 24 24" class="icon" aria-hidden="true">'+(paths[n]||paths.file)+'</svg>';
const H=3600000, STEP=2*H;
const D={electoral:'Electoral Intelligence',bawaslu:'BAWASLU Intelligence',candidate:'Candidate Intelligence'};
const cc=()=>state.coordinator, scope=()=>state.scope||'Authorized scope';
const canWrite=()=>state.can_write===true;
const I=n=>n==='activity'?'<svg viewBox="0 0 24 24" class="icon" aria-hidden="true"><path d="M2 12h4l3-8 5 16 3-8h5"/></svg>':n==='bell'?'<svg viewBox="0 0 24 24" class="icon" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></svg>':n==='zap'?'<svg viewBox="0 0 24 24" class="icon" aria-hidden="true"><path d="m13 2-9 12h7l-1 8 10-12h-7l1-8Z"/></svg>':ico(n);
const btnRR=(text,cmd,cls='',icon='',disabled=false)=>'<button type="button" class="'+cls+'" data-rm="'+e(cmd)+'" '+(disabled?'disabled':'')+'>'+(icon?I(icon):'')+e(text)+'</button>';
const status=(label,tone='gray')=>'<span class="rr-status '+tone+'"><i></i>'+e(label)+'</span>';
const stamp=(ms,short=false)=>new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Jakarta',...(short?{}:{day:'2-digit',month:'short'}),hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(ms))+' WIB';
const dateTick=(ms,hours)=>new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Jakarta',...(hours===168?{day:'2-digit',month:'short'}:hours===48?{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}:{hour:'2-digit',minute:'2-digit',hourCycle:'h23'})}).format(new Date(ms));
const fmt=n=>Math.round(n||0).toLocaleString('en-US');
const shortNum=n=>{n=Math.round(n||0);const unit=n>=1e9?[1e9,'B']:n>=1e6?[1e6,'M']:n>=1e3?[1e3,'K']:null;return unit?(n/unit[0]).toFixed(n/unit[0]>=100?0:1).replace(/\.0$/,'')+unit[1]:fmt(n)};
const SENT=[
 {key:'positive',label:'Positive',color:'#43866e',pale:'#edf5f0'},
 {key:'neutral',label:'Neutral',color:'#d5a54d',pale:'#fbf6e9'},
 {key:'negative',label:'Negative',color:'#b34d58',pale:'#fbefef'}
];
const hasResponse=r=>r.records.some(x=>x.kind==='response');
function sentimentMix(r){const counts=Object.fromEntries(SENT.map(s=>[s.key,0]));for(const x of activeSeries(r))for(const s of SENT)counts[s.key]+=x.sentiment?.[s.key]||0;return counts}
function sentimentShare(count,total){return total?Math.round(count/total*100)+'%':'—'}
const age=(t,n)=>{let h=Math.max(0,Math.floor((n-t)/H));return h<1?'Just detected':h<24?'Detected '+h+'h ago':'Detected '+Math.floor(h/24)+'d '+h%24+'h ago'};
const pct=n=>n===null?'—':(n>0?'+':'')+Math.round(n)+'%';
const sFor=r=>r.source;
let state={items:[],now:Math.floor(Date.now()/STEP)*STEP,reads:[],coordinator:false,can_write:false,scope:'',actor:''}, sourceList=[];
const visible=()=>state.items;
const findRR=id=>visible().find(r=>r.id===id);
const active=()=>visible().filter(r=>!r.archived);
const latest=r=>r.records[r.records.length-1]||null;
const pending=r=>Boolean(latest(r)?.pending);
const reaction=r=>[...r.records].reverse().find(x=>x.kind==='response'&&!['Monitoring only','Information verification','Refer for Full Investigation'].includes(x.type));
const referral=r=>r.records.some(x=>x.type==='Refer for Full Investigation');
function trend(r){
 const a=r.series.slice(-6);
 if(a.length<6||a.some((x,i)=>i>0&&x.t-a[i-1].t!==STEP)||(!r.archived&&a.at(-1).t!==state.now))return {key:'new',label:'New signal',tone:'blue',change:null};
 let prev=a.slice(0,3).reduce((z,x)=>z+x.m,0),recent=a.slice(3).reduce((z,x)=>z+x.m,0);
 let change=prev?100*(recent-prev)/prev:null;
 if(recent-prev>=6&&(change===null||change>=25))return {key:'rise',label:'Rising',tone:'red',change};
 if(prev-recent>=6&&change!==null&&change<=-25)return {key:'cool',label:'Stabilising',tone:'green',change};
 return {key:'steady',label:'Stable',tone:'amber',change};
}
let selected=null,period=24,q='',dom='all',loc='all',filterTrend='all',monitor='active',statFilter='all',formMode=null,showAlerts=false;
const getSelected=()=>findRR(selected);
function totals(r){const rows=r.series.filter(x=>x.t>state.now-period*H&&x.t<=state.now);return {m:rows.reduce((z,x)=>z+x.m,0),g:rows.some(x=>x.g!==null)?rows.reduce((z,x)=>z+(x.g??0),0):null,g_count:rows.reduce((z,x)=>z+(x.g_count||0),0),n:rows.length}}
const activeSeries=r=>r.series.filter(x=>x.t>state.now-period*H&&x.t<=state.now);
function matches(r,withStat=true){const s=sFor(r),t=trend(r);
 return (monitor==='all'||(monitor==='active'?!r.archived:r.archived))&&(dom==='all'||s.domain===dom)&&(loc==='all'||s.location===loc)&&(filterTrend==='all'||t.key===filterTrend)&&(!withStat||statFilter==='all'||(statFilter==='responses'?hasResponse(r):statFilter==='no-response'?!hasResponse(r):t.key===statFilter))&&[r.id,s.title,s.topic,s.location,D[s.domain],latest(r)?.outcome||''].join(' ').toLowerCase().includes(q.trim().toLowerCase());
}
function currentRows(){return visible().filter(r=>matches(r)).sort((a,b)=>Number(a.archived)-Number(b.archived)||({rise:0,new:1,steady:2,cool:3}[trend(a).key]-{rise:0,new:1,steady:2,cool:3}[trend(b).key])||totals(b).m-totals(a).m)}
function domainChip(s){return '<span class="rr-domain '+s.domain+'">'+e(s.domain==='electoral'?'Electoral':s.domain==='bawaslu'?'BAWASLU':'Candidate')+'</span>'}
function tabs(which){return '<div class="rr-tabs" role="group" aria-label="Case handling workflow">'+[['full','Full Investigation','brief',fullCount??'—'],['rapid','Rapid Response','zap',active().length]].map(([k,l,i,n])=>'<button type="button" data-rm="tab:'+k+'" class="'+(k===which?'active':'')+'" aria-pressed="'+(k===which)+'">'+I(i)+e(l)+' <span class="rr-tab-count">'+n+'</span></button>').join('')+'</div>'}
function periodButtons(){return '<div class="rr-period" role="group" aria-label="Observation period">'+[6,24,48,168].map(h=>'<button type="button" data-rm="period:'+h+'" class="'+(period===h?'active':'')+'" aria-pressed="'+(period===h)+'">'+(h===168?'7 days':h+'h')+'</button>').join('')+'</div>'}
function svgSpark(r){const a=activeSeries(r).slice(-10);if(a.length<2)return '<svg viewBox="0 0 70 25" aria-hidden="true"><path d="M4 20L66 20" stroke="currentColor" opacity=".4" fill="none" stroke-dasharray="3 3"/></svg>';let max=Math.max(1,...a.map(x=>x.m)),p=a.map((x,i)=>(i?'L':'M')+(4+i*62/(a.length-1))+' '+(22-x.m/max*19)).join(' ');return '<svg viewBox="0 0 70 25" aria-hidden="true"><path class="rr-spark-area" d="'+p+' L66 22 L4 22 Z" fill="currentColor" fill-opacity=".18" stroke="none"/><path d="'+p+'" stroke="currentColor" stroke-width="1.9" fill="none" stroke-linejoin="round" stroke-linecap="round"/></svg>'}
function observationSlots(rows){
 const start=state.now-period*H, slots=[];
 for(let t=start+STEP;t<=state.now;t+=STEP){
  const found=rows.map(r=>r.series.find(x=>x.t===t)).filter(Boolean);
  const sentiment=Object.fromEntries(SENT.map(s=>[s.key,found.reduce((z,x)=>z+(x.sentiment?.[s.key]||0),0)]));
  slots.push({t,m:found.length?found.reduce((z,x)=>z+x.m,0):null,g:found.some(x=>x.g!==null)?found.reduce((z,x)=>z+(x.g??0),0):null,sentiment});
 }
 return {start,slots};
}
function chartScale(max){if(max<=4)return 4;const rough=max/4,base=10**Math.floor(Math.log10(rough)),unit=[1,2,2.5,5,10].map(x=>x*base).find(x=>x>=rough)||base*10;return Math.ceil(unit)*4}
function chartFrame(max,start,kind='overall'){
 const W=kind==='sentiment'?520:620,h=kind==='sentiment'?184:151,left=43,right=13,top=12,bottom=27,gw=W-left-right,gh=h-top-bottom,cap=chartScale(max);
 const x=t=>left+(t-start)/(state.now-start)*gw,y=v=>top+gh-v/cap*gh;
 const ticks=[0,1,2,3,4].map(i=>{const val=cap*i/4,py=y(val);return '<line x1="'+left+'" y1="'+py+'" x2="'+(W-right)+'" y2="'+py+'" stroke="'+(i===0?'#cfd7d9':'#e7ebed')+'" '+(i?'stroke-dasharray="3 4"':'')+'/><text x="'+(left-7)+'" y="'+(py+3)+'" text-anchor="end">'+shortNum(val)+'</text>'}).join('');
 const nt=period===6?3:period===24?4:period===48?3:4;
 const labels=Array.from({length:nt+1},(_,i)=>{let t=start+(state.now-start)*i/nt;return '<text x="'+x(t)+'" y="'+(h-7)+'" text-anchor="'+(i===0?'start':i===nt?'end':'middle')+'">'+e(dateTick(t,period))+'</text>'}).join('');
 return {W,h,left,right,top,gh,gw,y,x,cap,ticks,labels};
}
function responseMarkers(markers,start,f){
 return markers.filter(m=>m.at>=start&&m.at<=state.now).map((m,i)=>'<g class="rr-response-mark"><line x1="'+f.x(m.at)+'" y1="'+f.top+'" x2="'+f.x(m.at)+'" y2="'+(f.top+f.gh)+'" stroke="#435d67" stroke-width="1.4" stroke-dasharray="4 3"/><circle cx="'+f.x(m.at)+'" cy="'+(f.top+3+i%2*6)+'" r="3.8" fill="#435d67" stroke="#fff" stroke-width="1"><title>'+e(m.type+' · '+stamp(m.at))+'</title></circle></g>').join('');
}
function graph(rows,metric='m'){
 const {start,slots}=observationSlots(rows),key='overview-'+metric,unit=metric==='m'?'mentions':'engagement',color=metric==='m'?'#9e3543':'#367b89',label=metric==='m'?'Total mentions':'Total engagement';
 const vals=slots.filter(p=>p[metric]!==null),max=Math.max(0,...vals.map(p=>p[metric])),f=chartFrame(max,start);
 let path='',segments=[],run=[];const finish=()=>{if(run.length){segments.push(run);run=[]}};
 slots.forEach(p=>{if(p[metric]===null){finish();return}run.push(p)});finish();
 const xy=p=>f.x(p.t).toFixed(2)+' '+f.y(p[metric]).toFixed(2);
 path=segments.map(a=>a.map((p,i)=>(i?'L':'M')+xy(p)).join(' ')).join(' ');
 const areas=segments.filter(a=>a.length>1).map(a=>a.map((p,i)=>(i?'L':'M')+xy(p)).join(' ')+' L'+f.x(a.at(-1).t)+' '+f.y(0)+' L'+f.x(a[0].t)+' '+f.y(0)+' Z').join(' ');
 const dots=vals.map(p=>'<g class="rr-chart-dots" tabindex="0" data-rr-tip="'+e(stamp(p.t)+' · '+fmt(p[metric])+' '+(metric==='m'?'mentions':'interactions')+' / 2h')+'" data-chart="'+key+'"><circle cx="'+f.x(p.t)+'" cy="'+f.y(p[metric])+'" r="7" fill="transparent"/><circle class="rr-metric-point" cx="'+f.x(p.t)+'" cy="'+f.y(p[metric])+'" r="'+(vals.length>24?1.65:2.7)+'" style="--rr-point:'+color+'" fill="'+color+'"/><title>'+e(stamp(p.t)+' · '+fmt(p[metric])+' '+(metric==='m'?'mentions':'interactions'))+'</title></g>').join('');
 const total=vals.reduce((z,p)=>z+p[metric],0);
 return '<div class="rr-overview-metric '+(metric==='m'?'mentions':'engagement')+'"><div class="rr-metric-head"><div><span class="rr-metric-title"><i style="background:'+color+'"></i>'+label+'</span><strong title="'+fmt(total)+'">'+(vals.length?fmt(total):'—')+'</strong></div><span class="rr-metric-unit">'+(metric==='m'?'Mentions':'Interactions')+' / 2h</span></div><div class="rr-graph"><svg viewBox="0 0 '+f.W+' '+f.h+'" preserveAspectRatio="xMidYMid meet" role="img" aria-label="'+e(label+' by two-hour collection interval')+'"><defs><linearGradient id="'+key+'-area" x1="0" x2="0" y1="0" y2="1"><stop stop-color="'+color+'" stop-opacity=".18"/><stop offset="1" stop-color="'+color+'" stop-opacity=".025"/></linearGradient></defs>'+f.ticks+f.labels+(areas?'<path d="'+areas+'" fill="url(#'+key+'-area)"/>':'')+(path?'<path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>':'')+dots+(!vals.length?'<text x="'+f.W/2+'" y="'+f.h/2+'" text-anchor="middle">No observed data in this period</text>':'')+'</svg></div><div class="rr-metric-foot" id="tip-'+key+'" aria-live="polite">WIB · '+(vals.length?'Observed data only':'No observations')+'</div></div>'
}
function overallCharts(rows){return '<div class="rr-dual-chart">'+graph(rows,'m')+graph(rows,'g')+'</div>'}
function sentimentGraph(r,markers=[]){
 const {start,slots}=observationSlots([r]),key='issue-sentiment';
 const vals=slots.filter(p=>p.m!==null),f=chartFrame(Math.max(0,...vals.map(p=>p.m)),start,'sentiment'),mix=sentimentMix(r),total=vals.reduce((z,p)=>z+p.m,0),classified=Object.values(mix).reduce((a,b)=>a+b,0);
 const width=Math.min(27,Math.max(2.3,f.gw/slots.length*.7));
 const bars=vals.map(p=>{
  let cumulative=0;const px=f.x(p.t)-width/2,barX=Math.max(f.left,Math.min(f.W-f.right-width,px));
  const seg=SENT.map(s=>{const n=p.sentiment[s.key],bottom=cumulative;cumulative+=n;return n?'<rect x="'+barX.toFixed(2)+'" y="'+f.y(cumulative).toFixed(2)+'" width="'+width.toFixed(2)+'" height="'+(f.y(bottom)-f.y(cumulative)).toFixed(2)+'" fill="'+s.color+'"/>':''}).join('');
  const classifiedHere=Object.values(p.sentiment).reduce((a,b)=>a+b,0);const shares=SENT.map(s=>sentimentShare(p.sentiment[s.key],classifiedHere));
  const label=stamp(p.t)+' · '+SENT.map((s,i)=>s.label+' '+shares[i]).join(' · ');
  return '<g class="rr-sentiment-bucket" tabindex="0" role="button" aria-label="'+e(label)+'" aria-describedby="tip-'+key+'" data-sent-time="'+e(stamp(p.t)+(classifiedHere!==p.m?' · '+classifiedHere+'/'+p.m+' classified':''))+'" data-sent-shares="'+e(shares.join('|'))+'"><rect class="rr-bucket-hit" x="'+barX.toFixed(2)+'" y="'+f.top+'" width="'+width.toFixed(2)+'" height="'+f.gh+'" fill="transparent"/>'+(classifiedHere<p.m?'<rect x="'+barX.toFixed(2)+'" y="'+f.y(p.m).toFixed(2)+'" width="'+width.toFixed(2)+'" height="'+(f.y(0)-f.y(p.m)).toFixed(2)+'" fill="none" stroke="#aeb8bd" stroke-dasharray="2 2"/>':'')+seg+'</g>'
 }).join('');
 const chart='<div class="rr-sentiment-plot"><div class="rr-plot-label">Mentions per 2h</div><div class="rr-graph"><svg viewBox="0 0 '+f.W+' '+f.h+'" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Positive, neutral and negative sentiment counts by two-hour observation">'+f.ticks+f.labels+bars+responseMarkers(markers,start,f)+(!vals.length?'<text x="'+f.W/2+'" y="'+f.h/2+'" text-anchor="middle">No observed data in this period</text>':'')+'</svg><div id="tip-'+key+'" class="rr-sentiment-tooltip" role="tooltip" hidden></div></div></div>';
 const breakdown='<div class="rr-sentiment-summary"><div class="rr-sentiment-head"><strong>Sentiment breakdown</strong><span>'+fmt(classified)+' / '+fmt(total)+' classified · selected period</span></div><div class="rr-sentiment-strip" role="img" aria-label="'+e(SENT.map(s=>s.label+' '+sentimentShare(mix[s.key],classified)).join(', '))+'">'+(classified?SENT.map(s=>'<i style="width:'+(mix[s.key]/classified*100)+'%;background:'+s.color+'" title="'+e(s.label+': '+fmt(mix[s.key]))+'"></i>').join(''):'')+'</div><div class="rr-sentiment-legend">'+SENT.map(s=>'<div class="rr-sentiment-item" style="--sent-color:'+s.color+';--sent-pale:'+s.pale+'"><span><i></i>'+s.label+'</span><div><strong>'+fmt(mix[s.key])+'</strong><b>'+sentimentShare(mix[s.key],classified)+'</b></div></div>').join('')+'</div></div>';
 return breakdown+chart+'<div class="rr-sentiment-chart-foot"><span>'+(markers.some(m=>m.at>=start&&m.at<=state.now)?'<i class="rr-marker-key"></i>Recorded response · ':'')+'WIB · 2h collection windows</span></div><p class="rr-sentiment-note">Sentiment uses saved classifications, including officer corrections. Unfilled bar height means unclassified mentions. Activity volume or sentiment alone does not establish a violation.</p>'
}
function cardStat(label,n,sub,k,icon,tone=''){return '<button type="button" class="rr-stat '+tone+(statFilter===k?' active':'')+'" data-rm="stat:'+k+'" aria-pressed="'+(statFilter===k)+'"><span class="rr-stat-label">'+I(icon)+e(label)+'</span><strong>'+fmt(n)+'</strong><small>'+e(sub)+'</small></button>'}
function statHTML(){
 let a=visible().filter(r=>matches(r,false)&&!r.archived),d=visible().filter(r=>matches(r,false)),recorded=d.filter(hasResponse).length,unrecorded=d.length-recorded;
 const responseCard='<div class="rr-stat rr-response-stat"><span class="rr-stat-label">'+I('checkfile')+'Response status</span><div class="rr-response-counts"><button type="button" data-rm="stat:responses" class="'+(statFilter==='responses'?'active':'')+'" aria-pressed="'+(statFilter==='responses')+'" aria-label="Filter issues with recorded response"><strong>'+fmt(recorded)+'</strong><span>Recorded</span></button><span class="rr-response-slash">/</span><button type="button" data-rm="stat:no-response" class="'+(statFilter==='no-response'?'active':'')+'" aria-pressed="'+(statFilter==='no-response')+'" aria-label="Filter issues without a response"><strong>'+fmt(unrecorded)+'</strong><span>No response</span></button></div></div>';
 return cardStat('Monitored issues',a.length,'Active observation','all','activity')+cardStat('Rising activity',a.filter(r=>trend(r).key==='rise').length,'Recent activity increase','rise','alert','rise')+responseCard+cardStat('Stabilising',a.filter(r=>trend(r).key==='cool').length,'Recent activity decreasing','cool','check','cool')
}
function rowHTML(r){const s=sFor(r),t=trend(r),v=totals(r),last=latest(r);
 const outcome=last?last.outcome:'No response recorded',pair=v.n?'<span class="rr-pair-mention">'+fmt(v.m)+'</span><span class="rr-value-slash">/</span><span class="rr-pair-engagement">'+(v.g===null?'—':shortNum(v.g))+'</span>':'— / —';
 return '<article class="rr-issue-row '+(r.id===selected?'selected':'')+'" data-rm="open:'+r.id+'" tabindex="0" role="button" aria-label="Open '+e(s.title)+'"><div><div class="rr-issue-meta"><span class="rr-issue-ref">'+r.id+'</span>'+domainChip(s)+'</div><h3 class="rr-issue-title">'+e(s.title)+'</h3><div class="rr-issue-meta">'+I('pin')+' '+e(s.location)+' · '+e(age(r.detectedAt,state.now))+'</div></div><div class="rr-trend-cell">'+status(r.archived?'Monitoring ended':t.label,r.archived?'gray':t.tone)+'<div class="rr-spark '+t.tone+'">'+svgSpark(r)+'<span>'+pct(t.change)+'</span></div></div><div class="rr-value rr-pair" title="'+e(v.n?fmt(v.m)+' mentions / '+(v.g===null?'engagement unavailable':fmt(v.g)+' recorded interactions'):'No collected observations')+'"><div class="rr-pair-values">'+pair+'</div><small>'+v.n+' observed windows</small></div><div class="rr-outcome-text rr-cell-outcome">'+e(outcome)+(last?'<small>'+e(stamp(last.at,true))+' · '+e(last.actor)+'</small>':'<small>Observation only</small>')+'</div>'+I('arrow')+'</article>'
}
function listHTML(rows){return '<div class="rr-table-head"><span>Monitored issue</span><span>Activity trend (6h)</span><span>Mentions <span class="rr-head-slash">/</span> <span class="rr-head-engagement">Engagement</span></span><span class="rr-cell-outcome">Latest outcome</span><span></span></div>'+(rows.length?rows.map(rowHTML).join(''):'<p class="rr-empty">No issues match the selected filters.</p>')}
function alertRows(){const read=new Set(state.reads||[]);return visible().flatMap(r=>r.alerts.map(n=>({...n,r,read:read.has(n.id)}))).sort((a,b)=>b.at-a.at)}
function unread(){return alertRows().filter(n=>!n.read).length}
function bellHTML(){let n=unread();return '<div class="rr-bell-wrap"><button type="button" class="rr-bell" data-rm="alerts" aria-label="Notifications'+(n?', '+n+' unread':'')+'" aria-expanded="'+showAlerts+'">'+I('bell')+(n?'<span class="rr-count">'+Math.min(99,n)+'</span>':'')+'</button></div>'}
function selectHTML(id,all,opts,val){return '<select id="'+id+'" aria-label="'+e(all)+'"><option value="all" '+(val==='all'?'selected':'')+'>'+e(all)+'</option>'+opts.map(([k,l])=>'<option value="'+e(k)+'" '+(val===k?'selected':'')+'>'+e(l)+'</option>').join('')+'</select>'}
function redrawLists(){
 const r=currentRows();let statsEl=$('#rrStats'),chartEl=$('#rrOverviewChart'),listEl=$('#rrIssues');
 if(statsEl)statsEl.innerHTML=statHTML();if(chartEl)chartEl.innerHTML=overallCharts(r);if(listEl)listEl.innerHTML=listHTML(r);
 if($('#rrIssueCount'))$('#rrIssueCount').textContent=r.length+' '+(r.length===1?'issue':'issues')+' · Last '+(period===168?'7 days':period+' hours');
 if($('#rrClearStat'))$('#rrClearStat').hidden=statFilter==='all';
 bindGraphTips();
}
function bindGraphTips(){
 root.querySelectorAll('[data-rr-tip]').forEach(g=>{const f=()=>{const t=$('#tip-'+g.dataset.chart);if(t)t.textContent=g.dataset.rrTip};g.onmouseenter=g.onfocus=f});
 const tip=$('#tip-issue-sentiment');
 if(!tip)return;
 const graph=tip.parentElement;
 const hide=()=>{tip.hidden=true};
 for(const bucket of graph.querySelectorAll('.rr-sentiment-bucket')){
  const show=()=>{
   const shares=bucket.dataset.sentShares.split('|');
   tip.innerHTML='<strong class="rr-sent-tip-time">'+e(bucket.dataset.sentTime)+'</strong>'+SENT.map((s,i)=>'<div class="rr-sent-tip-row"><span><i style="background:'+s.color+'"></i>'+s.label+'</span><b>'+e(shares[i])+'</b></div>').join('');
   tip.hidden=false;
   const bounds=graph.getBoundingClientRect(),hit=bucket.querySelector('.rr-bucket-hit').getBoundingClientRect(),segments=bucket.querySelectorAll('rect:not(.rr-bucket-hit)'),peak=segments.length?segments[segments.length-1].getBoundingClientRect().top:hit.bottom;
   const x=hit.right-bounds.left+7,opposite=hit.left-bounds.left-tip.offsetWidth-7;
   tip.style.left=Math.max(3,Math.min(bounds.width-tip.offsetWidth-3,x+tip.offsetWidth<=bounds.width-3?x:opposite))+'px';
   tip.style.top=Math.max(2,Math.min(bounds.height-tip.offsetHeight-2,peak-bounds.top-10))+'px';
  };
  bucket.onmouseenter=bucket.onfocus=bucket.onclick=show;
  bucket.onmouseleave=bucket.onblur=hide;
  bucket.onkeydown=ev=>{if(ev.key==='Escape'){hide();bucket.blur()}else if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();show()}};
 }
 graph.onmouseleave=hide;
}
function resetFilters(){q='';dom=loc=filterTrend='all';monitor='active';statFilter='all';period=24;showAlerts=false}
function scopeLocations(){return [...new Set(visible().map(r=>sFor(r).location))].sort().map(l=>[l,l])}
function renderRapid(){
 let mainScroll=$('#rrMain')?.scrollTop||0,drawerScroll=$('#rrDrawerBody')?.scrollTop||0;
 if(selected&&!getSelected()){selected=null;formMode=null}
 let s=getSelected();
 content.innerHTML='<div class="rr-layout '+(s?'with-detail':'')+'"><section class="rr-main" id="rrMain" aria-label="Rapid Response monitoring">'+head('Case Management','Assignments and follow-up from intelligence.',(canWrite()?btnRR('Monitor issue','catalog','primary','plus',busy):''))+tabs('rapid')+
 ''+(loading?'<p class="rr-load-note" role="status">Loading authorized monitoring issues…</p>':'')+(boardError?'<p class="rr-load-note rr-edit-error" role="alert">'+e(boardError)+' '+btnRR('Retry','reload','rr-text-link','refresh')+'</p>':'')+'<div class="rr-stats" id="rrStats">'+statHTML()+'</div><section class="rr-panel rr-activity"><div class="rr-panel-head"><div><h3>Overall activity trend</h3><p>Captured activity across monitored issues in the selected period</p></div>'+periodButtons()+'</div><div id="rrOverviewChart">'+overallCharts(currentRows())+'</div></section>'+
 '<div class="rr-list-head"><h2>Monitored issues</h2><span id="rrIssueCount"></span></div><div class="rr-filters"><label class="rr-search">'+I('search')+'<input id="rrQ" type="search" value="'+e(q)+'" placeholder="Search issues" aria-label="Search issues"></label>'+selectHTML('rrDomain','All intelligence',Object.entries(D),dom)+selectHTML('rrLocation','All locations',scopeLocations(),loc)+selectHTML('rrTrend','All trends',[['rise','Rising'],['new','New signal'],['steady','Stable'],['cool','Stabilising']],filterTrend)+'<select id="rrMonitor" aria-label="Monitoring state"><option value="active" '+(monitor==='active'?'selected':'')+'>Active monitoring</option><option value="archived" '+(monitor==='archived'?'selected':'')+'>Monitoring ended</option><option value="all" '+(monitor==='all'?'selected':'')+'>All issues</option></select>'+bellHTML()+'<button id="rrClearStat" type="button" data-rm="stat:all" '+(statFilter==='all'?'hidden':'')+'>Clear selection</button></div><div class="rr-filter-scope">Authorized scope: '+e(scope())+' · '+(cc()?'Coordinator overview':'Shared monitoring — no assignment required')+'</div>'+
 '<section class="rr-table" id="rrIssues">'+listHTML(currentRows())+'</section><p class="rr-footer">Two-hour observed collection windows. Only related saved evidence is counted; missing observations and engagement are not treated as zero. Mentions may overlap across issues.</p></section>'+(s?drawerHTML(s):'')+'</div>';
 $('#rrQ').oninput=ev=>{q=ev.target.value;redrawLists()};[['rrDomain',v=>dom=v],['rrLocation',v=>loc=v],['rrTrend',v=>filterTrend=v],['rrMonitor',v=>monitor=v]].forEach(([id,fn])=>$('#'+id).onchange=ev=>{fn(ev.target.value);redrawLists()});
 redrawLists();$('#rrMain').scrollTop=mainScroll;if($('#rrDrawerBody'))$('#rrDrawerBody').scrollTop=drawerScroll;
 if(formMode)bindForm(s);if(showAlerts)positionAlerts();else $('#rrNotificationPopup')?.remove();bindGraphTips()
}
function openIssue(id){if(!findRR(id))return tell('This issue is outside the selected role’s monitoring scope.');closeModal();selected=id;formMode=null;showAlerts=false;render();if($('#rrDrawerBody'))$('#rrDrawerBody').scrollTop=0}
async function readAlerts(ids){
 await request('/notifications/read','POST',{ids});
 state.reads=[...new Set([...state.reads,...ids])];render();
}
function positionAlerts(){
 $('#rrNotificationPopup')?.remove();let trigger=root.querySelector('.rr-bell');if(!trigger)return;
 let a=alertRows(),div=document.createElement('aside');div.id='rrNotificationPopup';div.className='rr-alerts';div.setAttribute('aria-label','Rapid Response notifications');
 div.innerHTML='<div class="rr-alert-head"><strong>Notifications '+(unread()?'· '+unread()+' unread':'')+'</strong>'+btnRR('Mark all as read','read-all','', '',!unread())+'</div>'+(a.length?a.map(n=>'<button type="button" class="rr-alert-row '+(n.read?'':'unread')+'" data-rm="read:'+e(n.id)+'"><span style="flex:none">'+I('alert')+'</span><span><strong>'+e(n.message)+'</strong><small>'+e(n.r.id)+' · '+e(sFor(n.r).title)+'</small><small>'+e(stamp(n.at))+'</small></span>'+I('arrow')+'</button>').join(''):'<p class="rr-empty">No monitoring alerts in this scope.</p>');
 root.append(div);let box=trigger.getBoundingClientRect(),w=Math.min(390,window.innerWidth-24);
 div.style.left=Math.max(12,Math.min(window.innerWidth-w-12,box.right-w))+'px';div.style.top=Math.min(box.bottom+7,window.innerHeight-Math.min(div.offsetHeight,window.innerHeight*.7)-12)+'px'
}
// Response outcome colours describe classified sentiment, never mention direction.
function outcomeSentiment(observation){
 const n=observation.m,counts=SENT.map(s=>observation.sentiment?.[s.key]);
 if(n===0)return {key:'unavailable',label:'No mentions',shares:null,share:null};
 if(!Number.isFinite(n)||n<0||counts.some(v=>!Number.isFinite(v)||v<0)||counts.reduce((a,b)=>a+b,0)<=0||counts.reduce((a,b)=>a+b,0)>n)return {key:'unavailable',label:'Sentiment unavailable',shares:null,share:null};
 const classified=counts.reduce((a,b)=>a+b,0),shares=counts.map(v=>Math.round(v/classified*1000)),max=Math.max(...counts),winners=counts.map((v,i)=>v===max?i:-1).filter(i=>i>=0);
 if(winners.length!==1)return {key:'unavailable',label:'No dominant sentiment',shares,share:null};
 const i=winners[0],s=SENT[i];return {key:s.key,label:s.label+' dominant'+(classified<n?' (classified)':''),shares,share:shares[i]};
}
const outcomeShare=v=>v===null||v===undefined?'—':(v/10).toFixed(1).replace(/\.0$/,'')+'%';
const outcomeDelta=v=>v===0?'0 pp':(v>0?'+':'−')+(Math.abs(v)/10).toFixed(1).replace(/\.0$/,'')+' pp';
function impact(r){
 let a=reaction(r);
 if(!a)return '<p class="rr-muted-copy">No intervention recorded yet. The system continues observing issue activity.</p>';
 let before=[...r.series].reverse().find(x=>x.t<=a.at),after=[...r.series].reverse().find(x=>x.t-STEP>=a.at&&x.t<=state.now);
 if(!before||!after)return '<div class="rr-result"><strong>Collecting post-response observations</strong><p>Waiting for a complete two-hour collection window after the recorded response.</p><small>Response: '+e(stamp(a.at))+'</small></div>';
 const delta=after.m-before.m;
 const ch=before.m?100*delta/before.m:null,max=Math.max(1,before.m,after.m),b=outcomeSentiment(before),f=outcomeSentiment(after);
 const comparison=delta===0?'No change in mentions':ch===null?'+'+fmt(delta)+' mentions · percentage unavailable (zero baseline)':Math.round(Math.abs(ch))+'% '+(delta>0?'increase':'decrease')+' in mentions';
 const cls=s=>'rr-outcome-'+s.key;
 const metric=(label,ob,s)=>'<div class="rr-outcome-metric '+cls(s)+'"><small>'+label+'</small><strong class="rr-outcome-value">'+fmt(ob.m)+'</strong><small>'+e(stamp(ob.t))+' · 2h</small><span class="rr-outcome-sent-label"><i></i>'+e(s.label)+(s.share===null?'':' · '+outcomeShare(s.share))+'</span></div>';
 const row=(label,ob,s)=>'<div class="rr-impact-bar-row '+cls(s)+'"><div class="rr-impact-bar-label"><span>'+label+'</span><strong class="rr-outcome-value">'+fmt(ob.m)+'</strong></div><div class="rr-bar" role="img" aria-label="'+e(label+': '+fmt(ob.m)+' mentions; '+s.label)+'"><i class="rr-outcome-fill" style="width:'+Math.round(ob.m/max*100)+'%"></i></div></div>';
 const changes='<section class="rr-outcome-sentiment"><div class="rr-outcome-sentiment-head"><strong>Change in sentiment share</strong><span title="Difference in sentiment share, measured in percentage points">Percentage-point change</span></div><div class="rr-outcome-sentiment-grid">'+SENT.map((s,i)=>{
  const beforeShare=outcomeShare(b.shares?.[i]),afterShare=outcomeShare(f.shares?.[i]),deltaLabel=b.shares&&f.shares?((f.shares[i]-b.shares[i])>0?'+':(f.shares[i]-b.shares[i])<0?'−':'')+(Math.abs(f.shares[i]-b.shares[i])/10).toFixed(1):'—';
  const accessible=s.label+': '+beforeShare+' before, '+afterShare+' after; '+(deltaLabel==='—'?'change unavailable':deltaLabel+' percentage-point change');
  return '<div class="rr-outcome-share-cell rr-outcome-'+s.key+'" tabindex="0" aria-label="'+e(accessible)+'"><span><i></i>'+s.label+'</span><strong class="rr-outcome-delta">'+deltaLabel+'</strong><div class="rr-outcome-share-tip" role="tooltip"><small>Before → After</small><b>'+beforeShare+' → '+afterShare+'</b></div></div>'
 }).join('')+'</div></section>';
 return '<div class="rr-impact">'+metric('Before response',before,b)+metric('Latest after response',after,f)+'</div><div class="rr-impact-bars">'+row('Before response',before,b)+row('After response',after,f)+'</div><p class="rr-impact-change rr-outcome-volume"><strong>'+e(comparison)+'</strong></p>'+changes+'<p class="rr-muted-copy">Equal two-hour collection windows. Bar length = mentions; colour = dominant sentiment. Sentiment share uses classified mentions. Observed changes do not establish that the response caused them.</p>'
}
function evidenceButton(r){return btnRR('View evidence ('+sFor(r).evidence.length+')','evidence:'+r.id,'rr-text-link','file')}
function recordHTML(x){return '<div class="rr-log-entry"><h4>'+e(x.kind==='outcome'?'Outcome updated':x.type)+' · '+e(x.outcome)+'</h4><small>'+e(x.actor)+' · '+e(stamp(x.at))+'</small><p>'+e(x.notes)+'</p>'+(x.ref?'<small>Reference: '+e(x.ref)+'</small>':'')+(x.attachment?'<small>'+btnRR(x.attachment,'download:'+x.id,'rr-text-link','download')+'</small>':'')+'</div>'}
function drawerHTML(r){let s=sFor(r),t=trend(r),v=totals(r),last=latest(r),write=!r.archived;
 const title='<div><div class="rr-detail-ref"><span>'+r.id+'</span><small>· '+e(D[s.domain])+'</small></div><h1 class="rr-detail-title">'+e(s.title)+'</h1><div class="rr-detail-meta">'+status(r.archived?'Monitoring ended':t.label,r.archived?'gray':t.tone)+'<span>'+I('pin')+' '+e(s.location)+'</span><span>'+e(age(r.detectedAt,state.now))+'</span></div></div>';
 const metrics='<section class="rr-panel rr-detail-metrics"><div><small>Mentions · '+(period===168?'7d':period+'h')+'</small><strong>'+(v.n?fmt(v.m):'—')+'</strong></div><div><small>Engagement</small><strong>'+(v.n?(v.g===null?'—':shortNum(v.g)):'—')+'</strong></div><div><small>Activity change · 6h</small><strong class="'+(t.tone==='red'?'red':t.tone==='green'?'green':'')+'">'+pct(t.change)+'</strong></div></section>';
 const chart='<section class="rr-panel rr-detail-chart"><div class="rr-panel-head"><div><h3>Activity trend &amp; sentiment</h3><p>'+e(stamp(r.detectedAt))+' · Detected</p></div>'+periodButtons()+'</div>'+sentimentGraph(r,r.records.filter(x=>x.kind==='response'))+'</section>';
 const info='<section class="rr-panel rr-info"><div class="rr-panel-head" style="margin:0"><h3>Issue context</h3>'+evidenceButton(r)+'</div><p>'+e(s.summary)+'</p><div class="rr-recommend"><h4>Recommended response</h4><p>'+e(s.recommendation)+'</p></div></section>';
 const result='<section class="rr-panel rr-info"><div class="rr-panel-head" style="margin:0"><h3>Latest response &amp; outcome</h3>'+(last?status(last.pending?'External confirmation pending':'Recorded',last.pending?'amber':'green'):'')+'</div>'+(last?'<div class="rr-result '+(last.pending?'pending':'')+'"><strong>'+e(last.outcome)+'</strong><p>'+e(last.notes)+'</p><small>'+e(last.type)+' · '+e(last.actor)+' · '+e(stamp(last.at))+'</small>'+(last.ref?'<small>Reference: '+e(last.ref)+'</small>':'')+(last.attachment?'<small>'+btnRR(last.attachment,'download:'+last.id,'rr-text-link','download')+'</small>':'')+'</div>':'<p class="rr-muted-copy">Observation only. No assignment or approval is required to record an authorized response.</p>')+
 (referral(r)?'<div class="rr-archive-note">'+I('brief')+' Referral noted for Full Investigation. Existing investigation permissions and steps remain unchanged.'+(cc()&&canWrite()&&s.related?'<div style="margin-top:5px">'+btnRR('Prepare in Full Investigation','full-prepare:'+r.id,'rr-text-link','arrow')+'</div>':'')+'</div>':'')+'</section>';
 const comparison='<section class="rr-panel rr-info"><h3>Response outcome monitoring</h3>'+impact(r)+'</section>';
 const log='<section class="rr-panel rr-info"><details class="rr-disclosure" style="padding-top:0;border:0"><summary>Response &amp; monitoring history ('+(r.records.length+r.history.length+1)+') '+I('arrow')+'</summary><div class="rr-log">'+[...r.records.map(x=>({at:x.at,html:recordHTML(x)})),...r.history.map(x=>({at:x.at,html:'<div class="rr-log-entry"><h4>'+e(x.label)+'</h4><small>'+e(x.actor)+' · '+e(stamp(x.at))+'</small><p>'+e(x.note)+'</p></div>'})),{at:r.detectedAt,html:'<div class="rr-log-entry"><h4>Signal detected</h4><small>'+e(stamp(r.detectedAt))+'</small><p>Monitoring started for the authorized Priority Action.</p></div>'}].sort((a,b)=>b.at-a.at).map(x=>x.html).join('')+'</div></details></section>';
 const metricsError=r.metrics_error?'<p class="rr-edit-error" role="alert">'+e(r.metrics_error)+'</p>':'';
 const archived=r.archived?'<p class="rr-archive-note">Monitoring ended '+e(stamp(r.closedAt))+' · '+e(r.closedReason)+'</p>':'';
 const actionForm=formMode?formHTML(r):'';
 return '<aside class="rr-drawer" aria-label="Rapid Response issue details"><header class="rr-drawer-top">'+btnRR('Back to monitoring','back','','back')+btnRR('Export summary','export:'+r.id,'rr-text-link','download')+'</header><div class="rr-drawer-body" id="rrDrawerBody">'+title+archived+metricsError+metrics+chart+info+result+actionForm+comparison+log+'</div><footer class="rr-detail-actions">'+(!canWrite()?'':r.archived?btnRR('Resume monitoring','resume:'+r.id,'primary','refresh'):formMode?btnRR('Cancel','cancel-form','','close'):btnRR('End monitoring','end:'+r.id,'','check')+(last?.pending?btnRR('Update outcome','outcome:'+r.id,'','file'):'')+btnRR('Record response','response:'+r.id,'primary','plus'))+'</footer></aside>'
}
const responseTypes=['Information verification','Public clarification','Platform report / takedown request','Coordination / referral','Monitoring only','Refer for Full Investigation'];
const outcomes={
 'Information verification':['Information verified','Verification inconclusive','No further action required'],
 'Public clarification':['Clarification issued','Clarification prepared — not yet issued','No further action required'],
 'Platform report / takedown request':['Request submitted — confirmation pending','Content removal confirmed','Content remains available','Request rejected','No further action required'],
 'Coordination / referral':['Responsible unit contacted — response pending','Responsible unit responded','No further action required'],
 'Monitoring only':['Monitoring continued','No further action required'],
 'Refer for Full Investigation':['Referral recorded — investigation required']
};
const allOutcomes=[...new Set(Object.values(outcomes).flat())];
const waitingOutcome=v=>/pending|not yet issued/i.test(v);
function formHTML(r){const isEnd=formMode==='end',isOutcome=formMode==='outcome',last=latest(r);
 return '<section class="rr-panel rr-edit" id="rrResponseForm"><h3>'+e(isEnd?'End monitoring':isOutcome?'Update outcome':'Record response')+'</h3><form id="rrRecordForm">'+(isEnd?'<p class="rr-muted-copy">Ending observation archives this issue. An unresolved external response remains visible; it cannot be represented as a completed outcome.</p>':'<div class="rr-edit-grid">'+(isOutcome?'<label>Previous response<input value="'+e(last?.type||'Response')+'" disabled></label>':'<label>Response taken *<select id="rrActionType" name="type">'+responseTypes.map(t=>'<option>'+e(t)+'</option>').join('')+'</select></label>')+'<label>Outcome *<select id="rrOutcome" name="outcome">'+(isOutcome?(outcomes[last?.type]||allOutcomes):outcomes[responseTypes[0]]).map(v=>'<option '+(isOutcome&&last?.outcome===v?'selected':'')+'>'+e(v)+'</option>').join('')+'</select></label></div>')+
 '<label>'+(isEnd?'Reason for ending monitoring *':'Outcome / notes *')+'<textarea id="rrNotes" name="notes" required maxlength="1600" placeholder="'+(isEnd?'Summarize the outcome and why monitoring can end.':'Briefly describe the finding, action or confirmed result.')+'"></textarea></label>'+
 (!isEnd?'<label>Reference / supporting link <input id="rrRef" name="ref" maxlength="350" placeholder="Reference ID, official notice or platform confirmation"><small>Required for a confirmed removal. Recording this does not send a report or publish anything.</small></label><label>Supporting document (optional)<input id="rrAttachment" type="file" accept=".pdf,.doc,.docx,.txt,.png,.jpg,.jpeg"><small>Optional supporting document, up to 2 MB.</small></label><label>Monitoring after recording<select id="rrContinue" name="continue"><option value="continue">Continue monitoring</option><option value="end">End monitoring after recording</option></select></label>':'')+
 '<p class="rr-edit-error" id="rrFormError" role="alert"></p><div class="rr-edit-footer">'+btnRR('Cancel','cancel-form')+'<button type="submit" class="primary">'+e(isEnd?'End monitoring':isOutcome?'Update outcome':'Record response')+'</button></div></form></section>'
}
function showForm(mode,r){if(!canWrite()||busy||!r||r.archived||(mode==='outcome'&&!pending(r)))return;formMode=mode;render();$('#rrResponseForm')?.scrollIntoView({block:'start',behavior:'smooth'})}
function bindForm(r){let form=$('#rrRecordForm');if(!form||!r)return;let types=$('#rrActionType'),sel=$('#rrOutcome'),cont=$('#rrContinue');
 if(types)types.onchange=()=>{sel.innerHTML=outcomes[types.value].map(x=>'<option>'+e(x)+'</option>').join('');update()};
 function update(){if(!sel||!cont)return;let hasPending=waitingOutcome(sel.value);cont.options[1].disabled=hasPending;if(hasPending)cont.value='continue'}
 if(sel)sel.onchange=update;update();
 form.onsubmit=async ev=>{
  ev.preventDefault();const current=getSelected();if(!current||current.archived||current.id!==r.id||busy||!canWrite())return;
  const fail=msg=>{const el=$('#rrFormError');if(el)el.textContent=msg};
  const notes=$('#rrNotes').value.trim();if(!notes)return fail('Enter brief notes or findings.');
  const action=formMode==='end'?'end':formMode==='outcome'?'outcome':'response';
  const payload={action,version:current.version,notes};
  if(action==='end'&&pending(current))return fail('Record the outstanding external outcome before ending monitoring.');
  if(action!=='end'){
   const type=types?.value||latest(current)?.type||'Information verification',outcome=sel.value,ref=$('#rrRef').value.trim();
   if(!responseTypes.includes(type)||!outcomes[type]?.includes(outcome))return fail('Choose a valid response and outcome.');
   if(outcome==='Content removal confirmed'&&!ref)return fail('Enter the confirmation reference before recording a removal as confirmed.');
   Object.assign(payload,{response_type:type,outcome,reference:ref,close:cont.value==='end'});
   const f=$('#rrAttachment').files?.[0];
   if(f){if(f.size>2*1024*1024)return fail('Choose a document up to 2 MB.');try{payload.attachment_name=f.name;payload.attachment_b64=await fileBase64(f)}catch(err){return fail(err.message)}}
  }
  if(busy)return;
  busy=true;const fields=[...form.querySelectorAll('button,input,textarea,select')];fields.forEach(el=>el.disabled=true);
  try{
   await request('/issues/'+encodeURIComponent(current.id)+'/action','POST',payload);
   formMode=null;await refresh(true);tell(action==='end'?'Monitoring ended. Outcome preserved.':action==='outcome'?'Outcome recorded.':'Response recorded.');
  }catch(err){fail(err.message);fields.forEach(el=>el.disabled=false);update()}finally{busy=false;if(!formMode)render()}
 }
}
function fileBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('Could not read supporting document.'));reader.readAsDataURL(file)})}
async function resume(r){
 if(!canWrite()||busy||!r.archived)return;
 busy=true;
 try{await request('/issues/'+encodeURIComponent(r.id)+'/action','POST',{action:'resume',version:r.version});await refresh(true);tell('Monitoring resumed.')}catch(err){tell(err.message)}finally{busy=false;render()}
}
const safeUrl=value=>{try{const u=new URL(value);return ['https:','http:'].includes(u.protocol)&&!u.username&&!u.password?u.href:''}catch{return ''}};
function evidenceModalRR(r){let s=sFor(r);showModal('Linked evidence','<div class="modal-body rr-modal-evidence">'+s.evidence.map(x=>'<div class="rr-evidence"><div class="row between wrap"><small>'+e(x.id)+'</small>'+status(x.review,x.review==='Verification needed'?'amber':'gray')+'</div><h3>'+e(x.title)+'</h3><p>'+e(x.text)+'</p>'+(safeUrl(x.url)?'<a class="rr-source-link" href="'+e(safeUrl(x.url))+'" target="_blank" rel="noopener noreferrer">Open original source</a>':'')+'</div>').join('')+'</div>',btnRR('Close','close'),false,r.id)}
async function catalog(){
 if(!canWrite()||busy)return;
 let generation=++catalogGeneration;
 showModal('Monitor issue','<div class="modal-body"><p class="small muted">Loading authorized Priority Actions…</p></div>',btnRR('Cancel','close'),false,'Rapid Response');
 const results=await Promise.allSettled(['electoral','reputation','candidate'].map(d=>request('/catalog/'+d)));
 if(disposed||generation!==catalogGeneration||!dialog.open)return;
 sourceList=results.flatMap(x=>x.status==='fulfilled'?x.value.sources||[]:[]);
 const groups=Object.entries(D).map(([k,l])=>{let list=sourceList.filter(s=>s.domain===k);return list.length?'<div class="rr-catalog-group"><h3>'+e(l)+'</h3><div class="rr-panel">'+list.map(s=>'<div class="rr-catalog-row"><div><h3>'+e(s.title)+'</h3><small>'+e(s.location)+' · '+e(s.topic)+'</small></div>'+btnRR(s.existing_id?'View issue':'Start monitoring',s.existing_id?'open:'+s.existing_id:'start:'+s.key,'','arrow')+'</div>').join('')+'</div></div>':''}).join('');
 const errors=results.flatMap((r,i)=>r.status==='rejected'?[e(['Electoral','BAWASLU','Candidate'][i])+': '+e(r.reason.message)]:[]);
 showModal('Monitor issue','<div class="modal-body"><p class="small muted" style="margin-bottom:12px">Choose a current Priority Action. No assignment is created.</p>'+(groups||'<p class="rr-empty">No current authorized Priority Actions available. Generate or refresh Intelligence first.</p>')+(errors.length?'<p class="rr-edit-error" role="alert">'+errors.join('<br>')+'</p>':'')+'</div>',btnRR('Cancel','close'),false,'Rapid Response')
}
async function newIssue(key){
 if(!canWrite()||busy)return;
 const s=sourceList.find(x=>x.key===key);if(!s)return;
 busy=true;dialog.querySelectorAll('button').forEach(b=>b.disabled=true);
 try{const result=await request('/issues','POST',{origin:s.origin});await refresh(true);openIssue(result.id);tell(result.existing?'Monitoring issue opened.':'Monitoring started.')}catch(err){tell(err.message);dialog.querySelectorAll('button').forEach(b=>b.disabled=false)}finally{busy=false;render()}
}
async function downloadDocument(r,id){
 try{await download(r.id,id,r.records.find(x=>String(x.id)===String(id))?.attachment)}catch(err){tell(err.message)}
}
function csvSafe(str){return String(str??'').replace(/[\x00-\x1f]/g,' ')}
function exportRR(r){
 const doc=new jsPDF({unit:'mm',format:'a4',compress:true}),s=sFor(r),v=totals(r),last=latest(r),tt=trend(r);
 let y=45,pageNo=1;const F=fonts;let font='helvetica';if(F?.regular&&F?.bold){doc.addFileToVFS('RR-Regular.ttf',F.regular);doc.addFont('RR-Regular.ttf','RR','normal');doc.addFileToVFS('RR-Bold.ttf',F.bold);doc.addFont('RR-Bold.ttf','RR','bold');font='RR'}
 function header(){doc.setFillColor(128,27,36);doc.rect(0,0,210,33,'F');doc.setTextColor(255);doc.setFont(font,'bold');doc.setFontSize(17);doc.text('Rapid Response | Outcome Summary',15,15);doc.setFont(font,'normal');doc.setFontSize(10);doc.text(r.id+' · Authorized monitoring record · '+stamp(state.now),15,23);doc.setTextColor(40,52,62);y=43}
 function room(n){if(y+n>275){doc.addPage();pageNo++;header()}}
 function section(t){room(12);doc.setFillColor(240,243,242);doc.roundedRect(15,y,180,9,1.5,1.5,'F');doc.setFont(font,'bold');doc.setFontSize(11);doc.setTextColor(128,27,36);doc.text(t,19,y+6);y+=14;doc.setTextColor(40,52,62)}
 function field(label,value){room(15);doc.setFont(font,'bold');doc.setFontSize(9);doc.text(label,17,y);y+=5;doc.setFont(font,'normal');doc.setFontSize(10);let lines=doc.splitTextToSize(String(value||'Not recorded'),175);for(const line of lines){room(6);doc.text(line,17,y);y+=5}y+=3}
 header();section('01  Issue overview');field('Title',s.title);field('Domain / location',D[s.domain]+' · '+s.location);field('Detected / observation state',stamp(r.detectedAt)+' · '+(r.archived?'Monitoring ended':tt.label));field('Summary',s.summary);section('02  Observed activity');field('Selected observation period',period===168?'Last 7 days':'Last '+period+' hours');field('Captured mentions / engagement',fmt(v.m)+' mentions · '+(v.g===null?'Engagement unavailable':fmt(v.g)+' recorded interactions')+' · '+v.n+' observed 2h windows');field('Recent change',pct(tt.change)+' (last 6h vs previous 6h)');const mix=sentimentMix(r);field('Recorded sentiment breakdown',SENT.map(s=>s.label+': '+fmt(mix[s.key])+' ('+sentimentShare(mix[s.key],Object.values(mix).reduce((a,b)=>a+b,0))+')').join(' · '));section('03  Latest response and outcome');if(last){field('Response recorded',last.type+' · '+last.actor+' · '+stamp(last.at));field('Outcome',last.outcome);field('Notes / reference',last.notes+(last.ref?'\nReference: '+last.ref:''));if(last.attachment)field('Supporting document',last.attachment)}else field('Outcome','No response recorded; monitoring only.');
 let a=reaction(r),before=a&&[...r.series].reverse().find(x=>x.t<=a.at),after=a&&[...r.series].reverse().find(x=>x.t-STEP>=a.at);
 if(before&&after){
  const b=outcomeSentiment(before),f=outcomeSentiment(after);
  field('Observed before / after',before.m+' mentions / 2h before and '+after.m+' mentions / 2h latest after. Changes do not establish causation.');
  field('Observed sentiment change',SENT.map((s,i)=>s.label+': '+outcomeShare(b.shares?.[i])+' to '+outcomeShare(f.shares?.[i])+(b.shares&&f.shares?' ('+outcomeDelta(f.shares[i]-b.shares[i])+')':'')).join(' · ')+' (pp = percentage points).');
 }
 if(r.archived)field('Monitoring ended',stamp(r.closedAt)+' · '+r.closedReason);
 section('04  Evidence and limitations');s.evidence.forEach(x=>field(x.id+' · '+x.title,x.text));field('Limitations','Saved collection and classification data. Missing observation windows and unknown engagement are not treated as zero. A response record is not a legal violation finding or a confirmed external action without evidence.');
 const pages=doc.getNumberOfPages();for(let i=1;i<=pages;i++){doc.setPage(i);doc.setDrawColor(222);doc.line(15,282,195,282);doc.setFont(font,'normal');doc.setFontSize(8);doc.setTextColor(105);doc.text('BAWASLU Intelligence Platform · Rapid Response',15,288);doc.text(i+' / '+pages,195,288,{align:'right'})}doc.save(r.id+'_Rapid_Response_Summary.pdf');tell('Outcome summary exported.')
}

function onClick(ev){
 if(!ev.target.closest('.rr-sentiment-bucket')){const tip=$('#tip-issue-sentiment');if(tip)tip.hidden=true}
 const t=ev.target.closest('[data-rm]');
 if(!t||!root.contains(t)){
  if(showAlerts&&!ev.target.closest('#rrNotificationPopup')&&!ev.target.closest('.rr-bell')){showAlerts=false;$('#rrNotificationPopup')?.remove();$('.rr-bell')?.setAttribute('aria-expanded','false')}
  return
 }
 if(t.disabled)return;
 ev.preventDefault();
 const [cmd,id]=t.dataset.rm.split(':'),r=findRR(id);
 if(cmd==='tab'){if(id==='full'&&!busy)onFull();return}
 if(cmd==='period'){if(!busy&&!formMode){period=+id;render()}return}
 if(cmd==='stat'){statFilter=id;redrawLists();return}
 if(cmd==='open'){if(!busy)openIssue(id);return}
 if(cmd==='back'){if(!busy){selected=null;formMode=null;render()}return}
 if(cmd==='catalog')return catalog();
 if(cmd==='start')return newIssue(id);
 if(cmd==='reload'){loading=true;render();return refresh(true)}
 if(cmd==='alerts'){showAlerts=!showAlerts;$('.rr-bell')?.setAttribute('aria-expanded',String(showAlerts));if(showAlerts)positionAlerts();else $('#rrNotificationPopup')?.remove();return}
 if(cmd==='read-all'){readAlerts(alertRows().filter(n=>!n.read).map(n=>n.id)).catch(err=>tell(err.message));return}
 if(cmd==='read'){const n=alertRows().find(n=>n.id===id);if(n)readAlerts([id]).then(()=>openIssue(n.r.id)).catch(err=>tell(err.message));return}
 if(cmd==='cancel-form'){if(!busy){formMode=null;render()}return}
 if(cmd==='close'){if(!busy)closeModal();return}
 if(cmd==='download'){const issue=getSelected();if(issue)downloadDocument(issue,id);return}
 if(!r)return;
 if(cmd==='evidence')return evidenceModalRR(r);
 if(['response','outcome','end'].includes(cmd))return showForm(cmd,r);
 if(cmd==='resume')return resume(r);
 if(cmd==='export')return exportRR(r);
 if(cmd==='full-prepare'&&cc()&&canWrite()&&referral(r)&&sFor(r).related){onPrepare(sFor(r));return}
}
function onKey(ev){
 if(ev.key==='Escape'&&showAlerts){showAlerts=false;$('#rrNotificationPopup')?.remove();$('.rr-bell')?.setAttribute('aria-expanded','false')}
 if((ev.key==='Enter'||ev.key===' ')&&ev.target.matches('article[data-rm]')&&root.contains(ev.target)){ev.preventDefault();ev.target.click()}
}
function resize(){if(showAlerts)positionAlerts()}
root.addEventListener('click',onClick);
root.addEventListener('keydown',onKey);
window.addEventListener('resize',resize);
function outside(ev){if(!root.contains(ev.target)&&showAlerts){showAlerts=false;$('#rrNotificationPopup')?.remove();$('.rr-bell')?.setAttribute('aria-expanded','false')}}
document.addEventListener('pointerdown',outside);
render();refresh(true);
const timer=setInterval(()=>refresh(),60000);
return {setFullCount(n){if(disposed)return;fullCount=n;if(!formMode&&!busy)render()},dispose(){disposed=true;requestSeq++;catalogGeneration++;clearInterval(timer);clearTimeout(toastTimer);root.removeEventListener('click',onClick);root.removeEventListener('keydown',onKey);window.removeEventListener('resize',resize);document.removeEventListener('pointerdown',outside);if(dialog.open)dialog.close();root.replaceChildren()}};
}
