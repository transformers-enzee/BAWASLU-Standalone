"""Case Management desk on the existing authorized case/report/audit store.

Desk metadata is versioned in immutable CaseTransition events; no parallel
case registry, mock officers, browser storage, provider calls or schema change.
"""
import base64
import binascii
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import casework as cw
from .access import profile, has, audit
from .auth import current_user
from .db import get_db
from .models import User, AccessGrant

router = APIRouter(prefix="/api/casework/desk", tags=["case-management"])
PREFIX = "DESK_"
PRIORITIES = ("No priority", "Urgent")
CC_ROLES = ("National Administrator", "Provincial Administrator")
DOCUMENT_EVENT = "CASE_DOCUMENT"
STAGES = ("DRAFT", "ASSIGNED", "INVESTIGATING", "INFORMATION", "SUBMITTED", "REVISION", "APPROVED", "RESOLVED")
WORKING = ("INVESTIGATING", "REVISION")
WIB = timezone(timedelta(hours=7))


def wib_today():
    return datetime.now(WIB).date()


def latest_metadata(db, ids):
    if not ids:
        return {}
    q = db.query(cw.CaseTransition.case_id, func.max(cw.CaseTransition.id).label("event_id")).filter(
        cw.CaseTransition.case_id.in_(ids), cw.CaseTransition.action.like("DESK_%")
    ).group_by(cw.CaseTransition.case_id).subquery()
    rows = db.query(cw.CaseTransition).join(q, q.c.event_id == cw.CaseTransition.id).all()
    return {r.case_id: cw._json(r.details_json, {}).get("metadata", {}) for r in rows}


def is_desk_case(db, case_id):
    return db.query(cw.CaseTransition.id).filter(
        cw.CaseTransition.case_id == case_id, cw.CaseTransition.action.like("DESK_%")).first() is not None


def _case(db, p, uid, case_id, *, lock=False):
    q = db.query(cw.CaseAssignment).filter_by(id=case_id)
    c = (q.with_for_update() if lock else q).one_or_none()
    if not c or not desk_visible(c,p,uid,latest_metadata(db,[case_id]).get(case_id)):
        raise HTTPException(404, "Case not found")
    return c


def is_coordinator(p):
    return p.get("role") in CC_ROLES and has(p,"add_intelligence") and has(p,"human_validation")


def desk_visible(c,p,uid,m=None):
    if not cw._visible(c,p,uid) or (m and m.get("stage")=="DISCARDED"):
        return False
    return is_coordinator(p) or (c.assignee_id==uid and (not m or m.get("stage")!="DRAFT"))


def desk_query(db,p,uid):
    q=cw._authorized_cases_query(db,p,uid)
    return q if is_coordinator(p) else q.filter(cw.CaseAssignment.assignee_id==uid)


def _coordinator(c,p,uid):
    return is_coordinator(p) and cw._editable(c,p,uid)


def _worker(c,p,uid):
    # Preserve the ability of a pre-existing administrator assignee to read,
    # but only Analyst/Officer accounts perform new investigations.
    return not is_coordinator(p) and cw._editable(c,p,uid) and c.assignee_id==uid and cw._team(p)==(c.target_scope,c.target_province)


def _date(value, required=False):
    if not value and not required:
        return ""
    try:
        day = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise HTTPException(422, "Choose a valid due date (WIB)")
    if day < wib_today():
        raise HTTPException(422, "Due date cannot be in the past (WIB)")
    return day.isoformat()


def _officer(db, scope, province, uid, *, approver=False):
    if uid is None:
        return None
    cw._assignee(db, scope, province, uid)
    grant = db.query(AccessGrant).filter_by(user_id=uid).one_or_none()
    perms = cw._json(grant.permissions_json, {}) if grant else {}
    if not grant or grant.access_role in CC_ROLES or not perms.get("add_intelligence") is True:
        raise HTTPException(422, "Select an authorized receiving officer or independent reviewer")
    return uid


def _origin_ref(domain, card):
    return {"domain": domain, "title_en": card["title"]["en"], "evidence_ids": sorted(set(card["evidence_ids"]))}


def _origin_key(ref):
    return hashlib.sha256(json.dumps(ref, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class PriorityOrigin(BaseModel):
    domain: Literal["electoral", "reputation", "candidate"]
    signature: str = Field(min_length=1,max_length=128)
    card_index: int = Field(default=0,ge=0,le=49)
    priority_id: str = Field(default="",max_length=100)
    period_days: int = 30
    jurisdiction: str = Field(default="all",max_length=128)
    tier: str = Field(default="all",max_length=30)
    date_from: str | None = None
    date_to: str | None = None
    region: str = Field(default="",max_length=160)
    topic: str = Field(default="",max_length=160)


class PrepareCase(BaseModel):
    origin: PriorityOrigin | None = None
    evidence_keys: list[str] = Field(default_factory=list,max_length=24)
    source_type: Literal["SOCIAL","INTELLIGENCE"] = "SOCIAL"
    source_id: str = Field(default="",max_length=72)
    campaign_id: int | None = None
    title: str = Field(default="",max_length=240)
    objective: str = Field(default="",max_length=2400)
    department: str = ""
    target_scope: Literal["NATIONAL","PROVINCE"] = "NATIONAL"
    target_province: str = ""
    assignee_id: int | None = None
    approver_id: int | None = None
    due_date: str = ""
    priority: Literal["No priority","Urgent","Normal","High"] = "No priority"
    actions: list[str] = Field(default_factory=list,max_length=12)
    send: bool = False


def _review_complete(row):
    return bool(row.get("source_stage")=="OFFICER_REVIEWED" and row.get("officer_review") and not row.get("missing_fields"))


def _priority_source(db,p,cid,rid,domain,*,review_complete=False,reviewed_province=""):
    """Attach a current cited source for verification, not a Human Review decision.

    Always check access to the actual campaign/post. A province mentioned by
    AI is not a verified receiving jurisdiction.
    """
    from .jurisdiction_review import scoped_post, jurisdiction_status
    try:
        campaign,post,relevant=scoped_post(db,p,cid,rid)
    except (ValueError,PermissionError):
        raise HTTPException(403,"Evidence no longer available")
    if relevant and domain!="reputation":
        src=cw._source(db,p,"SOCIAL",str(post.id),campaign.id)
    else:
        location=jurisdiction_status(db,campaign.id,post.id,post)
        label,type_={"reputation":("Institutional feedback","BAWASLU_ISSUE"),
                     "electoral":("Electoral process","ELECTORAL_ISSUE"),
                     "candidate":("Candidate monitoring","CANDIDATE")}[domain]
        src={"source_type":"SOCIAL","source_id":str(post.id),"campaign_id":campaign.id,
             "title":cw._clean(post.text_content,170),"excerpt":(post.text_content or "")[:950],
             "source_url":post.canonical_url or "","tags":[{"type":type_,"label":label,"verified":False}],
             "suggested_provinces":[],"verified_province":location.get("incident_province") if location.get("incident_jurisdiction_verified") else ""}
    if review_complete and reviewed_province:
        src["verified_province"]=reviewed_province
    src["review_required"]=not review_complete
    return src


def _candidate_sources(db,p,origin,keys,*,list_eligible=False,catalog=False):
    from . import candidate_intelligence_landscape as ci
    from .models import CampaignEvidence, MonitoringCampaign, SocialListeningResult, AuditEvent
    from .access import allowed
    from .inbox_gate_integrity import GATE1_AUDIT_SUBJECT
    from .inbox_publication_gate import OPERATIONAL_ACTION
    from .command_centre_reviewed import classify_pair,DECISION_ACTION,is_routing_qa
    try: candidates,scope,key=ci._scope(db,p,origin.model_dump())
    except (ValueError,PermissionError): raise HTTPException(422,"Invalid Candidate Intelligence scope")
    row,_=ci._get_row(db,p,key)
    if not ci._valid_row(row) or row.updated_at.isoformat()+"Z"!=origin.signature:
        raise HTTPException(409,"Candidate Intelligence changed; refresh the priority")
    report=json.loads(row.result_json)
    item=next((a for a in report.get("priorities",[]) if a["id"]==origin.priority_id),None)
    if not item: raise HTTPException(409,"Priority unavailable")
    evidence=ci._cited_authorized_evidence(db,p,candidates,scope,report,item["evidence_ids"])
    # Catalog titles must not disclose a report whose citations are no longer
    # visible to the coordinator.
    if catalog and (not evidence or {str(post["id"]) for post in evidence}!=set(map(str,item["evidence_ids"]))):
        raise HTTPException(409,"Candidate evidence changed; refresh intelligence")
    mapped={}
    for post in evidence:
        rid=int(post["id"])
        source=db.get(SocialListeningResult,rid)
        if not source: continue
        fallback=None
        for link in db.query(CampaignEvidence).filter(CampaignEvidence.result_id==rid,CampaignEvidence.match_method!="WATCHLIST_ACCOUNT").order_by(CampaignEvidence.campaign_id).all():
            campaign=db.get(MonitoringCampaign,link.campaign_id)
            if not campaign or not allowed(p,campaign) or is_routing_qa(campaign,source): continue
            def event(action):
                return db.query(AuditEvent).filter_by(subject_type=GATE1_AUDIT_SUBJECT,subject_id=f"{campaign.id}:{rid}",action=action).order_by(AuditEvent.id.desc()).first()
            valid=classify_pair(campaign,source,event(DECISION_ACTION),event(OPERATIONAL_ACTION))
            complete=bool(valid and valid.get("operations"))
            try:
                src=_priority_source(db,p,campaign.id,rid,"candidate",review_complete=complete,
                                     reviewed_province=(valid or {}).get("province") or "")
            except HTTPException: continue
            # Retain the existing preference for a fully reviewed link, but an
            # authorized current citation may also be assigned for verification.
            if complete:
                mapped[str(rid)]=src;break
            if fallback is None: fallback=src
        if str(rid) not in mapped and fallback is not None:
            mapped[str(rid)]=fallback
    if list_eligible: keys=list(mapped)[:24]
    if (not keys and not list_eligible) or not set(keys)<=set(mapped): raise HTTPException(422,"Select current authorized candidate evidence linked to a monitoring campaign")
    canonical=[f'{x["campaign_id"]}:{x["source_id"]}' for x in mapped.values()]
    ref={"domain":"candidate","title_en":item["title_en"],"evidence_ids":sorted(canonical),"priority_id":item["id"],"candidate_evidence_ids":sorted(str(x) for x in item["evidence_ids"])}
    card={"intelligence":{"en":item.get("finding_en",""),"id":item.get("finding_id","")},"why":item.get("outcome_en",""),"actions":[item.get("action_en",""),*item.get("supporting_steps_en",[])]}
    return [mapped[k] for k in sorted(set(keys))],ref,card


def _priority_sources(db,p,origin,keys,*,list_eligible=False):
    """Resolve current cited evidence within the authorized scope. Human Review
    status is retained, but is not a prerequisite for an internal assignment.
    Never trust title, source text, role or evidence IDs sent by UI."""
    if origin.domain=="candidate": return _candidate_sources(db,p,origin,keys,list_eligible=list_eligible)
    from .command_centre_reviewed import reviewed_summary
    from .inbox_human_decisions import _electoral_scan_slots
    from .inbox_human_gate import _read_enabled
    from . import electoral_ai_briefing as ea, bawaslu_ai_briefing as ba
    _read_enabled()
    if not _electoral_scan_slots.acquire(timeout=20):
        raise HTTPException(503,"Intelligence is busy; retry shortly")
    try:
        inputs={}
        rep=origin.domain=="reputation"
        kwargs={"bawaslu_workspace":True,"bawaslu_briefing_input":inputs} if rep else {
            "electoral_workspace":True,"electoral_compact":True,"briefing_input":inputs}
        summary=reviewed_summary(db,p,origin.date_from,origin.date_to,region=origin.region,topic=origin.topic,**kwargs)
        snapshot=inputs.get("snapshot")
        if not summary.get("complete") or not snapshot or snapshot.signature!=origin.signature:
            raise HTTPException(409,"Intelligence changed. Return to the priority action and refresh.")
        state=(ba if rep else ea).state(db,p,inputs["selection"],snapshot)
        cards=(state.get("result") or {}).get("output",{}).get("priorities",[])
        if state.get("status")!="CURRENT" or origin.card_index>=len(cards):
            raise HTTPException(409,"Current priority action unavailable; refresh intelligence")
        card=cards[origin.card_index]
        allowed_ids=set(card["evidence_ids"])
        if list_eligible:
            keys=[k for k in dict.fromkeys(card["evidence_ids"]) if k in snapshot.evidence][:24]
        if (not keys and not list_eligible) or not set(keys).issubset(allowed_ids & set(snapshot.evidence)):
            raise HTTPException(422,"Select evidence belonging to the current priority action")
        sources=[]
        for key in sorted(set(keys)):
            row=snapshot.evidence[key]
            cid,rid=key.split(":")
            sources.append(_priority_source(db,p,cid,rid,origin.domain,
                review_complete=_review_complete(row),reviewed_province=row.get("province") or ""))
        return sources,_origin_ref(origin.domain,card),card
    finally:
        _electoral_scan_slots.release()


def _candidate_origin_identity(ref):
    if ref and ref.get("domain")=="candidate":
        return (ref.get("priority_id"),ref.get("title_en"),tuple(sorted(set(ref.get("candidate_evidence_ids") or []))))
    return None


def _visible_active_origin(db,p,uid,origin_key,exclude=None,*,origin=None):
    if not origin_key:
        return None
    # A source-row lock serializes requests for the same priority. Read all
    # desk events rather than the 300-case presentation window. Only return
    # an existing ID if the requesting officer may see the case.
    q=db.query(cw.CaseAssignment).filter(cw.CaseAssignment.status!="CLOSED")
    if exclude:
        q=q.filter(cw.CaseAssignment.id!=exclude)
    ids=[x[0] for x in q.with_entities(cw.CaseAssignment.id).all()]
    candidate_identity=_candidate_origin_identity(origin)
    for cid,m in latest_metadata(db,ids).items():
        # The monitored candidate citations are stable even when Human Review
        # changes which campaign links can be attached. Match legacy cases too.
        if m.get("origin_key")==origin_key or (candidate_identity and candidate_identity==_candidate_origin_identity(m.get("origin"))):
            if not desk_visible(db.get(cw.CaseAssignment,cid),p,uid,m):
                raise HTTPException(409,"An active assignment already exists for this priority")
            return cid
    return None


def _event(db,c,p,uid,action,meta,note=""):
    c.updated_at=datetime.utcnow()
    db.add(cw.CaseTransition(case_id=c.id,actor_id=uid,action=PREFIX+action,
        details_json=json.dumps({"metadata":meta,"note":note},ensure_ascii=False)))
    # audit commits case, report, metadata and audit together.
    audit(db,p,"CaseAssignment",c.id,PREFIX+action,{"stage":meta["stage"],"note":note})


def _legacy_stage(c, report):
    if c.status=="CLOSED": return "RESOLVED"
    if report and report.status=="APPROVED": return "APPROVED"
    if report and report.status=="SUBMITTED": return "SUBMITTED"
    if report and report.status=="RETURNED": return "REVISION"
    return {"OPEN":"ASSIGNED","ASSIGNED":"ASSIGNED","IN_REVIEW":"INVESTIGATING","NEEDS_INFORMATION":"INFORMATION"}.get(c.status,"ASSIGNED")


def _row(c, meta, report=None):
    v=cw._case_view(c)
    v.update({"managed":bool(meta),"stage":meta.get("stage") if meta else _legacy_stage(c,report),
        "priority":("Urgent" if meta.get("priority")=="Urgent" else "No priority") if meta else None,"due_date":meta.get("due_date","") if meta else "",
        "origin":meta.get("origin") if meta else None,"approver_id":meta.get("approver_id") if meta else None,
        "returned":meta.get("returned") if meta and meta.get("stage")=="DRAFT" else None,
        "checklist_total":len(meta.get("actions",[])) if meta else 0,
        "checklist_done":sum(bool(a.get("done")) for a in meta.get("actions",[])) if meta else 0})
    return v


def _desk_options(user,db,p):
    opts=cw.options(user,db)
    opts.update(can_create=is_coordinator(p),case_role="coordinator" if is_coordinator(p) else "officer")
    # Only actual members of receiving/approval teams enter the dropdowns.
    grants={g.user_id:g for g in db.query(AccessGrant).filter(AccessGrant.user_id.in_([o["id"] for o in opts["officers"]])).all()}
    for o in opts["officers"]:
        grant=grants.get(o["id"])
        perms=cw._json(grant.permissions_json,{}) if grant else {}
        o.update(can_receive=bool(grant and perms.get("add_intelligence") is True and grant.access_role not in CC_ROLES),can_approve=bool(grant and grant.access_role in CC_ROLES and perms.get("human_validation") is True))
    return opts


@router.get("/board")
def board(user: User=Depends(current_user),db: Session=Depends(get_db),offset:int=0):
    p=profile(db,user);cw._require(p)
    if offset<0 or offset>1000000: raise HTTPException(422,"Invalid board offset")
    rows=desk_query(db,p,user.id).order_by(cw.CaseAssignment.updated_at.desc(),cw.CaseAssignment.id.desc()).offset(offset).limit(301).all()
    more=len(rows)>300;rows=rows[:300]
    ids=[c.id for c in rows];metadata=latest_metadata(db,ids);reports=cw._current_report_ids(db,ids)
    rows=[c for c in rows if desk_visible(c,p,user.id,metadata.get(c.id))]
    opts=_desk_options(user,db,p)
    result=[]
    for c in rows:
        m=metadata.get(c.id);r=reports.get(c.id)
        item=_row(c,m,r)
        if m:
            permissions=_permissions(c,p,user.id,m,r)
            item["permissions"]=permissions
        result.append(item)
    return {"cases":result,"options":opts,"window_limit":300,"limited":more,"next_offset":offset+300 if more else None}


@router.get("/links")
def links(user: User=Depends(current_user),db: Session=Depends(get_db)):
    p=profile(db,user);cw._require(p)
    cases=desk_query(db,p,user.id).all()
    metadata=latest_metadata(db,[c.id for c in cases])
    return {"links":[{"case_id":c.id,"stage":m["stage"],"origin":m["origin"]} for c in cases if (m:=metadata.get(c.id)) and m.get("origin") and desk_visible(c,p,user.id,m)]}


CATALOG_PERIODS = (7,14,30,90)
CATALOG_LOOKBACK_DAYS = 30
CATALOG_LIMIT = 24


def _saved_briefing_selections(db,p,policy,*,reputation=False):
    """Discover existing unfiltered cache keys without triggering a scan or AI.
    A rolling report saved yesterday has a different WIB cache key today.
    Try today's keys and recent saved window ends; revalidate the exact saved
    selection before displaying it. The one-way legacy key cannot enumerate
    arbitrary custom/topic/region filters.
    """
    from .models import ElectoralBriefingCache
    from sqlalchemy.exc import SQLAlchemyError
    today=wib_today()
    selections=[]
    def add(days,start,end):
        selection={"date_from":start or "", "date_to":end or "", "topic":"", "region":""}
        if not reputation: selection["region_basis"]="either"
        selections.append((days,start,end,policy.selection_key(p,selection)))
    add(0,None,None)
    for days in CATALOG_PERIODS:
        for age in range(CATALOG_LOOKBACK_DAYS+1):
            end=today-timedelta(days=age)
            add(days,(end-timedelta(days=days-1)).isoformat(),end.isoformat())
    try:
        cached={row[0] for row in db.query(ElectoralBriefingCache.key).filter(
            ElectoralBriefingCache.key.in_([x[3] for x in selections]),
            ElectoralBriefingCache.payload_json!="", ElectoralBriefingCache.signature!="").all()}
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503,"Saved intelligence cache unavailable")
    found=[]; counts={}
    for days,start,end,key in selections:
        # One recent fallback when today's saved result no longer matches
        # current authorized evidence; never scan all historical cache keys.
        if key in cached and counts.get(days,0)<(1 if days==0 else 2):
            found.append((days,start,end))
            counts[days]=counts.get(days,0)+1
    return found


def _catalog_row(p,origin,title,title_id,actions,priority_id,cited,eligible,days):
    scope,province=cw._team(p)
    scoped=[r for r in eligible if scope=="NATIONAL" or r.get("verified_province")==province]
    locations=sorted({r["verified_province"] for r in scoped if r.get("verified_province")})
    return {"origin":origin.model_dump(),"title":title,"title_id":title_id or title,
            "actions":actions,"priority_id":priority_id,"cited_count":cited,
            "sources":scoped[:24],"locations":locations,"period_days":days,
            "review_required":not bool(eligible) or any(r.get("review_required") for r in scoped),"scope_blocked":bool(eligible and not scoped)}


@router.get("/priorities/{domain}")
def available_priorities(domain: Literal["electoral","reputation","candidate"],user:User=Depends(current_user),db:Session=Depends(get_db)):
    """Read-only priority catalog. Review status is informational; no case or
    Human Review decision is created by listing current priorities."""
    p=profile(db,user);cw._require(p);_need(is_coordinator(p),"Only a Case Coordinator can prepare assignments")
    return priority_catalog(db,p,domain)


def priority_catalog(db,p,domain):
    """Shared scoped read for existing assignment catalog and Rapid Response."""
    cw._require(p)
    result=[];seen=set(); saved_count=0;current_count=0
    def finish():
        status="READY" if result else "NO_PRIORITIES" if current_count else "REFRESH_REQUIRED" if saved_count else "NO_SAVED"
        return {"priorities":result,"status":status}
    if domain=="candidate":
        from . import candidate_intelligence_landscape as ci
        for days in (30,7,14,90):
            try: candidates,scope,key=ci._scope(db,p,{"period_days":days,"jurisdiction":"all","tier":"all"})
            except (ValueError,PermissionError): continue
            row,_=ci._get_row(db,p,key)
            if not ci._valid_row(row): continue
            saved_count+=1
            report=json.loads(row.result_json)
            items=report.get("priorities",[])[:10]
            if not items: current_count+=1
            for i,item in enumerate(items):
                refs=tuple(sorted(set(map(str,item.get("evidence_ids",[])))))
                identity=(item["title_en"],refs)
                if not refs or identity in seen: continue
                origin=PriorityOrigin(domain=domain,signature=row.updated_at.isoformat()+"Z",
                                      card_index=i,priority_id=item["id"],period_days=days)
                try: sources,ref,card=_candidate_sources(db,p,origin,[],list_eligible=True,catalog=True)
                except HTTPException as e:
                    if e.status_code in (403,409,422): continue
                    raise
                except (ValueError,PermissionError): continue
                current_count+=1
                view=[{"key":str(r["source_id"]),"title":r.get("title",""),"verified_province":r.get("verified_province",""),"review_required":r.get("review_required",False)} for r in sources]
                en=[item.get("action_en",""),*item.get("supporting_steps_en",[])]
                ind=[item.get("action_id",""),*item.get("supporting_steps_id",[])]
                actions=[{"en":a,"id":ind[n] if n<len(ind) and ind[n] else a} for n,a in enumerate(en) if a]
                result.append(_catalog_row(p,origin,item["title_en"],item.get("title_id"),actions,item["id"],len(refs),view,days))
                seen.add(identity)
                if len(result)>=CATALOG_LIMIT: return finish()
        return finish()
    from .command_centre_reviewed import reviewed_summary
    from .inbox_human_decisions import _electoral_scan_slots
    from .inbox_human_gate import _read_enabled
    from . import electoral_ai_briefing as ea, bawaslu_ai_briefing as ba
    _read_enabled()
    rep=domain=="reputation";policy=ba if rep else ea
    selections=_saved_briefing_selections(db,p,policy,reputation=rep)
    saved_count=len(selections); confirmed_days=set()
    for days,start,end in selections:
        if days in confirmed_days: continue
        if not _electoral_scan_slots.acquire(timeout=20): raise HTTPException(503,"Intelligence is busy; retry shortly")
        try:
            inputs={}
            kwargs={"bawaslu_workspace":True,"bawaslu_briefing_input":inputs} if rep else {"electoral_workspace":True,"electoral_compact":True,"briefing_input":inputs}
            summary=reviewed_summary(db,p,start,end,region="",topic="",**kwargs)
            snap=inputs.get("snapshot")
            if not summary.get("complete") or not snap: continue
            state=policy.state(db,p,inputs["selection"],snap)
            if state.get("status")!="CURRENT": continue
            confirmed_days.add(days)
            current_count+=1
            for i,card in enumerate((state.get("result") or {}).get("output",{}).get("priorities",[])[:10]):
                refs=tuple(sorted(set(card.get("evidence_ids",[]))))
                # The state already performs the fresh scoped evidence check.
                # Keep the catalog independently fail-closed as well.
                if not refs or not set(refs).issubset(snap.evidence): continue
                identity=(card["title"]["en"],refs)
                if identity in seen: continue
                sources=[]
                for k in dict.fromkeys(card["evidence_ids"]):
                    row=snap.evidence[k]
                    complete=_review_complete(row)
                    sources.append({"key":k,"title":row.get("title",""),"verified_province":row.get("province","") if complete else "",
                                    "review_required":not complete})
                origin=PriorityOrigin(domain=domain,signature=snap.signature,card_index=i,date_from=start,date_to=end)
                result.append(_catalog_row(p,origin,card["title"]["en"],card["title"].get("id"),
                    card.get("actions",[]),card.get("priority_action_id",""),len(refs),sources,days))
                seen.add(identity)
                if len(result)>=CATALOG_LIMIT: return finish()
        finally: _electoral_scan_slots.release()
    return finish()


class PreparePreview(BaseModel):
    origin: PriorityOrigin
    evidence_keys: list[str] = Field(default_factory=list,max_length=24)


@router.post("/prepare-preview")
def prepare_preview(body: PreparePreview,user: User=Depends(current_user),db: Session=Depends(get_db)):
    """Read-only preview of the exact, currently authorized priority."""
    p=profile(db,user);cw._require(p,"add_intelligence");_need(is_coordinator(p),"Only a Case Coordinator can prepare assignments")
    sources,ref,_=_priority_sources(db,p,body.origin,body.evidence_keys,list_eligible=not body.evidence_keys)
    opts=_desk_options(user,db,p)
    blocked_reason="NO_AUTHORIZED_EVIDENCE" if not sources else None
    if opts["user_scope"]=="PROVINCE":
        if body.evidence_keys and any(r.get("verified_province")!=opts["user_province"] for r in sources):
            raise HTTPException(422,"All attached evidence must share the verified receiving province")
        sources=[r for r in sources if r.get("verified_province")==opts["user_province"]]
    if not sources and not blocked_reason:
        blocked_reason="NO_SCOPED_EVIDENCE"
    return {"options":opts,"title":ref["title_en"],"blocked_reason":blocked_reason,"sources":[
        {"key":str(r["source_id"]) if body.origin.domain=="candidate" else f'{r["campaign_id"]}:{r["source_id"]}',
         "title":r.get("title",""),"verified_province":r.get("verified_province",""),"excerpt":r.get("excerpt",""),"source_url":r.get("source_url",""),
         "review_required":r.get("review_required",False)} for r in sources]}


@router.post("/cases")
def prepare(body: PrepareCase,user: User=Depends(current_user),db: Session=Depends(get_db)):
    p=profile(db,user);cw._require(p,"add_intelligence");_need(is_coordinator(p),"Only a Case Coordinator can prepare assignments")
    if body.department and body.department not in cw.DEPARTMENTS:
        raise HTTPException(422,"Choose a valid department")
    if body.send and (not body.title.strip() or body.department not in cw.DEPARTMENTS):
        raise HTTPException(422,"Title and responsible department are required")
    due=_date(body.due_date,body.send)
    if body.send and not body.assignee_id:
        raise HTTPException(422,"Select a receiving officer")
    if body.origin:
        sources,origin,card=_priority_sources(db,p,body.origin,body.evidence_keys)
    else:
        sources=[cw._source(db,p,body.source_type,body.source_id,body.campaign_id)]
        origin=None;card={}
    primary=sources[0]
    prov=cw._validate_route(primary,p,body.target_scope,body.target_province)
    if body.target_scope=="PROVINCE" and any(s.get("verified_province")!=prov for s in sources):
        raise HTTPException(422,"All attached evidence must share the verified receiving province")
    assignee=_officer(db,body.target_scope,prov,body.assignee_id)
    approver=None # Any authorized Case Coordinator may review; no dedicated approver.
    origin_key=_origin_key(origin) if origin else ""
    # Lock the same canonical origin evidence row(s) even for disjoint subsets.
    locks={(s["source_type"],s["campaign_id"],s["source_id"]):s for s in sources}
    if origin:
        for key in origin["evidence_ids"]:
            cid,rid=key.split(":")
            locks.setdefault(("SOCIAL",int(cid),rid),{"source_type":"SOCIAL","campaign_id":int(cid),"source_id":rid})
    for _,src in sorted(locks.items(),key=lambda item:(item[0][0],str(item[0][1] or ""),item[0][2])):
        cw._lock_assignment_source(db,src)
    duplicate=_visible_active_origin(db,p,user.id,origin_key,origin=origin)
    if duplicate:
        return {"case_id":duplicate,"existing":True,"created_at":db.get(cw.CaseAssignment,duplicate).created_at.isoformat()}
    if not origin:
        existing=cw._authorized_cases_query(db,p,user.id).filter(
            cw.CaseAssignment.source_type==primary["source_type"],cw.CaseAssignment.source_id==primary["source_id"],
            cw.CaseAssignment.campaign_id==primary["campaign_id"],cw.CaseAssignment.status!="CLOSED").first()
        if existing: return {"case_id":existing.id,"existing":True,"created_at":existing.created_at.isoformat()}
    origin_scope,origin_province=cw._team(p)
    c=cw.CaseAssignment(title=cw._clean(body.title,240),source_type=primary["source_type"],source_id=primary["source_id"],
        campaign_id=primary["campaign_id"],source_url=primary["source_url"],source_excerpt=primary["excerpt"],
        tags_json=json.dumps(primary["tags"],ensure_ascii=False),suggested_provinces_json=json.dumps(primary["suggested_provinces"]),
        verified_province=primary.get("verified_province") or "",originating_scope=origin_scope,originating_province=origin_province,
        target_scope=body.target_scope,target_province=prov,target_department=body.department,assignee_id=assignee,
        created_by=user.id,status="ASSIGNED" if body.send else "OPEN",notes=body.objective.strip())
    canonical_actions=[(a.get("en") if isinstance(a,dict) else a) for a in card.get("actions",[])]
    actions=list(dict.fromkeys(a.strip()[:800] for a in (canonical_actions if body.origin and canonical_actions else body.actions) if isinstance(a,str) and a.strip()))
    if not actions:
        actions=["Review original evidence and record the verification outcome"]
    meta={"stage":"ASSIGNED" if body.send else "DRAFT","priority":"Urgent" if body.priority=="Urgent" else "No priority","due_date":due,"origin":origin,
          "origin_key":origin_key,"origin_selection":body.origin.model_dump() if body.origin else None,"approver_id":approver,"evidence":sources,"objective":body.objective.strip(),
          "actions":[{"text":a,"done":False,"note":"","status":"pending","documents":[]} for a in actions],"worknotes":[],"additional_evidence":[],"information":None,"information_history":[],"resolution":None,"resolution_history":[],"returned":None,
          "context":{"title":origin.get("title_en","") if origin else primary["title"],"intelligence":card.get("intelligence") or card.get("finding") or primary["excerpt"],"why":card.get("why") or card.get("why_it_matters") or ""},
          "report_floor":0,"assigned_by":user.id if body.send else None}
    db.add(c);db.flush()
    _event(db,c,p,user.id,"SEND" if body.send else "CREATED",meta)
    return {"case_id":c.id,"existing":False,"created_at":c.created_at.isoformat()}


def _permissions(c,p,uid,m,report):
    stage=m["stage"]
    coord=_coordinator(c,p,uid)
    worker=_worker(c,p,uid)
    # A designated reviewer is optional; a report author can never self-approve.
    reviewer=coord and (p.get("geographic_scope")=="Nationwide" or cw._team(p)==(c.target_scope,c.target_province)) and report is not None and report.created_by!=uid
    return {"coordinator":coord,"worker":worker,"reviewer":reviewer,
            "accept":stage=="ASSIGNED" and worker and cw._receiving_officer(c,p,uid),
            "send":coord and stage=="DRAFT","resolve":reviewer and stage=="APPROVED" and report is not None and report.status=="APPROVED",
            "reopen":coord and stage=="RESOLVED"}


@router.get("/cases/{case_id}")
def detail(case_id:int,user: User=Depends(current_user),db:Session=Depends(get_db)):
    p=profile(db,user);cw._require(p)
    c=_case(db,p,user.id,case_id)
    meta=latest_metadata(db,[c.id]).get(c.id)
    if not meta:
        return {"case":_row(c,None,cw._current_report_ids(db,[c.id]).get(c.id)),"managed":False}
    reports=db.query(cw.CaseReport).filter_by(case_id=c.id).order_by(cw.CaseReport.id.desc()).limit(50).all()
    current=next((r for r in reports if r.id>meta.get("report_floor",0)),None)
    events=db.query(cw.CaseTransition).filter_by(case_id=c.id).filter(cw.CaseTransition.action!="CASE_DOCUMENT").order_by(cw.CaseTransition.id.asc()).all()
    first=next((i for i,e in enumerate(events) if e.action=="DESK_SEND" or (e.action=="DESK_CREATED" and cw._json(e.details_json,{}).get("metadata",{}).get("stage")=="ASSIGNED")),len(events))
    events=[e for e in events[first:] if e.action not in ("DESK_SAVE_DRAFT","DESK_CREATED")]
    ids={c.created_by,c.assignee_id,meta.get("assigned_by"),(meta.get("returned") or {}).get("actor_id"),*[e.actor_id for e in events],*[r.created_by for r in reports],*[r.reviewed_by for r in reports]}-{None}
    names={u.id:u.full_name or u.email for u in db.query(User).filter(User.id.in_(ids)).all()}
    return {"case":_row(c,meta,current),"managed":True,"metadata":meta,
            "permissions":_permissions(c,p,user.id,meta,current),"actor_names":names,
            "reports":[cw._report_view(r) for r in reports],"current_report_id":current.id if current else None,
            "history":[{"id":e.id,"action":e.action,"actor_id":e.actor_id,"at":e.happened_at.isoformat(),
                        "note":cw._json(e.details_json,{}).get("note",""),"stage":cw._json(e.details_json,{}).get("metadata",{}).get("stage")} for e in events]}


class DeskAction(BaseModel):
    action: Literal["SAVE_DRAFT","DISCARD","SEND","ACCEPT","RETURN","PROPERTIES","REASSIGN","CHECK","NOTE","ADD_EVIDENCE","REQUEST_INFO","RESPOND","SAVE_REPORT","SUBMIT","APPROVE","REVISION","RESOLVE","REOPEN"]
    note: str = Field(default="",max_length=2400)
    due_date: str | None = None
    priority: Literal["No priority","Urgent","Normal","High"] | None = None
    title: str | None = Field(default=None,max_length=240)
    department: str | None = None
    task_status: Literal["pending","done","blocked"] | None = None
    blocked_reason: str = Field(default="",max_length=2400)
    evidence_title: str = Field(default="",max_length=240)
    reference: str = Field(default="",max_length=1800)
    recipient: str = Field(default="",max_length=240)
    document_name: str = Field(default="",max_length=180)
    document_data: str = Field(default="",max_length=7000000)
    follow_up_unit: str = Field(default="",max_length=120)
    assignee_id: int | None = None
    approver_id: int | None = None
    action_index: int | None = None
    done: bool = False
    report: cw.ReportDraft | None = None
    outcome: str = Field(default="",max_length=160)
    expected_stage: str


def _need(ok,message="This action is not available at the current stage"):
    if not ok: raise HTTPException(403,message)


def _note(body):
    if not body.note.strip(): raise HTTPException(422,"Enter a reason or verification note")
    return body.note.strip()


def _document(db,c,p,uid,body):
    if not body.document_data and not body.document_name: return None
    _need(has(p,"upload_evidence"),"Supporting evidence upload not authorized")
    if not body.document_data or not body.document_name: raise HTTPException(422,"Select a document")
    name=body.document_name.replace("\\","/").split("/")[-1]
    ext=name.rsplit(".",1)[-1].lower()
    if ext not in ("pdf","docx","txt","png","jpg","jpeg"): raise HTTPException(422,"Unsupported document type")
    try: raw=base64.b64decode(body.document_data,validate=True)
    except (ValueError,binascii.Error): raise HTTPException(422,"Invalid attachment")
    if not raw or len(raw)>5*1024*1024: raise HTTPException(422,"Document limit is 5 MB")
    signatures={"pdf":b"%PDF-","docx":b"PK\x03\x04","png":b"\x89PNG\r\n\x1a\n","jpg":b"\xff\xd8","jpeg":b"\xff\xd8"}
    if ext in signatures and not raw.startswith(signatures[ext]): raise HTTPException(422,"Document type does not match content")
    if db.query(cw.CaseTransition).filter_by(case_id=c.id,action=DOCUMENT_EVENT).count()>=10: raise HTTPException(422,"Maximum 10 documents per case")
    e=cw.CaseTransition(case_id=c.id,actor_id=uid,action=DOCUMENT_EVENT,details_json=json.dumps({"name":name,"data":body.document_data,"size":len(raw)}))
    db.add(e);db.flush()
    return {"id":e.id,"name":name,"size":len(raw)}


@router.get("/cases/{case_id}/documents/{document_id}")
def document(case_id:int,document_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from urllib.parse import quote
    p=profile(db,user);cw._require(p);_case(db,p,user.id,case_id)
    e=db.query(cw.CaseTransition).filter_by(id=document_id,case_id=case_id,action=DOCUMENT_EVENT).first()
    if not e: raise HTTPException(404,"Document not found")
    d=cw._json(e.details_json,{})
    return Response(base64.b64decode(d["data"]),media_type="application/octet-stream",headers={"Content-Disposition":"attachment; filename*=UTF-8''"+quote(d["name"],safe=""),"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})


def _send_preflight(db,p,uid,case_id,body):
    """Revalidate intelligence in a clean read transaction before draft writes.

    Compact intelligence scans can detach ORM instances and roll back the read
    transaction. Do not hold a case lock or change any assignment until this
    completes. The caller re-locks and compares the draft revision afterwards.
    """
    c=_case(db,p,uid,case_id)
    m=latest_metadata(db,[c.id]).get(c.id)
    if not m: raise HTTPException(409,"Use the existing casework workflow for this legacy assignment")
    if body.expected_stage!=m["stage"]: raise HTTPException(409,"Case changed; refresh and try again")
    _need(_coordinator(c,p,uid) and m["stage"]=="DRAFT")
    updated_at=c.updated_at
    refreshed=None
    if m.get("origin_selection"):
        selection=PriorityOrigin(**m["origin_selection"])
        selected=[str(src["source_id"]) if selection.domain=="candidate" else f'{src["campaign_id"]}:{src["source_id"]}' for src in m["evidence"]]
        refreshed,_,_=_priority_sources(db,p,selection,selected)
    # End any remaining read transaction, including candidate/manual cases.
    # The subsequent lock must load the current committed draft.
    db.rollback()
    return updated_at,m,refreshed


@router.post("/cases/{case_id}/action")
def action(case_id:int,body:DeskAction,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=profile(db,user);cw._require(p);uid=user.id
    preflight=_send_preflight(db,p,uid,case_id,body) if body.action=="SEND" else None
    c=_case(db,p,uid,case_id,lock=True)
    m=latest_metadata(db,[c.id]).get(c.id)
    if not m: raise HTTPException(409,"Use the existing casework workflow for this legacy assignment")
    if preflight is not None and (c.updated_at!=preflight[0] or m!=preflight[1]):
        raise HTTPException(409,"Case changed; refresh and try again")
    stage=m["stage"]
    m["priority"]="Urgent" if m.get("priority")=="Urgent" else "No priority"
    if body.expected_stage!=stage: raise HTTPException(409,"Case changed; refresh and try again")
    report=db.query(cw.CaseReport).filter(cw.CaseReport.case_id==c.id,cw.CaseReport.id>m.get("report_floor",0)).order_by(cw.CaseReport.id.desc()).first()
    perms=_permissions(c,p,uid,m,report);coord=perms["coordinator"];worker=perms["worker"];a=body.action
    note=body.note.strip()
    if a in ("SAVE_DRAFT","SEND"):
        _need(perms["send"])
        if m.get("returned"):
            if any(v is not None and v!=old for v,old in ((body.title,c.title),(body.department,c.target_department),(body.due_date,m.get("due_date")),(body.priority,m.get("priority")))):
                raise HTTPException(422,"Returned assignment details are retained; select another officer")
        if body.title is not None: c.title=cw._clean(body.title,240)
        if body.department is not None:
            if body.department and body.department not in cw.DEPARTMENTS: raise HTTPException(422,"Choose a valid department")
            c.target_department=body.department
        if body.priority is not None: m["priority"]="Urgent" if body.priority=="Urgent" else "No priority"
        if "assignee_id" in body.model_fields_set:
            if body.assignee_id and p.get("geographic_scope")=="Nationwide" and not m.get("returned"):
                g=db.query(AccessGrant).filter_by(user_id=body.assignee_id).one_or_none()
                if g and g.geographic_scope=="Province":
                    prov=g.province
                    if not prov or any(src.get("verified_province")!=prov for src in m["evidence"]):
                        raise HTTPException(422,"All attached records must have verified jurisdiction in the receiving province")
                    c.target_scope="PROVINCE";c.target_province=prov;c.verified_province=prov
                elif g and g.geographic_scope=="Nationwide":
                    c.target_scope="NATIONAL";c.target_province=""
            c.assignee_id=_officer(db,c.target_scope,c.target_province,body.assignee_id)
        if body.due_date is not None and body.due_date!=m.get("due_date"):
            m["due_date"]=_date(body.due_date,a=="SEND")
        if a=="SAVE_DRAFT":
            _event(db,c,p,uid,a,m,note)
            return {"case_id":c.id,"stage":"DRAFT"}
        if not c.title.strip() or c.target_department not in cw.DEPARTMENTS: raise HTTPException(422,"Title and responsible department are required")

        # Apply only the revalidated citations for this unchanged draft;
        # keep the jurisdiction and individual source access checks below.
        if m.get("origin_selection"):
            refreshed=preflight[2]
            if c.target_scope=="PROVINCE" and any(src.get("verified_province")!=c.target_province for src in refreshed):
                raise HTTPException(422,"All attached records must have verified jurisdiction in the receiving province")
            m["evidence"]=refreshed
        from .jurisdiction_review import scoped_post
        for src in m["evidence"]:
            if src["source_type"]=="SOCIAL":
                try:
                    scoped_post(db,p,src["campaign_id"],src["source_id"])
                except (ValueError,PermissionError):
                    raise HTTPException(403,"Attached evidence is no longer authorized")
            else:
                cw._source(db,p,src["source_type"],src["source_id"],src["campaign_id"])
        if not (m.get("returned") and m.get("due_date")==m["returned"].get("due_date")): _date(m["due_date"],True)
        if not c.assignee_id: raise HTTPException(422,"Select a receiving officer")
        _officer(db,c.target_scope,c.target_province,c.assignee_id)
        m["returned"]=None; m["stage"]="ASSIGNED";m["assigned_by"]=uid;m["assignment_change"]=None
    elif a=="DISCARD":
        _need(coord and stage=="DRAFT" and not m.get("returned"))
        m["stage"]="DISCARDED"
    elif a=="ACCEPT":
        _need(perms["accept"])
        if c.assignee_id is None: c.assignee_id=uid
        m["stage"]="INVESTIGATING";m["assignment_change"]=None
    elif a=="RETURN":
        _need(perms["accept"]); note=_note(body);m["stage"]="DRAFT"
        m["returned"]={"actor_id":uid,"actor_name":p["name"],"reason":note,"at":datetime.utcnow().isoformat(),"due_date":m.get("due_date")}
        c.assignee_id=None
    elif a=="PROPERTIES":
        _need(coord and stage in ("DRAFT","ASSIGNED"))
        note=_note(body)
        before=f"Priority: {m.get('priority','')} · Due date: {m.get('due_date','')}"
        if body.priority is not None: m["priority"]="Urgent" if body.priority=="Urgent" else "No priority"
        if body.due_date is not None and body.due_date!=m["due_date"]: m["due_date"]=_date(body.due_date,stage!="DRAFT")
        note=f"{note}\n{before} → Priority: {m.get('priority','')} · Due date: {m.get('due_date','')}"
        if stage=="ASSIGNED": m["assignment_change"]={"actor_id":uid,"at":datetime.utcnow().isoformat(),"reason":note}
    elif a=="REASSIGN":
        _need(coord and stage in ("DRAFT","ASSIGNED"))
        note=_note(body)
        if not body.assignee_id: raise HTTPException(422,"Choose a receiving officer")
        old_officer=c.assignee_id
        c.assignee_id=_officer(db,c.target_scope,c.target_province,body.assignee_id)
        note=f"{note}\nAssigned officer: {old_officer or 'Unassigned'} → {c.assignee_id}"
        if stage!="DRAFT":
            m["stage"]="ASSIGNED";m["information"]=None;m["assigned_by"]=uid;m["assignment_change"]={"actor_id":uid,"at":datetime.utcnow().isoformat(),"reason":note}
    elif a=="CHECK":
        _need(worker and stage in WORKING)
        i=body.action_index
        if i is None or not 0<=i<len(m["actions"]): raise HTTPException(422,"Invalid checklist item")
        note=_note(body)
        task_status=body.task_status or ("done" if body.done else "pending")
        if task_status=="blocked" and not body.blocked_reason.strip(): raise HTTPException(422,"Enter the blocked reason")
        item=m["actions"][i]
        item.update(done=task_status=="done",status=task_status,note=note,blocked_reason=body.blocked_reason.strip() if task_status=="blocked" else "")
        doc=_document(db,c,p,uid,body)
        if doc: item.setdefault("documents",[]).append(doc)
    elif a=="NOTE":
        _need(worker and stage in WORKING+("INFORMATION",));note=_note(body)
        m["worknotes"].append({"note":note,"actor_id":uid,"at":datetime.utcnow().isoformat()})
        m["worknotes"]=m["worknotes"][-100:]
    elif a=="ADD_EVIDENCE":
        _need(worker and stage in WORKING)
        note=_note(body)
        if not body.evidence_title.strip(): raise HTTPException(422,"Enter an evidence title")
        doc=_document(db,c,p,uid,body)
        m.setdefault("additional_evidence",[]).append({"title":body.evidence_title.strip(),"description":note,"reference":body.reference.strip(),"document":doc,"actor_id":uid,"at":datetime.utcnow().isoformat()})
    elif a=="REQUEST_INFO":
        _need(worker and stage in WORKING);note=_note(body)
        if m.get("information"): m.setdefault("information_history",[]).append(m["information"])
        m["information"]={"request":note,"recipient":body.recipient.strip() or c.target_department,"at":datetime.utcnow().isoformat(),"return_stage":stage,"due_date":_date(body.due_date) if body.due_date else ""}
        m["stage"]="INFORMATION"
    elif a=="RESPOND":
        _need(worker and stage=="INFORMATION");note=_note(body)
        m["information"]["response"]=note;m["information"]["response_at"]=datetime.utcnow().isoformat();m["stage"]=m["information"].get("return_stage","INVESTIGATING")
    elif a in ("SAVE_REPORT","SUBMIT"):
        _need(worker and stage in WORKING)
        if not body.report: raise HTTPException(422,"Enter report details")
        r=body.report
        if a=="SUBMIT" and (not all(x["done"] for x in m["actions"]) or not r.findings.strip() or not r.verification_notes.strip()):
            raise HTTPException(422,"Complete the checklist, findings and verification notes before submission")
        if not report or report.status!="DRAFT" or report.created_by!=uid:
            report=cw.CaseReport(case_id=c.id,created_by=uid,title=r.title,status="DRAFT",
                source_snapshot_json=json.dumps({"evidence":m["evidence"],"origin":m["origin"]},ensure_ascii=False))
            db.add(report)
        for key in ("title","executive_summary","findings","verification_notes","recommendations"):
            setattr(report,key,getattr(r,key))
        report.updated_at=datetime.utcnow()
        if a=="SUBMIT":
            if not r.executive_summary.strip() or not body.outcome.strip(): raise HTTPException(422,"Enter conclusion and proposed outcome")
            report.status="SUBMITTED";m["stage"]="SUBMITTED";m["revision"]=None
        db.flush()
        m.setdefault("report_outcomes",{})[str(report.id)]=body.outcome.strip()
    elif a in ("APPROVE","REVISION"):
        _need(stage=="SUBMITTED" and perms["reviewer"] and report.status=="SUBMITTED")
        if a=="REVISION":
            note=_note(body);m["revision"]={"actor_id":uid,"reason":note,"at":datetime.utcnow().isoformat()}
        if a=="APPROVE":
            note=_note(body)
            if not body.outcome.strip(): raise HTTPException(422,"Select an operational outcome")
            m["resolution"]={"outcome":body.outcome.strip(),"summary":note,"owner":body.follow_up_unit or c.target_department,"at":datetime.utcnow().isoformat(),"actor_id":uid}
        report.status="APPROVED" if a=="APPROVE" else "RETURNED";report.reviewed_by=uid
        report.review_comment=note;report.updated_at=datetime.utcnow();m["stage"]="RESOLVED" if a=="APPROVE" else "REVISION"
    elif a=="RESOLVE":
        _need(perms["resolve"]);note=_note(body)
        if not body.outcome.strip(): raise HTTPException(422,"Record an operational outcome")
        m["resolution"]={"outcome":body.outcome.strip(),"summary":note,"owner":body.follow_up_unit or c.target_department,"at":datetime.utcnow().isoformat(),"actor_id":uid};m["stage"]="RESOLVED"
    elif a=="REOPEN":
        _need(perms["reopen"]);note=_note(body)
        if not c.assignee_id: raise HTTPException(422,"Receiving officer required")
        _officer(db,c.target_scope,c.target_province,c.assignee_id)
        if m.get("origin"):
            for key in sorted(m["origin"]["evidence_ids"]):
                cid,rid=key.split(":");cw._lock_assignment_source(db,{"source_type":"SOCIAL","campaign_id":int(cid),"source_id":rid})
            if _visible_active_origin(db,p,uid,m.get("origin_key"),c.id,origin=m.get("origin")): raise HTTPException(409,"Another active assignment exists for this priority")
        else:
            src=m["evidence"][0]
            cw._lock_assignment_source(db,src)
            existing=cw._authorized_cases_query(db,p,uid).filter(
                cw.CaseAssignment.id!=c.id,cw.CaseAssignment.source_type==src["source_type"],
                cw.CaseAssignment.campaign_id==src["campaign_id"],cw.CaseAssignment.source_id==src["source_id"],
                cw.CaseAssignment.status!="CLOSED").first()
            if existing: raise HTTPException(409,"Another active assignment exists for this source")
        m["due_date"]=_date(body.due_date,True);m["stage"]="ASSIGNED";m["report_floor"]=report.id if report else m.get("report_floor",0)
        if m.get("resolution"): m.setdefault("resolution_history",[]).append(m["resolution"])
        m["resolution"]=None;m["information"]=None
        for item in m["actions"]: item.update(done=False,note="",status="pending",blocked_reason="")
    c.status={"DRAFT":"OPEN","ASSIGNED":"ASSIGNED","INFORMATION":"NEEDS_INFORMATION","RESOLVED":"CLOSED","DISCARDED":"CLOSED"}.get(m["stage"],"IN_REVIEW")
    _event(db,c,p,uid,a,m,note)
    return {"case_id":c.id,"stage":m["stage"]}


class NotificationRead(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=100)


@router.get("/notifications")
def notifications(user:User=Depends(current_user),db:Session=Depends(get_db)):
    from .case_desk_notifications import notification_feed
    p=profile(db,user)
    return notification_feed(db,p,user.id)


@router.post("/notifications/read")
def notifications_read(body:NotificationRead,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from .case_desk_notifications import mark_read
    p=profile(db,user)
    if any(len(key)>140 for key in body.ids):
        raise HTTPException(422,"Invalid notification identifier")
    return mark_read(db,p,user.id,body.ids)
