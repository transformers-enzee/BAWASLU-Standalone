import {useCallback,useEffect,useState} from 'react';

// A directory may restore its selection on a hard refresh of *that directory*.
// An in-app visit, including returning via the sidebar, always starts in Grid.
// Keep route visits in memory so a subsequent SPA visit cannot accidentally
// replay a choice from an earlier refresh in the same browser document.
const mountedDirectories=new Set();

function reloadedAtDirectory(pathname){
 try{
  const navigation=window.performance?.getEntriesByType?.('navigation')?.[0];
  if(navigation?.type!=='reload')return false;
  const opened=new URL(navigation.name);
  // A refreshed candidate profile is not a refreshed candidate directory.
  return opened.pathname===pathname&&!opened.searchParams.has('person')&&!opened.searchParams.has('create');
 }catch{return false}
}

export function useRefreshOnlyDirectoryView(pathname){
 const storageKey='bawaslu-listening-directory-view:'+pathname;
 const [view,setViewState]=useState(()=>{
  if(mountedDirectories.has(pathname)||!reloadedAtDirectory(pathname))return 'grid';
  try{return window.sessionStorage.getItem(storageKey)==='list'?'list':'grid'}
  catch{return 'grid'}
 });
 useEffect(()=>{mountedDirectories.add(pathname)},[pathname]);
 useEffect(()=>{
  try{window.sessionStorage.setItem(storageKey,view)}catch{}
 },[storageKey,view]);
 const setView=useCallback(next=>{
  const selected=next==='list'?'list':'grid';
  try{window.sessionStorage.setItem(storageKey,selected)}catch{}
  setViewState(selected);
 },[storageKey]);
 return [view,setView];
}
