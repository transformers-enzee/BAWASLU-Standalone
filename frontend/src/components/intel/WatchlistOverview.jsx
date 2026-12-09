import {useMemo,useState} from 'react';
import {ResponsiveContainer,LineChart,Line,XAxis,YAxis,CartesianGrid,Tooltip,Legend} from 'recharts';
import WatchlistPlatformBadge from './WatchlistPlatformBadge';

const platformsOf=post=>({'twitter':'X','twitter-ai-search':'X','x':'X','instagram':'Instagram','facebook':'Facebook','youtube':'YouTube','tiktok':'TikTok','threads':'Threads','reddit':'Reddit','online_news':'Online news'})[String(post.platform||'').toLowerCase()]||post.platform||'Other';
const validCount=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0?v:null;
const humanCount=value=>value==null?'—':Number(value).toLocaleString();
const loadingCount=(value,loading)=>value==null?(loading?'…':'—'):humanCount(value);
const safeLink=value=>{try{const url=new URL(value);return ['https:','http:'].includes(url.protocol)?url.href:null}catch{return null}};
const colors=['#2f6c8b','#a52a2f','#6d7990','#397d68','#b58b54','#8569a0','#c87964'];

export default function WatchlistOverview({data,summary,accounts,loading,error,onNavigate}){
 const [dateRange,setDateRange]=useState('all');
 const [source,setSource]=useState('ALL');
 const [platform,setPlatform]=useState('ALL');
 const saved=data?.posts||[];
 const platforms=useMemo(()=>[...new Set(saved.map(platformsOf))].sort(),[data]);
 const visible=useMemo(()=>{
  const days=Number(dateRange)||null;
  const cutoff=days?new Date(Date.now()-(days-1)*86400000).toISOString().slice(0,10):null;
  return saved.filter(p=>(source==='ALL'||p.relation===source)&&(platform==='ALL'||platformsOf(p)===platform)&&
    (!cutoff||(String(p.published_at||'').slice(0,10)>=cutoff&&String(p.published_at||'').slice(0,10).length===10)));
 },[data,source,dateRange,platform]);
 const stats=useMemo(()=>{
  const numbers=key=>visible.map(p=>validCount(p[key])).filter(v=>v!==null);
  const engagements=numbers('engagement_total'),views=numbers('views');
  return {visible:visible.length,engagements:engagements.length?engagements.reduce((a,b)=>a+b,0):null,
    accounts:new Set(visible.map(p=>String(p.author_name||'').trim()).filter(Boolean)).size,
    views:views.length?views.reduce((a,b)=>a+b,0):null,
    engagementCoverage:engagements.length,viewCoverage:views.length};
 },[visible]);
 const platformCounts=useMemo(()=>{
  const values=new Map();
  for(const post of visible){const key=platformsOf(post);values.set(key,(values.get(key)||0)+1)}
  return [...values].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
 },[visible]);
 const trend=useMemo(()=>{
  const byDay=new Map();
  for(const p of visible){
   const day=String(p.published_at||'').slice(0,10);
   if(!/^\d{4}-\d{2}-\d{2}$/.test(day))continue;
   if(!byDay.has(day))byDay.set(day,{day});
   const item=byDay.get(day),name=platformsOf(p);
   item[name]=(item[name]||0)+1;
  }
  return [...byDay.values()].sort((a,b)=>a.day.localeCompare(b.day)).slice(-25);
 },[visible]);
 const total=summary?.own_posts!=null&&summary?.related_posts!=null?summary.own_posts+summary.related_posts:data?.own_posts!=null&&data?.related_posts!=null?data.own_posts+data.related_posts:null;
 const sampleMax=data?.page_size||50;
 const incomplete=Number(data?.total||0)>saved.length;
 return <section className="v18-watch-overview" aria-label="Candidate monitoring overview">
  <header className="v18-watch-overview-heading">
   <h3>Monitoring overview</h3>
   <p>Explore the saved public activity associated with this candidate. Counts and labels do not establish personal involvement.</p>
  </header>
  <div className="v18-watch-overview-toolbar" aria-label="Filter candidate overview">
   <label>Published<select aria-label="Candidate overview date range" value={dateRange} onChange={e=>setDateRange(e.target.value)}>
    <option value="all">All saved dates</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option></select></label>
   <label>Source<select aria-label="Candidate overview post source" value={source} onChange={e=>setSource(e.target.value)}>
    <option value="ALL">All public posts</option><option value="OWN_POST">From their accounts</option><option value="THIRD_PARTY_MENTION">About them</option></select></label>
   <label>Platform<select aria-label="Candidate overview platform" value={platform} onChange={e=>setPlatform(e.target.value)}>
    <option value="ALL">All platforms</option>{platforms.map(name=><option key={name} value={name}>{name}</option>)}</select></label>
   {(dateRange!=='all'||source!=='ALL'||platform!=='ALL')&&<button type="button" className="v18-filter-clear" onClick={()=>{setDateRange('all');setSource('ALL');setPlatform('ALL')}}>Clear filters</button>}
  </div>
  <div className="v18-watch-routes">
   <article><span>Posts from their accounts</span><strong>{loadingCount(summary?.own_posts??data?.own_posts,loading)}</strong>
    <small>Saved posts associated with registered public accounts</small><button type="button" onClick={()=>onNavigate('Own Posts')}>View account posts →</button></article>
   <article><span>Posts about them</span><strong>{loadingCount(summary?.related_posts??data?.related_posts,loading)}</strong>
    <small>Saved third-party references and mentions</small><button type="button" onClick={()=>onNavigate('Related Posts')}>View related posts →</button></article>
  </div>
  <div className="v18-watch-sample-note">
   <span>{loading&&!data?'Retrieving saved activity…':error&&!data?'Saved activity unavailable':loading?'Refreshing saved activity…':saved.length+' recent saved source groups loaded'+(incomplete?' of '+humanCount(data.total)+' available':'')}</span>
   <span>Filters apply only to this loaded page, not the full {loadingCount(total,loading)} saved source groups.</span>
  </div>
  <div className="v18-watch-kpi-strip" aria-label="Candidate recent saved statistics">
   {[['Posts',stats.visible],['Engagements',stats.engagements],['Identified authors',stats.accounts],['Views',stats.views]].map(([label,value])=>
    <div key={label} className="v18-watch-kpi"><span>{label}</span><strong>{!data?(loading?'…':'—'):humanCount(value)}</strong><small>{label==='Engagements'&&stats.engagements===null||label==='Views'&&stats.views===null?'Provider metric unavailable':'Filtered loaded records'}</small></div>)}
  </div>
  <div className="v18-watch-charts">
   <section className="v18-watch-chart" aria-label="Conversation activity by platform">
    <div className="v18-watch-chart-heading"><h4>Conversation activity by platform</h4><p>Publication activity among the filtered recent saved records.</p></div>
    {loading&&!data?<p className="v18-watch-loading" role="status">Loading saved conversation activity…</p>:trend.length>0?<div className="v18-watch-chart-container"><ResponsiveContainer width="100%" height="100%">
     <LineChart data={trend} margin={{top:10,right:17,left:-20,bottom:2}}><CartesianGrid stroke="#e9e5e5" strokeDasharray="3 3"/>
      <XAxis dataKey="day" tick={{fontSize:10}} minTickGap={25}/><YAxis allowDecimals={false} tick={{fontSize:11}}/><Tooltip/><Legend/>
      {platformCounts.slice(0,7).map(([name],i)=><Line key={name} type="monotone" name={name} dataKey={name} stroke={colors[i%colors.length]} strokeWidth={2.2} dot={false} connectNulls/>)}
     </LineChart></ResponsiveContainer></div>:<p className="v18-empty">No dated posts match these filters.</p>}
   </section>
   <section className="v18-watch-chart v18-platform-breakdown" aria-label="Activity by platform">
    <div className="v18-watch-chart-heading"><h4>Activity by platform</h4><p>Number of filtered saved post groups by source.</p></div>
    {loading&&!data?<p className="v18-watch-loading" role="status">Loading source distribution…</p>:platformCounts.length?platformCounts.map(([name,count])=><div className="v18-watch-platform-row" key={name}>
     <div className="v18-watch-platform-caption"><span><WatchlistPlatformBadge platform={name}/>{name}</span><strong>{humanCount(count)}</strong></div>
     <div className="v18-watch-platform-track"><div style={{width:(count/visible.length*100)+'%'}}/></div>
    </div>):<p className="v18-empty">No saved activity matches these filters.</p>}
   </section>
  </div>
  <section className="v18-recent-watch" aria-label="Recent public activity">
   <div className="v18-section-head"><div><h3>Recent public activity</h3><p>Latest saved posts from registered accounts and third-party references.</p></div><button type="button" onClick={()=>onNavigate('Related Posts')}>Browse saved posts →</button></div>
   <div className="v18-watch-activity-grid">
    {visible.slice(0,3).map(post=><article className="v18-watch-activity" key={post.id}>
     <div className="v18-watch-recent-media" aria-label="Source platform; post image not available">
      <WatchlistPlatformBadge platform={post.platform}/><span>Saved public post</span>
     </div>
     <div className="v18-watch-recent-copy">
      <span className="v18-subtle">{platformsOf(post)} · {String(post.published_at||'').slice(0,10)||'Undated'}</span>
      <strong>{post.relation==='OWN_POST'?'From a registered account':'Third-party mention'}</strong>
      <p>{post.text||'No text available in this saved record.'}</p>
      <div><button type="button" onClick={()=>onNavigate(post.relation==='OWN_POST'?'Own Posts':'Related Posts')}>Open saved feed →</button>
       {safeLink(post.url)&&<a href={safeLink(post.url)} target="_blank" rel="noopener noreferrer">Original source</a>}</div>
     </div></article>)}
    {!visible.length&&!loading&&<p className="v18-empty">No saved public posts match the selected overview filters.</p>}
   </div>
   <p className="v18-subtle">No images are inferred from text. Only previously saved, authorized evidence is displayed. The overview is based on the most recent {sampleMax} records available from the existing feed.</p>
  </section>
  <div className="v18-watch-next"><h4>Continue monitoring</h4>
   <button type="button" onClick={()=>onNavigate(accounts.length?'Own Posts':'Channels')}>{accounts.length?'Review account posts':'Register a public account'} →</button>
   <button type="button" onClick={()=>onNavigate('Related Posts')}>Review related posts →</button>
  </div>
 </section>;
}
