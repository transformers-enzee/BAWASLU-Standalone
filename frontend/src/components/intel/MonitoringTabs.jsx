import { Link } from 'react-router-dom';
import {Target,UsersRound,ChevronRight} from 'lucide-react';

const workspaces=[
 ['projects','Projects','/social-listening',Target,'Topic & keyword monitoring'],
 ['watchlist','Watchlist','/watchlist',UsersRound,'Candidate profiles & public posts'],
];
export default function MonitoringTabs({active}){
 return <nav aria-label="Social Listening workspaces" data-officer-v18-workspaces className="grid grid-cols-1 gap-3 sm:grid-cols-2">
  {workspaces.map(([key,label,url,Icon,description])=>{
   const selected=active===key;
   return <Link key={key} to={url} aria-label={label} aria-current={selected?'page':undefined}
    className={'v18-workspace-link group flex min-h-[86px] items-center gap-3 rounded-xl border p-4 transition-colors '+(selected?'border-[#a52a2f] bg-[#fff5f4] text-[#7d2028]':'border-[#dce5ed] bg-white text-[#152c47] hover:border-[#a52a2f] hover:bg-[#fffafa]')}>
    <span className={'v18-workspace-icon flex h-11 w-11 shrink-0 items-center justify-center rounded-lg '+(selected?'bg-[#861f2a] text-white':'bg-[#eef0f1] text-[#56636e]')}><Icon size={22} aria-hidden="true"/></span>
    <span className="v18-workspace-copy min-w-0 flex-1"><strong className="block text-lg">{label}</strong><span className="mt-0.5 block text-sm">{description}</span></span>
    <ChevronRight size={18} aria-hidden="true" className="shrink-0"/>
   </Link>
  })}
 </nav>
}
