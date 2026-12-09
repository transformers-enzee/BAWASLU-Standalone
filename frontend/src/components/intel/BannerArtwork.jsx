import {useCallback,useEffect,useRef,useState} from 'react';
import {base44} from '@/api/base44Client';

/** Fetch authorized project/candidate artwork once for the whole directory. */
export function useBannerAssets(){
 const [assets,setAssets]=useState({});
 const [available,setAvailable]=useState(false);
 useEffect(()=>{
  let active=true;
  base44.bannerAssets.list().then(data=>{
   if(!active)return;
   setAssets(Object.fromEntries((data.assets||[]).map(asset=>[asset.kind+':'+asset.entity_id,asset])));
   setAvailable(data.storage_configured===true);
  }).catch(()=>{if(active)setAvailable(false)});
  return ()=>{active=false};
 },[]);
 const onSaved=useCallback(asset=>setAssets(old=>({...old,[asset.kind+':'+asset.entity_id]:asset})),[]);
 const onRemoved=useCallback((kind,id)=>setAssets(old=>{const next={...old};delete next[kind+':'+id];return next}),[]);
 return {assets,available,onSaved,onRemoved};
}

/** Image bytes never enter the Postgres database or a browser-side service key. */
export default function BannerArtwork({kind,id,label,asset,canEdit=false,onSaved,onRemoved}){
 const chooser=useRef(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const [showImage,setShowImage]=useState(true);
 useEffect(()=>setShowImage(true),[asset?.url]);
 async function upload(event){
  const file=event.target.files?.[0];event.target.value='';
  if(!file)return;
  if(!['image/jpeg','image/png','image/webp'].includes(file.type)){setError('Choose a JPEG, PNG, or WebP photo.');return}
  if(file.size>4*1024*1024){setError('Choose a photo of 4 MB or less.');return}
  setBusy(true);setError('');
  try{
   const response=await base44.bannerAssets.upload(kind,id,file);
   if(!response?.saved||!response?.asset?.url)throw new Error('The image was not saved');
   onSaved?.(response.asset);
  }catch(e){setError(e?.response?.data?.detail||e.message||'Image upload failed')}
  finally{setBusy(false)}
 }
 async function remove(){
  if(!asset||busy||!window.confirm('Remove the saved image? The placeholder will be restored.'))return;
  setBusy(true);setError('');
  try{await base44.bannerAssets.remove(kind,id);onRemoved?.(kind,id)}catch(e){setError(e?.response?.data?.detail||e.message||'Could not remove image')}finally{setBusy(false)}
 }
 return <>
  {asset?.url&&showImage&&<img className="v18-uploaded-banner" src={asset.url} alt={kind==='candidate'?'Uploaded candidate portrait (not independently verified)':'Uploaded monitoring project banner'} loading="lazy" referrerPolicy="no-referrer" onError={()=>setShowImage(false)}/>}
  {canEdit&&<>
   <button type="button" className="v18-banner-upload-button" disabled={busy} aria-label={(asset?'Replace ':'Upload ')+(kind==='candidate'?'candidate portrait':'project banner')+' for '+label} title={asset?'Replace saved image':'Upload JPEG, PNG or WebP (max 4 MB)'} onClick={event=>{event.stopPropagation();chooser.current?.click()}}>{busy?'…':'+'}</button>
   <input ref={chooser} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" tabIndex={-1} aria-label={'Choose image for '+label} onChange={upload}/>
   {asset?.url&&<button type="button" className="v18-banner-remove-button" disabled={busy} onClick={event=>{event.stopPropagation();remove()}} aria-label={'Remove saved image for '+label}>Remove image</button>}
   {error&&<div className="v18-banner-upload-error" role="alert">{error}</div>}
  </>}
 </>;
}
