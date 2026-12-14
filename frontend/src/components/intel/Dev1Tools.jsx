import {useOutletContext,useSearchParams} from 'react-router-dom';
import {canUseDev1Tools,showDev1Tools} from '@/lib/dev1Tools.mjs';
export function useDev1Tools(){
 const {access}=useOutletContext()||{};
 const [params,setParams]=useSearchParams();
 const demo=Boolean(window.__BAWASLU_DEMO_REPLICA__);
 const allowed=canUseDev1Tools(access,{demo}),enabled=showDev1Tools(access,params,{demo});
 function toggle(){const next=new URLSearchParams(params);if(enabled)next.delete('dev1_qa');else next.set('dev1_qa','1');setParams(next,{replace:true});}
 return {allowed,enabled,toggle};
}
export function Dev1ToolsToggle({tools}){
 if(!tools.allowed)return null;
 return <div className="flex items-center justify-end gap-2 text-xs"><button type="button" className="intel-ghost" aria-pressed={tools.enabled} onClick={tools.toggle}>{tools.enabled?'Hide developer tools':'Show developer tools'}</button>{tools.enabled&&<span className="text-amber-800">Developer tools enabled · existing permissions and safeguards apply</span>}</div>;
}
