export const REVIEW_PAGE_SIZE=10;
export function reviewPageRange(offset,count,total){
  return count>0?{first:offset+1,last:offset+count,total}:{first:0,last:0,total};
}
export async function fetchReviewPage(request,cursor=null,isCurrent=()=>true,includeCounts=true){
  let items=[],next=cursor,last=null,seen=new Set(),counts;
  do{
    if(!isCurrent())return null;
    const key=next??'first';
    if(seen.has(key))throw Error('Review queue cursor did not advance');
    seen.add(key);
    last=await request(next,REVIEW_PAGE_SIZE-items.length,includeCounts&&seen.size===1);
    if(!isCurrent())return null;
    if(last.decision_status_counts)counts=last.decision_status_counts;
    items.push(...(last.items||[]));
    next=last.has_more?last.next_cursor:null;
  }while(next&&items.length<REVIEW_PAGE_SIZE);
  return {...last,...(counts?{decision_status_counts:counts}:{}),items,next_cursor:next,has_more:Boolean(next)};
}
