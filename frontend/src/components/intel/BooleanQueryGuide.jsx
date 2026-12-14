import {useState} from 'react';
import {buildProjectExpression} from '@/lib/projectSearchGuide.mjs';

export default function BooleanQueryGuide({onApply,currentExpression}){
 const [values,setValues]=useState({required:'',alternatives:'',excluded:''});
 const [message,setMessage]=useState('');
 const [error,setError]=useState('');
 let generated='',problem='';
 try{generated=buildProjectExpression(values)}catch(e){problem=e.message}
 function apply(){
  setMessage('');setError('');
  try{
   const expression=buildProjectExpression(values);
   if(currentExpression.trim()&&currentExpression!==expression&&!window.confirm('Replace the current Boolean expression with the generated one?'))return;
   onApply(expression);setMessage('Expression inserted. You can edit it directly below.');
  }catch(e){setError(e.message)}
 }
 return <details className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-3">
  <summary className="cursor-pointer font-medium text-sm">Help me build a Boolean expression (optional)</summary>
  <p className="text-xs text-slate-600">Enter words or phrases separated by commas. Nothing is collected until you confirm a search.</p>
  {[['required','Must contain all (AND)','e.g. politik uang'],['alternatives','Must contain at least one (OR)','e.g. Bandung, Jawa Barat'],['excluded','Must not contain (NOT)','e.g. iklan']].map(([key,label,placeholder])=><label key={key} className="block text-sm font-medium">{label}<input className="intel-input mt-1 w-full" value={values[key]} placeholder={placeholder} onChange={e=>{setValues(v=>({...v,[key]:e.target.value}));setMessage('');setError('')}}/></label>)}
  <p className="text-xs font-semibold">Generated expression</p><pre className="whitespace-pre-wrap break-words rounded border bg-white p-2 text-xs" aria-live="polite">{generated||problem}</pre>
  <button type="button" className="intel-ghost" disabled={!generated} onClick={apply}>Use this expression</button>
  {message&&<p role="status" className="text-xs text-teal-800">{message}</p>}{error&&<p role="alert" className="text-xs text-red-700">{error}</p>}
 </details>
}
