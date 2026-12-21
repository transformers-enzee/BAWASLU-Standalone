import {useEffect} from 'react';
import {translateInterfaceLiteral} from '@/lib/LanguageContext';

// Translation is deliberately restricted to the presentation layer. Never
// translate AI answers, source evidence, user input, identifiers or records.
const EXCLUDE='[data-i18n-exempt], [data-source-evidence], [contenteditable], [role="log"], pre, code, textarea, [data-testid="source-post"], [data-testid="assistant-answer"]';
const SELECTORS='button, label, legend, option, th, h1, h2, h3, h4, summary, [role="tab"], [role="button"]';
// Plain paragraphs and small captions are eligible only within a named,
// presentation-only Candidate Listening surface, and only when an exact known
// interface phrase is translatable. User-supplied and provider text is excluded.
const CANDIDATE_DATA='[data-source-evidence], .v18-watchlist-post-snippet, .v18-post-drawer-full-text, .v18-evidence-references, .v18-evidence-field dd, .v18-person-card h3, .v18-profile-copy h2, .v18-profile-copy .v18-alias-chips, .v18-alias-pills, .v18-source-identity h4, .v18-source-field a, .v18-watchlist-post-publisher strong, .v18-post-drawer-source, .v18-profile-copy > p';
// Record the latest UI-controlled value separately from the last translation.
// React can replace the text of an existing node (e.g. 3 posts -> 258 posts).
// Never replay a previous source value over a newer React update.
const textCache=new WeakMap(),textRendered=new WeakMap();
const attrCache=new WeakMap(),attrRendered=new WeakMap();
const extra=new Map(Object.entries({
 'Conversation history':'Riwayat percakapan',
 'New conversation':'Percakapan baru',
 'Saved conversations':'Percakapan tersimpan',
 'Jump to latest':'Ke pesan terbaru',
 'Jump to latest chat message':'Ke pesan terbaru',
 'Try asking':'Coba tanyakan',
 'Answer source:':'Sumber jawaban:',
 'All platforms':'Semua platform',
 'All sentiments':'Semua sentimen',
 'Sort by':'Urutkan berdasarkan',
 'Newest first':'Terbaru dahulu',
 'Oldest first':'Terlama dahulu',
 'Engagement':'Interaksi',
 'Clear filters':'Hapus filter',
 'Captured posts':'Unggahan terkumpul',
 'Captured posts filters and sorting':'Filter dan urutan unggahan terkumpul',
 'From date':'Dari tanggal',
 'To date':'Hingga tanggal',
 'Keyword':'Kata kunci',
 'Search post text':'Cari isi unggahan',
 'Original source':'Sumber asli',
 'Confirm activation':'Konfirmasi aktivasi',
 'Refresh status':'Perbarui status',
 'Resume queued assessments':'Lanjutkan asesmen dalam antrean',
 'Actual throughput:':'Kecepatan pemrosesan:',
 'Last successful assessment:':'Asesmen berhasil terakhir:',
 'Estimated completion:':'Perkiraan selesai:',
 'Worker status:':'Status pekerja:',
 'Saved posts':'Unggahan tersimpan',
 'Full AI assessed':'Selesai asesmen AI',
 'Needs review':'Perlu ditinjau',
 'Unable to queue':'Gagal masuk antrean',
 'Processing':'Diproses',
 'Queued':'Dalam antrean',
 'Source-linked findings':'Temuan terkait sumber',
 'Human review audit trail':'Jejak audit tinjauan manusia',
 'No implied legal verdict':'Bukan putusan hukum',
 'AI operations & diagnostics':'Operasi dan diagnostik AI',
 'Legacy intelligence records and administrative review':'Catatan intelijen lama dan tinjauan administrasi',
 'View original source':'Lihat sumber asli',
 'Supporting intelligence records':'Catatan intelijen pendukung',
 'AI assessment in progress':'Asesmen AI sedang berlangsung',
 'Loading captured posts…':'Memuat unggahan terkumpul…',
 'No saved conversations yet. Your completed chats will appear here.':'Belum ada percakapan tersimpan.',
 'Auto · Hybrid':'Otomatis · Hibrida',
 'Saved evidence only':'Hanya bukti tersimpan',
 'GPT general knowledge':'Pengetahuan umum GPT',
 'Campaign-linked source posts':'Unggahan sumber terkait kampanye',
 'Actively tracked candidates':'Kandidat yang dipantau',
 'Monitoring campaigns':'Kampanye pemantauan',
 'Configured source platforms':'Platform sumber yang dikonfigurasi',
 'Campaign Dashboard':'Dasbor kampanye',
 'Open Dashboard':'Buka dasbor',
 'Start date':'Tanggal mulai',
 'Description':'Deskripsi',
 'Search campaigns':'Cari kampanye',
 'Default sources':'Sumber bawaan',
 'Watchlist':'Daftar pantauan'
}));
const translate=(text,language)=>language==='id'?(extra.get(text.trim())||translateInterfaceLiteral(text,'id')):text;
function eligible(el,literal){
 if(!el||el.closest(EXCLUDE)||el.closest(CANDIDATE_DATA)||(window.__BAWASLU_DEMO_REPLICA__&&el.closest('[data-demo-locale-owned]')))return false;
 if(el.closest(SELECTORS))return true;
 return Boolean(el.closest('[data-candidate-localization], [data-candidate-listening-portal]')&&
  translateInterfaceLiteral(literal,'id')!==literal);
}
export default function InterfaceLanguageBridge({language}){
 useEffect(()=>{
  const changed=new Set();
  const restore=()=>{
   for(const item of changed){
    if(item.nodeType===3){
     const original=textCache.get(item);
     // A newer React update wins over a stale translation cleanup.
     if(original!==undefined&&item.nodeValue===textRendered.get(item))item.nodeValue=original;
    }else{
     const values=attrCache.get(item),rendered=attrRendered.get(item)||{};
     if(values)for(const [k,v] of Object.entries(values)){
      if(item.getAttribute(k)===rendered[k])item.setAttribute(k,v);
     }
    }
   }
  };
  const apply=()=>{
   const roots=[document.querySelector('[data-intel-shell]'),
    ...document.querySelectorAll('[data-candidate-listening-portal]')].filter(Boolean);
   if(!roots.length)return;
   for(const root of roots){
   const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
   let n;while((n=walker.nextNode())){
    if(!n.nodeValue?.trim()||n.nodeValue.length>400||!eligible(n.parentElement,n.nodeValue))continue;
    const current=n.nodeValue;
    // Changes that did not come from this bridge are new live UI values.
    // Without this check, EN mode silently restores stale post counts.
    if(!textCache.has(n)||current!==textRendered.get(n))textCache.set(n,current);
    const result=translate(textCache.get(n),language);
    if(result!==current){n.nodeValue=result;changed.add(n)}
    textRendered.set(n,result);
   }
   root.querySelectorAll('[placeholder],[aria-label],[title]').forEach(el=>{
    if(el.closest(EXCLUDE)||el.closest(CANDIDATE_DATA)||(window.__BAWASLU_DEMO_REPLICA__&&el.closest('[data-demo-locale-owned]')))return;
    const originals=attrCache.get(el)||{},last=attrRendered.get(el)||{};
    for(const key of ['placeholder','aria-label','title']){
     if(!el.hasAttribute(key))continue;
     const current=el.getAttribute(key)||'';
     if(!(key in originals)||current!==last[key])originals[key]=current;
     const translated=translate(originals[key]||'',language);
     if(current!==translated){el.setAttribute(key,translated);changed.add(el)}
     last[key]=translated;
    }
    attrCache.set(el,originals);attrRendered.set(el,last);
   });
   }
  };
  let active=true;let scheduled=false;
  const queue=()=>{if(!active||scheduled)return;scheduled=true;queueMicrotask(()=>{scheduled=false;if(active)apply()})};
  const observer=new MutationObserver(queue);
  observer.observe(document.body,{subtree:true,childList:true,characterData:true});
  queue();
  return()=>{active=false;observer.disconnect();restore()};
 },[language]);
 return null;
}
