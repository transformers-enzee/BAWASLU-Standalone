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
