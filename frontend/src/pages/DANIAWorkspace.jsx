import {useEffect,useRef,useState} from 'react';
import {useLocation,useOutletContext} from 'react-router-dom';
import {BookOpen,Sparkles} from 'lucide-react';
import DANIAAssistant from './DANIAAssistant.jsx';
import DANIAKnowledgeDepository from './DANIAKnowledgeDepository.jsx';
import DANIAUnifiedResearch from '../components/dania/DANIAUnifiedResearch.jsx';
import '../components/dania/workspace-tabs.css';

const tabs=[{id:'chat',label:'GENERAL ASSISTANT (WORLDWIDE)',Icon:Sparkles},{id:'knowledge',label:'KNOWLEDGE DEPOSITORY',Icon:BookOpen}];
export default function DANIAWorkspace({workspace='OPERATIONAL',knowledgeEnabled=false}){
 const {search}=useLocation();
 const {access}=useOutletContext()||{};
 const query=new URLSearchParams(search);
 const [selected,setSelected]=useState(()=>query.get('panel')==='knowledge'?'knowledge':'chat');
 const [visited,setVisited]=useState(()=>query.get('panel')==='knowledge');
 const refs=useRef({});
 const [unified,setUnified]=useState(false),[unifiedQuestion,setUnifiedQuestion]=useState('');
 const leader=['National Administrator','National Leadership','Provincial Administrator'].includes(access?.role);
 const allowed=access?.status==='Active'&&access?.permissions?.view_intelligence===true&&(workspace!=='MANAGEMENT'||leader)&&!query.get('share')&&!new URLSearchParams(window.location.search).get('share');
 useEffect(()=>{if(new URLSearchParams(search).get('panel')==='knowledge'){setSelected('knowledge');setVisited(true)}},[search]);
 function openUnified(question=''){setUnifiedQuestion(question);setUnified(true)}
 function closeUnified(){setUnified(false);setUnifiedQuestion('')}
 function select(id){setSelected(id);if(id==='knowledge'){setVisited(true);closeUnified()}}
 function keydown(e,id){
  const i=tabs.findIndex(t=>t.id===id);let next;
  if(e.key==='ArrowRight')next=tabs[(i+1)%tabs.length].id;
  else if(e.key==='ArrowLeft')next=tabs[(i+tabs.length-1)%tabs.length].id;
  else if(e.key==='Home')next=tabs[0].id;
  else if(e.key==='End')next=tabs[tabs.length-1].id;
  else return;
  e.preventDefault();select(next);refs.current[next]?.focus();
 }
 // Keep feature navigation visible to authorized officers even when repository setup is incomplete.
 // Never mount the repository or issue document requests while its server flag is disabled.
 // Existing assistant remains mounted; no chat or document context is shared.
 const active=allowed?selected:'chat';
 return <div className={allowed?'dania-integrated-workspace':''}>
  {allowed&&<div key="tabs" role="tablist" aria-label="DANIA AI features" className="dania-feature-tabs" data-i18n-exempt="true">
   {tabs.map(({id,label,Icon})=><button key={id} type="button" ref={el=>{refs.current[id]=el}} id={'dania-feature-tab-'+id} role="tab" aria-selected={active===id} aria-controls={'dania-feature-panel-'+id} tabIndex={active===id?0:-1} onClick={()=>select(id)} onKeyDown={e=>keydown(e,id)}><Icon size={16}/>{label}</button>)}
  </div>}
  <div key="chat" id="dania-feature-panel-chat" role={allowed?'tabpanel':undefined} aria-labelledby={allowed?'dania-feature-tab-chat':undefined} hidden={active!=='chat'}>{allowed&&knowledgeEnabled&&!unified&&<div className="flex w-full justify-center"><button type="button" className="mb-3 inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-[#173950]" onClick={()=>openUnified()}><Sparkles size={16}/> Unified Intelligence — Auto / select sources</button></div>}
   <div hidden={unified&&allowed&&knowledgeEnabled}><DANIAAssistant workspace={workspace} onUnifiedQuestion={allowed&&knowledgeEnabled?openUnified:undefined}/></div>
   {unified&&allowed&&knowledgeEnabled&&<DANIAUnifiedResearch active={active==='chat'} defaultMode="AUTO" initialQuestion={unifiedQuestion} onClose={closeUnified}/>}</div>
  {allowed&&<div key="knowledge" id="dania-feature-panel-knowledge" role="tabpanel" aria-labelledby="dania-feature-tab-knowledge" hidden={active!=='knowledge'}>{knowledgeEnabled ? (visited&&<DANIAKnowledgeDepository active={active==='knowledge'}/>) : <section className="dania-knowledge-unavailable" aria-label="Knowledge Depository setup"><BookOpen size={26}/><div><h2>Knowledge Depository</h2><p>Institutional document access is not enabled in this environment.</p><p>Ask your administrator to verify the independent document database setup and enable Knowledge Depository. Until then, no institutional document retrieval or AI processing is performed.</p><button type="button" onClick={()=>select('chat')}>Return to General Assistant</button></div></section>}</div>}
 </div>;
}
