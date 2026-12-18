/** Display one complete sentence from an existing saved briefing.
 * Never clip prose mid-word or append ellipses that conceal evidence context.
 * Older summaries may contain clipped text saved by a previous backend.
 */
export function compactInsightText(value){
 const raw=String(value??'').replace(/\s+/g,' ').trim();
 if(!raw)return '';
 const match=raw.match(/^.*?[.!?](?=\s|$)/);
 if(match)return match[0].trim();
 // A previous backend may have saved an incomplete, truncated fragment.
 // Do not present that fragment as if it were a complete observation.
 if(/(?:\u2026|\.\.\.)\s*$/.test(raw))return '';
 return raw;
}
