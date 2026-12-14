import {NavLink,useLocation} from 'react-router-dom';
import {useEffect,useState} from 'react';
import {Home as HomeIcon,LayoutDashboard,Inbox,Database,BadgeCheck,Settings,Sparkles,Radio,BookOpen,ChevronDown,ChevronRight,Briefcase} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import {useAuth} from '@/lib/AuthContext';

// One officer navigation for all roles. Management vs Operational capabilities
// remain role-aware in the destination route; they are not duplicate menus.
// Deprecated assistants retain bookmarked routes, but are no longer advertised.
export default function AccessNavigation({access,user,build}){
  const {t,language}=useLanguage();
  const {appPublicSettings}=useAuth();
  const daniaEnabled=appPublicSettings?.public_settings?.dania_enabled===true;
  const location=useLocation();
  const [monitoringOpen,setMonitoringOpen]=useState(true);
  const [commandOpen,setCommandOpen]=useState(true);
  useEffect(()=>{if(location.pathname.startsWith('/workspace-status/'))setCommandOpen(true)},[location.pathname]);
  useEffect(()=>{if(location.pathname.startsWith('/social-listening')||location.pathname.startsWith('/watchlist'))setMonitoringOpen(true)},[location.pathname]);
  const leadership=['National Administrator','National Leadership','Provincial Administrator'].includes(access?.role);
  const can=(key)=>access?.permissions?.[key]===true;
  const common=[
    [leadership?'/management':'/',t('home'),HomeIcon,'view_intelligence'],
  ];
  const command=[['/smart-radar',language==='id'?'Pusat Komando':'Command Centre',LayoutDashboard,'view_intelligence']];
  const commandDomains=[
    ['/workspace-status/electoral',language==='id'?'Intelijen Pemilu':'Electoral Intelligence',LayoutDashboard,'view_intelligence'],
    ['/workspace-status/bawaslu',language==='id'?'Intelijen BAWASLU':'BAWASLU Intelligence',LayoutDashboard,'view_intelligence'],
    ['/workspace-status/candidate',language==='id'?'Intelijen Kandidat':'Candidate Intelligence',LayoutDashboard,'view_intelligence'],
  ];
  const oldCommand=[['/command-center',language==='id'?'Pusat Komando (Lama)':'Command Centre (Old)',LayoutDashboard,'view_intelligence']];
  const monitoringParent=[['/monitoring',language==='id'?'Pemantauan':'Monitoring',Radio,'view_intelligence']];
  const monitoring=[
    ['/social-listening',t('social_listening'),Radio,'view_intelligence'],
    ['/watchlist',language==='id'?'Pemantauan Kandidat':'Candidate Listening',Radio,'view_intelligence'],
  ];
  const operations=[
    ['/inbox',language==='id'?'Tinjauan Petugas':'Human Review',Inbox,'view_intelligence'],
    ['/case-management',language==='id'?'Manajemen Kasus':'Case Management',Briefcase,'view_intelligence'],
  ];
  const resources=[
    [leadership?'/management/ai-5':'/ai-5','AI-5 Assistant',Sparkles,'view_intelligence'],
    [daniaEnabled&&leadership?'/management/dania-ai':'/dania-ai','DANIA AI',Sparkles,'view_intelligence'],
    ['/dania-knowledge',language==='id'?'Repositori Pengetahuan':'Knowledge Depository',BookOpen,'view_intelligence'],
  ];
  const admin=[
    ['/sources',t('data_sources'),Database,'administration'],
    ['/validation',t('validation'),BadgeCheck,'human_validation'],
    ['/administration',access?.permissions?.manage_users===true?(language==='id'?'Kelola Pengguna':'Manage Users'):t('administration'),Settings,'administration'],
    ['/administration/reference-registry',language==='id'?'Registri Referensi':'Reference Registry',BookOpen,'administration'],
    ['/administration/quota',language==='id'?'Kuota':'Quota',Database,'administration'],
  ];
  const allowedAdmin=admin.filter(([, , ,permission])=>can(permission));
  function section(items,label,testId){
    if(!items.some(([, , ,permission])=>can(permission)))return null;
    return <section className="mt-4 border-t border-white/15 pt-3"><div className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[.11em] text-[#edbfc3]" data-testid={testId}>{label}</div>{links(items,label)}</section>;
  }
  function links(items,label){
    return <nav aria-label={label} className="space-y-0.5">
      {items.filter(([, , ,permission])=>can(permission)).map(([path,title,Icon])=>
        <NavLink key={path} to={path} end={path==='/'||path==='/management'||path==='/administration'}
          className={({isActive})=>'flex items-center gap-2.5 rounded-[7px] px-2.5 py-1.5 min-h-9 text-[13px] leading-tight transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-white '+
            (isActive?'bg-white/15 text-white font-semibold':'text-[#f4e7e5] hover:bg-white/10 hover:text-white')}>
          <Icon size={17} aria-hidden="true" className="shrink-0"/><span className="min-w-0 leading-snug">{title}</span>
        </NavLink>)}
    </nav>;
  }
  return <>
    <div className="flex shrink-0 items-center gap-3 border-b border-white/15 px-5 h-[72px]">
      <img src="/bawaslu-emblem.svg" alt="BAWASLU emblem" className="h-10 w-10 shrink-0 object-contain"/>
      <div><div className="font-bold text-[15px] leading-tight tracking-wide">BAWASLU</div>
        <div className="text-[10px] uppercase tracking-[.19em] text-[#f1d9d6]">Intelligence Platform</div></div>
    </div>
    <div data-i18n-exempt="true" className="intel-sidebar-scroll flex-1 min-h-0 overflow-y-auto px-3 py-3">
      <div className="px-3 pb-1.5 text-[10px] font-bold uppercase tracking-[.11em] text-[#edbfc3]"
        data-testid="unified-workspace-navigation">{language==='id'?'Intelijen':'Intelligence'}</div>
      {links(common,'BAWASLU workspace')}
      {can('view_intelligence')&&<div data-testid="command-centre-navigation" className="mt-1">
        <div className="flex items-center gap-1"><div className="min-w-0 flex-1">{links(command,'Command Centre')}</div><button type="button" aria-expanded={commandOpen} aria-label={language==='id'?'Bagian pusat komando':'Command Centre sections'} onClick={()=>setCommandOpen(v=>!v)} className="shrink-0 rounded-md p-2 text-white hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white">{commandOpen?<ChevronDown size={15} aria-hidden="true"/>:<ChevronRight size={15} aria-hidden="true"/>}</button></div>
        <div hidden={!commandOpen} className="ml-5 border-l border-white/20 pl-2">{links(commandDomains,language==='id'?'Domain intelijen':'Intelligence domains')}</div>
      </div>}
      {links(oldCommand,'Legacy Command Centre')}
      {can('view_intelligence')&&<div className="mt-1" data-testid="monitoring-navigation">
        <div className="flex items-center gap-1"><div className="min-w-0 flex-1">{links(monitoringParent,'Monitoring overview')}</div><button type="button" aria-expanded={monitoringOpen} aria-label={language==='id'?'Bagian pemantauan':'Monitoring sections'} onClick={()=>setMonitoringOpen(v=>!v)} className="shrink-0 rounded-md p-2 text-white hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white">{monitoringOpen?<ChevronDown size={15} aria-hidden="true"/>:<ChevronRight size={15} aria-hidden="true"/>}</button></div>
        <div hidden={!monitoringOpen} className="ml-5 border-l border-white/20 pl-2">{links(monitoring,language==='id'?'Pemantauan':'Monitoring')}</div>
      </div>}
      {section(operations,language==='id'?'Operasi':'Operations','operations-navigation')}
      {section(resources,language==='id'?'Sumber Daya':'Resources','resources-navigation')}
      {section(allowedAdmin,language==='id'?'Administrasi & Validasi':'Administration & Validation','administration-navigation')}
    </div>
    <div className="shrink-0 border-t border-white/15 px-4 py-3 text-xs text-[#f4e7e5] flex items-center gap-2.5">
      <div aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/15 text-sm font-semibold text-white">{(user?.full_name||user?.email||t('authorized_user')).trim().split(/\s+/).slice(0,2).map(word=>word.charAt(0).toUpperCase()).join('')}</div>
      <div className="min-w-0 flex-1">
        <div className="truncate font-semibold text-white">{user?.full_name||user?.email||t('authorized_user')}</div>
        <div className="mt-1 text-[11px] leading-tight">{t('secure_workspace')} · {build?.build_version?'Build '+build.build_version:'Build unavailable'}{build?.commit?' · '+build.commit.slice(0,7):''}</div>
      </div>
    </div>
  </>;
}
