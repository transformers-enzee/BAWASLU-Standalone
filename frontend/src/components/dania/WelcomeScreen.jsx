import {Sparkles,Globe2,FileText,Search,BriefcaseBusiness} from 'lucide-react';
const SHORTCUTS=[
 {icon:Globe2,label:'Research a topic',description:'Explore a question with public evidence.',prompt:'Explain the latest research on urban heat islands and cite reliable sources.'},
 {icon:FileText,label:'Analyze a document',description:'Upload a document first, then examine its content.',prompt:'Summarise my attached document and identify its main uncertainties.'},
 {icon:Search,label:'Examine evidence',description:'Challenge a claim or identify missing evidence.',prompt:'Challenge the assumption that social media represents public opinion and explain what evidence would support or refute it.'},
 {icon:BriefcaseBusiness,label:'Draft a document',description:'Create a working draft for human review.',prompt:'Draft a concise internal memo template for reporting verified findings, uncertainties and recommended next steps.'},
];
export default function WelcomeScreen({onChoose,disabled}){
 return <section data-testid="dania-welcome" className="mx-auto flex w-full max-w-2xl flex-col items-center px-2 py-6 text-center">
  <span className="rounded-2xl bg-[#e9eff5] p-3 text-[#173950]"><Sparkles size={27}/></span>
  <h2 className="mt-4 text-2xl font-bold tracking-tight text-[#173950] sm:text-3xl">How can I help you today?</h2>
  <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-600">Research, analyze evidence and create useful working documents. Start with a question or choose an example below.</p>
  <div className="mt-6 grid w-full gap-3 text-left sm:grid-cols-2">
   {SHORTCUTS.map(({icon:Icon,label,description,prompt})=><button key={label} type="button" disabled={disabled} onClick={()=>onChoose(prompt)} className="rounded-xl border border-slate-200 bg-white p-3 text-left transition hover:border-[#173950] hover:bg-slate-50 disabled:opacity-50">
    <Icon size={20} className="mb-2 text-[#173950]"/><strong className="block text-sm text-slate-900">{label}</strong><span className="mt-1 block text-xs leading-relaxed text-slate-600">{description}</span>
   </button>)}
  </div>
 </section>;
}
