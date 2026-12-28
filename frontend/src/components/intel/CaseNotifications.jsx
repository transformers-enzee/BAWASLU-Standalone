import React,{useCallback,useEffect,useRef,useState} from 'react';
import {Bell,ClipboardList,FileCheck2,Undo2,MessageSquare,CheckCircle2,Clock,FilePenLine,ChevronRight,AlertTriangle,RefreshCw} from 'lucide-react';
import {Popover,PopoverTrigger,PopoverContent} from '@/components/ui/popover';
import {caseDeskRequest,caseReference,displayDate} from '@/lib/caseDesk.mjs';

const TYPES={
 NEW_ASSIGNMENT:{title:['New assignment','Penugasan baru'],tone:'blue',icon:ClipboardList,action:['View assignment','Lihat penugasan'],message:['assigned a new task to you.','memberikan tugas baru kepada Anda.']},
 ASSIGNMENT_RETURNED:{title:['Assignment returned','Penugasan dikembalikan'],tone:'amber',icon:Undo2,action:['Reassign officer','Tugaskan ulang'],message:['returned the assignment.','mengembalikan penugasan.']},
 APPROVAL_REQUIRED:{title:['Approval required','Perlu persetujuan'],tone:'purple',icon:FileCheck2,action:['Review report','Tinjau laporan'],message:['submitted an investigation report.','mengirim laporan investigasi.']},
 REPORT_RESUBMITTED:{title:['Report resubmitted','Laporan dikirim ulang'],tone:'purple',icon:FileCheck2,action:['Review revised report','Tinjau laporan revisi'],message:['submitted a revised report.','mengirim laporan revisi.']},
 INFORMATION_REQUESTED:{title:['Information requested','Permintaan informasi'],tone:'amber',icon:MessageSquare,action:['View request','Lihat permintaan'],message:['requested additional information.','meminta informasi tambahan.']},
 INFORMATION_RECEIVED:{title:['Information received','Informasi diterima'],tone:'blue',icon:MessageSquare,action:['View case','Lihat kasus'],message:['recorded a response to the request.','mencatat respons atas permintaan informasi.']},
 INFORMATION_AVAILABLE:{title:['Information available','Informasi tersedia'],tone:'blue',icon:MessageSquare,action:['View case','Lihat kasus'],message:['recorded additional information.','mencatat informasi tambahan.']},
 ASSIGNMENT_ACCEPTED:{title:['Assignment accepted','Penugasan diterima'],tone:'blue',icon:CheckCircle2,action:['View case','Lihat kasus'],message:['accepted the assignment.','menerima penugasan.']},
 ASSIGNMENT_UPDATED:{title:['Assignment updated','Penugasan diperbarui'],tone:'blue',icon:FilePenLine,action:['Review changes','Tinjau perubahan'],message:['updated the assignment details.','memperbarui detail penugasan.']},
 REVISION_REQUIRED:{title:['Revision required','Perlu revisi'],tone:'red',icon:FilePenLine,action:['View revision','Lihat revisi'],message:['requested a report revision.','meminta revisi laporan.']},
 CASE_RESOLVED:{title:['Case resolved','Kasus selesai'],tone:'green',icon:CheckCircle2,action:['View outcome','Lihat hasil'],message:['resolved the case.','menyelesaikan kasus.']},
 REPORT_APPROVED:{title:['Report approved','Laporan disetujui'],tone:'green',icon:CheckCircle2,action:['View outcome','Lihat hasil'],message:['approved the report and resolved the case.','menyetujui laporan dan menyelesaikan kasus.']},
 CASE_REOPENED:{title:['Case reopened','Kasus dibuka kembali'],tone:'blue',icon:ClipboardList,action:['View assignment','Lihat penugasan'],message:['reopened the assignment.','membuka kembali penugasan.']},
 DUE_APPROACHING:{title:['Due date approaching','Tenggat mendekat'],tone:'amber',icon:Clock,action:['View case','Lihat kasus']},
 CASE_OVERDUE:{title:['Case overdue','Kasus terlambat'],tone:'red',icon:AlertTriangle,action:['Follow up','Tindak lanjuti']},
 ASSIGNMENT_OVERDUE:{title:['Assignment overdue','Penugasan terlambat'],tone:'red',icon:AlertTriangle,action:['View case','Lihat kasus']}
};
const EMPTY={notifications:[],unread_count:0,limited:false};
function relativeTime(value,language){
 const milliseconds=new Date(value).getTime()-Date.now();
 if(!Number.isFinite(milliseconds))return '';
 const seconds=Math.round(milliseconds/1000);
 const fmt=new Intl.RelativeTimeFormat(language==='id'?'id':'en',{numeric:'auto'});
 if(Math.abs(seconds)<60)return language==='id'?'Baru saja':'Just now';
 for(const [unit,size] of [['day',86400],['hour',3600],['minute',60]])if(Math.abs(seconds)>=size)return fmt.format(Math.round(seconds/size),unit);
 return fmt.format(seconds,'second');
}
function fullTime(value,language){
 const date=new Date(value);
 return Number.isFinite(+date)?date.toLocaleString(language==='id'?'id-ID':'en-GB',{timeZone:'Asia/Jakarta',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})+' WIB':'';
}
export default function CaseNotifications({language='en',refreshKey,onOpenCase}){
 const T=(en,id)=>language==='id'?id:en;
 const [open,setOpen]=useState(false),[filter,setFilter]=useState('all'),[feed,setFeed]=useState(EMPTY),[loading,setLoading]=useState(true),[writing,setWriting]=useState(false),[error,setError]=useState('');
 const active=useRef(null),request=useRef(0),mounted=useRef(false),mutating=useRef(false);
 const refresh=useCallback(async()=>{
  if(!mounted.current||mutating.current)return;
  active.current?.abort();const controller=new AbortController(),seq=++request.current;active.current=controller;
  try{const next=await caseDeskRequest('/desk/notifications','GET',null,controller.signal);if(mounted.current&&seq===request.current){setFeed(next);setError('')}}
  catch(e){if(mounted.current&&seq===request.current&&!controller.signal.aborted)setError('load')}
  finally{if(mounted.current&&seq===request.current&&!controller.signal.aborted)setLoading(false)}
 },[]);
 useEffect(()=>{
  mounted.current=true;refresh();
  const timer=window.setInterval(()=>{if(!document.hidden)refresh()},30000);
  const onVisible=()=>{if(!document.hidden)refresh()};
  document.addEventListener('visibilitychange',onVisible);window.addEventListener('focus',onVisible);
  return()=>{mounted.current=false;request.current++;active.current?.abort();window.clearInterval(timer);document.removeEventListener('visibilitychange',onVisible);window.removeEventListener('focus',onVisible)};
 },[refresh]);
 const lastKey=useRef(refreshKey);
 useEffect(()=>{if(lastKey.current!==refreshKey){lastKey.current=refreshKey;refresh()}},[refreshKey,refresh]);
 const mark=async(ids)=>{
  if(!ids.length||mutating.current)return;
  mutating.current=true;setWriting(true);active.current?.abort();const controller=new AbortController(),seq=++request.current;active.current=controller;
  try{const next=await caseDeskRequest('/desk/notifications/read','POST',{ids},controller.signal);if(mounted.current&&seq===request.current){setFeed(next);setError('')}}
  catch(e){if(mounted.current&&seq===request.current&&!controller.signal.aborted)setError('read')}
  finally{mutating.current=false;if(mounted.current&&seq===request.current){setWriting(false);setLoading(false)}}
 };
 const unread=feed.unread_count||0,items=(feed.notifications||[]).filter(n=>filter==='all'||!n.read);
 const openNotification=n=>{if(!n.read)mark([n.id]);setOpen(false);onOpenCase(n.case_id)};
 return <Popover open={open} onOpenChange={value=>{setOpen(value);if(value){setFilter('all');refresh()}}}>
  <PopoverTrigger asChild>
   <button type="button" className="cm-notification-trigger" data-testid="case-notification-bell" aria-label={T('Notifications','Notifikasi')+(unread?' · '+unread+' '+T('unread','belum dibaca'):'')} title={T('Notifications','Notifikasi')}><Bell size={19}/>{unread>0&&<span className="cm-notification-count" data-testid="notification-unread-count">{unread>99?'99+':unread}</span>}</button>
  </PopoverTrigger>
  <PopoverContent align="end" sideOffset={9} collisionPadding={12} className="cm-notifications-popover" aria-label={T('Case Management notifications','Notifikasi Manajemen Kasus')} data-i18n-exempt="true" lang={language} data-testid="case-notification-popover">
   <header className="cm-notification-head"><div className="cm-notification-heading"><h3>{T('Notifications','Notifikasi')}</h3>{unread>0&&<span className="cm-notification-new">{unread} {T('new','baru')}</span>}</div><button className="cm-notification-read-all" type="button" disabled={!unread||writing} onClick={()=>mark((feed.notifications||[]).filter(n=>!n.read).map(n=>n.id))}>{T('Mark all as read','Tandai semua dibaca')}</button></header>
   <div className="cm-notification-tabs" role="group" aria-label={T('Filter notifications','Filter notifikasi')}><button type="button" aria-pressed={filter==='all'} onClick={()=>setFilter('all')}>{T('All','Semua')}</button><button type="button" aria-pressed={filter==='unread'} onClick={()=>setFilter('unread')}>{T('Unread','Belum dibaca')}{unread>0?' ('+unread+')':''}</button></div>
   {error&&<div className="cm-notification-error" role="alert"><span>{error==='read'?T('Could not mark notifications as read.','Tidak dapat menandai notifikasi dibaca.'):T('Could not refresh notifications.','Tidak dapat memuat ulang notifikasi.')}</span><button type="button" onClick={refresh}><RefreshCw size={12}/>{T('Retry','Coba lagi')}</button></div>}
   <div className="cm-notification-list" role="list">
    {loading&&!items.length?<div className="cm-notification-empty">{T('Loading notifications…','Memuat notifikasi…')}</div>:!items.length?<div className="cm-notification-empty"><CheckCircle2 size={26}/><strong>{filter==='unread'?T("You're all caught up.","Semua notifikasi telah dibaca."):T('No notifications yet','Belum ada notifikasi')}</strong></div>:items.map(n=>{
     const cfg=TYPES[n.kind]||{title:['Case update','Pembaruan kasus'],tone:'gray',icon:Bell,action:['View case','Lihat kasus']};
     const Icon=cfg.icon,reference=caseReference({id:n.case_id,created_at:n.case_created_at});
     const message=cfg.message?(n.actor_name?n.actor_name+' '+T(...cfg.message):T(...cfg.title)):T('Due date: ','Tenggat: ')+displayDate(n.due_date,language)+' WIB';
     return <div role="listitem" key={n.id}><button type="button" className={'cm-notification-row '+(!n.read?'cm-notification-unread':'')} onClick={()=>openNotification(n)} data-testid="case-notification-row" data-kind={n.kind}>
      <span className={'cm-notification-icon cm-notification-'+cfg.tone}><Icon size={17}/></span>
      <span className="cm-notification-main"><span className="cm-notification-row-heading"><strong>{T(...cfg.title)}</strong><time dateTime={n.at} title={fullTime(n.at,language)}>{relativeTime(n.at,language)}</time>{!n.read&&<i className="cm-notification-dot" aria-label={T('Unread','Belum dibaca')}/>}</span><small className="cm-notification-ref">{reference}</small><span className="cm-notification-case-title">{n.title||T('Untitled assignment','Penugasan tanpa judul')}</span><span className="cm-notification-message">{message}</span><span className="cm-notification-action">{n.handled?<span className="cm-notification-handled"><CheckCircle2 size={12}/>{T('Handled','Ditangani')}</span>:n.requires_action?<span>{T(...cfg.action)}</span>:<span>{cfg.action&&['CASE_RESOLVED','REPORT_APPROVED'].includes(n.kind)?T(...cfg.action):T('View case','Lihat kasus')}</span>}<ChevronRight size={13}/></span></span>
     </button></div>
    })}
   </div>
   {feed.limited&&<div className="cm-notification-footer">{T('Showing recent notifications. Older activity is available in case history.','Menampilkan notifikasi terbaru. Aktivitas lama tersedia di riwayat kasus.')}</div>}
  </PopoverContent>
 </Popover>;
}
