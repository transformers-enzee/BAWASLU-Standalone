// Explicit QA opt-in does not grant any permission. The server still authorizes the GET.
export function canShowGate1PilotDiagnostics(access,requested){
  return requested==='1'
    && access?.status==='Active'
    && access?.role==='National Administrator'
    && access?.geographic_scope==='Nationwide'
    && access?.permissions?.administration===true
    && access?.permissions?.view_intelligence===true;
}
