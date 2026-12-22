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
