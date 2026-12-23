import {jsPDF} from 'jspdf';
import {fonts} from './caseReportFonts.mjs';
export function buildCaseReport(d,options,language='en'){
 const c=d.case,meta=d.metadata,r=d.reports.find(x=>x.id===d.current_report_id),closure=meta.resolution;
 if(c.stage!=='RESOLVED'||!r||!closure)throw Error('Only resolved cases with an approved report can be exported.');
 const doc=new jsPDF({orientation:'portrait',unit:'mm',format:'a4',compress:true,putOnlyUsedFonts:true});
 doc.addFileToVFS('NotoSans-Regular.ttf',fonts.regular);doc.addFont('NotoSans-Regular.ttf','NotoSans','normal');
 doc.addFileToVFS('NotoSans-Bold.ttf',fonts.bold);doc.addFont('NotoSans-Bold.ttf','NotoSans','bold');
 const m=15,W=210,H=297,right=W-m,width=W-2*m,bottom=277,id='CM-'+String(c.id).padStart(5,'0');
 const name=x=>d.actor_names?.[x]||options.officers?.find(o=>o.id===x)?.name||'Not recorded';
 const dates=v=>{if(!v)return 'Not recorded';const ss=v.length===10?v+'T00:00:00+07:00':(/[zZ]$|[+-]\d\d:\d\d$/.test(v)?v:v+'Z'),dt=new Date(ss);return Number.isFinite(+dt)?dt.toLocaleString(language==='id'?'id-ID':'en-GB',{timeZone:'Asia/Jakarta',day:'numeric',month:'short',year:'numeric',...(v.length>10?{hour:'2-digit',minute:'2-digit',hour12:false}:{})}):'Not recorded'};
 const domain=({electoral:'Electoral Intelligence',reputation:'Reputation Intelligence',candidate:'Candidate Intelligence'})[c.origin?.domain]||'Manual assignment';
 const translated=v=>typeof v==='string'?v:v?.[language]||v?.en||'';
 const versionFor=x=>d.reports.length-d.reports.findIndex(a=>a.id===x.id);
 const reportData=x=>({version:versionFor(x),status:x.status.toLowerCase(),author:name(x.created_by),at:dates(x.created_at),summary:x.executive_summary,findings:x.findings,limitations:x.verification_notes,outcome:meta.report_outcomes?.[x.id],recommendation:x.recommendations,review:x.reviewed_by?{actor:name(x.reviewed_by),at:dates(x.updated_at),note:x.review_comment}:null});
 const burg=[128,27,36],ink=[31,43,52],muted=[86,99,109],line=[192,201,205],soft=[244,246,247],white=[255,255,255],green=[39,99,70],greenSoft=[237,247,241],greenLine=[173,207,188],redSoft=[247,236,237];
 let y=0,activeSection='',activeTone='burg',chapterName='';
 const clean=v=>String(v??'').replace(/\r\n?/g,'\n').replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g,' ').replace(/[\u2010-\u2015]/g,'-').trim()||'Not recorded';
 const value=v=>clean(v),style=(size=10,weight='normal',color=ink)=>{doc.setFont('NotoSans',weight);doc.setFontSize(size);doc.setTextColor(...color)};
 const wrap=(v,w,size=10,weight='normal')=>{style(size,weight);return clean(v).split('\n').flatMap(l=>l.trim()?doc.splitTextToSize(l,w):[' '])};
 function rect(x,top,w,h,fill=white,stroke=line){doc.setFillColor(...fill);doc.setDrawColor(...stroke);doc.setLineWidth(.35);doc.rect(x,top,w,h,'FD')}
 function drawLines(lines,x,baseline,size=10,weight='normal',color=ink,lh=4.8){style(size,weight,color);lines.forEach((v,i)=>doc.text(v,x,baseline+i*lh))}
 function band(title,tone='burg'){
  const accent=tone==='green'?green:burg,fill=tone==='green'?greenSoft:redSoft,border=tone==='green'?greenLine:line;
  rect(m,y,width,10,fill,border);doc.setFillColor(...accent);doc.rect(m,y,2.4,10,'F');
  style(11,'bold',accent);doc.text(title,m+5,y+6.6);y+=10
 }
 function page(first=false,repeat=true){
  if(!first)doc.addPage();
  doc.setFillColor(...burg);doc.rect(0,0,W,18,'F');
  style(12,'bold',white);doc.text('BAWASLU',m,8.8);
  style(8.7,'normal',white);doc.text('SmartRadar Intelligence',m,14.2);
  style(8.6,'bold',white);doc.text('CASE MANAGEMENT',right,8.8,{align:'right'});
  style(7.8,'normal',white);doc.text('Operational case record',right,14.2,{align:'right'});
  style(8.2,'normal',muted);doc.text(id+'  |  '+(chapterName||'Case closure report'),m,24);
  y=30;
  if(repeat&&activeSection){band(activeSection+' (continued)',activeTone)}
 }
 function ensure(h){if(y+h>bottom)page()}
 function write(v,{size=10,weight='normal',color=ink,x=m,w=width,lh=5,after=1.5}={}){
  for(const row of wrap(v,w,size,weight)){ensure(lh+1);style(size,weight,color);doc.text(row,x,y+size*.29);y+=lh}y+=after
 }
 function chapter(name,first=false){
  chapterName=name;activeSection='';page(first,false);
  if(!first){write(name,{size:17,weight:'bold',lh:7.6,after:3})}
 }
 function section(title,reserve=16,tone='burg'){
  if(y+10+reserve>bottom)page(false,false);
  activeSection=title;activeTone=tone;band(title,tone)
 }
 function endSection(){y+=6;activeSection=''}
 // Two-column label/value table. Split genuinely long entries across pages, repeating their label.
 function field(label,v,{labelWidth=49,emphasis=false}={}){
  const pad=3,lh=4.65,ls=8.8,vs=10;
  let labelRows=wrap(label,labelWidth-pad*2,ls,'bold'),valRows=wrap(v,width-labelWidth-pad*2,vs,emphasis?'bold':'normal');
  let li=0,vi=0,part=0;
  while(li<labelRows.length||vi<valRows.length){
   const lab=li<labelRows.length?labelRows.slice(li):wrap(label+' (continued)',labelWidth-pad*2,ls,'bold'),
         leftVal=valRows.length-vi,needed=Math.max(lab.length,leftVal)*lh+6;
   if(y+needed>bottom&&needed<=bottom-42)page();
   if(bottom-y<13)page();
   let capacity=Math.max(1,Math.floor((bottom-y-6)/lh));
   const lChunk=lab.slice(0,capacity),vChunk=valRows.slice(vi,vi+capacity);
   const h=6+Math.max(lChunk.length,vChunk.length)*lh;
   rect(m,y,labelWidth,h,soft,line);rect(m+labelWidth,y,width-labelWidth,h,white,line);
   drawLines(lChunk,m+pad,y+5,ls,'bold',muted,lh);
   drawLines(vChunk,m+labelWidth+pad,y+5,vs,emphasis?'bold':'normal',ink,lh);
   y+=h;li+=lChunk.length;vi+=vChunk.length;part++;
   if(li<labelRows.length||vi<valRows.length)page()
  }
 }
 // Case data grid with clearly bordered and labeled cells.
 function grid(items){
  const cw=width/2,pad=3.3,lh=4.9;
  for(let i=0;i<items.length;i+=2){
   const pair=items.slice(i,i+2),cells=pair.map(([label,v])=>({label:wrap(label,cw-2*pad,8.6,'bold'),val:wrap(v,cw-2*pad,10,'normal')}));
   const h=Math.max(...cells.map(q=>q.label.length*4.0+q.val.length*lh+7));
   if(h>60){pair.forEach(([label,v])=>field(label,v));continue}
   ensure(h);
   cells.forEach((q,n)=>{const x=m+n*cw,w=pair.length===1?width:cw;
    rect(x,y,w,h,white,line);drawLines(q.label,x+pad,y+4.6,8.6,'bold',muted,4.0);drawLines(q.val,x+pad,y+4.6+q.label.length*4.0+1.7,10,'normal',ink,lh)
   });y+=h
  }
 }
 // Bordered record header and individual table rows for checklist, evidence and report versions.
 function itemHeading(title,meta='',tone='neutral'){
  const color=tone==='done'?green:ink,fill=tone==='done'?greenSoft:soft,stroke=tone==='done'?greenLine:line,pad=3.3;
  const t=wrap(title,width-2*pad,10.3,'bold'),a=meta?wrap(meta,width-2*pad,8.6,'normal'):[],h=6+t.length*4.8+a.length*4.2+(a.length?1:0);
  if(h>90){
   field('Record',title,{emphasis:true});if(meta)field('Details',meta);return
  }
  ensure(h+12);
  rect(m,y,width,h,fill,stroke);drawLines(t,m+pad,y+5.0,10.3,'bold',color,4.8);
  if(a.length)drawLines(a,m+pad,y+5+t.length*4.8+1,8.6,'normal',muted,4.2);
  y+=h
 }
 function itemGap(){y+=3}
 function documents(docs){if(docs?.length)field('Supporting documents (listed, not embedded)',docs.map(d=>d.name+(d.size!=null?' ('+Math.max(1,Math.ceil(d.size/1024))+' KB)':'')).join('\n'))}
 function reportVersion(report,previous=false){
  itemHeading('Report v'+value(report.version)+(previous?' - '+(report.status==='returned'?'Returned for revision':value(report.status)):' - Approved'),'Submitted by '+value(report.author)+' | '+value(report.at),previous?'neutral':'done');
  for(const [label,val] of [['Conclusion',report.summary],['Verification findings',report.findings],['Limitations / uncertainty',report.limitations],['Proposed outcome',report.outcome],['Recommended follow-up',report.recommendation]])field(label,val);
  if(report.review){grid([['Reviewed by',report.review.actor],['Reviewed at (WIB)',report.review.at]]);field(previous?'Review / revision rationale':'Approval rationale',report.review.note)}
  itemGap()
 }

 chapter('Case overview',true);
 write('Case closure report',{size:21,weight:'bold',lh:9,after:2});
 write(c.title,{size:14,weight:'bold',lh:6.4,after:3});
 const caseLine=wrap(id+'  |  '+domain,width-54,9.5,'bold'),caseH=Math.max(12,caseLine.length*4.5+5);
 ensure(caseH);rect(m,y,width,caseH,greenSoft,greenLine);drawLines(caseLine,m+4,y+5.6,9.5,'bold',ink,4.5);
 style(10,'bold',green);doc.text('RESOLVED',right-4,y+caseH/2+1.4,{align:'right'});y+=caseH+6;
 section('Case information',18);
 grid([['Assigned officer',name(c.assignee_id)],['Assigned by',name(meta.assigned_by||c.created_by)],['Responsible unit',c.target_department],['Location',c.target_province||'Nationwide'],['Due date (WIB)',dates(meta.due_date)],['Priority',c.priority],['Originating Priority Action',c.origin?.title_en||'Manual assignment'],['Report version','v'+versionFor(r)]]);endSection();
 section('Closure decision',18,'green');
 grid([['Resolved by',name(closure.actor_id)],['Resolved at (WIB)',dates(closure.at)]]);
 field('Confirmed operational outcome',closure.outcome,{emphasis:true});field('Resolution summary',closure.summary);endSection();
 chapter('Investigation report & context');section('Approved investigation report',35);reportVersion(reportData(r));endSection();
 section('Assignment context',20);field('Priority Action',translated(meta.context?.title)||c.origin?.title_en||c.title,{emphasis:true});grid([['Prepared by',name(c.created_by)],['Created at (WIB)',dates(c.created_at)]]);
 field('Intelligence',translated(meta.context?.intelligence)||c.source_excerpt);if(meta.context?.why)field('Why it matters',translated(meta.context.why));endSection();
 chapter('Verification & supporting evidence');section('Verification checklist',32);
 const tasks=meta.actions||[];field('Verification progress',tasks.filter(t=>t.done).length+' / '+tasks.length+' actions completed',{emphasis:true});
 tasks.forEach((t,i)=>{itemHeading((i+1)+'. '+value(t.text),t.done?'Completed':t.status==='blocked'?'Blocked':'Pending',t.done?'done':'neutral');field('Description / finding',t.note);if(t.blocked_reason)field('Reason for blockage',t.blocked_reason);documents(t.documents);itemGap()});endSection();
 section('Linked source evidence',32);
 (meta.evidence||[]).forEach((e,i)=>{itemHeading((i+1)+'. '+value(e.title),value(e.source_id)+' | '+value(e.source_type));field('Recorded source extract',e.excerpt);if(e.source_url)field('Original source',e.source_url);itemGap()});endSection();
 if(meta.additional_evidence?.length){section('Officer-added evidence',32);meta.additional_evidence.forEach((e,i)=>{itemHeading((i+1)+'. '+value(e.title),name(e.actor_id)+' | '+dates(e.at));field('Description',e.description);if(e.reference)field('Source / reference',e.reference);documents(e.document?[e.document]:[]);itemGap()});endSection()}
 if(meta.worknotes?.length){section('Investigation notes',32);meta.worknotes.forEach((n,i)=>{itemHeading('Note '+(i+1),name(n.actor_id)+' | '+dates(n.at));field('Note',n.note);itemGap()});endSection()}
 const requests=[...(meta.information_history||[]),...(meta.information?[meta.information]:[])];if(requests.length){section('Information requests and responses',32);requests.forEach((q,i)=>{itemHeading('Request '+(i+1),value(q.recipient)+' | '+dates(q.at));grid([['Response due (WIB)',dates(q.due_date)],['Response recorded (WIB)',dates(q.response_at)]]);field('Request',q.request);field('Response',q.response||'No response recorded');itemGap()});endSection()}
 const prior=d.reports.filter(x=>x.id!==r.id).reverse();if(prior.length){section('Previous report versions',32);prior.forEach(x=>reportVersion(reportData(x),true));endSection()}
 if(meta.resolution_history?.length){section('Previous resolutions',32);meta.resolution_history.forEach((q,i)=>{itemHeading('Closure '+(i+1),name(q.actor_id)+' | '+dates(q.at));field('Outcome',q.outcome);field('Summary',q.summary);itemGap()});endSection()}
 chapter('Activity & audit trail');section('Activity history',28);d.history.forEach((h,i)=>field(dates(h.at)+' WIB\n'+name(h.actor_id),(i+1)+'. '+h.action.replace('DESK_','').replaceAll('_',' ')+'\n'+value(h.note),{labelWidth:62}));if(!d.history.length)field('Activity log','No activity history recorded.');endSection();
 section('Report scope',20);field('Operational record','This document records the assignment, investigation and closure decision. It does not establish a legal violation or constitute an official legal finding. Supporting files are identified by name and are not embedded in this PDF.');endSection();
 const total=doc.getNumberOfPages(),exported=dates(new Date().toISOString());
 for(let i=1;i<=total;i++){doc.setPage(i);doc.setDrawColor(...line);doc.setLineWidth(.45);doc.line(m,283,right,283);style(8,'bold',ink);doc.text(id+'  |  Case closure report',m,288);doc.text('Page '+i+' of '+total,right,288,{align:'right'});style(7.5,'normal',muted);doc.text('Exported '+exported+' WIB  |  Operational case record',m,292)}
 doc.setProperties({title:'Case closure report - '+id,subject:'BAWASLU Case Management operational record',author:'SmartRadar Intelligence',creator:'BAWASLU Case Management'});return doc;
}
export async function exportCaseReport(d,options,language='en'){const doc=buildCaseReport(d,options,language);doc.save('BAWASLU_CM-'+String(d.case.id).padStart(5,'0')+'_Closure_Report.pdf');}
