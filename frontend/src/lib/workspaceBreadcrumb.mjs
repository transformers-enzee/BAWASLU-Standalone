// Presentation-only route labels. Never infer permissions from a URL.
const labels=[
 ['/feedback','Resources','Feedback','Sumber Daya','Masukan'],
 ['/monitoring','Intelligence','Monitoring','Intelijen','Pemantauan'],
 ['/administration/quota','Administration','Quota','Administrasi','Kuota'],
 ['/workspace-status/electoral','Intelligence','Electoral Intelligence','Intelijen','Intelijen Pemilu'],
 ['/workspace-status/bawaslu','Intelligence','BAWASLU Intelligence','Intelijen','Intelijen BAWASLU'],
 ['/workspace-status/candidate','Intelligence','Candidate Intelligence','Intelijen','Intelijen Kandidat'],
 ['/case-management','Operations','Case Management','Operasi','Manajemen Kasus'],
 ['/command-centre-old','Intelligence','Command Centre (Old)','Intelijen','Pusat Komando (Lama)'],
 ['/command-center','Intelligence','Intelligence Dashboard','Intelijen','Dasbor Intelijen'],
 ['/command-centre','Intelligence','Command Centre','Intelijen','Pusat Komando'],
 ['/smart-radar','Intelligence','Command Centre','Intelijen','Pusat Komando'],
 ['/social-listening','Intelligence','Social Listening','Intelijen','Pemantauan Media Sosial'],
 ['/watchlist','Intelligence','Candidate Listening','Intelijen','Pemantauan Kandidat'],
 ['/human-review','Operations','Human Review','Operasi','Tinjauan Petugas'],
 ['/inbox','Operations','Human Review','Operasi','Tinjauan Petugas'],
 ['/casework','Operations','Case Management','Operasi','Manajemen Kasus'],
 ['/dania-knowledge','Resources','Knowledge Depository','Sumber Daya','Repositori Pengetahuan'],
 ['/management/dania-ai','Resources','SMARTR AI','Sumber Daya','SMARTR AI'],
 ['/dania-ai','Resources','SMARTR AI','Sumber Daya','SMARTR AI'],
 ['/management/smartr-ai','Resources','SMARTR AI','Sumber Daya','SMARTR AI'],
 ['/smartr-ai','Resources','SMARTR AI','Sumber Daya','SMARTR AI'],
 ['/management/ai-5','Resources','AI-5 Assistant','Sumber Daya','AI-5 Assistant'],
 ['/ai-5','Resources','AI-5 Assistant','Sumber Daya','AI-5 Assistant'],
 ['/administration/demo-feedback','Administration','Demo Feedback','Administrasi','Masukan Demo'],
 ['/administration/reference-registry','Administration','Reference Registry','Administrasi','Registri Referensi'],
 ['/administration/users','Administration','Manage Users','Administrasi','Kelola Pengguna'],
 ['/administration/acceptance-review','Administration','Acceptance Review','Administrasi','Tinjauan Penerimaan'],
 ['/administration/integration','Administration','Integration Readiness','Administrasi','Kesiapan Integrasi'],
 ['/administration','Administration','Administration','Administrasi','Administrasi'],
 ['/sources','Administration','Data Sources','Administrasi','Sumber Data'],
 ['/validation','Administration','Validation','Administrasi','Validasi'],
 ['/add','Workspace','Add Intelligence','Ruang Kerja','Tambah Intelijen'],
 ['/management','Intelligence','Home','Intelijen','Beranda'],
 ['/','Intelligence','Home','Intelijen','Beranda']
];
export function workspaceBreadcrumb(pathname,language='en',search=''){
 const id=language==='id';
 if(pathname==='/inbox'&&new URLSearchParams(search).get('casework')==='1')return {section:id?'Operasi':'Operations',page:id?'Manajemen Kasus':'Case Management'};
 const row=labels.find(([path])=>pathname===path||(path!=='/'&&pathname.startsWith(path+'/')));
 return {section:row?row[id?3:1]:(id?'Ruang Kerja':'Workspace'),page:row?row[id?4:2]:(id?'Halaman':'Page')};
}
