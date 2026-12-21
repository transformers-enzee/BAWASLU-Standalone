import {useCallback,useEffect,useRef,useState} from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import {ImagePlus,Trash2} from 'lucide-react';
import {base44} from '@/api/base44Client';

/** Fetch authorized project/candidate artwork once for the whole directory. */
export function useBannerAssets(){
 const [assets,setAssets]=useState({});
 const [available,setAvailable]=useState(false);
 const [loading,setLoading]=useState(true);
 useEffect(()=>{
  let active=true;
  base44.bannerAssets.list().then(data=>{
   if(!active)return;
   setAssets(Object.fromEntries((data.assets||[]).map(asset=>[asset.kind+':'+asset.entity_id,asset])));
   setAvailable(data.storage_configured===true);
  }).catch(()=>{if(active)setAvailable(false)}).finally(()=>{if(active)setLoading(false)});
  return ()=>{active=false};
 },[]);
 const onSaved=useCallback(asset=>setAssets(old=>({...old,[asset.kind+':'+asset.entity_id]:asset})),[]);
 const onRemoved=useCallback((kind,id)=>setAssets(old=>{const next={...old};delete next[kind+':'+id];return next}),[]);
 return {assets,available,loading,onSaved,onRemoved};
}

/** The browser never fetches the pasted URL or receives a Supabase service key. */
export default function BannerArtwork({kind,id,label,asset,canEdit=false,compactControls=false,onSaved,onRemoved}){
 const chooser=useRef(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const [showImage,setShowImage]=useState(true);
 const [open,setOpen]=useState(false),[mode,setMode]=useState('file'),[imageUrl,setImageUrl]=useState('');
 useEffect(()=>setShowImage(true),[asset?.url]);
 function completed(response){
  if(!response?.saved||!response?.asset?.url)throw new Error('The image was not saved');
  onSaved?.(response.asset);
  setImageUrl('');
  setOpen(false);
 }
 function failure(error){setError(error?.response?.data?.detail||error?.response?.data?.error||error.message||'Image upload failed')}
 async function upload(event){
  const file=event.target.files?.[0];event.target.value='';
  if(!file)return;
  if(!['image/jpeg','image/png','image/webp'].includes(file.type)){setError('Choose a JPEG, PNG, or WebP photo.');return}
  if(file.size>4*1024*1024){setError('Choose a photo of 4 MB or less.');return}
  setBusy(true);setError('');
  try{completed(await base44.bannerAssets.upload(kind,id,file))}
  catch(e){failure(e)}
  finally{setBusy(false)}
 }
 async function importFromUrl(event){
  event.preventDefault();
  if(busy)return;
  const url=imageUrl.trim();
  if(url.length>2048||!/^https:\/\//i.test(url)){
   setError('Enter a direct public HTTPS image URL (maximum 2048 characters).');return;
  }
  setBusy(true);setError('');
  try{completed(await base44.bannerAssets.importUrl(kind,id,url))}
  catch(e){failure(e)}
  finally{setBusy(false)}
 }
 async function remove(){
  if(!asset||busy||!window.confirm('Remove the saved image? The placeholder will be restored.'))return;
  setBusy(true);setError('');
  try{await base44.bannerAssets.remove(kind,id);onRemoved?.(kind,id)}
  catch(e){failure(e)}
  finally{setBusy(false)}
 }
 return <>
  {asset?.url&&showImage&&<img className="v18-uploaded-banner" src={asset.url} alt={kind==='candidate'?'Uploaded candidate portrait (not independently verified)':'Uploaded monitoring project banner'} loading="lazy" referrerPolicy="no-referrer" onError={()=>setShowImage(false)}/>}
  {canEdit&&<>
   <Dialog.Root open={open} onOpenChange={next=>{if(!busy){setOpen(next);if(next){setMode('file');setError('');setImageUrl('')}}}}>
    <Dialog.Trigger asChild><button type="button" className={'v18-banner-upload-button'+(compactControls?' v18-banner-compact-control':'')} disabled={busy}
     aria-label={(asset?'Replace ':'Upload ')+(kind==='candidate'?'candidate portrait':'project banner')+' for '+label}
     title={asset?'Replace saved image':'Add image from file or URL'} onClick={event=>event.stopPropagation()}>{busy?'…':compactControls?<ImagePlus size={17} aria-hidden="true"/>:'+'}</button></Dialog.Trigger>
    <Dialog.Portal>
     <Dialog.Overlay className="v18-banner-source-overlay"/>
     <Dialog.Content className="v18-banner-source-modal" aria-describedby="v18-banner-source-description"
      onEscapeKeyDown={event=>{if(busy)event.preventDefault()}}
      onInteractOutside={event=>{if(busy)event.preventDefault()}}>
      <div className="v18-banner-source-heading">
       <div><span className="v18-settings-kicker">Monitoring imagery</span>
        <Dialog.Title>{asset?'Replace saved image':'Add an image'}</Dialog.Title>
        <Dialog.Description id="v18-banner-source-description">Add {kind==='candidate'?'a candidate portrait':'a project banner'} using a local image file or a public image URL.</Dialog.Description>
       </div>
       <Dialog.Close asChild><button type="button" aria-label="Close image upload" disabled={busy}>×</button></Dialog.Close>
      </div>
      <div className="v18-banner-source-body">
       <div className="v18-banner-source-tabs" role="tablist" aria-label="Image source">
        <button type="button" role="tab" aria-selected={mode==='file'} disabled={busy} onClick={()=>{setMode('file');setError('')}}>Upload file</button>
        <button type="button" role="tab" aria-selected={mode==='url'} disabled={busy} onClick={()=>{setMode('url');setError('')}}>Import from URL</button>
       </div>
       {mode==='file'?<div className="v18-banner-file-option">
        <p>Choose a JPEG, PNG or WebP image from your device (maximum 4 MB).</p>
        <input ref={chooser} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" tabIndex={-1} aria-label={'Choose image file for '+label} onChange={upload}/>
        <button type="button" className="v18-banner-source-submit" disabled={busy} onClick={()=>chooser.current?.click()}>{busy?'Saving image…':'Choose image file'}</button>
       </div>:<form className="v18-banner-url-form" onSubmit={importFromUrl}>
        <label>Direct image URL<input type="url" required maxLength={2048} disabled={busy} autoComplete="url"
         placeholder="https://example.com/portrait.jpg" value={imageUrl} onChange={event=>setImageUrl(event.target.value)}/></label>
        <p>Use a public HTTPS JPEG, PNG or WebP image link. Safe HTTPS redirects are supported; private-network links are blocked. Maximum download: 4 MB.</p>
        <button className="v18-banner-source-submit" type="submit" disabled={busy||!imageUrl.trim()}>{busy?'Importing image…':'Import and save image'}</button>
       </form>}
       {error&&<p role="alert" className="v18-banner-source-error">{error}</p>}
       <p className="v18-banner-source-footnote">Use images you have permission to use. Imported images are checked, compressed and stored in the BAWASLU Supabase bucket.</p>
      </div>
     </Dialog.Content>
    </Dialog.Portal>
   </Dialog.Root>
   {asset?.url&&<button type="button" className={'v18-banner-remove-button'+(compactControls?' v18-banner-compact-control':'')} disabled={busy} onClick={event=>{event.stopPropagation();remove()}} aria-label={'Remove saved image for '+label} title="Remove saved image">{compactControls?<Trash2 size={16} aria-hidden="true"/>:'Remove image'}</button>}
   {error&&!open&&<div className="v18-banner-upload-error" role="alert">{error}</div>}
  </>}
 </>;
}

