// Visibility is not authorization. Every API action retains server-side checks.
export function canUseDev1Tools(access,{demo=false}={}){
 return !demo&&access?.status==='Active'&&access.permissions?.view_intelligence===true&&
  access.permissions?.administration===true&&['National Administrator','Provincial Administrator'].includes(access.role);
}
export function showDev1Tools(access,search,{demo=false}={}){
 return canUseDev1Tools(access,{demo})&&new URLSearchParams(search).get('dev1_qa')==='1';
}
export function changePlatformSelection(current,platform,checked){
 return checked?(current.includes(platform)?[...current]:[...current,platform]):current.filter(x=>x!==platform);
}
