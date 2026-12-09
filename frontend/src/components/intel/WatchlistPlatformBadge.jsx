import React from 'react';
import {Newspaper} from 'lucide-react';

// Local, consistent SVG shapes from the Simple Icons project. This component
// identifies the original source platform; it never implies endorsement.
// Brand marks remain trademarks of their respective platform owners.
const sourceNames={facebook:'Facebook',instagram:'Instagram',tiktok:'TikTok',youtube:'YouTube',
 twitter:'X','twitter-ai-search':'X',x:'X',threads:'Threads',reddit:'Reddit',
 online_news:'Online news',news:'Online news'};
const assets={Facebook:'facebook',Instagram:'instagram',TikTok:'tiktok',YouTube:'youtube',
 X:'x',Threads:'threads',Reddit:'reddit'};
export default function WatchlistPlatformBadge({platform}){
 const raw=String(platform||'').trim();
 const name=sourceNames[raw.toLowerCase()]||raw||'Source';
 const asset=assets[name];
 return <span className={'v18-platform-badge v18-platform-'+name.toLowerCase().replace(/[^a-z0-9]+/g,'-')}
  title={name} role="img" aria-label={name}>
  {asset?<img src={'/brand-icons/'+asset+'.svg'} alt="" aria-hidden="true" loading="lazy"/>:
   <Newspaper aria-hidden="true" size={18}/>}
 </span>;
}
