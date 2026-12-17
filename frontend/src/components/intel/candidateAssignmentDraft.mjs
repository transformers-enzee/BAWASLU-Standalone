// Candidate Intelligence assignment content only. Independent from UI and API.
// Preserve citations and scope, never turn a suggested action into a finding.
const labels={
 en:{title:'BAWASLU | ASSIGNMENT DRAFT',subject:'ISSUE',scope:'REPORTING SCOPE',period:'Period',days:'days',jurisdiction:'Jurisdiction',tier:'Candidate tier',allJurisdictions:'All jurisdictions',allTiers:'All tiers',context:'CONTEXT',action:'RECOMMENDED VERIFICATION',gaps:'INFORMATION GAPS',sources:'SUPPORTING SAVED POSTS',noGaps:'Not specified',noContent:'Not provided',noUrl:'Source URL unavailable',notice:'Draft for authorized officer review. No case or violation finding is created automatically.'},
 id:{title:'BAWASLU | DRAF PENUGASAN',subject:'ISU',scope:'CAKUPAN LAPORAN',period:'Periode',days:'hari',jurisdiction:'Wilayah',tier:'Tingkat kandidat',allJurisdictions:'Semua wilayah',allTiers:'Semua tingkat',context:'KONTEKS',action:'VERIFIKASI YANG DISARANKAN',gaps:'INFORMASI YANG BELUM TERSEDIA',sources:'UNGGAHAN TERSIMPAN PENDUKUNG',noGaps:'Belum ditentukan',noContent:'Tidak tersedia',noUrl:'URL sumber tidak tersedia',notice:'Draf untuk pemeriksaan petugas berwenang. Tidak ada kasus atau penetapan pelanggaran yang dibuat secara otomatis.'}
};
export function buildAssignmentDraft(sources,priority,report,scope,language='en'){
 const lang=language==='id'?'id':'en',suffix='_'+lang,field=(item,key)=>String(item?.[key+suffix]||'').trim();
 const selected=(sources||[]).map(source=>({id:String(source.id||''),date:String(source.date||'').slice(0,10),
  platform:String(source.platform||''),url:String(source.url||'')}));
 return {
  language:lang, issue:field(priority,'title')||field(report,'headline'),
  context:field(priority,'finding')||field(report,'summary'),
  action:field(priority,'action')||field(report,'supervision_focus'),
  gaps:field(priority,'information_gaps'),
  periodDays:Number(scope?.period_days)||0,
  jurisdiction:scope?.jurisdiction&&scope.jurisdiction!=='all'?String(scope.jurisdiction):'',
  tier:scope?.tier&&scope.tier!=='all'?String(scope.tier):'',
  sources:selected
 };
}
export function assignmentLabels(language='en'){return labels[language==='id'?'id':'en']}
export function formatAssignmentDraft(draft){
 const t=assignmentLabels(draft.language);
 const section=(label,value)=>label+'\n'+(value||t.noContent);
 return [
  t.title,'',
  section(t.subject,draft.issue),'',
  t.scope,
  t.period+': '+draft.periodDays+' '+t.days,
  t.jurisdiction+': '+(draft.jurisdiction||t.allJurisdictions),
  t.tier+': '+(draft.tier||t.allTiers),'',
  section(t.context,draft.context),'',
  section(t.action,draft.action),'',
  section(t.gaps,draft.gaps||t.noGaps),'',
  t.sources+' ('+draft.sources.length+')',
  ...draft.sources.map((s,i)=>((i+1)+'. '+(s.date||'—')+' | '+(s.platform||'—')+' | #'+s.id+'\n   '+(s.url||t.noUrl))),
  '',t.notice
 ].join('\n');
}
