// Report-level content sections. No API/AI calls or dashboard state.
import {SENTIMENT_KEYS,candidateSentimentDay} from './candidateIntelligenceTimeline.mjs';
import {PDF_COLORS as C,cleanPdfText as clean} from './candidateIntelligencePdfLayout.mjs';
const number=(value,locale)=>new Intl.NumberFormat(locale).format(Number(value)||0);
export const REPORT_TEXT={
 en:{title:'Candidate Intelligence Report',period:'Reporting period',days:'days',generated:'Exported:',overview:'03  Candidate Intelligence Overview',
  trend:'02  Candidate Intelligence Trend',summary:'01  Situation Briefing',priorities:'04  Priority Intelligence & Actions',
  focus:'Supervision focus',needs:'What BAWASLU needs to know',finding:'Finding',action:'Recommended action',outcome:'Expected outcome',
  gaps:'Information gaps',unit:'Suggested responsible unit',steps:'Supporting steps',
  limitations:'Coverage limitations',sourceBasis:'Source basis',source:'distinct saved posts',candidates:'registered candidates',aiGenerated:'Briefing generated:',
  noBrief:'No saved AI briefing is available for this reporting period and scope.',noData:'Saved Candidate Listening metrics are incomplete or unavailable for some candidates.',
  violations:'Violation status',mentions:'Mentions',engagement:'Engagement',sentiment:'Sentiment share',daily:'Daily',
  candidate:'Candidate',notAvailable:'Unavailable',noSentiment:'Not classified',noViolation:'No violation recorded',
  potential:'Potential violation',verified:'No violation identified',verify:'Requires verification',positive:'Positive',neutral:'Neutral',negative:'Negative',
  coverage:'Engagement excludes unavailable values. Sentiment shares use classified posts only. Violation status requires officer review.',
  disclaimer:'AI observations are not legal findings. Any potential issue or suggested action requires authorized officer review.',
  noPriorities:'No source-supported priority items are available for this scope.',
  noTrend:'No eligible saved time-series data for this trend.',chartNote:'The chart reflects the selected series; the briefing and overview cover the reporting scope.',sentimentNote:'Daily number of classified saved posts; bars show sentiment counts. The net sentiment line is positive% minus negative% (-100% to +100%), with gaps for dates without classified posts.',netSentiment:'Net sentiment'},
 id:{title:'Laporan Intelijen Kandidat',period:'Periode laporan',days:'hari',generated:'Diekspor:',overview:'03  Ringkasan Intelijen Kandidat',
  trend:'02  Tren Intelijen Kandidat',summary:'01  Ringkasan Situasi',priorities:'04  Prioritas Intelijen & Tindakan',
  focus:'Fokus Pengawasan',needs:'Hal yang Perlu Diketahui BAWASLU',finding:'Temuan',action:'Tindakan yang direkomendasikan',outcome:'Hasil yang diharapkan',
  gaps:'Kekurangan informasi',unit:'Unit yang disarankan',steps:'Langkah pendukung',
  limitations:'Batasan cakupan',sourceBasis:'Dasar sumber',source:'unggahan tersimpan unik',candidates:'kandidat terdaftar',aiGenerated:'Ringkasan dibuat:',
  noBrief:'Belum ada ringkasan AI tersimpan untuk periode dan cakupan laporan ini.',noData:'Sebagian metrik Pemantauan Kandidat tersimpan tidak lengkap atau tidak tersedia.',
  violations:'Status pelanggaran',mentions:'Penyebutan',engagement:'Interaksi',sentiment:'Proporsi sentimen',daily:'Harian',
  candidate:'Kandidat',notAvailable:'Tidak tersedia',noSentiment:'Belum terklasifikasi',noViolation:'Tidak ada pelanggaran tercatat',
  potential:'Potensi pelanggaran',verified:'Tidak ada pelanggaran teridentifikasi',verify:'Perlu verifikasi',positive:'Positif',neutral:'Netral',negative:'Negatif',
  coverage:'Interaksi tidak mencakup nilai yang tidak tersedia. Proporsi sentimen menggunakan unggahan terklasifikasi. Status pelanggaran memerlukan peninjauan petugas.',
  disclaimer:'Pengamatan AI bukan temuan hukum. Setiap isu potensial atau tindakan yang disarankan memerlukan peninjauan petugas berwenang.',
  noPriorities:'Belum ada prioritas yang didukung sumber untuk cakupan ini.',
  noTrend:'Tidak ada data deret waktu untuk tren ini.',chartNote:'Grafik mencerminkan seri yang dipilih; ringkasan dan tinjauan mencakup cakupan laporan.',sentimentNote:'Jumlah unggahan terklasifikasi harian; batang menunjukkan hitungan sentimen. Garis sentimen bersih adalah persentase positif dikurangi negatif (-100% hingga +100%), dengan jeda pada tanggal tanpa klasifikasi.',netSentiment:'Sentimen bersih'}
};
const field=(item,name,lang)=>clean(item?.[name+'_'+lang]);
const rgb=hex=>/^#?[0-9a-f]{6}$/i.test(hex||'')?[0,2,4].map(i=>parseInt(hex.replace('#','').slice(i,i+2),16)):C.red;
export function drawSituation(l,s,t,lang,locale){
 l.section(t.summary,16);
 const report=s.report;
 if(!report){l.write(t.noBrief,{color:C.muted,size:11});return}
 l.write(field(report,'headline',lang),{size:15,bold:true,after:3});
 l.write(field(report,'summary',lang),{size:11,after:4});
 l.pair([[t.focus,field(report,'supervision_focus',lang)],[t.needs,field(report,'needs_to_know',lang)]]);
 l.write(t.sourceBasis+': '+number(report.analyzed_saved_posts,locale)+' '+t.source+'  |  '+number(report.registered_candidates?.length,locale)+' '+t.candidates,{size:9,color:C.muted,after:1.5});
 if(s.reportGeneratedAt)l.write(t.aiGenerated+' '+clean(s.reportGeneratedAt).replace('T',' ').slice(0,16)+' UTC',{size:9,color:C.muted});
 if(field(report,'limitations',lang))l.labelled(t.limitations,field(report,'limitations',lang),{size:10});
 l.gap(4);
}
export function drawTrend(l,s,t,lang,locale){
 const chart=s.chart||[],series=s.series||[],p=l.pdf;
 l.section(t.trend,chart.length&&series.length?70:12);
 if(!chart.length||!series.length){l.write(t.noTrend,{color:C.muted});return}
 const metric=s.filters.metric;
 l.write(t.daily+' '+(metric==='sentiment'?t.sentiment+(s.sentimentCandidate?' — '+s.sentimentCandidate:''):metric==='engagement'?t.engagement:t.mentions),{size:10,bold:true,after:2});
 const plot={x:l.margin+16,y:l.y+2,w:l.width-(metric==='sentiment'?36:22),h:47};
 const values=chart.flatMap(d=>metric==='sentiment'
  ?SENTIMENT_KEYS.map(key=>Number(d.sentimentCounts?.[key])||0)
  :series.map(ser=>d[ser.id])).filter(v=>v!=null&&Number.isFinite(Number(v))).map(Number);
 const max=Math.max(4,Math.ceil(Math.max(1,...(metric==='sentiment'?chart.map(d=>d.classified||0):values))/4)*4);
 const axis=new Intl.NumberFormat(locale,{notation:'compact',maximumFractionDigits:1});
 for(let j=0;j<5;j++){
  const yy=plot.y+j*plot.h/4;
  l.rule(yy,plot.x,plot.x+plot.w);
  l.line(axis.format(max*(4-j)/4),plot.x-3,yy-1.9,{size:8,align:'right',color:C.muted});
 }
 const unit=plot.w/(metric==='sentiment'?Math.max(1,chart.length):Math.max(1,chart.length-1));
 const chartX=i=>plot.x+(metric==='sentiment'?(i+.5):i)*unit;
 if(metric==='sentiment'){
  const width=unit*.72;
  chart.forEach((day,i)=>{
   if(!day.classified)return;
   let offset=0;
   for(const key of SENTIMENT_KEYS){
    const volume=Math.max(0,Number(day.sentimentCounts?.[key])||0);
    const color={positive:C.green,neutral:C.yellow,negative:C.negative}[key];
    if(volume>0)l.box(chartX(i)-width/2,plot.y+plot.h*(1-(offset+volume)/max),width,plot.h*volume/max,color,0);
    offset+=volume;
   }
  });
  // Independent +/-100% right axis; post volumes stay on the left axis.
  for(const [value,label] of [[100,'+100%'],[50,'+50%'],[0,'0%'],[-50,'-50%'],[-100,'-100%']]){
   l.line(label,plot.x+plot.w+2,plot.y+(100-value)*plot.h/200-1.4,{size:7,align:'left',color:C.muted});
  }
  p.setDrawColor(143,158,181);p.setLineWidth(.2);
  p.line(plot.x,plot.y+plot.h/2,plot.x+plot.w,plot.y+plot.h/2);
  p.setDrawColor(54,92,157);p.setLineWidth(.7);
  let previous=null;
  chart.forEach((day,i)=>{
   const score=day.classified?(day.netSentiment??candidateSentimentDay({sentiment_counts:day.sentimentCounts}).netSentiment):null;
   if(score===null||!Number.isFinite(Number(score))){previous=null;return}
   const point=[chartX(i),plot.y+(100-Math.max(-100,Math.min(100,Number(score))))*plot.h/200];
   if(previous)p.line(...previous,...point);
   if(chart.length<=30){p.setFillColor(54,92,157);p.circle(...point,.6,'F')}
   previous=point;
  });
 }else for(const ser of series){
  p.setDrawColor(...rgb(ser.color));p.setLineWidth(.65);
  let previous=null;
  chart.forEach((d,i)=>{
   const raw=d[ser.id];
   if(raw==null||!Number.isFinite(Number(raw))){previous=null;return}
   const point=[chartX(i),plot.y+(1-Math.max(0,Math.min(max,Number(raw)))/max)*plot.h];
   if(previous)p.line(...previous,...point);else if(chart.length===1){p.setFillColor(...rgb(ser.color));p.circle(...point,.8,'F')}
   previous=point;
  });
 }
 const ticks=[...new Set([0,Math.floor((chart.length-1)/3),Math.floor(2*(chart.length-1)/3),chart.length-1])];
 const tickDate=new Intl.DateTimeFormat(locale,{day:'numeric',month:'short',timeZone:'UTC'});
 ticks.forEach(i=>{const date=new Date(chart[i].date+'T12:00:00Z');l.line(Number.isNaN(date.getTime())?'—':tickDate.format(date),chartX(i),plot.y+plot.h+2,{size:8,align:'center',color:C.muted})});
 l.y=plot.y+plot.h+9;
 for(let i=0;i<series.length;i+=2){
  const pair=series.slice(i,i+2),height=Math.max(...pair.map(ser=>l.measure(ser.name,l.width/2-9,{size:9})));
  l.reserve(height+2);
  pair.forEach((ser,j)=>{
   const x=l.margin+j*l.width/2;p.setFillColor(...rgb(ser.color));p.circle(x+1.5,l.y+1.6,1.2,'F');
   l.lines(ser.name,l.width/2-9,{size:9}).forEach((line,k)=>l.line(line,x+5,l.y+k*4.54,{size:9}));
  });l.y+=height;
 }
 if(metric==='sentiment'){
  l.reserve(6);p.setDrawColor(54,92,157);p.setLineWidth(.8);
  p.line(l.margin+1,l.y+2,l.margin+6,l.y+2);
  l.line(t.netSentiment,l.margin+9,l.y,{size:9,color:C.muted});l.y+=5;
 }
 l.gap(3);if(metric==='sentiment')l.write(t.sentimentNote,{size:9,color:C.muted,after:2});l.write(t.chartNote,{size:9,color:C.muted,after:4});
}
export function drawOverview(l,s,t,lang,locale,portraits){
 const p=l.pdf,statuses={POTENTIAL_VIOLATION:[t.potential,C.negative],NO_VIOLATION_IDENTIFIED:[t.verified,C.green],REQUIRES_VERIFICATION:[t.verify,C.yellow],NO_VIOLATION_RECORDED:[t.noViolation,C.muted]};
 const cols=[15,65,108,130,159,195],head=[t.candidate,t.violations,t.mentions,t.engagement,t.sentiment];
 l.section(t.overview,31);
 if(s.errors)l.write(t.noData,{color:C.negative,size:9.5});
 const drawHead=()=>{
  const headerHeight=Math.max(10,...head.map((label,i)=>l.measure(label,cols[i+1]-cols[i]-4,{size:8.5,bold:true})+5));
  l.reserve(headerHeight+15);l.box(l.margin,l.y,l.width,headerHeight,C.panel,2);
  head.forEach((label,i)=>l.lines(label,cols[i+1]-cols[i]-4,{size:8.5,bold:true}).forEach((line,k)=>l.line(line,cols[i]+2,l.y+2+k*4.29,{size:8.5,bold:true,color:C.muted})));
  l.y+=headerHeight;
 };
 drawHead();
 for(const [i,row] of s.rows.entries()){
  const status=statuses[row.status]||statuses.NO_VIOLATION_RECORDED;
  const nameLines=l.lines(row.name,cols[1]-cols[0]-17,{size:9.5,bold:true});
  const statusLines=l.lines(status[0],cols[2]-cols[1]-4,{size:9});
  const h=Math.max(16,Math.max(nameLines.length*4.8,statusLines.length*4.54)+7);
  if(l.y+h>l.bottom){l.newPage();drawHead()}
  const y=l.y,base=y+h/2,px=cols[0]+2,py=base-5.5;
  if(i%2===1)l.box(l.margin,y,l.width,h,[251,252,253],0);
  let embedded=false;if(portraits[i])try{p.addImage(portraits[i],'JPEG',px,py,11,11);embedded=true}catch{}
  if(!embedded){l.box(px,py,11,11,[236,239,242],2);l.line(clean(row.name).split(/\s+/).filter(Boolean).slice(0,2).map(x=>x[0].toUpperCase()).join('')||'—',px+5.5,py+3.2,{size:9,bold:true,color:C.muted,align:'center'})}
  nameLines.forEach((line,k)=>l.line(line,cols[0]+16,base-nameLines.length*4.8/2+k*4.8,{size:9.5,bold:true}));
  statusLines.forEach((line,k)=>l.line(line,cols[1]+2,base-statusLines.length*4.54/2+k*4.54,{size:9,color:status[1]}));
  const metric=(value,start,end)=>{const lines=l.lines(value,end-start-4,{size:9,bold:true});lines.forEach((line,k)=>l.line(line,end-2,base-lines.length*4.54/2+k*4.54,{size:9,bold:true,align:'right'}))};
  metric(row.missing?'—':number(row.mentions,locale),cols[2],cols[3]);metric(row.missing?'—':row.engagement==null?t.notAvailable:number(row.engagement,locale),cols[3],cols[4]);
  const counts=['positive','neutral','negative'].map(k=>Number(row.sentiments?.[k])||0),total=counts.reduce((a,b)=>a+b,0);
  if(total>0){
   const x=cols[4]+2,w=cols[5]-x-2;let offset=0;
   [C.green,C.yellow,C.negative].forEach((color,j)=>{const part=w*counts[j]/total;if(part>0)l.box(x+offset,base-3.8,part,2.7,color,0);offset+=part});
   counts.forEach((v,j)=>l.line(Math.round(v*100/total)+'%',x+j*w/3+w/6,base+.6,{size:8,color:[C.green,[150,105,25],C.negative][j],align:'center'}));
  }else l.lines(row.missing?'—':t.noSentiment,cols[5]-cols[4]-4,{size:8.5}).forEach((line,k)=>l.line(line,cols[4]+2,base-2+k*4.3,{size:8.5,color:C.muted}));
  l.rule(y+h);l.y+=h;
 }
 l.reserve(19);l.gap(3);
 const legend=[[t.positive,C.green],[t.neutral,C.yellow],[t.negative,C.negative]];
 legend.forEach(([label,color],i)=>{const x=l.margin+i*44;l.box(x,l.y+1.1,3,3,color,1);l.line(label,x+5,l.y,{size:9,color:C.muted})});
 l.y+=7;l.write(t.coverage,{size:9,color:C.muted,after:4});
}
export function drawPriorities(l,s,t,lang){
 const items=s.report?.priorities||[];
 // The analytical notes are deliberately separated from the metrics.
 if(items.length&&l.y>l.pageTop+30)l.newPage();
 l.section(t.priorities,20);
 if(!items.length)l.write(t.noPriorities,{size:11,color:C.muted});
 for(const [i,item] of items.entries()){
  const title=(i+1)+'. '+field(item,'title',lang),finding=field(item,'finding',lang);
  const pairs=[[[t.action,field(item,'action',lang)],[t.outcome,field(item,'outcome',lang)]],[[t.gaps,field(item,'information_gaps',lang)],[t.unit,field(item,'responsible_unit',lang)]]];
  const steps=(item['supporting_steps_'+lang]||[]).filter(step=>clean(step));
  const estimated=l.measure(title,l.width-10,{size:13,bold:true})+15+l.measure(finding,l.width,{size:11})+12+pairs.reduce((h,pair)=>h+l.pairHeight(pair)+4,0)+steps.reduce((h,step)=>h+l.measure(step,l.width-8,{size:10.5})+2,0)+(steps.length?12:0);
  if(i>0&&estimated<l.bottom-l.pageTop)l.reserve(estimated);
  l.titleBand(title);
  l.continuation=(lang==='id'?'Prioritas ':'Priority ')+(i+1)+(lang==='id'?' (lanjutan)':' (continued)');
  l.labelled(t.finding,finding);
  for(const pair of pairs)l.pair(pair);
  if(steps.length){
   l.reserve(15);l.write(t.steps,{size:10,bold:true,color:C.muted,after:2});
   for(const [j,step] of steps.entries())l.write((j+1)+'. '+clean(step),{size:10.5,indent:5,after:1.5});
  }
  l.continuation=null;
  l.gap(4);if(l.y<l.bottom)l.rule(l.y);l.gap(5);
 }
 l.write(t.disclaimer,{size:9.5,color:C.muted,after:0});
}
