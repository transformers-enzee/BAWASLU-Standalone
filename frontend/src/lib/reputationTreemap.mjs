// Squarify weighted rectangles over the measured treemap viewport. Geometry
// is deterministic and area, not width or height alone, represents the metric.
export function squarifyTopics(items,width,height){
 if(!(width>0&&height>0))return [];
 const source=items.filter(r=>Number.isFinite(r.area)&&r.area>0);
 const total=source.reduce((s,r)=>s+r.area,0);
 if(!total)return [];
 const weights=source.map(r=>({...r,scaled:r.area/total*width*height}));
 const worst=(row,side)=>{
  if(!row.length||side<=0)return Infinity;
  const areas=row.map(r=>r.scaled),sum=areas.reduce((s,v)=>s+v,0),side2=side*side;
  return Math.max(side2*Math.max(...areas)/(sum*sum),(sum*sum)/(side2*Math.min(...areas)));
 };
 const out=[];
 let x=0,y=0,w=width,h=height,queue=weights.slice(),row=[];
 function place(group){
  const sum=group.reduce((s,r)=>s+r.scaled,0);
  if(w>=h){
   const colWidth=sum/h;let yy=y;
   for(const r of group){const rh=r.scaled/colWidth;out.push({...r,x,y:yy,w:colWidth,h:rh});yy+=rh}
   x+=colWidth;w=Math.max(0,w-colWidth);
  }else{
   const rowHeight=sum/w;let xx=x;
   for(const r of group){const rw=r.scaled/rowHeight;out.push({...r,x:xx,y,w:rw,h:rowHeight});xx+=rw}
   y+=rowHeight;h=Math.max(0,h-rowHeight);
  }
 }
 while(queue.length){
  const next=queue[0],side=Math.min(w,h);
  if(!row.length||worst([...row,next],side)<=worst(row,side)){row.push(queue.shift());}
  else{place(row);row=[];}
 }
 if(row.length)place(row);
 return out;
}

// The default detail must be the entire authorized landscape, not the largest
// treemap tile. The backend totals include pending and undated records.
export function reputationDetailBucket(landscape,selected){
 return selected?landscape?.topics?.[selected]:landscape?.totals;
}

export const REPUTATION_ACTIVITY_SENTIMENTS=['POSITIVE','NEUTRAL','NEGATIVE'];
const dayMs=86400000;
const padDate=d=>new Date(d).toISOString().slice(0,10);
const sum=(rows,key)=>rows.reduce((n,row)=>n+(Number.isFinite(row?.[key])?row[key]:0),0);
export function reputationActivityTimeline(landscape,selected){
 const p=landscape?.period,activity=landscape?.activity;
 if(!p?.from||!p?.to||!activity)return [];
 const start=Date.parse(p.from),end=Date.parse(p.to);
 if(!Number.isFinite(start)||!Number.isFinite(end)||end<start)return [];
 const duration=Math.floor((end-start)/dayMs)+1;
 const step=duration<=7?1:duration<=14?2:duration<=35?7:duration<=100?14:Math.ceil(duration/8);
 // Backend uses exclusive primary-topic buckets; each campaign-source record
 // belongs to exactly one topic per selection. Never add regional buckets.
 const groups=selected?[activity[selected]||{}]:Object.values(activity);
 const days=groups.flatMap(group=>Object.entries(group||{}));
 const out=[];
 for(let s=start;s<=end;s+=step*dayMs){
  const from=padDate(s),to=padDate(Math.min(end,s+(step-1)*dayMs));
  const rows=days.filter(([d])=>d>=from&&d<=to).map(([,r])=>r);
  const breakdown=field=>Object.fromEntries(REPUTATION_ACTIVITY_SENTIMENTS.map(key=>[key,sum(rows.map(row=>row[field]),key)]));
  out.push({from,to,records:sum(rows,'records'),engagement:sum(rows,'engagement'),known:sum(rows,'engagement_known'),sentiments:breakdown('sentiments'),engagement_by_sentiment:breakdown('engagement_by_sentiment')});
 }
 return out;
}

// Preserve the complete observed bar height, but never assign unavailable
// sentiment to neutral or estimate engagement from post proportions.
export function reputationActivitySegments(bucket,metric='posts'){
 const total=metric==='engagement'?bucket.engagement:bucket.records;
 const counts=metric==='engagement'?bucket.engagement_by_sentiment:bucket.sentiments;
 const segments=REPUTATION_ACTIVITY_SENTIMENTS.map(key=>({key,value:Number.isFinite(counts?.[key])&&counts[key]>=0?counts[key]:0}));
 const classified=segments.reduce((n,segment)=>n+segment.value,0);
 if(!Number.isFinite(total)||total<=0)return [];
 if(classified>total)return [{key:'UNAVAILABLE',value:total}];
 const remaining=total-classified;
 return [...segments.filter(segment=>segment.value>0),...(remaining>0?[{key:'UNAVAILABLE',value:remaining}]:[])];
}

// Keep readable proportional layouts unchanged. On a highly skewed
// distribution, reserve a labelled minimum-width side rail for meaningful
// topics, so they remain clickable without fabricating the underlying counts.
const MIN_TILE_W=118,MIN_TILE_H=83,RAIL_W=140,LOW_VOLUME_SHARE=.01;
const readable=r=>r.w>=MIN_TILE_W-1e-6&&r.h>=MIN_TILE_H-1e-6;
const areaSum=rows=>rows.reduce((n,r)=>n+r.area,0);

function sideRailTopics(items,width,height){
 const total=areaSum(items);
 if(width<RAIL_W+MIN_TILE_W||height<MIN_TILE_H)return null;
 // Prefer the smallest rail grouping that leaves every main tile readable.
 for(let k=1;k<items.length&&k*MIN_TILE_H<=height+1e-6;k++){
  const main=items.slice(0,-k),rail=items.slice(-k);
  const railW=Math.max(RAIL_W,width*areaSum(rail)/total);
  if(width-railW<MIN_TILE_W)continue;
  const mainRects=squarifyTopics(main,width-railW,height);
  if(mainRects.length!==main.length||!mainRects.every(readable))continue;
  // Water-fill only rail heights that would be too short; the remaining
  // vertical area retains the exact relative weighting of the other tiles.
  const heights=new Map();
  let remaining=rail.slice(),space=height;
  while(remaining.length){
   const weight=areaSum(remaining),short=remaining.filter(r=>space*r.area/weight<MIN_TILE_H);
   if(!short.length){for(const r of remaining)heights.set(r.key,space*r.area/weight);break}
   for(const r of short)heights.set(r.key,MIN_TILE_H);
   space-=short.length*MIN_TILE_H;
   remaining=remaining.filter(r=>!heights.has(r.key));
  }
  let y=0;
  const railRects=rail.map((r,i)=>{
   const h=i===rail.length-1?height-y:heights.get(r.key);
   const out={...r,x:width-railW,y,w:railW,h};y+=h;return out;
  });
  if(railRects.every(readable))return [...mainRects,...railRects];
 }
 return null;
}

export function adaptiveTopicLayout(items,width,height){
 const ordered=items.filter(r=>Number.isFinite(r.area)&&r.area>0).sort((a,b)=>b.area-a.area||a.key.localeCompare(b.key));
 const unavailable=items.filter(r=>!Number.isFinite(r.area)||r.area<=0);
 const total=areaSum(ordered),visible=[...ordered],compact=[];
 let rects=[],adjusted=false;
 if(width<MIN_TILE_W||height<MIN_TILE_H||!Number.isFinite(width)||!Number.isFinite(height)){
  return {rects:[],compact:[...ordered,...unavailable],total,plotted:0,adjusted:false};
 }
 while(visible.length){
  rects=squarifyTopics(visible,width,height);
  const unreadable=rects.filter(r=>!readable(r)).sort((a,b)=>a.area-b.area||a.key.localeCompare(b.key));
  if(!unreadable.length)break;
  // Move only genuinely small (under 1% of the actual metric) and
  // unreadable tiles first. Avoid losing meaningful topics to a thin strip.
  const tiny=unreadable.filter(r=>r.area/total<LOW_VOLUME_SHARE);
  if(tiny.length){
   for(const r of tiny)compact.push(...visible.splice(visible.findIndex(v=>v.key===r.key),1));
   rects=[];continue;
  }
  const rail=sideRailTopics(visible,width,height);
  if(rail){rects=rail;adjusted=true;break}
  // A narrow viewport may still not fit all meaningful topics. Preserve
  // access through the list rather than concealing labels or overlapping.
  const key=unreadable[0].key;
  compact.push(...visible.splice(visible.findIndex(r=>r.key===key),1));rects=[];
 }
 compact.sort((a,b)=>b.area-a.area||a.key.localeCompare(b.key));
 return {rects,compact:[...compact,...unavailable],total,plotted:areaSum(rects),adjusted};
}

// Use exactly the same saved per-topic buckets as the activity bars.
export function reputationActivityTopicRank(landscape,bucket,sentiment,metric='posts'){
 if(!REPUTATION_ACTIVITY_SENTIMENTS.includes(sentiment)||!bucket?.from||!bucket?.to)return [];
 return Object.entries(landscape?.activity||{}).map(([key,days])=>{
  const rows=Object.entries(days||{}).filter(([d])=>d>=bucket.from&&d<=bucket.to).map(([,r])=>r);
  const posts=sum(rows.map(r=>r.sentiments),sentiment),engagement=sum(rows.map(r=>r.engagement_by_sentiment),sentiment);
  return {key,posts,engagement,value:metric==='engagement'?engagement:posts};
 }).filter(r=>r.value>0).sort((a,b)=>b.value-a.value||a.key.localeCompare(b.key)).slice(0,3);
}

export function reputationActivityEvidenceParams(scope,topic,bucket,sentiment,caseKey){
 if(!scope||!topic||!bucket?.from||!bucket?.to||bucket.from>bucket.to||!REPUTATION_ACTIVITY_SENTIMENTS.includes(sentiment))return null;
 return {...scope,date_from:bucket.from,date_to:bucket.to,topic,detail_view:'reputation',
  detail_kind:caseKey?'case':'all',...(caseKey?{detail_key:caseKey}:{}),detail_offset:0,
  feedback_sentiment:sentiment,feedback_sort:'engagement'};
}
