/** Resolve hovered platform counts from the actual hovered date, not a
 * previously cached tooltip payload. Pure function shared with QA. */
export function platformTrendAtDate(rows,date,platforms,metric){
 if(!date||!['posts','engagement','views'].includes(metric))return null;
 const row=(rows||[]).find(item=>item?.date===date);
 if(!row)return null;
 return {date,values:Object.keys(platforms||{}).map(platform=>({
  platform,value:Number.isFinite(Number(row[platform+'__'+metric]))?Number(row[platform+'__'+metric]):0
 }))};
}

/** Recharts provides the actual data record in activePayload.
 * Prefer it to activeLabel, which can temporarily describe an earlier hovered
 * tick when the chart rerenders. The tooltip is rendered by Recharts itself,
 * so cursor, active point and values always come from the same interaction. */
export function platformTrendFromTooltip(rows,{active,label,payload}={},platforms,metric){
 if(!active)return null;
 const record=payload?.find(item=>item?.payload?.date)?.payload;
 const day=String(record?.date||label||'');
 return platformTrendAtDate(rows,day,platforms,metric);
}

/** Pick the nearest real plotted dot by its on-screen X coordinate.
 * Each dot represents one row in the chronologically ordered trend data.
 * Unlike Recharts activePayload, these DOM coordinates cannot hold a stale
 * previously hovered record. */
export function nearestTrendPoint(positions,pointerX,rowCount){
 if(!Number.isFinite(pointerX)||!Number.isInteger(rowCount)||rowCount<1)return null;
 const valid=(positions||[]).filter(p=>Number.isInteger(p.index)&&p.index>=0&&p.index<rowCount&&Number.isFinite(p.x));
 if(!valid.length)return null;
 return valid.reduce((best,item)=>Math.abs(item.x-pointerX)<Math.abs(best.x-pointerX)?item:best).index;
}

/** Resolve the date from the actual SVG dot metadata instead of assuming every
 * series renders a complete, index-aligned set of dots. Recharts may omit
 * missing values in one series, which makes positional array indices unsafe.
 * Repeat dates across series are deliberately collapsed.
 */
export function nearestTrendDate(positions,pointerX){
 if(!Number.isFinite(pointerX))return null;
 const byDate=new Map();
 for(const p of positions||[]){
  if(typeof p?.date!=='string'||!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(p.date)||!Number.isFinite(p.x))continue;
  const prev=byDate.get(p.date);
  if(prev){prev.sum+=p.x;prev.count++}
  else byDate.set(p.date,{date:p.date,sum:p.x,count:1});
 }
 const plotted=[...byDate.values()].map(p=>({date:p.date,x:p.sum/p.count})).sort((a,b)=>a.x-b.x);
 if(!plotted.length)return null;
 // Limit activation to the plot's date range, not the axes or empty margins.
 if(plotted.length>1){
  const leftGap=plotted[1].x-plotted[0].x;
  const rightGap=plotted.at(-1).x-plotted.at(-2).x;
  if(pointerX<plotted[0].x-leftGap/2||pointerX>plotted.at(-1).x+rightGap/2)return null;
 }
 return plotted.reduce((best,p)=>Math.abs(p.x-pointerX)<Math.abs(best.x-pointerX)?p:best);
}
