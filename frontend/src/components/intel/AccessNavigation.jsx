import {NavLink} from 'react-router-dom';
import {Home as HomeIcon,LayoutDashboard,Inbox,Database,BadgeCheck,Settings,Sparkles,Radio,BookOpen} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import {useAuth} from '@/lib/AuthContext';

// One officer navigation for all roles. Management vs Operational capabilities
// remain role-aware in the destination route; they are not duplicate menus.
// Deprecated assistants retain bookmarked routes, but are no longer advertised.
export default function AccessNavigation({access,user,build}){
  const {t,language}=useLanguage();
  const {appPublicSettings}=useAuth();
  const daniaEnabled=appPublicSettings?.public_settings?.dania_enabled===true;
  const leadership=['National Administrator','National Leadership','Provincial Administrator'].includes(access?.role);
  const can=(key)=>access?.permissions?.[key]===true;
  const common=[
    [leadership?'/management':'/',t('home'),HomeIcon,'view_intelligence'],
    ['/smart-radar',language==='id'?'Pusat Komando':'Command Centre',LayoutDashboard,'view_intelligence'],
    ['/command-center',language==='id'?'Pusat Komando (Lama)':'Command Centre (Old)',LayoutDashboard,'view_intelligence'],
    ['/social-listening',t('social_listening'),Radio,'view_intelligence'],
  ];
  const operations=[
    ['/inbox',language==='id'?'Tinjauan Petugas':'Human Review',Inbox,'view_intelligence'],
  ];
  const resources=[
    [leadership?'/management/ai-5':'/ai-5','AI-5 Assistant',Sparkles,'view_intelligence'],
    ...(daniaEnabled ? [[leadership?'/management/dania-ai':'/dania-ai','DANIA AI',Sparkles,'view_intelligence']] : []),
  ];
  const admin=[
    ['/sources',t('data_sources'),Database,'administration'],
    ['/validation',t('validation'),BadgeCheck,'human_validation'],
    ['/administration',access?.permissions?.manage_users===true?(language==='id'?'Kelola Pengguna':'Manage Users'):t('administration'),Settings,'administration'],
    ['/administration/reference-registry',language==='id'?'Registri Referensi':'Reference Registry',BookOpen,'administration'],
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
