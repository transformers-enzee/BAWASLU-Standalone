import {Link} from 'react-router-dom';
import {useLanguage,translateInterfaceLiteral} from '@/lib/LanguageContext';
const safeLink=value=>{try{const url=new URL(value);return ['https:','http:'].includes(url.protocol)?url.href:null}catch{return null}};
const simple=value=>typeof value==='string'&&value.trim()?value.trim():null;
const pretty=value=>simple(value)?.replaceAll('_',' ').toLowerCase().replace(/^./,ch=>ch.toUpperCase())||null;
const metric=value=>typeof value==='number'&&Number.isFinite(value)&&value>=0?value.toLocaleString():'Not reported';
const date=value=>simple(value)?.replace('T',' · ').replace(/Z$/,' UTC')||'Not recorded';
const matchLabel={REGISTERED_ACCOUNT_EVIDENCE_LINK:'Registered account evidence link',REGISTERED_HANDLE_MATCH:'Registered account handle match',EXACT_REGISTERED_ALIAS:'Registered alias match',NORMALIZED_ALIAS:'Normalized alias match',SAVED_AI_CANDIDATE_SIGNAL:'Saved candidate signal',REFERENCE_OUTSIDE_DISPLAY_EXCERPT:'Reference outside excerpt'};
const CONTROLLED_LABELS=new Set(['Capture context','Match method','Account linkage','Personal involvement','Sentiment','Central relevance','Review state','Author attribution']);
function Field({label,value}){
 const {language}=useLanguage();
 const raw=value==null||value===''?'Not recorded':String(value);
 const display=raw==='Not recorded'||CONTROLLED_LABELS.has(label)?translateInterfaceLiteral(raw,language):raw;
 return <div className="v18-evidence-field"><dt>{translateInterfaceLiteral(label,language)}</dt><dd data-i18n-exempt="true">{display}</dd></div>;
}
export default function PostEvidenceDetails({post,kind='project'}){
 if(!post)return null;
 const watch=kind==='watchlist',url=safeLink(post.canonical_url||post.url);
 const linked=Array.isArray(post.saved_assessments)?post.saved_assessments:[];
 const matches=Array.isArray(post.alias_matches)?post.alias_matches:[];
 const relation=post.relation==='OWN_POST'?'Registered account post':post.relation==='THIRD_PARTY_MENTION'?'Third-party mention':null;
 return <div className="v18-evidence-inspector">
  <section className="v18-evidence-panel" aria-label="Saved post information">
   <header><div><span className="v18-evidence-kicker">SAVED EVIDENCE</span><h3>Post information</h3></div><span className="v18-evidence-record">Capture #{post.id}</span></header>
   <dl className="v18-evidence-fields">
    <Field label="Platform" value={post.platform}/>
    <Field label="Publication time" value={date(post.published_at)}/>
    <Field label="Publisher" value={post.author_display||post.author_name}/>
    <Field label="Public account handle" value={post.observed_handle}/>
    <Field label="Content type" value={pretty(post.content_type)}/>
    <Field label="Capture context" value={relation||'Project saved post'}/>
   </dl>
   <div className="v18-evidence-metrics" aria-label="Saved engagement metrics">
    {[['Likes',post.likes],['Comments',post.comments],['Shares',post.shares],['Views',post.views],['Total interactions',post.engagement_total]].map(([label,value])=><div key={label}><span>{label}</span><strong>{metric(value)}</strong></div>)}
   </div>
   <div className="v18-evidence-origin">{url?<a href={url} target="_blank" rel="noopener noreferrer">Open original post ↗</a>:<span>Original post URL unavailable</span>}<small>Values come from stored provider evidence; missing metrics are not zero.</small></div>
  </section>
  {watch?<section className="v18-evidence-panel" aria-label="Saved candidate matching evidence">
   <header><div><span className="v18-evidence-kicker">SOURCE ASSOCIATION</span><h3>Why this post is associated</h3></div></header>
   <p className="v18-evidence-caveat">{post.relation==='OWN_POST'?'Matched to a registered public account. This does not verify personal authorship or endorsement.':'Saved reference to the monitored candidate. A mention does not establish involvement or confirm an allegation.'}</p>
   <dl className="v18-evidence-fields">
    <Field label="Match method" value={matchLabel[post.match_method]||pretty(post.match_method)}/>
    <Field label="Association state" value={pretty(post.candidate_attribution_status)}/>
    <Field label="Account linkage" value={post.relation==='OWN_POST'?(post.account_evidence_link_verified?'Saved account evidence link':'Registered handle association; unverified'):'Not applicable'}/>
    <Field label="Personal involvement" value="Not independently verified"/>
   </dl>
   {matches.length>0&&<div className="v18-evidence-references"><strong>Saved names or aliases matched</strong><div>{matches.slice(0,8).map((m,i)=><span key={i}>{simple(m.observed_reference)||simple(m.registered_alias)||'Matched reference'}</span>)}</div></div>}
   {post.source_group&&<p className="v18-evidence-provenance">{post.source_group.record_count} stored capture(s) in source group{post.source_group.status==='REVIEW_VARIANTS'?' · Differences require review':''}. Original captures remain separate.</p>}
  </section>:<section className="v18-evidence-panel" aria-label="Saved classification">
   <header><div><span className="v18-evidence-kicker">SAVED CLASSIFICATION</span><h3>Monitoring signals</h3></div></header>
   <dl className="v18-evidence-fields">
    <Field label="Sentiment" value={post.sentiment||'Not assessed'}/>
    <Field label="Central relevance" value={post.central_relevance?.label||'Not assessed'}/>
    <Field label="Review state" value={pretty(post.review_state)}/>
    <Field label="Author attribution" value={typeof post.author_attribution==='string'?pretty(post.author_attribution):'Unverified'}/>
   </dl>
  </section>}
  {watch&&linked.length>0&&<section className="v18-evidence-panel" aria-label="Previously saved project assessments">
   <header><div><span className="v18-evidence-kicker">SAVED ANALYSIS</span><h3>Related assessments</h3></div></header>
   <p className="v18-evidence-caveat">Saved advisory records for this capture, not confirmed violations or legal findings.</p>
   {linked.map((a,i)=><article key={String(a.campaign_id)+'-'+String(a.assessment_version)+'-'+i} className="v18-evidence-linked-assessment"><strong>{a.campaign_name||'Saved assessment'}</strong><span>{a.sentiment||'Sentiment unavailable'} · {pretty(a.review_status)||'Review status unavailable'}{a.assessment_version!=null?' · v'+a.assessment_version:''}</span>
    {(a.potential_issues||[]).length>0&&<small>Potential signals (unverified): {a.potential_issues.map(x=>x.category_name).filter(Boolean).join(', ')}</small>}
    {a.campaign_id&&<Link to={'/inbox?campaign_id='+encodeURIComponent(a.campaign_id)+'&result_id='+encodeURIComponent(post.id)}>Open saved assessment →</Link>}
   </article>)}
  </section>}
 </div>;
}
