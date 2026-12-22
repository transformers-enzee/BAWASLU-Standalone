import {NavLink,useLocation} from 'react-router-dom';
import {useEffect,useState} from 'react';
import {LayoutDashboard,Inbox,Database,Settings,Sparkles,Radio,BookOpen,ChevronDown,ChevronRight,Landmark,Shield,UsersRound,FolderSearch,MessageSquareText,BriefcaseBusiness} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import {useAuth} from '@/lib/AuthContext';

// V2.11 sidebar: navigation only. Existing feature components and API routes are unchanged.
// Temporarily hidden items retain their existing routes and backend functionality.
export default function AccessNavigation({access,user,build,collapsed=false}){
  const {t,language}=useLanguage();
  const {appPublicSettings}=useAuth();
  const daniaEnabled=appPublicSettings?.public_settings?.dania_enabled===true;
  const location=useLocation();
  const [monitoringOpen,setMonitoringOpen]=useState(true);
  const [commandOpen,setCommandOpen]=useState(true);
  useEffect(()=>{
    if(location.pathname.startsWith('/workspace-status/')||location.pathname.startsWith('/smart-radar'))setCommandOpen(true);
    if(location.pathname.startsWith('/monitoring')||location.pathname.startsWith('/social-listening')||location.pathname.startsWith('/watchlist'))setMonitoringOpen(true);
  },[location.pathname]);
  const leadership=['National Administrator','National Leadership','Provincial Administrator'].includes(access?.role);
  const can=(key)=>access?.permissions?.[key]===true;
  const command=[
    ['/smart-radar',language==='id'?'Pusat Komando':'Command Centre',LayoutDashboard,'view_intelligence'],
  ];
  const commandDomains=[
    ['/workspace-status/electoral',language==='id'?'Intelijen Pemilu':'Electoral Intelligence',Landmark,'view_intelligence'],
    ['/workspace-status/bawaslu',language==='id'?'Intelijen BAWASLU':'BAWASLU Intelligence',Shield,'view_intelligence'],
    ['/workspace-status/candidate',language==='id'?'Intelijen Kandidat':'Candidate Intelligence',UsersRound,'view_intelligence'],
  ];
  const monitoringParent=[['/monitoring',language==='id'?'Pemantauan':'Monitoring',Radio,'view_intelligence']];
  const monitoring=[
    ['/social-listening',language==='id'?'Pemantauan Media Sosial':'Social Listening',FolderSearch,'view_intelligence'],
    ['/watchlist',language==='id'?'Pemantauan Kandidat':'Candidate Listening',UsersRound,'view_intelligence'],
  ];
  const operations=[
    ['/inbox?gate1=1',language==='id'?'Tinjauan Petugas':'Human Review',Inbox,'view_intelligence'],
    ['/case-management',language==='id'?'Manajemen Kasus':'Case Management',BriefcaseBusiness,'view_intelligence'],
  ];
  const resources=[
    ...(daniaEnabled?[[leadership?'/management/smartr-ai':'/smartr-ai','SMARTR AI',Sparkles,'view_intelligence']]:[]),
  ];
  const feedback=window.__BAWASLU_LIVE_DEMO__?[['/feedback',language==='id'?'Masukan':'Feedback',MessageSquareText,'view_intelligence']]:[];
  const admin=[
    ['/administration/reference-registry',language==='id'?'Registri Referensi':'Registry',BookOpen,'administration'],
    ['/administration',can('manage_users')?(language==='id'?'Kelola Pengguna':'Manage Users'):(language==='id'?'Administrasi':'Administration'),Settings,'administration'],
    ...(access?.role==='National Administrator'&&access?.status==='Active'&&!window.__BAWASLU_LIVE_DEMO__&&!window.__BAWASLU_DEMO_REPLICA__?[['/administration/demo-feedback',language==='id'?'Masukan Demo':'Demo Feedback',MessageSquareText,'administration']]:[]),
    ['/administration/quota',language==='id'?'Kuota':'Quota',Database,'administration'],
  ];
  function links(items,label,{nested=false}={}){
    return <nav aria-label={label} className={nested?'space-y-0.5':'space-y-0.5'}>
      {items.filter(([, , ,permission])=>can(permission)).map(([path,title,Icon,permission,pending])=>
        <NavLink key={path} to={path} end={path==='/'||path==='/management'||path==='/administration'}
          aria-label={title}
          className={({isActive})=>{
            const active=isActive&&(path!=='/inbox?gate1=1'||new URLSearchParams(location.search).get('gate1')==='1');
            return 'flex items-center gap-2.5 rounded-[7px] px-2.5 py-1.5 min-h-9 text-[13px] leading-tight transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-white '+
              (active?'bg-white/20 text-white font-semibold':'text-[#f4e7e5] hover:bg-white/10 hover:text-white');
          }}>
          {!nested&&<Icon size={17} aria-hidden="true" className="shrink-0"/>}
          <span className="min-w-0 flex-1 leading-snug">{title}</span>
          {pending&&<span className="shrink-0 rounded bg-white/10 px-1.5 py-0.5 text-[10px] text-[#f0cdd0]">{language==='id'?'Menunggu':'Pending'}</span>}
        </NavLink>)}
    </nav>;
  }
  function section(items,label,testId){
    if(!items.some(([, , ,permission])=>can(permission)))return null;
    return <section className="mt-3 border-t border-white/15 pt-3" data-testid={testId}>
      <div className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[.11em] text-[#edbfc3]">{label}</div>
      {links(items,label)}
    </section>;
  }
  const groupToggle=(expanded,setExpanded,name)=><button type="button"
    aria-expanded={expanded} aria-label={name}
    onClick={()=>setExpanded(value=>!value)}
    className="shrink-0 rounded-md p-2 text-white hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white">
    {expanded?<ChevronDown size={15} aria-hidden="true"/>:<ChevronRight size={15} aria-hidden="true"/>}
  </button>;
  // Compact rail keeps every permission-allowed destination accessible by
  // icon and keyboard, without removing the existing expanded navigation.
  function compactLinks(items,label){
    const available=items.filter(([, , ,permission])=>can(permission));
    if(!available.length)return null;
    return <nav aria-label={label} className="flex flex-col gap-1 border-b border-white/15 py-2 last:border-b-0">
      {available.map(([path,title,Icon])=><NavLink key={path} to={path}
        end={path==='/'||path==='/management'||path==='/administration'}
        title={title} aria-label={title}
        className={({isActive})=>'grid h-10 w-10 place-items-center rounded-lg transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-white '+
          (isActive?'bg-white/20 text-white':'text-[#f4e7e5] hover:bg-white/10 hover:text-white')}>
        <Icon size={20} aria-hidden="true"/>
      </NavLink>)}
    </nav>;
  }
  if(collapsed)return <>
    <NavLink to="/smart-radar" aria-label="BAWASLU workspace home"
      className="grid h-[72px] shrink-0 place-items-center border-b border-white/15 hover:bg-white/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white">
      <img src="/bawaslu-emblem.svg" alt="BAWASLU emblem" className="h-10 w-10 object-contain"/>
    </NavLink>
    <div data-testid="compact-workspace-navigation" className="intel-sidebar-scroll flex-1 min-h-0 overflow-y-auto px-3 py-3">
      {compactLinks(command,'Command Centre')}
      {compactLinks(commandDomains,language==='id'?'Domain intelijen':'Intelligence domains')}
      {compactLinks(monitoringParent,language==='id'?'Pemantauan':'Monitoring')}
      {compactLinks(monitoring,language==='id'?'Pemantauan':'Listening')}
      {compactLinks(operations,language==='id'?'Operasi':'Operations')}
      {compactLinks([...resources,...feedback],language==='id'?'Sumber daya':'Resources')}
      {compactLinks(admin,language==='id'?'Administrasi':'Administration')}
    </div>
    <div className="grid min-h-[62px] shrink-0 place-items-center border-t border-white/15"
      title={user?.full_name||user?.email||t('authorized_user')}>
      <div aria-hidden="true" className="grid h-9 w-9 place-items-center rounded-full bg-white/15 text-xs font-semibold text-white">
        {(user?.full_name||user?.email||t('authorized_user')).trim().split(/\s+/).slice(0,2).map(word=>word.charAt(0).toUpperCase()).join('')}
      </div>
    </div>
  </>;
  return <>
    <NavLink to="/smart-radar" aria-label="BAWASLU workspace home"
      className="flex shrink-0 items-center gap-3 border-b border-white/15 px-5 h-[72px] hover:bg-white/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white">
      <img src="/bawaslu-emblem.svg" alt="BAWASLU emblem" className="h-10 w-10 shrink-0 object-contain"/>
      <div><div className="font-bold text-[15px] leading-tight tracking-wide">BAWASLU</div>
        <div className="text-[10px] uppercase tracking-[.19em] text-[#f1d9d6]">Intelligence Platform</div></div>
    </NavLink>
    <div data-i18n-exempt="true" className="intel-sidebar-scroll flex-1 min-h-0 overflow-y-auto px-3 py-3">
      <div className="px-3 pb-1.5 text-[10px] font-bold uppercase tracking-[.11em] text-[#edbfc3]"
        data-testid="unified-workspace-navigation">{language==='id'?'INTELIJEN':'INTELLIGENCE'}</div>
      {can('view_intelligence')&&<div data-testid="command-centre-navigation">
        <div className="flex items-center gap-1">
          <div className="min-w-0 flex-1">{links(command,'Command Centre')}</div>
          {groupToggle(commandOpen,setCommandOpen,language==='id'?'Bagian pusat komando':'Command Centre sections')}
        </div>
        <div hidden={!commandOpen} className="ml-5 mb-1 border-l border-white/20 pl-2">
          {links(commandDomains,language==='id'?'Domain intelijen':'Intelligence domains',{nested:true})}
        </div>
      </div>}
      {can('view_intelligence')&&<div className="mt-1" data-testid="monitoring-navigation">
        <div className="flex items-center gap-1">
          <div className="min-w-0 flex-1">{links(monitoringParent,'Monitoring overview')}</div>
          {groupToggle(monitoringOpen,setMonitoringOpen,language==='id'?'Bagian pemantauan':'Monitoring sections')}
        </div>
        <div hidden={!monitoringOpen} className="ml-5 mb-1 border-l border-white/20 pl-2">
          {links(monitoring,language==='id'?'Pemantauan':'Monitoring',{nested:true})}
        </div>
      </div>}
      {section(operations,language==='id'?'OPERASI':'OPERATIONS','operations-navigation')}
      {section([...resources,...feedback],language==='id'?'SUMBER DAYA':'RESOURCES','resources-navigation')}
      {section(admin,language==='id'?'ADMINISTRASI':'ADMINISTRATION','administration-navigation')}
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
