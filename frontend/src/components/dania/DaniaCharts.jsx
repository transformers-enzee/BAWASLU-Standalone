import {Bar,BarChart,CartesianGrid,Cell,Line,LineChart,LabelList,Pie,PieChart,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts';

const palette=['#802536','#B65A68','#365C71','#64748B','#9C755F','#75618C','#4A7864','#9A853D','#485A74','#C07D60','#7D6173','#536B6E'];
const publicPiePalette=['#356A9A','#4A7864','#C07D60','#75618C','#9A853D','#64748B'];
const sentimentPiePalette=['#4A7864','#94A3B8','#B65A68'];
const chartPalette=chart=>chart.sentiment_distribution?sentimentPiePalette:chart.public_statistical&&chart.type==='doughnut'?publicPiePalette:palette;
const percent=(v,total)=>total>0?(100*v/total).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+'%':'';
const validMonth=v=>typeof v==='string'&&/^(19|20)\d{2}-(0[1-9]|1[0-2])$/.test(v);
const missingPeriods=chart=>Array.isArray(chart.missing_periods)?chart.missing_periods.filter(y=>typeof y==='string'&&(/^(19|20)\d{2}$/.test(y)||(chart.monthly_series===true&&validMonth(y)))):[];
const format=v=>Number(v).toLocaleString(undefined,{maximumFractionDigits:10});
const short=v=>new Intl.NumberFormat(undefined,{notation:'compact',maximumFractionDigits:1}).format(v);
const label=v=>String(v).length>21?String(v).slice(0,20)+'…':String(v);
const labels={
 English:{missing:'Unverified or non-comparable periods not plotted:',data:'View data',category:'Category',value:'Value',monitoring:'Shown labels may overlap. Counts refer to matched source groups, not unique people, public-opinion polling or confirmed violations.',time:'Only discussed, observed publication periods are shown. Missing dates are not zero activity; counts are matched source groups, not unique people or confirmed violations.'},
 Indonesian:{missing:'Periode yang belum terverifikasi atau tidak sebanding tidak ditampilkan:',data:'Lihat data',category:'Kategori',value:'Nilai',monitoring:'Label dapat tumpang tindih. Angka menunjukkan kelompok sumber yang cocok, bukan jumlah orang unik, hasil survei opini publik, atau pelanggaran yang terbukti.',time:'Hanya periode publikasi tercatat yang dibahas ditampilkan. Tanggal yang tidak tersedia bukan berarti nol aktivitas; angka bukan jumlah orang unik atau pelanggaran terbukti.'},
 Malay:{missing:'Tempoh yang belum disahkan atau tidak setanding tidak dipaparkan:',data:'Lihat data',category:'Kategori',value:'Nilai',monitoring:'Label mungkin bertindih. Angka menunjukkan kumpulan sumber sepadan, bukan jumlah individu unik, tinjauan pendapat awam atau pelanggaran yang disahkan.',time:'Hanya tempoh penerbitan direkodkan yang dibincangkan dipaparkan. Tarikh yang tiada bukan aktiviti sifar; angka bukan jumlah individu unik atau pelanggaran disahkan.'}
};
function Visual({chart,primary=false}){
 const points=chart.points,unit=chart.unit;
 const colors=chartPalette(chart);
 const total=points.reduce((sum,p)=>sum+p.value,0);
 const distribution=(chart.public_statistical||chart.sentiment_distribution)&&chart.type==='doughnut'&&total>0;
 // Blank display-only monthly slots retain real time spacing. These are
 // never evidence points, tooltip values, exported counts, or fake zeros.
 const plotPoints=chart.monthly_series===true&&chart.public_statistical===true
  ?[...points,...missingPeriods(chart).filter(validMonth).filter(m=>!points.some(p=>p.label===m)).map(label=>({label,value:null}))].sort((a,b)=>a.label.localeCompare(b.label)):points;
 const monthTick=v=>validMonth(v)?new Intl.DateTimeFormat(chart.language==='Indonesian'?'id-ID':chart.language==='Malay'?'ms-MY':'en',{month:'short',timeZone:'UTC'}).format(new Date(v+'-01T00:00:00Z')):v;
 const tooltip=<Tooltip formatter={(v)=>[format(v)+' '+unit+(distribution?' ('+percent(v,total)+')':''),unit]} contentStyle={{fontSize:12,borderRadius:8,maxWidth:260,whiteSpace:'normal'}}/>;
 const height=primary?340:chart.type==='bar'?Math.max(200,Math.min(440,points.length*34+48)):260;
 const verticalBars=primary&&chart.type==='bar';
 return <div className="dania-chart-plot" aria-hidden="true" style={{height,minWidth:0,maxWidth:"100%"}}>
  <div style={{height:"100%",overflowX:verticalBars||(chart.public_statistical&&points.length>12)?"auto":undefined}}><div style={{height:"100%",minWidth:verticalBars?Math.max(300,points.length*84):chart.public_statistical&&points.length>12?points.length*55:0}}>
  <ResponsiveContainer width="100%" height="100%">
   {chart.type==='line'?<LineChart data={plotPoints} margin={{top:12,right:18,left:0,bottom:12}}>
    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false}/>
    <XAxis dataKey="label" tick={{fontSize:11,fill:'#475569'}} tickMargin={6} minTickGap={10} tickFormatter={chart.monthly_series?monthTick:undefined}/>
    <YAxis tickFormatter={short} tick={{fontSize:11,fill:'#475569'}} width={46}/>
    {tooltip}
    <Line type="linear" dataKey="value" stroke={primary?"#365C71":palette[0]} strokeWidth={2.5} dot={{r:4}} activeDot={{r:6}} connectNulls={false} isAnimationActive={false}/>
   </LineChart>:chart.type==='doughnut'?<PieChart>
    <Pie data={points} dataKey="value" nameKey="label" innerRadius="48%" outerRadius="76%" isAnimationActive={false} paddingAngle={1}>
     {points.map((p,i)=><Cell key={p.label} fill={colors[i%colors.length]}/>)}
    </Pie>{tooltip}
   </PieChart>:verticalBars?<BarChart data={plotPoints} margin={{top:25,right:18,left:0,bottom:14}}>
    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false}/>
    <XAxis dataKey="label" interval={0} height={60} tickMargin={7} tick={{fontSize:10,fill:'#475569'}} tickFormatter={v=>String(v).length>19?String(v).slice(0,18)+'…':String(v)}/>
    <YAxis tickFormatter={short} width={52} tick={{fontSize:11,fill:'#475569'}}/>
    {tooltip}<Bar dataKey="value" fill="#365C71" radius={[5,5,0,0]} maxBarSize={56} isAnimationActive={false}><LabelList dataKey="value" position="top" formatter={short} style={{fontSize:10,fill:'#334155'}}/></Bar>
   </BarChart>:<BarChart data={points} layout="vertical" margin={{top:8,right:18,left:0,bottom:8}}>
    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" horizontal={false}/>
    <XAxis type="number" tickFormatter={short} tick={{fontSize:11,fill:'#475569'}}/>
    <YAxis type="category" dataKey="label" tickFormatter={label} width={116} tick={{fontSize:11,fill:'#475569'}} interval={0}/>
    {tooltip}<Bar dataKey="value" fill={palette[0]} radius={[0,4,4,0]} maxBarSize={22} isAnimationActive={false}/>
   </BarChart>}
  </ResponsiveContainer></div></div>
 </div>;
}
export function visibleCharts(charts,sourceById){
 // Saved/shared turns can outlive a source entitlement; never render any
 // visualization missing one of its authorized citation owners.
 return (Array.isArray(charts)?charts:[]).slice(0,2).filter(c=>
  ['bar','line','doughnut'].includes(c?.type)&&typeof c.title==='string'&&typeof c.unit==='string'&&
  Array.isArray(c.points)&&c.points.length>=2&&c.points.length<=(c.public_statistical===true?40:12)&&
  c.points.every(p=>typeof p.label==='string'&&Number.isFinite(p.value)&&sourceById.has(p.source_id))&&
  (!c.public_discourse||(Array.isArray(c.source_ids)&&c.source_ids.length>0&&c.source_ids.every(id=>sourceById.has(id))))&&
  (!c.sentiment_distribution||!c.source_ids||(Array.isArray(c.source_ids)&&c.source_ids.every(id=>sourceById.has(id)))));
}
export default function DaniaCharts({charts,sourceById,renderCitations,primary=false}){
 const valid=visibleCharts(charts,sourceById);
 if(!valid.length)return null;
 return <div className="dania-charts" data-testid="dania-charts">
  {valid.map((chart,i)=>{
   const l=labels[chart.language]||labels.English;
   const citations=[...new Set([...chart.points.map(p=>p.source_id),...((chart.sentiment_distribution||chart.public_discourse)&&Array.isArray(chart.source_ids)?chart.source_ids:[])])].map(id=>sourceById.get(id));
   const colors=chartPalette(chart),total=chart.points.reduce((sum,p)=>sum+p.value,0);
   const missing=missingPeriods(chart);
   return <figure data-testid="dania-chart" key={i} className="dania-chart-card" aria-label={chart.title}>
    <figcaption><h3>{chart.title}</h3><p>{chart.unit}{chart.period?' · '+chart.period:''}</p></figcaption>
    <Visual chart={chart} primary={primary}/>
    {chart.type==='doughnut'&&<div className="dania-chart-legend">{chart.points.map((p,i)=><span key={p.label}><i style={{background:colors[i%colors.length]}}/>{p.label}: {format(p.value)}{(chart.public_statistical||chart.sentiment_distribution)&&total>0?' ('+percent(p.value,total)+')':''}</span>)}</div>}
    {missing.length>0&&<p className="dania-chart-note">{l.missing} {missing.join(', ')}</p>}
    {chart.public_discourse&&<p className="dania-chart-note">{chart.discourse_time?(chart.language==='Indonesian'?'Jumlah catatan dalam sampel teramati; periode yang tidak teramati bukan nol.':chart.language==='Malay'?'Jumlah rekod sampel diperhatikan; tempoh tidak diperhatikan bukan sifar.':'Counts in the observed sample; unobserved periods are not zero.'):(chart.language==='Indonesian'?'Sampel sumber publik yang diklasifikasikan; bukan survei nasional. Tema dapat tumpang tindih kecuali distribusi tema utama.':chart.language==='Malay'?'Sampel sumber awam diklasifikasikan; bukan tinjauan nasional. Tema boleh bertindih kecuali taburan tema utama.':'Classified public-source sample, not a national poll. Themes may overlap unless showing the primary-theme distribution.')}</p>}
    {chart.sentiment_distribution?<p className="dania-chart-note">{chart.source_ids?(chart.language==='Indonesian'?'Persentase berdasarkan sampel pernyataan publik terklasifikasi, bukan survei opini publik.':chart.language==='Malay'?'Peratusan berdasarkan sampel kenyataan awam diklasifikasikan, bukan tinjauan pendapat awam.':'Percentages describe a classified sample of public statements, not a public-opinion poll.'):(chart.language==='Indonesian'?'Persentase berdasarkan percakapan terklasifikasi, bukan survei opini publik.':chart.language==='Malay'?'Peratusan berdasarkan perbualan diklasifikasikan, bukan tinjauan pendapat awam.':'Percentages are based on classified conversations, not a public-opinion poll.')}</p>:chart.monitoring&&<p className="dania-chart-note">{chart.monitoring_time?l.time:l.monitoring}</p>}
    <details className="dania-chart-data">
     <summary>{l.data}</summary>
     <table><thead><tr><th>{l.category}</th><th>{l.value} ({chart.unit})</th></tr></thead>
      <tbody>{chart.points.map(p=><tr key={p.label}><th scope="row">{p.label}</th><td>{format(p.value)}</td></tr>)}</tbody>
     </table>
    </details>
    <div className="dania-chart-sources">{renderCitations?.(citations)}</div>
   </figure>;
  })}
 </div>;
}
