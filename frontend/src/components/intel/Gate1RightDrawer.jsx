import {useEffect,useRef} from 'react';

export default function Gate1RightDrawer({
  open,
  title,
  description,
  onClose,
  onSave,
  saveDisabled=false,
  saving=false,
  saveLabel='Save change',
  children,
}) {
  const closeRef=useRef(null);
  const returnFocus=useRef(null);
  const onCloseRef=useRef(onClose);
  onCloseRef.current=onClose;

  useEffect(()=>{
    if(!open)return undefined;
    returnFocus.current=document.activeElement;
    closeRef.current?.focus();
    const previousOverflow=document.body.style.overflow;
    document.body.style.overflow='hidden';
    const onKeyDown=(event)=>{
      if(event.key==='Escape'){
        event.preventDefault();
        onCloseRef.current?.();
      }
      if(event.key==='Tab'){
        const root=document.querySelector('[data-testid="gate1-field-drawer"]');
        if(!root)return;
        const nodes=[...root.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[href],[tabindex]:not([tabindex="-1"])')]
          .filter(node=>node.offsetParent!==null);
        if(!nodes.length)return;
        const first=nodes[0],last=nodes[nodes.length-1];
        if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
        else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
      }
    };
    document.addEventListener('keydown',onKeyDown);
    return ()=>{
      document.removeEventListener('keydown',onKeyDown);
      document.body.style.overflow=previousOverflow;
      returnFocus.current?.focus?.();
    };
  },[open]);

  if(!open)return null;
  return <div className="fixed inset-0 z-[100] flex justify-end" data-testid="gate1-field-drawer">
    <button type="button" aria-label="Close field editor"
      className="absolute inset-0 bg-slate-900/35 backdrop-blur-[1px]"
      onClick={onClose}/>
    <aside role="dialog" aria-modal="true" aria-labelledby="gate1-drawer-title"
      aria-describedby="gate1-drawer-description"
      className="relative z-10 flex h-full w-full max-w-[620px] flex-col border-l border-slate-200 bg-white shadow-2xl">
      <header className="flex shrink-0 items-start justify-between gap-4 border-b border-slate-200 px-5 py-4">
        <div className="min-w-0">
          <h2 id="gate1-drawer-title" className="text-base font-semibold text-slate-900">{title}</h2>
          <p id="gate1-drawer-description" className="mt-1 text-xs text-slate-500">{description}</p>
        </div>
        <button ref={closeRef} type="button" className="intel-ghost shrink-0 px-3 py-1.5 text-xs"
          onClick={onClose}>Close</button>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-4">
        {children}
      </div>
      <footer className="flex shrink-0 items-center justify-end gap-2 border-t border-slate-200 bg-white px-5 py-4">
        <button type="button" className="intel-ghost text-xs" onClick={onClose}>Cancel</button>
        <button type="button" className="rounded-lg bg-[#801b24] px-4 py-2 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
          disabled={saveDisabled||saving} onClick={onSave}>
          {saving?'Saving…':saveLabel}
        </button>
      </footer>
    </aside>
  </div>;
}
