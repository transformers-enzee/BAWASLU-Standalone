// Presentation contract only. No sample intelligence or inferred case status.
export const perspectives = ['operations','reputation'];
export const sections = [
 ['situation','Situation briefing','Ringkasan situasi'],
 ['priorities','Priority Intelligence & Actions','Intelijen Prioritas dan Tindakan'],
 ['focus','Regional supervision focus','Fokus pengawasan wilayah','Service & coordination focus','Fokus pelayanan dan koordinasi'],
 ['progress','Follow-up & outcomes','Tindak lanjut dan hasil'],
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
