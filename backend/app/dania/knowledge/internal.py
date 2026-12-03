"""Fixed, authenticated, read-only upstream BAWASLU API adapter.
No database connection, arbitrary URL, write action, shared service token or fallback.
"""
import json
import os
import re
from urllib.parse import urlsplit
import httpx
from fastapi import HTTPException
from app.access import has
from app.unified_ai.saved import score

MAX_RESPONSE=8*1024*1024
MODULES=("SOCIAL_LISTENING","CANDIDATE_TRACKING","REVIEWED_INTELLIGENCE","COMMAND_CENTRE","ACTION_DESK")
def enabled():
    return os.getenv("DANIA_INTERNAL_MODEL_PROCESSING_ALLOWED","").lower().strip() in ("true","1")

def modules_for(question):
    q=question.casefold()
    keys={
      "SOCIAL_LISTENING":r"social listening|social media|media sosial|monitoring|percakapan|mention|inbox",
      "CANDIDATE_TRACKING":r"candidate|kandidat|calon|watchlist|pelacakan",
      "REVIEWED_INTELLIGENCE":r"reviewed intelligence|validated|verified|intelijen|terverifikasi|validated intelligence",
      "COMMAND_CENTRE":r"command cent(er|re)|pusat komando|dashboard|indikator|ringkasan risiko",
      "ACTION_DESK":r"action desk|casework|assignment|penugasan|case status|status kasus|tindak lanjut"}
    return [k for k,v in keys.items() if re.search(v,q)] or list(MODULES)

def origin():
    raw=os.getenv("DANIA_INTERNAL_API_ORIGIN","").strip().rstrip("/")
    try:
        u=urlsplit(raw)
        if u.scheme!="https" or not u.hostname or u.username or u.password or u.path or u.query or u.fragment or u.port not in (None,443):
            raise ValueError()
        # Configured by trusted administrator, never supplied by a question.
        if u.hostname in ("localhost","127.0.0.1") or "." not in u.hostname:raise ValueError()
    except ValueError:raise HTTPException(503,"Approved upstream BAWASLU HTTPS origin is not configured") from None
    return raw

def identity_matches(local,remote_user,remote):
    if not has(local,"view_intelligence") or not has(remote,"view_intelligence"):return False
    if not local.get("email") or local["email"].casefold()!=str(remote_user.get("email","")).casefold():return False
    if str(remote.get("id"))!=str(remote_user.get("id")):return False
    # Exact matched scope avoids cross-deployment privilege widening. The
    # upstream still enforces its own per-record permissions on each request.
    if local.get("geographic_scope")!=remote.get("geographic_scope"):return False
    if local.get("geographic_scope") not in ("Nationwide","Province","Regency/City","Regency / City"):return False
    for field in ("province_code","regency_city_code"):
        if str(local.get(field) or "")!=str(remote.get(field) or ""):return False
    if local["geographic_scope"]!="Nationwide" and not local.get("province_code"):return False
    if local["geographic_scope"] in ("Regency/City","Regency / City") and not local.get("regency_city_code"):return False
    return True

def _object(client,method,path,body=None):
    opts={} if body is None else {"json":body}
    with client.stream(method,path,**opts) as response:
        if response.status_code in (401,403):raise HTTPException(403,"Upstream officer access denied")
        response.raise_for_status()
        out=bytearray()
        for chunk in response.iter_bytes(chunk_size=65536):
            out.extend(chunk)
            if len(out)>MAX_RESPONSE:raise HTTPException(503,"Upstream response exceeds bounded retrieval")
        value=json.loads(out)
        if not isinstance(value,dict):raise ValueError("Invalid upstream response")
        return value

def _rows(data,key):
    value=data.get(key)
    if not isinstance(value,list):raise ValueError("Invalid upstream data contract")
    return [x for x in value if isinstance(x,dict)]

def _read(client,path,action,data=None,ident=None):
    # Only call exact known read actions, never dispatch model-produced names.
    allowed={
       "/api/functions/socialListening":{"campaignIntelligenceInbox"},
       "/api/functions/registry":{"watchlistSummary","watchlistCapturedFeed"},
       "/api/functions/intelligence":{"list"}}
    if action not in allowed.get(path,set()):raise ValueError("Read action not permitted")
    body={"action":action,"data":data or {}}
    if ident is not None:body["id"]=ident
    return _object(client,"POST",path,body)

def _source(module,ident,title,excerpt,date="",url="",status=""):
    return {"group":"INTERNAL","module":module,"record_id":str(ident)[:120],
            "title":str(title or module)[:240],"excerpt":str(excerpt or "")[:2200],
            "date":str(date or "")[:32],"url":"","status":str(status or "")[:160],
            "locator":module+" · record "+str(ident)[:120]}

def _rank(question,rows,limit=5):
    ranked=sorted(rows,key=lambda x:score(question,x["title"]+" "+x["excerpt"]),reverse=True)
    return ranked[:limit]

def collect(local,question,token,requested=None,transport=None):
    if not enabled():raise HTTPException(503,"Internal model processing has not been authorised by the administrator")
    if not isinstance(token,str) or not 12<=len(token)<=4096 or re.search(r"\s",token):
        raise HTTPException(403,"Provide your own authorised upstream BAWASLU session token")
    base=origin()
    selected=requested or modules_for(question)
    if any(x not in MODULES for x in selected):raise HTTPException(422,"Invalid internal module")
    rows=[];statuses={}
    try:
        with httpx.Client(base_url=base,headers={"Authorization":"Bearer "+token},timeout=httpx.Timeout(20,connect=5),
                          follow_redirects=False,trust_env=False,transport=transport) as client:
            me=_object(client,"GET","/api/auth/me")
            access=_object(client,"POST","/api/functions/getMyEffectiveAccess",{}).get("access")
            if not isinstance(access,dict) or not identity_matches(local,me,access):
                raise HTTPException(403,"Upstream identity or assigned jurisdiction does not match this DANIA officer")
            for module in selected:
                found=[]
                try:
                    if module=="SOCIAL_LISTENING":
                        result=_read(client,"/api/functions/socialListening","campaignIntelligenceInbox",{"paged":True,"page_size":50})
                        for row in _rows(result,"findings"):
                            if not row.get("id"):continue
                            found.append(_source(module,row["id"],"Captured social evidence · "+str(row.get("platform","")),
                               row.get("text_content"),row.get("published_at"),status="Captured/assessed signal; not a legal finding"))
                    elif module=="CANDIDATE_TRACKING":
                        result=_read(client,"/api/functions/registry","watchlistSummary")
                        candidates=_rows(result,"items")
                        for row in candidates:
                            if not row.get("id"):continue
                            found.append(_source(module,row["id"],row.get("name"),
                              "Registered candidate. Monitoring priority: "+str(row.get("priority",""))+"; status: "+str(row.get("status","")),status="Registry, not a finding of misconduct"))
                        matches=[x for x in candidates if str(x.get("name","")).strip() and str(x["name"]).casefold() in question.casefold()]
                        for candidate in matches[:2]:
                            ident=str(candidate.get("id",""))
                            if not ident.isdigit():continue
                            feed=_read(client,"/api/functions/registry","watchlistCapturedFeed",{"page":1,"page_size":20},ident)
                            for row in _rows(feed,"posts"):
                                if not row.get("id"):continue
                                found.append(_source(module,row["id"],str(candidate["name"])+" · "+str(row.get("relation","")),
                                  row.get("text"),row.get("published_at"),status=str(row.get("match_method",""))+"; stored post, not legal determination"))
                    elif module=="REVIEWED_INTELLIGENCE":
                        result=_read(client,"/api/functions/intelligence","list")
                        for row in _rows(result,"items"):
                            if row.get("review_status")!="Validated as Relevant Intelligence" or not row.get("intelligence_id"):continue
                            found.append(_source(module,row["intelligence_id"],row.get("title"),
                              row.get("original_content"),row.get("publication_datetime") or row.get("publication_date"),
                              status="Validated as relevant; evidence verification: "+str(row.get("verification_status","unknown"))))
                    elif module=="COMMAND_CENTRE":
                        result=_object(client,"POST","/api/functions/commandCenter",{"period":"7d"})
                        if not isinstance(result.get("period"),dict) or not isinstance(result.get("indicators"),dict):raise ValueError("Invalid dashboard snapshot")
                        snapshot={key:result.get(key) for key in ("period","scope","indicators","coverage")}
                        found.append(_source(module,"authorized-7d-snapshot","Command Centre · authorized seven-day snapshot",
                            json.dumps(snapshot,ensure_ascii=False),result.get("generated_at"),status="Scoped aggregate; not independent evidence"))
                    else:
                        result=_object(client,"GET","/api/casework/cases")
                        for row in _rows(result,"cases"):
                            if row.get("id") is None:continue
                            info={k:row.get(k) for k in ("status","target_department","target_province","source_type","source_id","updated_at")}
                            found.append(_source(module,row["id"],row.get("title"),json.dumps(info,ensure_ascii=False),
                                row.get("updated_at"),status="Authorized case status; not adjudication"))
                    found=[x for x in found if x["excerpt"].strip()]
                    rows.extend(_rank(question,found,5))
                    statuses[module]={"status":"AVAILABLE" if found else "NO_VISIBLE_RECORDS","sampled":len(found),"selected":min(len(found),5)}
                except (httpx.HTTPError,ValueError,TypeError,KeyError,HTTPException):
                    statuses[module]={"status":"UNAVAILABLE_OR_DENIED","sampled":0,"selected":0}
            # Recheck officer access immediately before returning any collected evidence.
            latest=_object(client,"POST","/api/functions/getMyEffectiveAccess",{}).get("access")
            if not isinstance(latest,dict) or not identity_matches(local,me,latest):
                raise HTTPException(403,"Upstream officer access changed")
    except HTTPException:raise
    except (httpx.HTTPError,ValueError,TypeError,KeyError):
        raise HTTPException(503,"Authorised BAWASLU read API is unavailable") from None
    return rows,statuses

def verify(local,token,transport=None):
    if not enabled() or not isinstance(token,str) or not 12<=len(token)<=4096 or re.search(r"\s",token):
        raise HTTPException(403,"Upstream officer access unavailable")
    try:
        with httpx.Client(base_url=origin(),headers={"Authorization":"Bearer "+token},timeout=httpx.Timeout(20,connect=5),
                          follow_redirects=False,trust_env=False,transport=transport) as client:
            me=_object(client,"GET","/api/auth/me")
            access=_object(client,"POST","/api/functions/getMyEffectiveAccess",{}).get("access")
            if not isinstance(access,dict) or not identity_matches(local,me,access):
                raise HTTPException(403,"Upstream officer access changed")
    except HTTPException:raise
    except (httpx.HTTPError,ValueError,TypeError,KeyError):
        raise HTTPException(503,"Could not revalidate upstream officer access") from None
