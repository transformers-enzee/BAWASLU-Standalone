import {Link} from 'react-router-dom';
import {Radio,Users,Landmark,Shield,BookOpen,ArrowRight,Briefcase,Sparkles,Newspaper} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';

// All fixtures are fictional, static, and independent of the operational system.
// No fetch, external URLs, data client, AI, submission, or storage.
const domains={
 electoral:{name:['Electoral Intelligence','Intelijen Pemilu'],icon:Landmark,topics:[['Voter information','Informasi pemilih'],['Election procedures','Prosedur pemilu'],['Public guidance','Panduan publik']],numbers:[24,16,8]},
 bawaslu:{name:['BAWASLU Intelligence','Intelijen BAWASLU'],icon:Shield,topics:[['Public guidance','Panduan publik'],['Service accessibility','Akses layanan'],['Institutional information','Informasi kelembagaan']],numbers:[18,12,6]},
 candidate:{name:['Candidate Intelligence','Intelijen Kandidat'],icon:Users,topics:[['Fictional profile A','Profil fiktif A'],['Fictional profile B','Profil fiktif B'],['Fictional profile C','Profil fiktif C']],numbers:[3,2,4]}
};
const quota=[
 {label:['Social Listening collection','Pengumpulan media sosial'],unit:['collection credits','kredit pengumpulan'],used:120,limit:1000,icon:Radio},
 {label:['Candidate Listening collection','Pengumpulan pemantauan kandidat'],unit:['collection credits','kredit pengumpulan'],used:60,limit:500,icon:Users},
 {label:['AI Assistant usage','Penggunaan asisten AI'],unit:['requests','permintaan'],used:85,limit:1000,icon:Sparkles}
];
const platforms=['Facebook','Instagram','TikTok','YouTube','X','Threads','Online News'];
const platformLogos={Facebook:'facebook.svg',Instagram:'instagram.svg',TikTok:'tiktok.svg',YouTube:'youtube.svg',X:'x.svg',Threads:'threads.svg'};
const sampleCases=[
 {id:'DEMO-001',title:['Public information follow-up','Tindak lanjut informasi publik'],scope:['Example jurisdiction','Wilayah contoh'],officer:['Demo Officer A','Petugas demo A'],stage:['Example record','Catatan contoh']},
 {id:'DEMO-002',title:['Public guidance documentation','Dokumentasi panduan publik'],scope:['Example jurisdiction','Wilayah contoh'],officer:['Unassigned (sample)','Belum ditugaskan (contoh)'],stage:['Draft example','Contoh draf']}
];
function Banner({kicker,title,description}){return <header className="v211-section-banner"><div><p className="v211-kicker">{kicker}</p><h1>{title}</h1><p>{description}</p></div></header>}
function Symbol({Icon}){return <span className="grid h-11 w-11 shrink-0 place-items-center rounded-lg bg-[#f8e9ea] text-[#801b24]"><Icon size={23} aria-hidden="true"/></span>}
function Stat({label,value}){return <div className="intel-card p-4"><p>{label}</p><p className="font-semibold">{value}</p></div>}
export default function WorkspaceSamplePages({section}){
 const {language}=useLanguage(),id=language==='id',T=(en,local)=>id?local:en,L=pair=>pair[id?1:0],N=n=>n.toLocaleString(id?'id-ID':'en-US');
 const notice=<div role="note" className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950"><BookOpen size={17} className="mt-0.5 shrink-0" aria-hidden="true"/><span>{T('Fictional sample data for interface review only. No live records, requests, assignments, billing or quota changes.','Data contoh fiktif hanya untuk tinjauan antarmuka. Tidak ada catatan langsung, permintaan, penugasan, penagihan, atau perubahan kuota.')}</span></div>;
 const wrap=(title,kicker,description,children)=><div data-testid={'workspace-sample-'+section} data-i18n-exempt="true" className="max-w-[1500px] mx-auto space-y-5"><Banner title={title} kicker={kicker} description={description}/>{notice}{children}</div>;
 if(section==='monitoring')return <div data-testid="workspace-sample-monitoring" data-i18n-exempt="true" className="mx-auto max-w-[1500px] space-y-4">
  <Banner title={T('Monitoring','Pemantauan')}
    kicker={T('Intelligence sources','Sumber intelijen')}
    description={T('Explore collected conversations and public candidate information.','Jelajahi percakapan yang terkumpul dan informasi publik kandidat.')}/>
  <div className="flex items-center justify-between gap-3">
    <div>
      <h2 className="text-lg font-semibold text-[#202a36]">{T('Monitoring coverage','Cakupan pemantauan')}</h2>
      <p className="mt-1 text-xs text-slate-500">{T('Choose a workspace to view its saved projects and profiles.','Pilih ruang kerja untuk melihat proyek dan profil tersimpan.')}</p>
    </div>
  </div>
  <div className="grid gap-4 lg:grid-cols-2" data-testid="monitoring-coverage">
    <article className="intel-card flex min-w-0 flex-col gap-4 p-5" data-testid="monitoring-social-listening">
      <div className="flex items-center gap-3">
        <Symbol Icon={Radio}/>
        <div><h3 className="text-lg font-semibold text-[#202a36]">{T('Social Listening','Pemantauan Media Sosial')}</h3>
          <p className="text-xs text-slate-500">{T('Explore by topic or keyword','Jelajahi berdasarkan topik atau kata kunci')}</p></div>
      </div>
      <div>
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-[#5e6975]">{T('What you can explore','Yang dapat dijelajahi')}</h4>
        <ul className="list-disc space-y-1.5 pl-5 text-[13px] leading-relaxed marker:text-[#a52a2f]">
          <li>{T('Public conversations on electoral and BAWASLU topics','Percakapan publik terkait pemilu dan BAWASLU')}</li>
          <li>{T('Project dashboards, trends and engagement','Dasbor proyek, tren dan interaksi')}</li>
          <li>{T('Original posts, media and news articles','Unggahan asli, media dan artikel berita')}</li>
        </ul>
      </div>
      <div className="border-t border-[#e0e4e9] pt-3">
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-slate-500">{T('Monitored topics','Topik terpantau')}</h4>
        <p className="text-[13px] leading-relaxed text-slate-600">{T('Open the existing project list to see saved topics, available results and collection dates.','Buka daftar proyek yang ada untuk melihat topik tersimpan, hasil yang tersedia dan tanggal pengumpulan.')}</p>
      </div>
      <div className="mt-auto flex items-center justify-between gap-2 rounded-md bg-[#f6f7f9] px-3 py-2 text-xs">
        <span className="text-slate-500">{T('Latest collection','Pengumpulan terbaru')}</span>
        <span className="font-semibold text-[#202a36]">{T('See project dashboard','Lihat dasbor proyek')}</span>
      </div>
      <Link className="flex items-center justify-between gap-3 border-t border-[#e0e4e9] pt-3 text-[13px] font-semibold text-[#a52a2f] hover:underline" to="/social-listening">
        {T('Explore Social Listening','Jelajahi Pemantauan Media Sosial')} <ArrowRight size={17} aria-hidden="true"/>
      </Link>
    </article>
    <article className="intel-card flex min-w-0 flex-col gap-4 p-5" data-testid="monitoring-candidate-listening">
      <div className="flex items-center gap-3">
        <Symbol Icon={Users}/>
        <div><h3 className="text-lg font-semibold text-[#202a36]">{T('Candidate Listening','Pemantauan Kandidat')}</h3>
          <p className="text-xs text-slate-500">{T('Explore by candidate','Jelajahi berdasarkan kandidat')}</p></div>
      </div>
      <div>
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-[#5e6975]">{T('What you can explore','Yang dapat dijelajahi')}</h4>
        <ul className="list-disc space-y-1.5 pl-5 text-[13px] leading-relaxed marker:text-[#a52a2f]">
          <li>{T('Registered candidates and public social profiles','Kandidat terdaftar dan profil sosial publik')}</li>
          <li>{T('Posts from their own accounts','Unggahan dari akun mereka sendiri')}</li>
          <li>{T('Posts and news about them','Unggahan dan berita tentang mereka')}</li>
        </ul>
      </div>
      <div className="border-t border-[#e0e4e9] pt-3">
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-slate-500">{T('Available coverage','Cakupan yang tersedia')}</h4>
        <div className="space-y-2 text-[13px]">
          <div className="flex justify-between gap-3"><span>{T('Candidate profiles','Profil kandidat')}</span><span className="text-right text-slate-500">{T('View Watchlist','Lihat daftar pantauan')}</span></div>
          <div className="flex justify-between gap-3"><span>{T('Registered channels','Kanal terdaftar')}</span><span className="text-right text-slate-500">{T('See each profile','Lihat setiap profil')}</span></div>
          <div className="flex justify-between gap-3"><span>{T('Profile jurisdictions','Wilayah profil')}</span><span className="text-right text-slate-500">{T('See profile details','Lihat detail profil')}</span></div>
        </div>
      </div>
      <div className="mt-auto flex items-center justify-between gap-2 rounded-md bg-[#f6f7f9] px-3 py-2 text-xs">
        <span className="text-slate-500">{T('Latest collection','Pengumpulan terbaru')}</span>
        <span className="font-semibold text-[#202a36]">{T('See candidate profile','Lihat profil kandidat')}</span>
      </div>
      <Link className="flex items-center justify-between gap-3 border-t border-[#e0e4e9] pt-3 text-[13px] font-semibold text-[#a52a2f] hover:underline" to="/watchlist">
        {T('Explore Candidate Listening','Jelajahi Pemantauan Kandidat')} <ArrowRight size={17} aria-hidden="true"/>
      </Link>
    </article>
  </div>
  <section className="intel-card p-4" data-testid="monitoring-source-platforms">
    <h3 className="text-sm font-semibold text-[#202a36]">{T('Source platforms','Platform sumber')}</h3>
    <p className="mt-1 text-xs text-slate-500">{T('These are source types, not a live availability or collection-status indicator.','Ini adalah jenis sumber, bukan indikator ketersediaan atau status pengumpulan langsung.')}</p>
    <div className="mt-3 flex flex-wrap gap-2">
      {platforms.map(p=><span key={p} className="inline-flex items-center gap-2 rounded-md border border-[#e0e4e9] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#202a36]">
        {p==='Online News'?<Newspaper size={19} aria-hidden="true" className="text-[#a52a2f]"/>:
          <img alt="" aria-hidden="true" src={'/brand-icons/'+platformLogos[p]} width={19} height={19} className="h-[19px] w-[19px] object-contain"/>}
        {p}
      </span>)}
    </div>
  </section>
  <p className="text-xs text-slate-500">{T('This page is a navigation guide; opening it does not start collection or make an AI assessment. Actual totals and dates remain in the existing dashboards.','Halaman ini adalah panduan navigasi; membukanya tidak memulai pengumpulan atau penilaian AI. Jumlah dan tanggal aktual tetap tersedia pada dasbor yang ada.')}</p>
 </div>;
 if(section==='quota')return wrap(T('Quota','Kuota'),T('Administration','Administrasi'),T('Illustrative monthly usage and resource allowances.','Contoh penggunaan bulanan dan alokasi sumber daya.'),<>
  <div className="grid gap-4 lg:grid-cols-3">{quota.map(q=><article key={q.label[0]} className="intel-card p-5 space-y-4"><Symbol Icon={q.icon}/><div><h2 className="text-lg font-semibold">{L(q.label)}</h2><p className="text-sm text-slate-500">{T('Monthly','Bulanan')} {L(q.unit)}</p></div><div className="flex items-baseline flex-wrap gap-1"><strong className="text-3xl tabular-nums">{N(q.used)}</strong><span className="text-sm text-slate-500"> / {N(q.limit)}</span></div><div role="progressbar" aria-label={L(q.label)} aria-valuemin={0} aria-valuemax={q.limit} aria-valuenow={q.used} className="h-2.5 rounded-full bg-slate-100 overflow-hidden"><div className="h-full rounded-full bg-[#801b24]" style={{width:(q.used/q.limit*100)+'%'}}/></div><div className="flex justify-between gap-2 text-xs text-slate-600"><span>{N(q.limit-q.used)} {T('remaining','tersisa')}</span><span>{Math.round(q.used/q.limit*100)}% {T('used','terpakai')}</span></div><p className="border-t pt-3 text-xs text-slate-500">{T('Sample monthly limit · read only','Contoh batas bulanan · hanya baca')}</p></article>)}</div>
  <section className="intel-card p-5"><h2 className="font-semibold">{T('Quota policy','Kebijakan kuota')}</h2><p className="text-sm text-slate-600 mt-2">{T('These example values are not actual provider usage or enforced limits.','Nilai contoh ini bukan penggunaan penyedia atau batas yang diberlakukan.')}</p></section>
 </>);
 if(section==='cases')return wrap(T('Case Management','Manajemen Kasus'),T('Operations','Operasi'),T('Fictional internal follow-up records.','Catatan tindak lanjut internal fiktif.'),<>
  <div className="v211-statstrip"><Stat label={T('Sample records','Catatan contoh')} value="2"/><Stat label={T('Draft example','Contoh draf')} value="1"/><Stat label={T('Example record','Catatan contoh')} value="1"/><Stat label={T('Live assignments','Penugasan langsung')} value="—"/></div>
  <section className="intel-card v211-admin-table"><div className="p-5"><h2 className="font-semibold text-lg">{T('Case register','Daftar kasus')}</h2><p className="text-sm text-slate-500 mt-1">{T('Read-only examples, not registered cases.','Contoh hanya baca, bukan kasus terdaftar.')}</p></div><div className="v211-table-scroll"><table className="intel-table min-w-[700px]"><thead><tr>{[T('Case','Kasus'),T('Title & jurisdiction','Judul & wilayah'),T('Assigned officer','Petugas'),T('Stage','Tahap')].map(x=><th key={x} scope="col">{x}</th>)}</tr></thead><tbody>{sampleCases.map(c=><tr key={c.id}><td>{c.id}</td><td><strong>{L(c.title)}</strong><p className="text-xs text-slate-500 mt-1">{L(c.scope)}</p></td><td>{L(c.officer)}</td><td><span className="v211-account-status">{L(c.stage)}</span></td></tr>)}</tbody></table></div></section>
 </>);
 const domain=domains[section];
 if(!domain)return null;
 return wrap(L(domain.name),T('Command Centre','Pusat Komando'),T('Small illustrative overview for interface review.','Ringkasan contoh kecil untuk tinjauan antarmuka.'),<>
  {section==='candidate'?<div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{domain.topics.map((p,i)=><article key={p[0]} className="intel-card p-5 space-y-4"><div className="flex items-center gap-3"><Symbol Icon={Users}/><div><h2 className="font-semibold">{L(p)}</h2><p className="text-xs text-slate-500">{T('Example profile','Profil contoh')}</p></div></div><div className="grid grid-cols-2 gap-2 border-t pt-3"><div><p className="text-xs text-slate-500">{T('Sample channels','Kanal contoh')}</p><p className="text-xl font-semibold">{domain.numbers[i]}</p></div><div><p className="text-xs text-slate-500">{T('Example documents','Dokumen contoh')}</p><p className="text-xl font-semibold">{i+2}</p></div></div></article>)}</div>:<><div className="v211-statstrip">{domain.topics.map((p,i)=><Stat key={p[0]} label={L(p)} value={N(domain.numbers[i])}/>)}<Stat label={T('Total examples','Total contoh')} value={N(domain.numbers.reduce((a,v)=>a+v,0))}/></div><section className="intel-card p-5 space-y-4"><div className="flex items-center gap-3"><Symbol Icon={domain.icon}/><div><h2 className="text-lg font-semibold">{T('Illustrative topic distribution','Distribusi topik contoh')}</h2><p className="text-xs text-slate-500">{T('Static sample counts','Jumlah contoh statis')}</p></div></div>{domain.topics.map((p,i)=><div key={p[0]} className="space-y-1.5"><div className="flex justify-between gap-2 text-sm"><span>{L(p)}</span><strong>{N(domain.numbers[i])}</strong></div><div className="h-3 rounded-full bg-slate-100" aria-hidden="true"><div className="h-full rounded-full bg-[#a52a2f]" style={{width:(domain.numbers[i]/Math.max(...domain.numbers)*100)+'%'}}/></div></div>)}</section></>}
  <section className="intel-card p-5"><h2 className="font-semibold">{T('Sample source context','Konteks sumber contoh')}</h2><p className="text-sm text-slate-600 mt-2">{T('Illustrations are unrelated to actual individuals, events or findings. No assessments are generated.','Ilustrasi tidak terkait individu, peristiwa, atau temuan nyata. Tidak ada penilaian yang dihasilkan.')}</p></section>
 </>);
}
