import {useEffect,useRef,useState} from 'react';
import {ChevronRight,X} from 'lucide-react';
import {Popover,PopoverAnchor,PopoverContent} from '@/components/ui/popover';
import {useLiveSummary} from '@/components/intel/CommandCentreLive';
import {fmt,topicLabel} from '@/lib/bawasluFeedback.mjs';
import {reputationActivityTopicRank,reputationActivityEvidenceParams} from '@/lib/reputationTreemap.mjs';

function TopEvidence({access,params,reload,language,onEvidence}){
 const T=(en,id)=>language==='id'?id:en;
 const result=useLiveSummary(access,params,reload);
 const rows=(result.data?.evidence?.items||[]).filter(r=>Number.isFinite(r.engagement)&&r.engagement>=0).slice(0,3);
 if(result.state==='loading')return <p role="status" className="rep-activity-empty">{T('Loading top evidence…','Memuat bukti teratas…')}</p>;
 if(result.state!=='ready')return <p role="status" className="rep-activity-empty">{T('Evidence unavailable. Reopen this segment to retry.','Bukti tidak tersedia. Buka kembali segmen ini untuk mencoba lagi.')}</p>;
 if(!rows.length)return <p className="rep-activity-empty">{T('No evidence with recorded engagement in this segment.','Tidak ada bukti dengan interaksi tercatat pada segmen ini.')}</p>;
 return <div className="rep-activity-evidence-list">{rows.map(r=><button key={r.campaign_id+':'+r.result_id} type="button" className="rep-activity-evidence" onClick={()=>onEvidence(r)}>
  <span className="rep-activity-evidence-meta"><span>{r.platform||T('Source','Sumber')}</span><strong>{fmt(r.engagement,language)} {T('engagement','interaksi')}</strong></span>
  <span className="rep-activity-excerpt">{r.excerpt||T('No saved source excerpt','Tidak ada kutipan sumber tersimpan')}</span>
  <span className="rep-activity-view">{T('View Evidence','Lihat Bukti')} <ChevronRight size={13}/></span>
 </button>)}</div>;
}

// An SVG rect is the real anchor. The portalled panel can be hovered, pinned
// by a click/tap, and navigated with a keyboard without changing bar geometry.
export default function ReputationActivityPopover({id,active,setActive,rect,segment,bucket,bucketLabel,label,metric,landscape,focus,language,access,scopeParams,reload,choose,onEvidence}){
 const T=(en,id)=>language==='id'?id:en;
 const open=active?.id===id,pinned=open&&active.pinned;
 const anchor=useRef(null),timer=useRef(null),keyboardOpen=useRef(false);
 const [ready,setReady]=useState(false);
 const cancel=()=>{clearTimeout(timer.current);timer.current=null};
 useEffect(()=>()=>clearTimeout(timer.current),[]);
 useEffect(()=>{cancel();setReady(false);if(!open)return;const t=setTimeout(()=>setReady(true),180);return()=>clearTimeout(t)},[open]);
 const close=()=>{cancel();setActive(prev=>prev?.id===id?null:prev)};
 const hoverIn=e=>{if(e.pointerType==='touch')return;cancel();setActive(prev=>prev?.pinned?prev:{id,pinned:false})};
 const hoverOut=e=>{if(e.pointerType==='touch'||pinned)return;cancel();timer.current=setTimeout(()=>setActive(prev=>prev?.id===id&&!prev.pinned?null:prev),200)};
 const toggle=(keyboard=false)=>{cancel();keyboardOpen.current=keyboard;setActive(prev=>prev?.id===id&&prev.pinned?null:{id,pinned:true})};
 const params=open&&ready&&focus?reputationActivityEvidenceParams(scopeParams,focus,bucket,segment.key):null;
 const rank=open&&!focus?reputationActivityTopicRank(landscape,bucket,segment.key,metric):[];
 const metricLabel=metric==='posts'?T('posts','unggahan'):T('engagement','interaksi');
 const title=focus?T('Top engaging evidence','Bukti dengan interaksi tertinggi'):T('Top discussed topics','Topik paling banyak dibahas');
 return <Popover open={open} onOpenChange={value=>{if(!value)close()}}>
  <PopoverAnchor asChild><rect {...rect} ref={anchor} data-sentiment={segment.key} data-testid="reputation-activity-segment" tabIndex={0} role="button" aria-haspopup="dialog" aria-expanded={open} aria-label={bucketLabel+' · '+label+' · '+fmt(segment.value,language)+' '+metricLabel} className="rep-activity-segment" onPointerEnter={hoverIn} onPointerLeave={hoverOut} onClick={()=>toggle()} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle(true)}else if(e.key==='Escape'){e.preventDefault();close()}}}/></PopoverAnchor>
  <PopoverContent side="left" align="center" sideOffset={9} collisionPadding={12} className="rep-activity-popover !p-0 !bg-white" aria-label={title} onPointerEnter={hoverIn} onPointerLeave={hoverOut} onOpenAutoFocus={e=>{if(!keyboardOpen.current)e.preventDefault()}} onCloseAutoFocus={e=>{e.preventDefault();if(keyboardOpen.current)anchor.current?.focus();keyboardOpen.current=false}} onInteractOutside={e=>{if(anchor.current?.contains(e.target))e.preventDefault()}} onEscapeKeyDown={close}>
   <div className="rep-activity-head"><div><div className="rep-activity-context"><span className={'rep-activity-tag rep-activity-'+segment.key.toLowerCase()}>{label}</span><span>{fmt(segment.value,language)} {metricLabel}</span></div><p>{bucketLabel} · {focus?topicLabel(focus,language):T('All topics','Semua topik')}</p><h4>{title}</h4></div><button type="button" className="rep-breakdown-close" aria-label={T('Close','Tutup')} onClick={close}><X size={16}/></button></div>
   {focus?(params?<TopEvidence access={access} params={params} reload={reload} language={language} onEvidence={row=>{keyboardOpen.current=false;close();onEvidence?.(row,focus,bucket,segment.key,anchor.current)}}/>:<p className="rep-activity-empty">{T('Loading top evidence…','Memuat bukti teratas…')}</p>):rank.length?<div className="rep-activity-topic-list">{rank.map(row=><button type="button" key={row.key} onClick={()=>{close();choose(row.key)}} className="rep-activity-topic"><span><strong>{topicLabel(row.key,language)}</strong><small>{fmt(row.posts,language)} {T('posts','unggahan')}{metric==='engagement'?' · '+fmt(row.engagement,language)+' '+T('engagement','interaksi'):''}</small></span><span className="rep-activity-topic-value">{fmt(row.value,language)} <ChevronRight size={14}/></span></button>)}</div>:<p className="rep-activity-empty">{T('No matching topics in this segment.','Tidak ada topik sesuai pada segmen ini.')}</p>}
   <p className="rep-activity-foot">{focus?T('Ranked by recorded engagement; unavailable engagement excluded.','Diurutkan menurut interaksi tercatat; interaksi tidak tersedia dikecualikan.'):metric==='posts'?T('Ranked by matching posts; click a topic to explore.','Diurutkan menurut unggahan sesuai; klik topik untuk menjelajahi.'):T('Ranked by matching recorded engagement; click a topic to explore.','Diurutkan menurut interaksi tercatat yang sesuai; klik topik untuk menjelajahi.')}</p>
  </PopoverContent>
 </Popover>
}
