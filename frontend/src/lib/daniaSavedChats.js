/** DANIA-only recent list, source filters and full-library search. */
export const RECENT_CHAT_LIMIT = 3;
export const HISTORY_FILTERS = [['ALL','All conversations'],['GENERAL','General Research'],['DOCUMENTS','Knowledge Depository'],['MIXED','Mixed Research']];
export function canExpandSavedChats(count) {
 return Number.isInteger(count) && count > RECENT_CHAT_LIMIT;
}
export function historyTypes(chat) {
 return Array.isArray(chat?.source_types) ? chat.source_types : ['GENERAL'];
}
export function historyLabel(chat) {
 if(chat?.access_blocked)return 'Restricted';
 const types=historyTypes(chat);
 if(types.includes('PDF'))return types.includes('WWW')?'PDF + WWW':'PDF';
 if(types.includes('DOC'))return types.includes('WWW')?'DOC + WWW':'DOC';
 if(types.includes('SMART_RADAR'))return types.includes('WWW')?'WWW + SmartRadar':'SmartRadar';
 if(types.includes('WWW'))return 'WWW';
 if(types.includes('ATTACHMENT'))return 'Attachment';
 return 'General';
}
export function savedChatsForDisplay(chats, expanded = false, search = '', filter = 'ALL') {
 const all = Array.isArray(chats) ? chats : [];
 const query = String(search || '').trim().toLocaleLowerCase();
 const filtered=all.filter(chat=>{
  const types=historyTypes(chat);
  const document=types.includes('PDF')||types.includes('DOC');
  if(filter==='DOCUMENTS'&&!document)return false;
  if(filter==='MIXED'&&!(document&&types.includes('WWW')))return false;
  if(filter==='GENERAL'&&(document||types.includes('SMART_RADAR')||chat.access_blocked))return false;
  return !query||[chat.title,...(chat.document_names||[])].some(v=>String(v||'').toLocaleLowerCase().includes(query));
 });
 return expanded||query ? filtered : filtered.slice(0,RECENT_CHAT_LIMIT);
}
