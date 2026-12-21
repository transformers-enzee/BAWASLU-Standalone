// Automatic classification is an authorized, foreground-only action. The
// server still checks the fresh snapshot, lease, cache and daily budget.
export function topicClassificationKey(access,classification){
 if(!access?.id||typeof classification?.signature!=='string'||!/^[a-f0-9]{64}$/.test(classification.signature))return null;
 return JSON.stringify([access.id,classification.signature]);
}
export function autoClassificationKey({access,classification,visible,ready,active,attempted}){
 const key=topicClassificationKey(access,classification);
 if(!key||!visible||!ready||active||classification?.enabled!==true||classification?.can_generate!==true||classification.status!=='READY'||!(classification.pending_records>0)||attempted?.has(key))return null;
 return key;
}
