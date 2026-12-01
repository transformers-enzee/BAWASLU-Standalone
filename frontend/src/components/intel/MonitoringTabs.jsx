import { Link } from 'react-router-dom';
export default function MonitoringTabs({active}){
 return <nav aria-label="Social Listening workspaces" className="flex gap-2 border-b border-[#dce5ed] pb-2">
  {[['projects','Projects','/social-listening'],['watchlist','Watchlist','/watchlist']].map(([key,label,url])=>
   <Link key={key} to={url} aria-current={active===key?'page':undefined}
    className={'rounded-lg px-5 py-3 font-semibold text-sm '+(active===key?'bg-[#a52a2f] text-white':'bg-white text-[#152c47] border border-[#dce5ed]')}>{label}</Link>)}
 </nav>
}
