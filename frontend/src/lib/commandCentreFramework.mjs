// Presentation contract only. No sample intelligence or inferred case status.
export const perspectives = ['operations','reputation'];
export const sections = [
 ['situation','Situation briefing','Ringkasan situasi'],
 ['progress','Follow-up & outcomes','Tindak lanjut dan hasil'],
 ['priorities','Priority Intelligence & Actions','Intelijen Prioritas dan Tindakan'],
 ['focus','Regional supervision focus','Fokus pengawasan wilayah','Service & coordination focus','Fokus pelayanan dan koordinasi'],
 ['basis','Intelligence basis','Dasar intelijen']
];
export const discoverySlots = {
 operations:[['Related reports','Hubungan antarlaporan'],['Recurring & cross-regional patterns','Pola berulang dan lintas wilayah'],['Duplicate or recycled information','Informasi duplikat atau lama'],['Cross-perspective connections','Hubungan lintas perspektif']],
 reputation:[['Underlying service barriers','Hambatan pelayanan'],['Information consistency across channels','Konsistensi informasi antarkanal'],['Positive service practices','Praktik pelayanan yang baik'],['Cross-perspective connections','Hubungan lintas perspektif']]
};
export const preparationSlots = {
 operations:[['Emerging issues','Isu yang mulai muncul'],['Election-stage preparedness','Persiapan tahapan pemilu'],['Intelligence gaps','Kesenjangan intelijen']],
 reputation:[['Emerging information needs','Kebutuhan informasi baru'],['Service preparedness','Persiapan pelayanan'],['Intelligence gaps','Kesenjangan intelijen']]
};
export const scopeLabels = {operations:['Supervision jurisdiction','Wilayah pengawasan'],reputation:['Monitoring coverage','Cakupan pemantauan']};

// Analysis facets contribute to one stable intelligence item; disposition is not a second item.
export const intelligenceTypes = [
 ['all','All','Semua'],['act','Act Now','Tindak lanjuti'],['verify','Verify First','Verifikasi dahulu'],
 ['prepare','Prepare','Persiapkan'],['discovery','Discovery','Temuan'],['monitor','Monitor','Pantau']
];
export const priorityRanks = [1,2,3];
export const canProposeAction = type => ['act','verify','prepare'].includes(type);
export function filterIntelligence(items,type='all'){
 if(!intelligenceTypes.some(row=>row[0]===type))return [];
 return items.filter(item=>type==='all'||item.type===type);
}

// Geographic browsing is presentation-only; it never grants access to intelligence.
const regionName=v=>String(v||'').trim().toLowerCase().replace(/\s+/g,' ');
const regionAliases={'daerah istimewa yogyakarta':'di yogyakarta','yogyakarta':'di yogyakarta','jakarta':'dki jakarta','daerah khusus ibukota jakarta':'dki jakarta','kepulauan bangka-belitung':'kepulauan bangka belitung'};
export function canBrowseProvince(access,province){
 if(access?.geographic_scope==='Nationwide')return true;
 const normalize=v=>regionAliases[regionName(v)]||regionName(v);
 return Boolean(['Province','Regency/City'].includes(access?.geographic_scope)&&normalize(access?.province)&&normalize(access.province)===normalize(province));
}
export const progressSlots=[
 ['in_progress','In progress','Dalam proses'],
 ['awaiting','Needs confirmation','Perlu konfirmasi'],
 ['completed','Completed','Selesai']
];

// Future authorized items carry explicit evidence-linked province codes.
// Multi-region items remain a single item, included for each linked province.
export function filterRegionalIntelligence(items,provinceCode,type='all'){
 return filterIntelligence(items,type).filter(item=>!provinceCode||(Array.isArray(item.province_codes)&&item.province_codes.includes(provinceCode)));
}
