import {useEffect,useRef,useState,useId} from 'react';
import {CheckCircle2,Clock3,X,ChevronDown,ChevronRight} from 'lucide-react';
import {Popover,PopoverAnchor,PopoverContent} from '@/components/ui/popover';
import {TOPICS,topicLabel,fmt} from '@/lib/bawasluFeedback.mjs';
import {cardTargetProgress,isActionResolved,priorityActionStatusLabels} from '@/lib/reputationPriorityActions.mjs';

const topicKeys=Object.keys(TOPICS).filter(k=>!['pending','unclassified'].includes(k));
function Bar({row}){
 return <span className="rep-inline-track" aria-hidden="true"><i style={{width:row.total?row.resolved/row.total*100+'%':'0%'}} className="rep-inline-resolved"/><i style={{width:row.total?row.outstanding/row.total*100+'%':'0%'}} className="rep-inline-outstanding"/></span>;
}
export function TopicBreakdown({overall,language,onOpen,onClose}){
 const T=(en,id)=>language==='id'?id:en;
 return <div data-testid="priority-action-topic-breakdown">
  <div className="rep-breakdown-head"><div><h4>{T('Topics addressed','Topik yang ditangani')}</h4><p>{fmt(overall.total,language)} {T('related actions','tindakan terkait')}</p></div><button type="button" onClick={onClose} className="rep-breakdown-close" aria-label={T('Close breakdown','Tutup rincian')}><X size={16}/></button></div>
  {overall.rows.length>0?<><div className="rep-breakdown-columns"><span>{T('Topic','Topik')}</span><span className="rep-breakdown-r">{T('Resolved','Selesai')}</span><span className="rep-breakdown-u">{T('Unresolved','Belum selesai')}</span></div>
  <div className="rep-breakdown-list">
   {overall.rows.map(r=><div key={r.key} className="rep-breakdown-row" data-breakdown-topic={r.key} data-total={r.total} data-resolved={r.resolved} data-unresolved={r.outstanding}>
     <button className="rep-breakdown-topic" type="button" onClick={e=>onOpen(e,'topic',r.key,'all')} title={T('View actions for this topic','Lihat tindakan untuk topik ini')}><span className="rep-breakdown-topic-label">{topicLabel(r.key,language)}</span><Bar row={r}/></button>
     <button type="button" className="rep-breakdown-count rep-breakdown-r" aria-label={topicLabel(r.key,language)+' · '+r.resolved+' '+T('resolved','selesai')} onClick={e=>onOpen(e,'topic',r.key,'resolved')}>{fmt(r.resolved,language)}</button>
     <button type="button" className="rep-breakdown-count rep-breakdown-u" aria-label={topicLabel(r.key,language)+' · '+r.outstanding+' '+T('unresolved','belum selesai')} onClick={e=>onOpen(e,'topic',r.key,'unresolved')}>{fmt(r.outstanding,language)}</button>
   </div>)}
  </div></>:<div className="rep-action-empty">{T('No tracked actions for this priority.','Tidak ada tindakan tercatat untuk prioritas ini.')}</div>}
  {overall.rows.length>1&&<button type="button" className="rep-breakdown-related" onClick={e=>onOpen(e,'overall',null,'all')}><span>{T('View all related actions','Lihat semua tindakan terkait')}</span><ChevronRight size={15}/></button>}
  <div className="rep-breakdown-foot">{overall.overlap?T('An action may address more than one topic and is counted once overall.','Satu tindakan dapat menangani lebih dari satu topik dan dihitung sekali dalam total.'):T('Only linked topics are shown.','Hanya topik terkait ditampilkan.')}</div>
 </div>;
}
export default function ReputationPriorityProgress({card,actions,evidence,language}){
 const T=(en,id)=>language==='id'?id:en;
 const topic=card.topic_key,overall=cardTargetProgress(card,actions,topicKeys);
 const sourceTopics=[...new Set((card.evidence_ids||[]).flatMap(id=>Object.keys(evidence?.[id]?.institutional_topics||{})))].filter(k=>topicKeys.includes(k));
 const [detail,setDetail]=useState(null),[expanded,setExpanded]=useState(false),[pinned,setPinned]=useState(false);
 const dialog=useRef(null),trigger=useRef(null),closeTimer=useRef(null),titleId=useId(),popupId=useId();
 const active=detail?.kind==='overall'?overall:overall?.rows.find(r=>r.key===detail?.key);
 const bucket=detail?.bucket;
 const filtered=(active?.actions||[]).filter(a=>bucket==='all'||(bucket==='resolved'&&isActionResolved(a))||(bucket==='unresolved'&&!isActionResolved(a)));
 const title=bucket==='resolved'?T('Resolved actions','Tindakan selesai'):bucket==='unresolved'?T('Unresolved actions','Tindakan belum selesai'):T('Priority actions','Tindakan prioritas');
 const detailLabel=detail?.kind==='overall'?T('Related actions','Tindakan terkait'):topicLabel(detail?.key||'',language);
 const signature=JSON.stringify([topic,card.topic_keys,card.evidence_ids,overall?.actions.map(a=>[a.id,a.status,a.topic_keys])]);
 const cancelClose=()=>{if(closeTimer.current!==null){clearTimeout(closeTimer.current);closeTimer.current=null}};
 const closeBreakdown=()=>{cancelClose();setPinned(false);setExpanded(false)};
 const closeDetail=()=>{setDetail(null);if(dialog.current?.open)dialog.current.close();trigger.current?.focus()};
 useEffect(()=>{setDetail(null);closeBreakdown();if(dialog.current?.open)dialog.current.close()},[signature]);
 useEffect(()=>()=>cancelClose(),[]);
 useEffect(()=>{if(detail&&dialog.current&&!dialog.current.open)dialog.current.showModal()},[detail]);
 const hoverIn=e=>{if(e.pointerType==='touch'||detail)return;cancelClose();setExpanded(true)};
 const hoverOut=e=>{if(e.pointerType==='touch'||pinned)return;cancelClose();closeTimer.current=setTimeout(()=>setExpanded(false),180)};
 const toggle=e=>{cancelClose();if(pinned){closeBreakdown()}else {setPinned(true);setExpanded(true);if(e.detail===0)requestAnimationFrame(()=>document.getElementById(popupId)?.querySelector('button')?.focus())}};
 const open=(e,kind,key,bucket)=>{closeBreakdown();setDetail({kind,key,bucket})};
 return <div className="rep-inline-progress rep-card-hover" data-testid="inline-priority-action-progress" data-action-topic={topic} data-resolved={overall?.resolved} data-outstanding={overall?.outstanding}>
  <Popover open={expanded} onOpenChange={open=>{if(!open)closeBreakdown();else setExpanded(true)}}>
   <PopoverAnchor asChild>
    <button type="button" ref={trigger} className="rep-overall-trigger" data-action-scope="overall" data-total={overall?.total} data-resolved={overall?.resolved} data-unresolved={overall?.outstanding} aria-haspopup="dialog" aria-expanded={expanded} aria-controls={expanded?popupId:undefined} onPointerEnter={hoverIn} onPointerLeave={hoverOut} onClick={toggle}>
     <span className="rep-inline-target"><span className="rep-inline-target-name"><strong>{T('Overall action progress','Progres keseluruhan tindakan')}</strong></span><span className="rep-inline-total">{overall?fmt(overall.total,language)+' '+T('actions','tindakan'):T('Not linked','Belum terhubung')}<ChevronDown size={14} className={expanded?'rep-overall-chevron is-expanded':'rep-overall-chevron'}/></span></span>
     {overall?<Bar row={overall}/>:<span className="rep-inline-track rep-unavailable-track" aria-hidden="true"/>}
     <span className="rep-inline-counts"><span className="rep-inline-count rep-inline-count-resolved"><CheckCircle2 size={13}/><strong>{overall?fmt(overall.resolved,language):'—'}</strong> {T('Resolved','Selesai')}</span><span className="rep-inline-count rep-inline-count-outstanding"><Clock3 size={13}/><strong>{overall?fmt(overall.outstanding,language):'—'}</strong> {T('Unresolved','Belum selesai')}</span></span>
    </button>
   </PopoverAnchor>
   <PopoverContent id={popupId} side="bottom" align="start" sideOffset={5} collisionPadding={12} className="rep-breakdown-popover !p-0 !bg-white" onPointerEnter={hoverIn} onPointerLeave={hoverOut} onInteractOutside={e=>{if(trigger.current?.contains(e.target))e.preventDefault()}} onOpenAutoFocus={e=>e.preventDefault()} onCloseAutoFocus={e=>e.preventDefault()} onEscapeKeyDown={closeBreakdown} aria-label={T('Topics addressed','Topik yang ditangani')}>
    {overall?<TopicBreakdown overall={overall} language={language} onOpen={open} onClose={closeBreakdown}/>:<div>
     <div className="rep-breakdown-head"><div><h4>{T('Action progress unavailable','Progres tindakan tidak tersedia')}</h4><p>{T('This priority is not linked to Case Management.','Prioritas ini belum terhubung ke Manajemen Kasus.')}</p></div><button type="button" onClick={closeBreakdown} className="rep-breakdown-close" aria-label={T('Close','Tutup')}><X size={16}/></button></div>
     {!!sourceTopics.length&&<div className="rep-source-topics"><strong>{T('Source topics','Topik sumber')}</strong>{sourceTopics.map(k=><span key={k}>{topicLabel(k,language)}</span>)}<p>{T('Action targets and resolution status are not confirmed.','Target tindakan dan status penyelesaian belum terkonfirmasi.')}</p></div>}
    </div>}
   </PopoverContent>
  </Popover>
  <dialog ref={dialog} className="rep-action-dialog" onCancel={e=>{e.preventDefault();closeDetail()}} aria-labelledby={titleId}>
    <div className="rep-action-dialog-head"><div><div className="rep-detail-label">{T('Priority actions','Tindakan prioritas')}</div><h3 id={titleId}>{detailLabel}</h3><p>{title} · {filtered.length}</p></div><button type="button" className="rep-action-close" onClick={closeDetail} aria-label={T('Close','Tutup')}><X size={20}/></button></div>
    <div className="rep-action-dialog-body">{filtered.length?filtered.map(a=><article key={a.id} className="rep-action-item"><div className="rep-action-item-meta"><span>{a.id}{detail?.kind==='overall'?' · '+topicLabel(a.topic,language):''}</span><span className={'rep-action-status '+(isActionResolved(a)?'is-resolved':'is-outstanding')}>{priorityActionStatusLabels[a.status][language==='id'?1:0]}</span></div><h4>{a.title[language]}</h4><div className="rep-action-item-meta"><span>{T('Source date','Tanggal sumber')} · {a.source_date}</span><span>{a.case_id||T('No assignment yet','Belum ditugaskan')}</span></div></article>):<div className="rep-action-empty">{T('No actions in this category.','Tidak ada tindakan pada kategori ini.')}</div>}</div>
    <div className="rep-action-dialog-foot">{T('Resolved indicates a closed action, not a resolved topic.','Selesai berarti tindakan ditutup, bukan topik telah terselesaikan.')}</div>
  </dialog>
 </div>;
}
