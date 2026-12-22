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
  out.push({from,to,records:sum(rows,'records'),engagement:sum(rows,'engagement'),known:sum(rows,'engagement_known')});
 }
 return out;
}
