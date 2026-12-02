/** DANIA-only recent list and full-library search. */
export const RECENT_CHAT_LIMIT = 3;
export function canExpandSavedChats(count) {
 return Number.isInteger(count) && count > RECENT_CHAT_LIMIT;
}
export function savedChatsForDisplay(chats, expanded = false, search = '') {
 const all = Array.isArray(chats) ? chats : [];
 const query = String(search || '').trim().toLocaleLowerCase();
 if(query) return all.filter(chat=>String(chat?.title||'').toLocaleLowerCase().includes(query));
 return expanded ? all : all.slice(0,RECENT_CHAT_LIMIT);
}
