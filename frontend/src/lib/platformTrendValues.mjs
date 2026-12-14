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
