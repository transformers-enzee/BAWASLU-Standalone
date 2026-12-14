import {useEffect,useRef} from 'react';
import Dev1SavedAssessmentWorkbench from '@/components/intel/Dev1SavedAssessmentWorkbench';
export default function ManualAssessmentDialog({onClose,...props}){
 const ref=useRef(null);
 useEffect(()=>{const dialog=ref.current;if(dialog&&!dialog.open)dialog.showModal();return()=>{if(dialog?.open)dialog.close()}},[]);
 return <dialog ref={ref} onCancel={e=>{e.preventDefault();onClose()}} aria-label="Run AI Assessment" className="w-[min(94vw,760px)] max-h-[88vh] overflow-auto rounded-xl p-4 m-auto shadow-xl backdrop:bg-black/40">
  <div className="flex justify-between items-center gap-2 mb-3"><h2 className="text-lg font-bold">Run AI Assessment</h2><button type="button" className="intel-ghost" onClick={onClose}>Close</button></div>
  <Dev1SavedAssessmentWorkbench {...props}/>
 </dialog>;
}
