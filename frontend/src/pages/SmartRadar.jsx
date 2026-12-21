import {useEffect,useRef} from 'react';
import {useLocation,useOutletContext} from 'react-router-dom';
import ManagementBriefings from '@/components/intel/ManagementBriefings';
import SmartRadarViolationIntelligence from '@/components/intel/SmartRadarViolationIntelligence';
import CommandCentreBlueprint from '@/components/intel/CommandCentreBlueprint';
import CommandCentreFramework from '@/components/intel/CommandCentreFramework';
import CommandCentreLanding from '@/components/intel/CommandCentreLanding';
import {useLanguage} from '@/lib/LanguageContext';

// Command Centre opens the supplied BAWASLU HTML-derived mosaic directly.
// Historical subviews remain available by explicit deep link, without a
// second navigation bar competing with the primary Command Centre sidebar.
export default function SmartRadar(){
 const {language}=useLanguage();
 const {access}=useOutletContext();
 const {search,pathname}=useLocation();
 const frameRef=useRef(null);
 const demo=Boolean(window.__BAWASLU_DEMO_REPLICA__);
 const view=window.__BAWASLU_LIVE_DEMO__?'overview':new URLSearchParams(search).get('view')||'overview';
 const mosaic=!demo&&!['framework','actions','reports','blueprint'].includes(view);
 const sendLocale=()=>frameRef.current?.contentWindow?.postMessage(
  {type:'BAWASLU_UI_LANGUAGE',language},window.location.origin);
 useEffect(()=>{sendLocale()},[language]);
 return <section aria-label="Command Centre" className={mosaic?"h-full w-full bg-[#f7f5f2]":"-mx-5 -my-5 md:-mx-9 md:-my-9 bg-[#f7f5f2]"}>
  {demo?<iframe ref={frameRef} onLoad={sendLocale} title="BAWASLU Command Centre" src="/demo/smart-radar.html?build=130.0"
    className="block w-full border-0 bg-[#f7f5f2]" style={{height:'calc(100vh - 76px)',minHeight:640}}/>:
   view==='framework'?<CommandCentreFramework access={access}/>:
   view==='actions'?<SmartRadarViolationIntelligence access={access}/>:
   view==='reports'?<ManagementBriefings/>:
   view==='blueprint'?<CommandCentreBlueprint access={access}/>:
   <CommandCentreLanding access={access}/>}
 </section>;
}
