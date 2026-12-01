import {compileBooleanProjectSearch} from './booleanPostSearch.mjs';

export function cleanTerms(value){
 const terms=String(value??'').split(/[\n,]+/u).map(x=>x.trim()).filter(Boolean);
 const seen=new Set();
 return terms.filter(term=>{const key=term.toLocaleLowerCase('id-ID');if(seen.has(key))return false;seen.add(key);return true});
}
const quote=term=>'"'+term.replace(/\\/gu,'\\\\').replace(/"/gu,'\\"')+'"';

export function buildProjectExpression({required='',alternatives='',excluded=''}={}){
 const must=cleanTerms(required),any=cleanTerms(alternatives),not=cleanTerms(excluded);
 if(!must.length&&!any.length)throw new Error('Add at least one required or alternative keyword.');
 if([...must,...any,...not].some(x=>x.length>120))throw new Error('Each term must be 120 characters or fewer.');
 const parts=must.map(quote);
 if(any.length)parts.push(any.length===1?quote(any[0]):'('+any.map(quote).join(' OR ')+')');
 if(not.length)parts.push('NOT '+(not.length===1?quote(not[0]):'('+not.map(quote).join(' OR ')+')'));
 const expression=parts.join(' AND ');
 compileBooleanProjectSearch(expression);
 return expression;
}

export function topicSuggestion(name,existing=[]){
 const topic=String(name??'').trim();
 if(!topic||topic.length>120||existing.some(x=>String(x).toLocaleLowerCase('id-ID')===topic.toLocaleLowerCase('id-ID')))return null;
 return topic;
}
