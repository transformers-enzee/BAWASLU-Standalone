import {useCallback,useEffect,useState} from 'react';
import {base44} from '@/api/base44Client';

export function useWorkspaceMedia(kind,scopeKey=''){
 const [assets,setAssets]=useState({});
 const [editableIds,setEditableIds]=useState([]);
 const [available,setAvailable]=useState(false);
 const [revision,setRevision]=useState(0);
 useEffect(()=>{
  if(window.__BAWASLU_DEMO_REPLICA__)return;
  let alive=true;
  base44.workspaceImages.manifest(kind).then(data=>{
   if(!alive)return;
   setAvailable(data.available===true);
   setAssets(data.items||{});
   setEditableIds(data.editable_ids||[]);
  }).catch(()=>{if(alive){setAvailable(false);setAssets({});setEditableIds([])}});
  return ()=>{alive=false};
 },[kind,revision,scopeKey]);
 const refresh=useCallback(()=>setRevision(n=>n+1),[]);
 return {assets,editableIds,available,refresh};
}

export function WorkspaceImage({kind,id,revision,alt='',fallback}){
 const [src,setSrc]=useState(null);
 const [failed,setFailed]=useState(false);
 useEffect(()=>{
  let active=true,objectUrl=null;
  setSrc(null);setFailed(false);
  if(revision){
   base44.workspaceImages.read(kind,id,revision).then(blob=>{
    if(!active)return;
    objectUrl=URL.createObjectURL(blob);
    setSrc(objectUrl);
   }).catch(()=>{if(active)setFailed(true)});
  }
  return ()=>{active=false;if(objectUrl)URL.revokeObjectURL(objectUrl)};
 },[kind,id,revision]);
 return src&&!failed?<img src={src} alt={alt} loading="lazy" onError={()=>setFailed(true)}/>:fallback;
}

export function WorkspaceMediaEditor({kind,id,hasPhoto=false,editable=false,onChanged}){
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 if(!editable)return null;
 async function change(e){
  const file=e.target.files?.[0];e.target.value='';
  if(!file)return;
  if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>4*1024*1024){
   setError('Select JPG, PNG or WEBP up to 4 MB');return;
  }
  setBusy(true);setError('');
  try{await base44.workspaceImages.save(kind,id,file);onChanged?.()}
  catch(err){setError(err?.response?.data?.error||err.message||'Unable to save image')}
  finally{setBusy(false)}
 }
 async function remove(){
  if(busy||!window.confirm('Remove this display image? Saved posts and candidate records are not affected.'))return;
  setBusy(true);setError('');
  try{await base44.workspaceImages.remove(kind,id);onChanged?.()}
  catch(err){setError(err?.response?.data?.error||err.message||'Unable to remove image')}
  finally{setBusy(false)}
 }
 return <div className="v18-media-editor">
  <label className={busy?'v18-media-upload is-busy':'v18-media-upload'}>{busy?'Saving…':hasPhoto?'Change photo':'Add photo'}
   <input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy} onChange={change} aria-label={'Upload '+kind+' display image'}/>
  </label>
  {hasPhoto&&<button className="v18-media-remove" type="button" disabled={busy} onClick={remove}>Remove</button>}
  {error&&<p className="v18-media-error" role="alert">{error}</p>}
 </div>;
}
