import {useEffect,useRef,useState,useId} from 'react';
import {CheckCircle2,Clock3,ChevronDown,X} from 'lucide-react';
import {Popover,PopoverAnchor,PopoverContent} from '@/components/ui/popover';
import {TOPICS,topicLabel,fmt} from '@/lib/bawasluFeedback.mjs';
import {expectedActionProjection} from '@/lib/reputationPriorityActions.mjs';

const topicKeys=Object.keys(TOPICS).filter(k=>!['pending','unclassified'].includes(k));

function ExpectedBar({row}){
 const valid=Number.isFinite(row?.total)&&row.total>0&&Number.isFinite(row.expected)&&row.expected>=0&&row.expected<=row.total;
 return <span className={'rep-inline-track'+(valid?'':' rep-unavailable-track')} aria-hidden="true">
  {valid&&<><i className="rep-inline-resolved" style={{width:(row.expected/row.total*100)+'%'}}/><i className="rep-inline-outstanding" style={{width:(row.remaining/row.total*100)+'%'}}/></>}
 </span>;
}

export default function ReputationPriorityProgress({card,evidence,language,landscape}){
 const coverage=expectedActionProjection(card,evidence,topicKeys,landscape);
 return <ExpectedActionCoverage card={card} coverage={coverage} language={language} topicName={key=>topicLabel(key,language)}/>;
}

export function ExpectedActionCoverage({card,coverage,language,topicName,issueTopic=false,candidateScope=false}){
 const T=(en,id)=>language==='id'?id:en;
 const [expanded,setExpanded]=useState(false),[pinned,setPinned]=useState(false);
 const trigger=useRef(null),closeTimer=useRef(null),popupId=useId();
 const signature=JSON.stringify([card.evidence_ids,coverage]);
 const cancelClose=()=>{if(closeTimer.current!==null){clearTimeout(closeTimer.current);closeTimer.current=null}};
 const close=()=>{cancelClose();setPinned(false);setExpanded(false)};
 useEffect(()=>{close()},[signature]);
 useEffect(()=>()=>cancelClose(),[]);
 const hoverIn=e=>{if(e.pointerType==='touch')return;cancelClose();setExpanded(true)};
 const hoverOut=e=>{if(e.pointerType==='touch'||pinned)return;cancelClose();closeTimer.current=setTimeout(()=>setExpanded(false),180)};
 const toggle=e=>{cancelClose();if(pinned){close()}else{setPinned(true);setExpanded(true);if(e.detail===0)requestAnimationFrame(()=>document.getElementById(popupId)?.querySelector('button')?.focus())}};
 return <div className="rep-inline-progress rep-card-hover" data-testid="expected-action-coverage" data-records={coverage?.records} data-topics={coverage?.topicCount} data-expected={coverage?.expected} data-remaining={coverage?.remaining??undefined}>
  <Popover open={expanded} onOpenChange={open=>{if(!open)close();else setExpanded(true)}}>
   <PopoverAnchor asChild>
    <button type="button" ref={trigger} className="rep-overall-trigger" aria-haspopup="dialog" aria-expanded={expanded} aria-controls={expanded?popupId:undefined} onPointerEnter={hoverIn} onPointerLeave={hoverOut} onClick={toggle}>
     <span className="rep-inline-target"><span className="rep-inline-target-name"><strong>{T('Expected action coverage','Cakupan tindakan yang diharapkan')}</strong></span><span className="rep-inline-total">{coverage?.total!=null?fmt(coverage.total,language)+' '+(candidateScope?T('candidate-related records','catatan terkait kandidat'):issueTopic?T('issue-topic records','catatan topik isu'):T('target-topic records','catatan topik sasaran')):coverage?.records>0?fmt(coverage.records,language)+' '+T('linked records','catatan terkait'):T('Coverage unavailable','Cakupan tidak tersedia')}<ChevronDown size={14} className={expanded?'rep-overall-chevron is-expanded':'rep-overall-chevron'}/></span></span>
     <ExpectedBar row={coverage}/>
     <span className="rep-inline-counts"><span className="rep-inline-count rep-inline-count-resolved"><CheckCircle2 size={13}/><strong>{fmt(coverage?.topicCount?coverage.expected:null,language)}</strong> {T('Expected to address','Diperkirakan ditangani')}</span><span className="rep-inline-count rep-inline-count-outstanding"><Clock3 size={13}/><strong>{fmt(coverage?.remaining,language)}</strong> {T('Remaining','Tersisa')}</span></span>
    </button>
   </PopoverAnchor>
   <PopoverContent id={popupId} side="bottom" align="start" sideOffset={5} collisionPadding={12} className="rep-breakdown-popover !p-0 !bg-white" onPointerEnter={hoverIn} onPointerLeave={hoverOut} onInteractOutside={e=>{if(trigger.current?.contains(e.target))e.preventDefault()}} onOpenAutoFocus={e=>e.preventDefault()} onCloseAutoFocus={e=>e.preventDefault()} onEscapeKeyDown={close} aria-label={T('Expected action coverage','Cakupan tindakan yang diharapkan')}>
    <div className="rep-breakdown-head"><div><h4>{candidateScope?T('Expected coverage by candidate','Perkiraan cakupan per kandidat'):issueTopic?T('Expected coverage by issue topic','Perkiraan cakupan per topik isu'):T('Expected coverage by topic','Perkiraan cakupan per topik')}</h4><p>{coverage?.records>0?fmt(coverage.records,language)+' '+T('linked evidence records','catatan bukti terkait'):T('No linked evidence available','Bukti terkait belum tersedia')}</p></div><button type="button" onClick={close} className="rep-breakdown-close" aria-label={T('Close','Tutup')}><X size={16}/></button></div>
    {coverage?.rows?.length>0?<><div className="rep-breakdown-columns"><span>{candidateScope?T('Candidate','Kandidat'):issueTopic?T('Issue topic','Topik isu'):T('Topic','Topik')}</span><span className="rep-breakdown-r">{T('Expected','Perkiraan')}</span><span className="rep-breakdown-u">{T('Remaining','Tersisa')}</span></div>
    <div className="rep-breakdown-list">{coverage.rows.map(row=><div key={row.key} data-breakdown-topic={row.key} className="rep-breakdown-row"><div className="rep-breakdown-topic"><span className="rep-breakdown-topic-label">{candidateScope?row.name:topicName(row.key)}</span><ExpectedBar row={row}/></div><span className="rep-breakdown-count rep-breakdown-r">{fmt(row.expected,language)}</span><span className="rep-breakdown-count rep-breakdown-u">{fmt(row.remaining,language)}</span></div>)}</div></>:<div className="rep-action-empty">{candidateScope?T('No cited records match the current candidate data.','Tidak ada catatan rujukan yang cocok dengan data kandidat saat ini.'):T('No identified topics in the cited evidence.','Belum ada topik teridentifikasi pada bukti yang dirujuk.')}</div>}
    <div className="rep-breakdown-foot">{candidateScope?T('Expected coverage uses cited posts within the current reporting scope for the candidates referenced by the action. Remaining posts are outside this action’s scope, not unresolved cases or verified violations.','Cakupan perkiraan menggunakan unggahan rujukan dalam cakupan laporan saat ini untuk kandidat terkait tindakan. Unggahan tersisa berada di luar cakupan tindakan, bukan kasus belum selesai atau pelanggaran terverifikasi.'):issueTopic?T('Expected coverage uses cited records within the selected period, region and issue topics. Remaining records are outside this action’s scope, not unresolved cases or verified violations.','Cakupan perkiraan menggunakan catatan yang dirujuk dalam periode, wilayah, dan topik isu terpilih. Catatan tersisa berada di luar cakupan tindakan ini, bukan kasus belum selesai atau pelanggaran terverifikasi.'):T('Expected coverage is based on cited records. Remaining records are outside this action’s scope, not confirmed unresolved cases.','Cakupan perkiraan berdasarkan catatan yang dirujuk. Catatan tersisa berada di luar cakupan tindakan ini, bukan kasus belum selesai yang terkonfirmasi.')}{coverage?.overlap&&<p>{candidateScope?T('A post may reference multiple candidates and is counted once overall.','Satu unggahan dapat merujuk beberapa kandidat dan dihitung sekali secara keseluruhan.'):T('Records may address multiple topics and are counted once overall.','Catatan dapat mencakup beberapa topik dan dihitung sekali secara keseluruhan.')}</p>}{coverage?.records>coverage?.classified&&<p>{fmt(coverage.records-coverage.classified,language)} {candidateScope?T('cited records not matched to current candidate metrics','catatan rujukan yang tidak cocok dengan metrik kandidat saat ini'):T('records without an identified target topic','catatan tanpa topik sasaran teridentifikasi')}</p>}</div>
   </PopoverContent>
  </Popover>
 </div>;
}
