import React from 'react';

const normalize=value=>String(value||'').toLowerCase().trim();
export default function WatchlistPlatformBadge({platform}){
 const p=normalize(platform);
 const name=({'facebook':'Facebook','instagram':'Instagram','tiktok':'TikTok','youtube':'YouTube',
   'twitter':'X','twitter-ai-search':'X','x':'X','threads':'Threads','reddit':'Reddit',
   'online_news':'Online news'})[p]||platform||'Source';
 let logo;
 if(name==='Instagram')logo=<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17" cy="7" r="1.2" fill="currentColor" stroke="none"/></svg>;
 else if(name==='Facebook')logo=<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M14.1 22v-8.5h2.8l.4-3.3h-3.2V8.1c0-1 .3-1.6 1.7-1.6h1.7V3.6c-.3 0-1.3-.1-2.5-.1-2.5 0-4.1 1.5-4.1 4.3v2.4H8v3.3h2.9V22z"/></svg>;
 else if(name==='YouTube')logo=<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M21.6 7a2.8 2.8 0 0 0-2-2C17.8 4.5 12 4.5 12 4.5s-5.8 0-7.6.5a2.8 2.8 0 0 0-2 2A29 29 0 0 0 2 12a29 29 0 0 0 .4 5 2.8 2.8 0 0 0 2 2c1.8.5 7.6.5 7.6.5s5.8 0 7.6-.5a2.8 2.8 0 0 0 2-2A29 29 0 0 0 22 12a29 29 0 0 0-.4-5zM10 15.5v-7l6 3.5z"/></svg>;
 else if(name==='TikTok')logo=<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M16.8 3c.2 2.1 1.4 3.4 3.6 3.6v3.1a8.7 8.7 0 0 1-3.6-1.1V15a6 6 0 1 1-6.1-6v3.4a2.6 2.6 0 1 0 2.6 2.6V3z"/></svg>;
 else if(name==='X')logo=<span aria-hidden="true" className="v18-platform-letter">𝕏</span>;
 else if(name==='Threads')logo=<span aria-hidden="true" className="v18-platform-letter">@</span>;
 else if(name==='Reddit')logo=<span aria-hidden="true" className="v18-platform-letter">r</span>;
 else logo=<span aria-hidden="true" className="v18-platform-letter">◎</span>;
 return <span className={'v18-platform-badge v18-platform-'+name.toLowerCase().replace(/[^a-z0-9]+/g,'-')} title={name} role="img" aria-label={name}>{logo}</span>;
}
