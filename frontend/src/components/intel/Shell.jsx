import { useEffect, useRef, useState } from 'react';
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { ChevronRight, ChevronsLeft, ChevronsRight, LogOut, Menu, Plus, X } from 'lucide-react';
import { workspaceBreadcrumb } from '@/lib/workspaceBreadcrumb.mjs';
import { base44 } from '@/api/base44Client';
import AccessNavigation from '@/components/intel/AccessNavigation';
import { useLanguage } from '@/lib/LanguageContext';
import InterfaceLanguageBridge from '@/components/intel/InterfaceLanguageBridge';
import DemoFeedbackWidget from '@/demo/DemoFeedbackWidget.jsx';
import StagingFeedbackWidget from '@/demo/StagingFeedbackWidget.jsx';
import DemoAccessNavigation from '@/demo/DemoAccessNavigation.jsx';

const POLRI_DEMO=import.meta.env.VITE_POLRI_DEMO==='1';
export default function Shell(){
 const [open,setOpen]=useState(false),[deniedView,setDeniedView]=useState(false),[user,setUser]=useState(null),[access,setAccess]=useState(null),[error,setError]=useState('');
 const [buildInfo,setBuildInfo]=useState({build_version:null,commit:''});
 // The desktop navigation rail can be collapsed without changing any route.
 const [sidebarCollapsed,setSidebarCollapsed]=useState(()=>{
  try{return window.localStorage.getItem('bawaslu-sidebar-collapsed')==='true'}
  catch{return false}
 });
 const menuDialog=useRef(null), menuTrigger=useRef(null), mainContent=useRef(null);
 const uiBuildVersion=import.meta.env.VITE_BUILD_VERSION||'';
 const uiBuildCommit=import.meta.env.VITE_BUILD_COMMIT||'';
 const mismatchedBuild=Boolean((uiBuildVersion&&buildInfo.build_version&&uiBuildVersion!==buildInfo.build_version)||(uiBuildCommit&&buildInfo.commit&&uiBuildCommit!==buildInfo.commit));
 const location=useLocation(),navigate=useNavigate(),{language,setLanguage,t}=useLanguage();
 const demo=Boolean(window.__BAWASLU_DEMO_REPLICA__);
 const liveDemo=Boolean(window.__BAWASLU_LIVE_DEMO__);
 const breadcrumb=workspaceBreadcrumb(location.pathname,language,location.search);
 const commandCentreMosaic=location.pathname==='/smart-radar'&&!['framework','actions','reports','blueprint'].includes(new URLSearchParams(location.search).get('view'));
 const changeLanguage=next=>{
  setLanguage(next);
  if(demo){const params=new URLSearchParams(location.search);params.set('lang',next);
   navigate({pathname:location.pathname,search:'?'+params.toString(),hash:location.hash},{replace:true});}
 };
 const logout=()=>base44.auth.logout(true);
 useEffect(()=>{base44.auth.me().then(setUser).catch(()=>{});base44.functions.invoke('getMyEffectiveAccess',{}).then(r=>setAccess(r.data.access)).catch(e=>setError(e.response?.data?.error||'Unable to load BAWASLU access. Please reload.'))},[]);
 useEffect(()=>{const controller=new AbortController();fetch('/api/health',{signal:controller.signal,cache:'no-store'}).then(r=>{if(!r.ok)throw Error('Build metadata unavailable');return r.json()}).then(info=>setBuildInfo({build_version:info.build_version||null,commit:info.commit||''})).catch(()=>{});return ()=>controller.abort()},[]);
 useEffect(()=>{setOpen(false);setDeniedView(false)},[location.pathname,location.search]);
 useEffect(()=>{try{window.localStorage.setItem('bawaslu-sidebar-collapsed',String(sidebarCollapsed))}catch{}},[sidebarCollapsed]);
 useEffect(()=>{
  if(!open)return;
  const dialog=menuDialog.current;
  if(!dialog)return;
  const media=window.matchMedia('(min-width: 1024px)');
  const closeOnDesktop=()=>{if(media.matches)setOpen(false)};
  if(media.matches){setOpen(false);return}
  if(!dialog.open)dialog.showModal();
  media.addEventListener('change',closeOnDesktop);
  return ()=>{
   media.removeEventListener('change',closeOnDesktop);
   if(dialog.open)dialog.close();
   if(menuTrigger.current?.getClientRects().length)menuTrigger.current.focus({preventScroll:true});
  };
 },[open]);
 // Allow direct links to different demo modules to carry the language.
 useEffect(()=>{if(!demo)return;const requested=new URLSearchParams(location.search).get('lang');
  if((requested==='id'||requested==='en')&&requested!==language)setLanguage(requested);
 },[demo,location.search]);
 if(error)return <div role="alert" className="p-6">{error}</div>;
 if(!access)return <div className="p-6 text-sm">{t('loading_access')}</div>;
 if(access.status!=='Active')return <div role="alert" className="p-6">{t('inactive_access')}</div>;
 const desktopNav=demo?<DemoAccessNavigation access={access} user={user}/>:<AccessNavigation access={access} user={user} build={buildInfo} collapsed={sidebarCollapsed}/>;
 const mobileNav=demo?<DemoAccessNavigation access={access} user={user}/>:<AccessNavigation access={access} user={user} build={buildInfo}/>;
 return <><style>{`.intel-sidebar-scroll{scrollbar-width:none;-ms-overflow-style:none}.intel-sidebar-scroll::-webkit-scrollbar{display:none;width:0;height:0}
.bawaslu-desktop-sidebar{width:248px;transition:width 250ms cubic-bezier(.22,1,.36,1)}
.bawaslu-desktop-sidebar[data-collapsed="true"]{width:72px}
@media(prefers-reduced-motion:reduce){.bawaslu-desktop-sidebar{transition:none!important}}`}</style><InterfaceLanguageBridge language={language}/><div data-intel-shell className={deniedView?'min-h-screen':'min-h-screen flex'}>
  {!demo&&!deniedView&&<button type="button" data-i18n-exempt="true" data-testid="workspace-skip-content"
    className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:rounded-md focus:bg-white focus:px-4 focus:py-3 focus:text-[#801b24] focus:shadow-md focus:outline focus:outline-2 focus:outline-[#801b24]"
    onClick={()=>mainContent.current?.focus()}>{language==='id'?'Lewati ke konten utama':'Skip to main content'}</button>}
  {!deniedView&&<aside id="workspace-desktop-sidebar" data-collapsed={!demo&&sidebarCollapsed?'true':'false'}
    className={'bawaslu-desktop-sidebar intel-sidebar-scroll relative z-30 hidden lg:flex lg:flex-col shrink-0 bg-[#801b24] text-white sticky top-0 h-dvh '+(demo?'overflow-y-auto':'overflow-visible')}>
    {desktopNav}
    {!demo&&<button type="button" data-testid="sidebar-collapse-toggle"
      onClick={()=>setSidebarCollapsed(value=>!value)}
      aria-label={sidebarCollapsed?(language==='id'?'Perluas sidebar':'Expand sidebar'):(language==='id'?'Ciutkan sidebar':'Collapse sidebar')}
      aria-expanded={!sidebarCollapsed} aria-controls="workspace-desktop-sidebar"
      title={sidebarCollapsed?(language==='id'?'Perluas sidebar':'Expand sidebar'):(language==='id'?'Ciutkan sidebar':'Collapse sidebar')}
      className="absolute -right-3 top-[40px] z-[40] grid h-6 w-6 -translate-y-1/2 place-items-center rounded-full border border-[#dcd6d6] bg-white text-[#801b24] shadow-[0_2px_8px_rgba(30,30,30,0.17)] transition-colors hover:border-[#a54854] hover:bg-[#fbf1f2] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#801b24]">
      {sidebarCollapsed?<ChevronsRight size={13} strokeWidth={2.6} aria-hidden="true"/>:<ChevronsLeft size={13} strokeWidth={2.6} aria-hidden="true"/>}
    </button>}
   </aside>}
  {!deniedView&&open&&<dialog id="workspace-mobile-navigation" ref={menuDialog} aria-label={t('open_menu')} onCancel={e=>{e.preventDefault();setOpen(false)}} onClick={e=>{if(e.target===e.currentTarget)setOpen(false)}} className="fixed inset-0 m-0 h-dvh max-h-none w-full max-w-none border-0 bg-transparent p-0 backdrop:bg-black/50 lg:hidden">
   <aside className={'intel-sidebar-scroll relative h-full w-[248px] max-w-full flex flex-col bg-[#801b24] text-white '+(demo?'overflow-y-auto':'overflow-hidden')}><button type="button" autoFocus aria-label={t('close_menu')} onClick={()=>setOpen(false)} className="absolute right-2 top-2 z-10 rounded-md p-1 hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white"><X size={18}/></button>{mobileNav}</aside>
  </dialog>}
  <div className={deniedView?'min-h-screen':'min-w-0 flex-1'+(demo?'':' v211-workspace-content')+(location.pathname==='/monitoring'?' mo-monitoring-shell':'')}>
   {!deniedView&&<header data-demo-locale-owned={window.__BAWASLU_DEMO_REPLICA__?"true":undefined} className={"h-[72px] bg-white border-b border-[#e0e4e9] flex items-center justify-between gap-3 px-4 md:px-7"+(demo?"":" sticky top-0 z-20 max-sm:h-[62px] max-sm:px-3")}><div className="flex min-w-0 items-center gap-3"><button ref={menuTrigger} type="button" onClick={()=>setOpen(true)} className="lg:hidden shrink-0 rounded-md p-1 focus-visible:outline focus-visible:outline-2" aria-label={t('open_menu')} aria-expanded={open} aria-haspopup="dialog"><Menu size={22}/></button>{demo?<span className="text-[11px] font-bold uppercase tracking-[.18em] text-[#9d5357]">{POLRI_DEMO&&demo?'SMART RADAR':t('election_supervision_intelligence')}</span>:<nav data-i18n-exempt="true" aria-label={language==='id'?'Jejak navigasi':'Breadcrumb'} className="flex min-w-0 items-center gap-2 text-xs"><span className="hidden sm:inline text-slate-500 shrink-0">{breadcrumb.section}</span><ChevronRight aria-hidden="true" size={14} className="hidden sm:block shrink-0 text-slate-400"/><span aria-current="page" className="truncate font-semibold text-[#202a36]">{breadcrumb.page}</span></nav>}</div><div className="flex items-center gap-2">{liveDemo&&<span className="rounded-md bg-slate-100 px-2 py-1 text-xs font-semibold text-slate-700">{language==='id'?'Demo hanya-baca':'Read-only demo'}</span>}<div className="inline-flex rounded-lg border border-[#d9e2e8] bg-[#f7fafb] p-1"><button type="button" onClick={()=>changeLanguage('en')} aria-pressed={language==='en'} aria-label="English" title="English" className={'px-2.5 py-1.5 rounded-md text-xs font-semibold '+(language==='en'?'bg-white text-[#163750] shadow-sm':'text-[#718398]')}>EN</button><button type="button" onClick={()=>changeLanguage('id')} aria-pressed={language==='id'} aria-label="Bahasa Indonesia" title="Bahasa Indonesia" className={'px-2.5 py-1.5 rounded-md text-xs font-semibold '+(language==='id'?'bg-white text-[#163750] shadow-sm':'text-[#718398]')}>ID</button></div>{!demo&&(access.permissions?.add_intelligence===true||access.permissions?.manage_watchlist===true)&&<details className="relative group" data-testid="add-monitoring-menu"><summary className="intel-button flex cursor-pointer list-none items-center gap-1.5 [&::-webkit-details-marker]:hidden" aria-label={language==='id'?'Tambah Pemantauan':'Add Monitoring'}><Plus size={16}/><span className="hidden sm:inline">{language==='id'?'Tambah Pemantauan':'Add Monitoring'}</span><span className="sm:hidden">{language==='id'?'Tambah':'Add'}</span><ChevronRight size={14} className="rotate-90"/></summary><div className="absolute right-0 top-full z-50 mt-2 min-w-[240px] rounded-lg border border-slate-200 bg-white p-1.5 shadow-xl">{access.permissions?.add_intelligence===true&&<Link to="/social-listening?create=1" className="block rounded-md px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100">{language==='id'?'Proyek Pemantauan Media Sosial':'Social Listening Project'}</Link>}{access.permissions?.manage_watchlist===true&&<Link to="/watchlist?create=1" className="block rounded-md px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100">{language==='id'?'Profil Pemantauan Kandidat':'Candidate Listening Profile'}</Link>}</div></details>}{!window.__BAWASLU_DEMO_REPLICA__&&<button type="button" onClick={logout} className="intel-ghost" aria-label={t('log_out')}><LogOut size={16}/><span className="hidden md:inline">{t('log_out')}</span></button>}</div></header>}
   <div className="sr-only" data-build-version={buildInfo.build_version||'unavailable'} data-ui-build-version={uiBuildVersion||'unavailable'} data-ui-build-commit={uiBuildCommit||'unavailable'}>BAWASLU API build {buildInfo.build_version||'unavailable'}, browser UI build {uiBuildVersion||'unavailable'}</div>
   {mismatchedBuild&&<div role="alert" className="mx-5 mt-4 flex flex-wrap items-center gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950"><span>The browser is showing an older interface (UI {uiBuildVersion}; server {buildInfo.build_version}). Reload to apply the latest dashboard and Watchlist fixes.</span><button type="button" className="rounded-md bg-amber-900 px-3 py-2 font-semibold text-white" onClick={()=>window.location.reload()}>Reload latest interface</button></div>}
   <main ref={mainContent} id="workspace-main-content" tabIndex={-1} className={deniedView?'min-h-screen flex items-center justify-center p-5 md:p-9':location.pathname==='/'?'max-w-[1600px] mx-auto p-4 md:px-6 md:py-4':commandCentreMosaic?'w-full p-0 lg:h-[calc(100dvh-72px)] lg:overflow-hidden':location.pathname==='/monitoring'?'max-w-[1530px] mx-auto p-3 md:px-5 md:py-3 mo-monitoring-main':'max-w-[1530px] mx-auto p-5 md:p-9'}><Outlet context={{access,setDeniedView}}/></main>
   {!commandCentreMosaic&&<footer className="px-5 pb-2 text-[10px] text-slate-400 text-right" style={POLRI_DEMO&&demo?{display:"none"}:undefined} aria-label="Build version">UI {uiBuildVersion?'v'+uiBuildVersion:'unknown'} · API {buildInfo.build_version?'v'+buildInfo.build_version:'unavailable'}</footer>}{POLRI_DEMO&&demo&&<footer className="px-5 pb-2 text-[10px] text-slate-400 text-right" aria-label="Demo build">Smart Radar · Demo</footer>}
  </div>
 </div>{window.__BAWASLU_DEMO_REPLICA__&&!import.meta.env.VITE_DEMO_STANDALONE&&<DemoFeedbackWidget/>}{liveDemo&&location.pathname!=='/feedback'&&location.pathname!=='/feedback/'&&<StagingFeedbackWidget/>}</>;
}