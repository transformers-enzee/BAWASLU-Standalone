import {useEffect,useRef} from 'react';
import {useLanguage} from '@/lib/LanguageContext';

// Original approved SmartRadar V6.2 is retained as an isolated legacy view.
// The parent Shell and AccessGate protect this route; the embedded dashboard
// uses its existing same-origin, authorised API calls. No backend changes.
export default function SmartRadarLegacy(){
  const {language}=useLanguage();
  const frame=useRef(null);
  const sendLanguage=()=>frame.current?.contentWindow?.postMessage(
    {type:'BAWASLU_UI_LANGUAGE',language},window.location.origin);
  useEffect(()=>{sendLanguage()},[language]);
  return <section aria-label="Command Centre (Old)" className="-mx-5 -my-5 md:-mx-9 md:-my-9 bg-[#faf9f8]">
    <iframe ref={frame} title="BAWASLU Command Centre — Original V6.2"
      src="/ui-freeze/smart-radar-v6_2.html?build=128.4"
      onLoad={sendLanguage} className="block w-full border-0 bg-[#faf9f8]"
      style={{height:'calc(100vh - 76px)',minHeight:640}}/>
  </section>;
}
