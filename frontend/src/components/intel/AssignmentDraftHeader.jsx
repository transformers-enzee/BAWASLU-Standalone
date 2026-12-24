import {MapPin} from 'lucide-react';
import './intelligence-assignment-panel.css';

// This is shared by the Intelligence drawer and the stored Case Management draft.
export function DraftReference({reference,domain,badge,onDiscard,busy=false,discardLabel='Discard draft'}){
 return <div className="ia-ref-row">
  <div className="ia-ref">
   {reference&&<><strong className="ia-case-reference">{reference}</strong><span className="ia-ref-dot" aria-hidden="true">·</span></>}
   <span className="ia-domain">{domain}</span>
   {badge&&<span className={'ia-badge'+(badge.tone==='amber'?' ia-badge-returned':'')}><i/>{badge.label}</span>}
  </div>
  {onDiscard&&<button type="button" className="ia-discard" disabled={busy} onClick={onDiscard}>{discardLabel}</button>}
 </div>;
}
export function DraftSourceCard({priorityId,title,location,sourceLabel='Priority Action',unknownLocation='Location not established'}){
 return <section className="ia-source">
  <div className="ia-source-label">{sourceLabel}{priorityId?' · '+priorityId:''}</div>
  <strong>{title}</strong>
  <small><MapPin size={12} aria-hidden="true"/>{location||unknownLocation}</small>
 </section>;
}
