import {useEffect,useId,useRef} from 'react';

export default function PostDetailsDrawer({open,onClose,children,title='Post details',subtitle='Original evidence & AI assessment'}){
 const headingId=useId(),panel=useRef(null);
 useEffect(()=>{
  if(!open)return;
  const previous=document.activeElement,bodyOverflow=document.body.style.overflow;
  document.body.style.overflow='hidden';
  const escape=e=>{if(e.key==='Escape'){e.stopPropagation();onClose()}};
  window.addEventListener('keydown',escape);
  panel.current?.focus();
  return ()=>{window.removeEventListener('keydown',escape);document.body.style.overflow=bodyOverflow;
   if(previous?.isConnected&&typeof previous.focus==='function')previous.focus();
  };
 },[open,onClose]);
 if(!open)return null;
 return <div className="v18-post-drawer-backdrop" onMouseDown={event=>{if(event.target===event.currentTarget)onClose()}}>
  <aside className="v18-post-drawer" ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby={headingId}>
   <header className="v18-post-drawer-heading">
    <div><h2 id={headingId}>{title}</h2><p>{subtitle}</p></div>
    <button type="button" aria-label="Close post details" onClick={onClose}>×</button>
   </header>
   <div className="v18-post-drawer-content">{children}</div>
   <footer className="v18-post-drawer-footer"><button type="button" onClick={onClose}>Close</button></footer>
  </aside>
 </div>;
}
