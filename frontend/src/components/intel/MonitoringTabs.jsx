import { Link } from 'react-router-dom';
import {FolderSearch,UsersRound,ArrowRight,CheckCircle2} from 'lucide-react';

const workspaces=[
 ['projects','Projects','/social-listening',FolderSearch,'Monitor topics & issues','Standard keyword and Boolean searches'],
 ['watchlist','Watchlist','/watchlist',UsersRound,'Monitor candidates & public figures','Candidate listening and registered account tracking'],
];
export default function MonitoringTabs({active}){
 return <nav aria-label="Social Listening workspaces" data-officer-v18-workspaces className="grid grid-cols-1 gap-3 sm:grid-cols-2">
  {workspaces.map(([key,label,url,Icon,purpose,detail])=>{
   const selected=active===key;
   return <Link key={key} to={url} aria-label={label} aria-current={selected?'page':undefined}
    className={'group flex min-h-[112px] items-start gap-3 rounded-xl border-2 p-4 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a52a2f] '+(selected?'border-[#a52a2f] bg-[#fff5f4] text-[#7d2028]':'border-[#dce5ed] bg-white text-[#152c47] hover:border-[#a52a2f] hover:bg-[#fffafa]')}>
    <span className={'flex h-11 w-11 shrink-0 items-center justify-center rounded-lg '+(selected?'bg-[#a52a2f] text-white':'bg-[#eef3f7] text-[#41657f]')}><Icon size={23} aria-hidden="true"/></span>
    <span className="min-w-0 flex-1"><span className="flex flex-wrap items-center gap-x-2 gap-y-1"><strong className="text-lg">{label}</strong>{selected&&<span className="inline-flex items-center gap-1 text-xs font-semibold"><CheckCircle2 size={14} aria-hidden="true"/> Current workspace</span>}</span><span className="mt-1 block text-sm font-medium text-[#19324a]">{purpose}</span><span className="mt-1 block text-xs text-[#526d83]">{detail}</span></span>
    {!selected&&<ArrowRight size={18} aria-hidden="true" className="mt-1 shrink-0 text-[#a52a2f]"/>}
   </Link>
  })}
 </nav>
}
