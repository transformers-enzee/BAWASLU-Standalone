// Count one originating priority entry once, irrespective of its number of recommendations/cases.
// Only a formally Resolved action is resolved; all other active workflow stages are outstanding.
export const isActionResolved = action => action.status === 'RESOLVED';
export const priorityActionStatusLabels={
 NOT_ASSIGNED:['Not assigned','Belum ditugaskan'],
 DRAFT:['Draft','Draf'],
 AWAITING_ACCEPTANCE:['Awaiting acceptance','Menunggu penerimaan'],
 INVESTIGATION:['Investigation','Investigasi'],
 PENDING_APPROVAL:['Pending approval','Menunggu persetujuan'],
 RESOLUTION:['Awaiting resolution','Menunggu penutupan'],
 RESOLVED:['Resolved','Selesai'],
};
// A card may explicitly address one or several topics. Aggregate only those
// with action links to its evidence, deduplicating stable action IDs overall.
// If one action covers two topics, it contributes once to the card overall
// and once to each explicitly targeted topic, not to unrelated categories.
export function cardTargetProgress(card,actions,knownTopicKeys){
 // Only durable origin IDs can establish a link to Case Management. A
 // shared topic or source alone is not sufficient to infer a case relation.
 if(!Array.isArray(actions)||!card?.priority_action_id||!Array.isArray(card.evidence_ids))return null;
 const allowed=new Set(knownTopicKeys);
 const targets=[...new Set([card.topic_key,...(Array.isArray(card.topic_keys)?card.topic_keys:[])].filter(k=>allowed.has(k)))];
 if(!targets.length)return null;
 const sourceIds=new Set(card.evidence_ids);
 const byTopic=new Map(targets.map(key=>[key,{key,total:0,resolved:0,outstanding:0,actions:[]}]));
 const unique=new Map();
 for(const a of actions){
  if(!a?.id||a.priority_action_id!==card.priority_action_id||!Object.hasOwn(priorityActionStatusLabels,a.status))continue;
  const linkedSources=[a.source_id,...(Array.isArray(a.source_ids)?a.source_ids:[])];
  if(!linkedSources.some(id=>sourceIds.has(id)))continue;
  const mapped=[...new Set([a.topic,...(Array.isArray(a.topic_keys)?a.topic_keys:[])])].filter(k=>byTopic.has(k));
  if(!mapped.length)continue;
  if(!unique.has(a.id))unique.set(a.id,{...a,topic_keys:[]});
  else if(unique.get(a.id).status!==a.status)return null;
  const record=unique.get(a.id);
  for(const key of mapped)if(!record.topic_keys.includes(key))record.topic_keys.push(key);
 }
 for(const record of unique.values()){
  for(const key of record.topic_keys){
   const row=byTopic.get(key);row.actions.push(record);row.total++;row[isActionResolved(record)?'resolved':'outstanding']++;
  }
 }
 const rows=[...byTopic.values()].filter(r=>r.total>0).sort((a,b)=>b.total-a.total||b.outstanding-a.outstanding||a.key.localeCompare(b.key));
 const tracked=[...unique.values()],resolved=tracked.filter(isActionResolved).length;
 return {rows,actions:tracked,total:tracked.length,resolved,outstanding:tracked.length-resolved,overlap:rows.reduce((n,r)=>n+r.total,0)>tracked.length};
}

// Expected scope is derived from the exact authorized evidence cited by the
// generated recommendation. This is not a predicted resolution or case status.
export function expectedActionCoverage(card,evidence,knownTopicKeys){
 if(!Array.isArray(card?.evidence_ids)||!evidence||typeof evidence!=='object')return null;
 const allowed=new Set(knownTopicKeys);
 const declared=[card.topic_key,...(Array.isArray(card.topic_keys)?card.topic_keys:[])].filter(k=>allowed.has(k));
 const targets=declared.length?new Set(declared):allowed;
 const ids=[...new Set(card.evidence_ids)].filter(id=>typeof id==='string'&&id&&Object.hasOwn(evidence,id)&&evidence[id]&&typeof evidence[id]==='object');
 const topicCounts=new Map();
 let classified=0;
 for(const id of ids){
  const keys=Object.keys(evidence[id].institutional_topics||{}).filter(k=>targets.has(k));
  if(keys.length)classified++;
  for(const key of keys)topicCounts.set(key,(topicCounts.get(key)||0)+1);
 }
 const rows=[...topicCounts].map(([key,records])=>({key,records})).sort((a,b)=>b.records-a.records||a.key.localeCompare(b.key));
 return {records:ids.length,topicCount:rows.length,classified,rows,overlap:rows.reduce((n,r)=>n+r.records,0)>classified};
}

// Model expected coverage inside the topics supported by the card's evidence.
// Topic counts refer to the current reporting period and authorized selection.
// The remaining segment is outside this recommendation's cited scope, never
// a forecast of public sentiment or a confirmed unresolved case count.
export function expectedActionProjection(card,evidence,knownTopicKeys,landscape){
 const coverage=expectedActionCoverage(card,evidence,knownTopicKeys);
 if(!coverage)return null;
 const exclusive=landscape?.method==='AI_EXCLUSIVE_REPUTATION_TOPIC_V1';
 const rows=coverage.rows.map(row=>{
  const total=landscape?.topics?.[row.key]?.records;
  const valid=Number.isSafeInteger(total)&&total>=row.records;
  return {...row,expected:row.records,total:valid?total:null,remaining:valid?total-row.records:null};
 });
 // Aggregate denominators only for exclusive, nonoverlapping primary topics.
 // If an evidence snapshot and current totals disagree, leave the bar unknown.
 const comparable=exclusive&&!coverage.overlap&&rows.length>0&&rows.every(row=>row.total!==null);
 const total=comparable?rows.reduce((n,row)=>n+row.total,0):null;
 const expected=coverage.classified;
 return {...coverage,rows,expected,total,remaining:total===null?null:total-expected};
}
