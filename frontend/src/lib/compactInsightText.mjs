/** Keep previously saved, verbose briefings readable without any new AI call.
 * New generations are already restricted by the backend prompt and word caps.
 */
export function compactInsightText(value,maxWords=30,maxChars=210){
 const words=String(value||'').replace(/\s+/g,' ').trim().split(' ').filter(Boolean);
 if(!words.length)return '';
 const limited=words.slice(0,maxWords).join(' ');
 const text=limited.length>maxChars
  ?limited.slice(0,maxChars).replace(/\s+\S*$/,'').trim()
  :limited;
 return text+(text.length<String(value||'').replace(/\s+/g,' ').trim().length?'…':'');
}
