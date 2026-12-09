import {useState} from 'react';
import {Link} from 'react-router-dom';
import {FolderSearch,ContactRound,ArrowRight,CircleHelp} from 'lucide-react';

export default function MonitoringGuide({onCreateProject,onAddPerson,canManage=true}){
 const key='bawaslu-monitoring-guide-dismissed-v1';
 const [hidden,setHidden]=useState(()=>{try{return localStorage.getItem(key)==='1'}catch{return false}});
 function toggle(value){setHidden(value);try{localStorage.setItem(key,value?'1':'0')}catch{}}
 if(hidden)return <button type="button" className="inline-flex items-center gap-2 text-sm text-[#526d83] underline" onClick={()=>toggle(false)}><CircleHelp size={16}/> How to use Social Listening</button>;
 return <section aria-label="Getting started with Social Listening" className="rounded-xl border border-[#dce5ed] bg-white p-4 sm:p-5 space-y-3">
  <div className="flex flex-wrap justify-between items-start gap-2"><div><h2 className="text-lg font-semibold text-[#152c47]">What would you like to monitor?</h2><p className="text-sm text-[#60768c]">Choose what you want to learn. You can use either workspace independently.</p></div><button type="button" className="text-xs text-[#60768c] underline" onClick={()=>toggle(true)}>Hide guide</button></div>
  <div className="grid gap-3 md:grid-cols-2">
   <article className="rounded-xl border border-[#dce5ed] p-4 space-y-2"><FolderSearch className="text-[#527895]" size={25}/><h3 className="font-semibold">Monitor a topic <span className="text-xs font-normal text-[#60768c]">· Projects</span></h3><p className="text-sm text-[#526d83]">Find public conversations about an issue, company or organization. See collected posts, sentiment and conversation trends.</p><p className="text-xs text-[#60768c]">Examples: Apple, NVIDIA, BAWASLU, politik uang.</p>{onCreateProject?<button type="button" className="intel-button inline-flex gap-2 items-center" onClick={onCreateProject}>Create a project <ArrowRight size={16}/></button>:<Link className="intel-ghost inline-flex items-center gap-2" to="/social-listening">Open Projects <ArrowRight size={16}/></Link>}</article>
   <article className="rounded-xl border border-[#dce5ed] p-4 space-y-2"><ContactRound className="text-[#527895]" size={25}/><h3 className="font-semibold">Track an individual <span className="text-xs font-normal text-[#60768c]">· Watchlist</span></h3><p className="text-sm text-[#526d83]">Follow registered public profiles, set up Candidate Listening, and browse saved mentions across authorized Projects without new collection charges.</p><p className="text-xs text-[#60768c]">Examples: candidates and public officials.</p>{onAddPerson&&canManage?<button type="button" className="intel-button inline-flex items-center gap-2" onClick={onAddPerson}>Add to Watchlist <ArrowRight size={16}/></button>:<Link className="intel-ghost inline-flex items-center gap-2" to="/watchlist">Open Watchlist <ArrowRight size={16}/></Link>}</article>
  </div>
  <p className="text-xs text-[#60768c]">Opening saved data does not start a new collection. New searches may require provider credits and confirmation.</p>
 </section>
}
