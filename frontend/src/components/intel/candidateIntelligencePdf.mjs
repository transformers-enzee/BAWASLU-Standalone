// Printable, data-grounded Candidate Intelligence report. No API/AI calls.
// All data is supplied from the same selected, authorized screen snapshot.
const PALETTE={
 red:[128,27,36], ink:[27,43,61], muted:[98,110,122], rule:[221,225,229],
 pale:[251,245,245], green:[53,133,103], yellow:[210,162,60], negative:[189,80,88]
};
const TEXT={
 en:{title:'Candidate Intelligence',scope:'Applied filters',period:'Reporting period',jur:'Jurisdiction',
  tier:'Candidate tier',trendMetric:'Trend metric',focus:'Chart candidate focus',date:'Selected chart date',
  hidden:'Hidden chart series',sort:'Overview sorting',all:'All',overview:'02  Candidate Intelligence Overview',
  trend:'01  Candidate Intelligence Trend',summary:'03  Situation Briefing',
  priorities:'04  Priority Intelligence & Actions',intelligenceSummary:'Intelligence Summary',
  supervisionFocus:'Supervision focus',needs:'What BAWASLU needs to know',
  noBrief:'No AI-generated briefing was saved for this selection. No AI findings were invented.',
  noData:'Saved Candidate Listening metrics are incomplete or unavailable for some candidates.',
  evidence:'Supporting saved post IDs',action:'Recommended action',outcome:'Expected outcome',
  gaps:'Information gaps',unit:'Suggested responsible unit',steps:'Supporting steps',
  sourceBasis:'Saved-post source basis',generated:'Report generated',aiGenerated:'AI briefing generated',
  violations:'Violation Status',mentions:'Mentions',engagement:'Engagement',sentiment:'Sentiment share',
  candidate:'Candidate',source:'Source records',noSentiment:'Not classified',
  noViolation:'No violation recorded',potential:'Potential violation',verified:'No violation identified',
  verify:'Requires verification',disclaimer:'AI observations are not legal findings. All potential issues and assignments require authorized officer review.',
  overall:'This Situation Briefing is cross-candidate for the selected scope; chart candidate selection does not alter its evidence base.',
  classified:'Positive / Neutral / Negative',noPriorities:'No supported AI priority cards saved.',
  noTrend:'No eligible saved time-series data for this selected trend.',
  model:'Model',notAvailable:'Unavailable'},
 id:{title:'Intelijen Kandidat',scope:'Filter yang diterapkan',period:'Periode laporan',jur:'Wilayah',
  tier:'Tingkat kandidat',trendMetric:'Metrik tren',focus:'Fokus kandidat pada grafik',date:'Tanggal grafik yang dipilih',
  hidden:'Garis kandidat tersembunyi',sort:'Urutan ringkasan',all:'Semua',overview:'02  Ringkasan Intelijen Kandidat',
  trend:'01  Tren Intelijen Kandidat',summary:'03  Ringkasan Situasi',
  priorities:'04  Prioritas Intelijen & Tindakan',intelligenceSummary:'Ringkasan Intelijen',
  supervisionFocus:'Fokus Pengawasan',needs:'Hal yang Perlu Diketahui BAWASLU',
  noBrief:'Belum ada ringkasan AI tersimpan untuk filter ini. Tidak ada temuan buatan ditambahkan.',
  noData:'Sebagian metrik Pemantauan Kandidat tersimpan tidak lengkap atau tidak tersedia.',
  evidence:'ID unggahan tersimpan pendukung',action:'Tindakan yang direkomendasikan',outcome:'Hasil yang diharapkan',
  gaps:'Kekurangan informasi',unit:'Unit yang disarankan',steps:'Langkah pendukung',
  sourceBasis:'Dasar sumber tersimpan',generated:'Laporan dibuat',aiGenerated:'Ringkasan AI dibuat',
  violations:'Status pelanggaran',mentions:'Penyebutan',engagement:'Interaksi',sentiment:'Proporsi sentimen',
  candidate:'Kandidat',source:'Sumber',noSentiment:'Belum terklasifikasi',
  noViolation:'Tidak ada pelanggaran tercatat',potential:'Potensi pelanggaran',verified:'Tidak ada pelanggaran teridentifikasi',
  verify:'Perlu verifikasi',disclaimer:'Pengamatan AI bukan temuan hukum. Semua isu dan penugasan memerlukan tinjauan petugas berwenang.',
  overall:'Ringkasan Situasi mencakup seluruh kandidat sesuai filter; pilihan garis grafik tidak mengubah dasar bukti.',
  classified:'Positif / Netral / Negatif',noPriorities:'Belum ada kartu prioritas AI yang didukung bukti.',
  noTrend:'Tidak ada data deret waktu untuk tren yang dipilih.',
  model:'Model',notAvailable:'Tidak tersedia'}
};
const n=v=>Number.isFinite(Number(v))?Number(v):0;
const clean=s=>String(s==null?'':s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,'').trim();
const pct=(a,total)=>total>0?Math.round(100*a/total):0;
function scopeKey(x){return [x.period,x.region,x.tier].join('|')}
export function buildCandidateExportSnapshot({language='en',filters,rows,chart,series,reportState,reportScopeKey,selectedDate=null,errors=false}){
 if(!filters||!Number.isInteger(filters.period)||filters.period<1)throw new Error('A valid Candidate Intelligence reporting period is required');
 const selectedKey=scopeKey(filters);
 // Never attach an old report after the user changed filters.
 const valid=reportScopeKey===selectedKey&&reportState?.status==='ready';
 return {
  language:language==='id'?'id':'en',filters:{...filters},
  rows:(rows||[]).map(c=>({
   id:String(c.id),name:String(c.name||''),portraitUrl:typeof c.portraitUrl==='string'?c.portraitUrl:null,mentions:n(c.mentions),
   engagement:c.covered?n(c.engagement):null,missing:Boolean(c.missing),
   status:c.violationStatus||'NO_VIOLATION_RECORDED',
   sentiments:{positive:n(c.sentiments?.positive),neutral:n(c.sentiments?.neutral),negative:n(c.sentiments?.negative)},
   daily:(c.daily||[]).map(d=>({date:d.date,mentions:n(d.mentions),engagement:n(d.engagement)}))
  })),
  chart:(chart||[]).map(d=>({...d})),
  series:(series||[]).map(c=>({id:String(c.id),name:String(c.name),color:c.color||'#801b24'})),
  selectedDate,errors:Boolean(errors),
  report:valid?reportState.report:null,
  reportGeneratedAt:valid?reportState.generated_at:null,
  reportModel:valid?reportState.model:null
 };
}
// Load only stored, authorized artwork already supplied by the dashboard.
// Crop to a square and normalize JPEG/PNG/WebP to PDF-compatible JPEG.
export function loadCandidatePortrait(url){
 if(!url||typeof Image==='undefined'||typeof document==='undefined')return Promise.resolve(null);
 return new Promise(resolve=>{
  const image=new Image();
  const finish=value=>{clearTimeout(timer);image.onload=null;image.onerror=null;resolve(value)};
  const timer=setTimeout(()=>finish(null),8000);
  image.crossOrigin='anonymous';image.referrerPolicy='no-referrer';
  image.onerror=()=>finish(null);
  image.onload=()=>{
   try{
    const side=Math.min(image.naturalWidth,image.naturalHeight);
    if(!side)return finish(null);
    const canvas=document.createElement('canvas');canvas.width=canvas.height=144;
    const ctx=canvas.getContext('2d');
    if(!ctx)return finish(null);
    ctx.fillStyle='#ffffff';ctx.fillRect(0,0,144,144);
    ctx.drawImage(image,(image.naturalWidth-side)/2,(image.naturalHeight-side)/2,side,side,0,0,144,144);
    finish(canvas.toDataURL('image/jpeg',.85));
   }catch{finish(null)}
  };
  image.src=url;
 });
}

export async function createCandidateIntelligencePdf(snapshot,{loadPortrait=loadCandidatePortrait}={}){

 const {jsPDF}=await import('jspdf');
 const pdf=new jsPDF({orientation:'portrait',unit:'mm',format:'a4',compress:true});
 const lang=snapshot.language==='id'?'id':'en',t=TEXT[lang];
 const portraits=await Promise.all(snapshot.rows.map(async row=>{try{return row.portraitUrl?await loadPortrait(row.portraitUrl):null}catch{return null}}));
 const margin=15,width=180,right=195,bottom=269,footer=282;
 let y=19;
 const setColor=color=>pdf.setTextColor(...color);
 const ensure=h=>{if(y+h>bottom){pdf.addPage();y=20}};
 const rect=(x,top,w,h,bg,border=null)=>{
  if(bg)pdf.setFillColor(...bg);
  if(border)pdf.setDrawColor(...border);
  pdf.roundedRect(x,top,w,h,2,2,bg&&border?'FD':bg?'F':'S');
 };
 const paragraph=(text,opts={})=>{
  const {size=10,line=5.2,bold=false,indent=0,color=PALETTE.ink,after=2}=opts;
  pdf.setFont('helvetica',bold?'bold':'normal');pdf.setFontSize(size);setColor(color);
  const lines=pdf.splitTextToSize(clean(text)||'—',width-indent);
  // Allow long sections to continue on subsequent pages.
  for(const segment of lines){
   ensure(line+0.5);pdf.text(segment,margin+indent,y);y+=line;
  }
  y+=after;
 };
 const heading=(text,follow=10)=>{
  // Reserve the divider, heading and first content together.
  ensure(18+follow);
  pdf.setDrawColor(...PALETTE.rule);pdf.setLineWidth(.22);
  pdf.line(margin,y+1,right,y+1);
  y+=10;
  paragraph(text,{size:13,line:6.3,bold:true,after:2.7});
 };
 const caption=(name,value)=>{
  if(!value)return;
  ensure(12);
  paragraph(name,{bold:true,size:9,line:4.7,after:0});
  paragraph(value,{size:9.5,line:5,after:4});
 };
 const statuses={
  POTENTIAL_VIOLATION:[t.potential,PALETTE.negative],
  NO_VIOLATION_IDENTIFIED:[t.verified,PALETTE.green],
  REQUIRES_VERIFICATION:[t.verify,PALETTE.yellow],
  NO_VIOLATION_RECORDED:[t.noViolation,PALETTE.muted]
 };
 const field=(item,name)=>clean(item?.[name+'_'+lang]);
 const f=snapshot.filters;
 const timestamp=new Date().toISOString().replace('T',' ').slice(0,16)+' UTC';
 // Title band reproduces the institutional maroon from the HTML prototype.
 pdf.setFillColor(...PALETTE.red);pdf.rect(0,0,210,36,'F');
 setColor([255,255,255]);pdf.setFont('helvetica','bold');pdf.setFontSize(19);
 pdf.text('BAWASLU',margin,15);pdf.setFontSize(13);pdf.text(t.title,margin,24);
 pdf.setFont('helvetica','normal');pdf.setFontSize(8);pdf.text(timestamp,right,17,{align:'right'});
 y=46;
 heading(t.scope);
 const labels=[
  [t.jur,f.region==='all'?t.all:f.region],
  [t.period,String(f.period)+' '+(lang==='id'?'hari':'days')],
  [t.tier,f.tier==='all'?t.all:f.tier],
  [t.trendMetric,({mentions:t.mentions,engagement:t.engagement,sentiment:t.sentiment})[f.metric]||f.metric],
  [t.focus,f.chartFocus||t.all],
  [t.sort,f.sort==='engagement'?t.engagement:t.mentions]
 ];
 if(snapshot.selectedDate)labels.push([t.date,snapshot.selectedDate]);
 if(f.hidden?.length)labels.push([t.hidden,f.hidden.join(', ')]);
 for(let i=0;i<labels.length;i+=2){
  const pair=labels.slice(i,i+2);
  pdf.setFont('helvetica','normal');pdf.setFontSize(9);
  const valueLines=pair.map(([,value])=>pdf.splitTextToSize(clean(value)||'—',86));
  const height=8+Math.max(...valueLines.map(lines=>lines.length))*4.3;
  ensure(height);
  pair.forEach(([label,value],index)=>{
   const x=margin+index*92;
   pdf.setFont('helvetica','bold');pdf.setFontSize(8);setColor(PALETTE.muted);pdf.text(clean(label),x,y);
   pdf.setFont('helvetica','normal');pdf.setFontSize(9);setColor(PALETTE.ink);
   pdf.text(valueLines[index],x,y+4.3,{lineHeightFactor:1.25});
  });y+=height;
 }
 if(snapshot.errors)paragraph(t.noData,{color:PALETTE.negative,size:9});
 const chart=snapshot.chart||[],series=snapshot.series||[];
 heading(t.trend,chart.length&&series.length?66:10);
 if(chart.length&&series.length){
  const plot={x:margin+14,y:y+2,w:width-21,h:45};
  const values=chart.flatMap(d=>series.map(s=>snapshot.filters.metric==='sentiment'?d.sentimentShare:d[s.id]))
    .filter(v=>v!=null&&Number.isFinite(Number(v))).map(Number);
  const max=snapshot.filters.metric==='sentiment'?100:Math.max(1,...values);
  pdf.setDrawColor(...PALETTE.rule);pdf.setLineWidth(.2);
  for(let j=0;j<5;j++){
   const yy=plot.y+j*plot.h/4;
   pdf.line(plot.x,yy,plot.x+plot.w,yy);
   pdf.setFontSize(7);setColor(PALETTE.muted);
   pdf.text(String(Math.round(max*(4-j)/4)),plot.x-3,yy+1,{align:'right'});
  }
  const last=Math.max(chart.length-1,1),unit=plot.w/last;
  for(const ss of series){
   const hex=String(ss.color||'#801b24').replace('#','');
   const rgb=hex.length===6?[0,2,4].map(x=>parseInt(hex.slice(x,x+2),16)):PALETTE.red;
   pdf.setDrawColor(...rgb);pdf.setLineWidth(.65);
   let previous=null;
   chart.forEach((d,index)=>{
    const raw=snapshot.filters.metric==='sentiment'?d.sentimentShare:d[ss.id];
    if(raw==null||!Number.isFinite(Number(raw))){previous=null;return}
    const point=[plot.x+index*unit,plot.y+(1-Math.max(0,Math.min(max,Number(raw)))/max)*plot.h];
    if(previous)pdf.line(...previous,...point);
    previous=point;
   });
  }
  const ticks=[0,Math.floor((chart.length-1)/3),Math.floor(2*(chart.length-1)/3),chart.length-1];
  pdf.setFontSize(7);setColor(PALETTE.muted);
  [...new Set(ticks)].forEach(index=>pdf.text(String(chart[index]?.date||'').slice(5),plot.x+index*unit,plot.y+plot.h+5,{align:'center'}));
  y=plot.y+plot.h+10;
  // Compact two-column legend with wrapping for long candidate names.
  for(let i=0;i<series.length;i+=2){
   pdf.setFont('helvetica','normal');pdf.setFontSize(8);
   const pair=series.slice(i,i+2);
   const labels=pair.map(ss=>pdf.splitTextToSize(clean(ss.name),width/2-9));
   const height=Math.max(...labels.map(lines=>lines.length))*4.2;
   ensure(height+2);
   pair.forEach((ss,j)=>{
    const x=margin+j*width/2;
    const hex=String(ss.color||'#801b24').replace('#','');
    const rgb=hex.length===6?[0,2,4].map(k=>parseInt(hex.slice(k,k+2),16)):PALETTE.red;
    pdf.setFillColor(...rgb);pdf.circle(x+1.5,y-1.1,1.1,'F');
    setColor(PALETTE.ink);pdf.text(labels[j],x+5,y);
   });
   y+=height;
  }
  y+=3;
 }else paragraph(t.noTrend,{size:9,color:PALETTE.muted});
 heading(t.overview,28);
 const cols=[margin,margin+49,margin+94,margin+116,margin+145];
 const head=[t.candidate,t.violations,t.mentions,t.engagement,t.sentiment];
 const drawTableHead=()=>{
  ensure(12);rect(margin,y-3,width,9,[246,247,249]);
  pdf.setFontSize(7.5);pdf.setFont('helvetica','bold');setColor(PALETTE.muted);
  head.forEach((name,i)=>pdf.text(name,cols[i]+2,y+3,{maxWidth:(cols[i+1]||right)-cols[i]-3}));y+=10;
 };
 drawTableHead();
 for(const [index,row] of snapshot.rows.entries()){
  pdf.setFontSize(8.3);pdf.setFont('helvetica','bold');
  const nameLines=pdf.splitTextToSize(clean(row.name),cols[1]-cols[0]-17);
  pdf.setFont('helvetica','normal');
  const statusLines=pdf.splitTextToSize((statuses[row.status]||statuses.NO_VIOLATION_RECORDED)[0],cols[2]-cols[1]-4);
  const ht=Math.max(15,Math.max(nameLines.length,statusLines.length)*4+5);
  if(y+ht>bottom){pdf.addPage();y=20;drawTableHead()}
  pdf.setDrawColor(...PALETTE.rule);pdf.setLineWidth(.2);pdf.line(margin,y+ht,right,y+ht);
  const px=cols[0]+2,py=y+(ht-10)/2;
  let embedded=false;
  if(portraits[index]){
   try{pdf.addImage(portraits[index],'JPEG',px,py,10,10);embedded=true}catch{/* malformed/unavailable photo: use initials */}
  }
  if(!embedded){
   rect(px,py,10,10,[239,241,244]);
   pdf.setFontSize(8);pdf.setFont('helvetica','bold');setColor(PALETTE.muted);
   const initials=clean(row.name).split(/\s+/).filter(Boolean).slice(0,2).map(word=>word[0].toUpperCase()).join('')||'—';
   pdf.text(initials,px+5,py+6.2,{align:'center'});
  }
  const rowBaseline=y+ht/2+1.1;
  pdf.setFontSize(8.3);pdf.setFont('helvetica','bold');setColor(PALETTE.ink);
  pdf.text(nameLines,cols[0]+15,rowBaseline-(nameLines.length-1)*1.65,{lineHeightFactor:1.15});
  pdf.setFont('helvetica','normal');setColor((statuses[row.status]||statuses.NO_VIOLATION_RECORDED)[1]);
  pdf.text(statusLines,cols[1]+2,rowBaseline-(statusLines.length-1)*1.65,{lineHeightFactor:1.15});
  setColor(PALETTE.ink);pdf.setFontSize(8);
  pdf.text(row.missing?'—':row.mentions.toLocaleString('en-US'),cols[2]+2,rowBaseline);
  pdf.text(row.engagement==null?t.notAvailable:row.engagement.toLocaleString('en-US'),cols[3]+2,rowBaseline);
  const total=n(row.sentiments.positive)+n(row.sentiments.neutral)+n(row.sentiments.negative);
  if(total>0){
   const percentages=[pct(row.sentiments.positive,total),pct(row.sentiments.neutral,total),pct(row.sentiments.negative,total)];
   const xx=cols[4]+2,bw=right-xx-2;
   let offset=0;
   [PALETTE.green,PALETTE.yellow,PALETTE.negative].forEach((color,i)=>{
    const w=bw*([row.sentiments.positive,row.sentiments.neutral,row.sentiments.negative][i]/total);pdf.setFillColor(...color);if(w>0)pdf.rect(xx+offset,rowBaseline-3.3,w,2.3,'F');offset+=w;
   });
   pdf.setFontSize(7);setColor(PALETTE.muted);pdf.text(percentages.join(' / ')+'%',xx,rowBaseline+3.0);
  }else{pdf.setFontSize(7);setColor(PALETTE.muted);pdf.text(t.noSentiment,cols[4]+2,rowBaseline)}
  y+=ht;
 }
 y+=4;
 heading(t.summary);
 const report=snapshot.report;
 if(!report){paragraph(t.noBrief,{size:10,color:PALETTE.muted});}
 else{
  caption(t.intelligenceSummary,field(report,'headline'));
  paragraph(field(report,'summary'),{size:10,line:5.4,after:5});
  caption(t.supervisionFocus,field(report,'supervision_focus'));
  caption(t.needs,field(report,'needs_to_know'));
  paragraph(t.overall,{size:8.5,color:PALETTE.muted,after:3});
  paragraph(t.sourceBasis+': '+n(report.analyzed_saved_posts).toLocaleString('en-US')+' '+t.source+
   ' · '+(report.registered_candidates||[]).join(', '),{size:8.5,color:PALETTE.muted});
  if(snapshot.reportGeneratedAt)paragraph(t.aiGenerated+': '+clean(snapshot.reportGeneratedAt)+' · '+t.model+': '+clean(snapshot.reportModel||t.notAvailable),
   {size:8,color:PALETTE.muted});
 }
 heading(t.priorities);
 const priorities=report?.priorities||[];
 if(!priorities.length)paragraph(t.noPriorities,{color:PALETTE.muted,size:9});
 for(let i=0;i<priorities.length;i++){
  const item=priorities[i];
  ensure(19);
  paragraph(String(i+1)+'. '+field(item,'title'),{size:11,bold:true,line:5.4,after:3});
  paragraph(field(item,'finding'),{size:9.5,line:5.1,after:3});
  for(const [label,key] of [[t.action,'action'],[t.outcome,'outcome'],[t.gaps,'information_gaps'],[t.unit,'responsible_unit']]){
   caption(label,field(item,key));
  }
  const steps=item['supporting_steps_'+lang]||[];
  if(steps.length){paragraph(t.steps,{size:9,bold:true,after:0});
   steps.forEach((step,j)=>paragraph(String(j+1)+'. '+clean(step),{size:9,line:4.8,indent:3,after:1}));y+=2;
  }
  caption(t.evidence,(item.evidence_ids||[]).join(', ')||t.notAvailable);
 }
 if(report?.briefing_evidence_ids?.length){
  ensure(20);heading(t.evidence);
  paragraph((report.briefing_evidence_ids||[]).join(', '),{size:8.5,color:PALETTE.muted});
 }
 ensure(14);paragraph(t.disclaimer,{size:8.5,color:PALETTE.muted,after:0});
 const pages=pdf.getNumberOfPages();
 for(let i=1;i<=pages;i++){
  pdf.setPage(i);pdf.setDrawColor(...PALETTE.rule);pdf.setLineWidth(.2);pdf.line(margin,275,right,275);
  pdf.setFont('helvetica','normal');pdf.setFontSize(8);setColor(PALETTE.muted);
  pdf.text('BAWASLU · '+t.title,margin,footer);
  pdf.text(String(i)+' / '+String(pages),right,footer,{align:'right'});
 }
 return pdf;
}
export async function downloadCandidateIntelligencePdf(snapshot){
 const pdf=await createCandidateIntelligencePdf(snapshot);
 const f=snapshot.filters,lang=snapshot.language==='id'?'id':'en';
 const filename=['BAWASLU_Candidate_Intelligence',new Date().toISOString().slice(0,10),String(f.period)+'d',lang.toUpperCase()].join('_')+'.pdf';
 pdf.save(filename);
 return filename;
}

