export function captureReviewScope(campaignId,resultId,generation){
  return {campaignId:String(campaignId??''),resultId:String(resultId??''),generation};
}

export function sameReviewScope(a,b){
  return a.campaignId===b.campaignId&&a.resultId===b.resultId&&a.generation===b.generation;
}

export async function readScopedReview({request,scope,current,onSuccess,onError}){
  try{
    const response=await request();
    if(sameReviewScope(scope,current()))onSuccess(response);
  }catch(error){
    if(sameReviewScope(scope,current()))onError(error);
  }
}

// An already-authorized write may finish after navigation; only its current
// evidence generation may trigger refresh or Save & Next in the parent.
export function completeScopedReview({scope,current,onComplete}){
  if(!sameReviewScope(scope,current()))return false;
  onComplete();return true;
}
