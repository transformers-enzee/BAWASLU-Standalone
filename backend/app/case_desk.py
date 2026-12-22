"""Case Management desk on the existing authorized case/report/audit store.

Desk metadata is versioned in immutable CaseTransition events; no parallel
case registry, mock officers, browser storage, provider calls or schema change.
"""
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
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
PRIORITIES = ("Normal", "High", "Urgent")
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
    if not c or not cw._visible(c, p, uid):
        raise HTTPException(404, "Case not found")
    return c


def _coordinator(c, p, uid):
    return cw._editable(c,p,uid) and (c.created_by == uid or p.get("role") in ("National Administrator", "Provincial Administrator"))


def _worker(c,p,uid):
    return cw._editable(c,p,uid) and c.assignee_id == uid and cw._team(p)[0] == c.target_scope and (
        c.target_scope == "NATIONAL" or cw._team(p)[1] == c.target_province)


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
    perms = cw._json(grant.permissions_json, {})
    if perms.get("human_validation" if approver else "add_intelligence") is not True:
        raise HTTPException(422, "Select an authorized receiving officer or independent reviewer")
    return uid


def _origin_ref(domain, card):
    return {"domain": domain, "title_en": card["title"]["en"], "evidence_ids": sorted(set(card["evidence_ids"]))}


def _origin_key(ref):
    return hashlib.sha256(json.dumps(ref, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class PriorityOrigin(BaseModel):
    domain: Literal["electoral", "reputation"]
    signature: str = Field(min_length=64,max_length=64)
    card_index: int = Field(ge=0,le=49)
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
    title: str = Field(min_length=1,max_length=240)
    objective: str = Field(min_length=1,max_length=2400)
    department: str
    target_scope: Literal["NATIONAL","PROVINCE"] = "NATIONAL"
    target_province: str = ""
    assignee_id: int | None = None
    approver_id: int | None = None
    due_date: str = ""
    priority: Literal["Normal","High","Urgent"] = "Normal"
    actions: list[str] = Field(default_factory=list,max_length=12)
    send: bool = False


def _priority_sources(db,p,origin,keys):
    """Resolve the current server-generated card, including current scope and
    officer review. Never trust title, source text, role or evidence IDs sent by UI."""
    from .command_centre_reviewed import reviewed_summary
    from .inbox_human_decisions import _electoral_scan_slots
    from .inbox_human_gate import _read_enabled
    from . import electoral_ai_briefing as ea, bawaslu_ai_briefing as ba
    from .jurisdiction_review import scoped_post, jurisdiction_status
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
        if not keys or not set(keys).issubset(allowed_ids):
            raise HTTPException(422,"Select evidence belonging to the current priority action")
        sources=[]
        for key in sorted(set(keys)):
            row=snapshot.evidence.get(key,{})
            # Unreviewed and incomplete evidence cannot be promoted by an assignment.
            if row.get("source_stage")!="OFFICER_REVIEWED" or not row.get("officer_review") or row.get("missing_fields"):
                raise HTTPException(422,"Complete Human Review for the selected evidence before preparing a case")
            cid,rid=key.split(":")
            if rep or row.get("ai_relevance") not in ("RELEVANT","HIGHLY_RELEVANT"):
                # Reputation evidence and officer-corrected relevance need not have saved AI relevance. Current
                # authorized institutional feedback and an officer review are required.
                try:
                    campaign,post,_=scoped_post(db,p,cid,rid)
                except (ValueError,PermissionError):
                    raise HTTPException(403,"Evidence no longer available")
                location=jurisdiction_status(db,campaign.id,post.id,post)
                src={"source_type":"SOCIAL","source_id":str(post.id),"campaign_id":campaign.id,
                     "title":cw._clean(post.text_content,170),"excerpt":(post.text_content or "")[:950],
                     "source_url":post.canonical_url or "","tags": [{"type":"BAWASLU_ISSUE" if rep else "ELECTORAL_ISSUE","label":"Institutional feedback" if rep else "Electoral process","verified":False}],
                     "suggested_provinces":[],"verified_province":location.get("incident_province") if location.get("incident_jurisdiction_verified") else ""}
            else:
                # Saved AI relevance is not a legal finding. Selected evidence
                # was additionally gated by the current reviewed snapshot above.
                src=cw._source(db,p,"SOCIAL",rid,int(cid))
            # The current officer-reviewed operational-field projection is
            # authoritative for jurisdiction; source office mentions are not.
            if row.get("province"):
                src["verified_province"]=row["province"]
            sources.append(src)
        return sources,_origin_ref(origin.domain,card)
    finally:
        _electoral_scan_slots.release()


def _visible_active_origin(db,p,uid,origin_key,exclude=None):
    if not origin_key:
        return None
    # A source-row lock serializes requests for the same priority. Read all
    # desk events rather than the 300-case presentation window. Only return
    # an existing ID if the requesting officer may see the case.
    q=db.query(cw.CaseAssignment).filter(cw.CaseAssignment.status!="CLOSED")
    if exclude:
        q=q.filter(cw.CaseAssignment.id!=exclude)
    ids=[x[0] for x in q.with_entities(cw.CaseAssignment.id).all()]
    for cid,m in latest_metadata(db,ids).items():
        if m.get("origin_key")==origin_key:
            if not cw._visible(db.get(cw.CaseAssignment,cid),p,uid):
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
        "priority":meta.get("priority") if meta else None,"due_date":meta.get("due_date","") if meta else "",
        "origin":meta.get("origin") if meta else None,"approver_id":meta.get("approver_id") if meta else None,
        "checklist_total":len(meta.get("actions",[])) if meta else 0,
        "checklist_done":sum(bool(a.get("done")) for a in meta.get("actions",[])) if meta else 0})
    return v


@router.get("/board")
def board(user: User=Depends(current_user),db: Session=Depends(get_db)):
    p=profile(db,user);cw._require(p)
    rows=cw._authorized_cases_query(db,p,user.id).order_by(cw.CaseAssignment.updated_at.desc(),cw.CaseAssignment.id.desc()).limit(300).all()
    rows=[c for c in rows if cw._visible(c,p,user.id)]
    ids=[c.id for c in rows];metadata=latest_metadata(db,ids);reports=cw._current_report_ids(db,ids)
    opts=cw.options(user,db)
    # Only actual members of receiving/approval teams enter the dropdowns.
    grants={g.user_id:g for g in db.query(AccessGrant).filter(AccessGrant.user_id.in_([o["id"] for o in opts["officers"]])).all()}
    for o in opts["officers"]:
        grant=grants.get(o["id"])
        perms=cw._json(grant.permissions_json,{}) if grant else {}
        o.update(can_receive=perms.get("add_intelligence") is True,can_approve=perms.get("human_validation") is True)
    result=[]
    for c in rows:
        m=metadata.get(c.id);r=reports.get(c.id)
        item=_row(c,m,r)
        if m:
            permissions=_permissions(c,p,user.id,m,r)
            item["permissions"]=permissions
        result.append(item)
    return {"cases":result,"options":opts,"window_limit":300,"limited":len(rows)==300}


@router.get("/links")
def links(user: User=Depends(current_user),db: Session=Depends(get_db)):
    p=profile(db,user);cw._require(p)
    cases=cw._authorized_cases_query(db,p,user.id).with_entities(cw.CaseAssignment.id).all()
    metadata=latest_metadata(db,[x[0] for x in cases])
    return {"links":[{"case_id":cid,"stage":m["stage"],"origin":m["origin"]} for cid,m in metadata.items() if m.get("origin")]}


@router.post("/cases")
def prepare(body: PrepareCase,user: User=Depends(current_user),db: Session=Depends(get_db)):
    p=profile(db,user);cw._require(p,"add_intelligence")
    if not body.title.strip() or not body.objective.strip() or body.department not in cw.DEPARTMENTS:
        raise HTTPException(422,"Title, objective and responsible department are required")
    due=_date(body.due_date,body.send)
    if body.send and not body.assignee_id:
        raise HTTPException(422,"Select a receiving officer")
    if body.origin:
        sources,origin=_priority_sources(db,p,body.origin,body.evidence_keys)
    else:
        sources=[cw._source(db,p,body.source_type,body.source_id,body.campaign_id)]
        origin=None
    primary=sources[0]
    prov=cw._validate_route(primary,p,body.target_scope,body.target_province)
    if body.target_scope=="PROVINCE" and any(s.get("verified_province")!=prov for s in sources):
        raise HTTPException(422,"All attached evidence must share the verified receiving province")
    assignee=_officer(db,body.target_scope,prov,body.assignee_id)
    approver=_officer(db,body.target_scope,prov,body.approver_id,approver=True)
    if assignee and assignee==approver:
        raise HTTPException(422,"Receiving officer and reviewer must be different")
    origin_key=_origin_key(origin) if origin else ""
    # Lock the same canonical origin evidence row(s) even for disjoint subsets.
    locks={(s["source_type"],s["campaign_id"],s["source_id"]):s for s in sources}
    if origin:
        for key in origin["evidence_ids"]:
            cid,rid=key.split(":")
            locks.setdefault(("SOCIAL",int(cid),rid),{"source_type":"SOCIAL","campaign_id":int(cid),"source_id":rid})
    for _,src in sorted(locks.items(),key=lambda item:(item[0][0],str(item[0][1] or ""),item[0][2])):
        cw._lock_assignment_source(db,src)
    duplicate=_visible_active_origin(db,p,user.id,origin_key)
    if duplicate:
        return {"case_id":duplicate,"existing":True}
    if not origin:
        existing=cw._authorized_cases_query(db,p,user.id).filter(
            cw.CaseAssignment.source_type==primary["source_type"],cw.CaseAssignment.source_id==primary["source_id"],
            cw.CaseAssignment.campaign_id==primary["campaign_id"],cw.CaseAssignment.status!="CLOSED").first()
        if existing: return {"case_id":existing.id,"existing":True}
    origin_scope,origin_province=cw._team(p)
    c=cw.CaseAssignment(title=cw._clean(body.title,240),source_type=primary["source_type"],source_id=primary["source_id"],
        campaign_id=primary["campaign_id"],source_url=primary["source_url"],source_excerpt=primary["excerpt"],
        tags_json=json.dumps(primary["tags"],ensure_ascii=False),suggested_provinces_json=json.dumps(primary["suggested_provinces"]),
        verified_province=primary.get("verified_province") or "",originating_scope=origin_scope,originating_province=origin_province,
        target_scope=body.target_scope,target_province=prov,target_department=body.department,assignee_id=assignee,
        created_by=user.id,status="ASSIGNED" if body.send else "OPEN",notes=body.objective.strip())
    actions=list(dict.fromkeys(a.strip()[:800] for a in body.actions if a.strip()))
    if not actions:
        actions=["Review original evidence and record the verification outcome"]
    meta={"stage":"ASSIGNED" if body.send else "DRAFT","priority":body.priority,"due_date":due,"origin":origin,
          "origin_key":origin_key,"origin_selection":body.origin.model_dump() if body.origin else None,"approver_id":approver,"evidence":sources,"objective":body.objective.strip(),
          "actions":[{"text":a,"done":False,"note":""} for a in actions],"worknotes":[],"information":None,"resolution":None,
          "report_floor":0}
    db.add(c);db.flush()
    _event(db,c,p,user.id,"CREATED",meta)
    return {"case_id":c.id,"existing":False}


def _permissions(c,p,uid,m,report):
    stage=m["stage"]
    coord=_coordinator(c,p,uid)
    worker=_worker(c,p,uid)
    # A designated reviewer is optional; a report author can never self-approve.
    reviewer=has(p,"human_validation") and cw._team(p)==(c.target_scope,c.target_province) and report is not None and report.created_by!=uid and m.get("approver_id") in (None,uid)
    return {"coordinator":coord,"worker":worker,"reviewer":reviewer,
            "accept":stage=="ASSIGNED" and cw._receiving_officer(c,p,uid),
            "send":coord and stage=="DRAFT","resolve":coord and stage=="APPROVED" and report is not None and report.status=="APPROVED",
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
    events=db.query(cw.CaseTransition).filter_by(case_id=c.id).order_by(cw.CaseTransition.id.desc()).limit(100).all()
    return {"case":_row(c,meta,current),"managed":True,"metadata":meta,
            "permissions":_permissions(c,p,user.id,meta,current),
            "reports":[cw._report_view(r) for r in reports],"current_report_id":current.id if current else None,
            "history":[{"id":e.id,"action":e.action,"actor_id":e.actor_id,"at":e.happened_at.isoformat(),
                        "note":cw._json(e.details_json,{}).get("note",""),"stage":cw._json(e.details_json,{}).get("metadata",{}).get("stage")} for e in events]}


class DeskAction(BaseModel):
    action: Literal["SEND","ACCEPT","RETURN","PROPERTIES","REASSIGN","CHECK","NOTE","REQUEST_INFO","RESPOND","SAVE_REPORT","SUBMIT","APPROVE","REVISION","RESOLVE","REOPEN"]
    note: str = Field(default="",max_length=2400)
    due_date: str | None = None
    priority: Literal["Normal","High","Urgent"] | None = None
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


@router.post("/cases/{case_id}/action")
def action(case_id:int,body:DeskAction,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=profile(db,user);cw._require(p)
    c=_case(db,p,user.id,case_id,lock=True)
    m=latest_metadata(db,[c.id]).get(c.id)
    if not m: raise HTTPException(409,"Use the existing casework workflow for this legacy assignment")
    stage=m["stage"]
    if body.expected_stage!=stage: raise HTTPException(409,"Case changed; refresh and try again")
    report=db.query(cw.CaseReport).filter(cw.CaseReport.case_id==c.id,cw.CaseReport.id>m.get("report_floor",0)).order_by(cw.CaseReport.id.desc()).first()
    perms=_permissions(c,p,user.id,m,report);coord=perms["coordinator"];worker=perms["worker"];a=body.action
    note=body.note.strip()
    if a=="SEND":
        _need(perms["send"])
        # Recheck that the original attached evidence is still within the
        # coordinator's authorized source scope before dispatching a draft.
        from .jurisdiction_review import scoped_post
        for src in m["evidence"]:
            if src["source_type"]=="SOCIAL":
                try:
                    scoped_post(db,p,src["campaign_id"],src["source_id"])
                except (ValueError,PermissionError):
                    raise HTTPException(403,"Attached evidence is no longer authorized")
            else:
                cw._source(db,p,src["source_type"],src["source_id"],src["campaign_id"])
        if body.assignee_id: c.assignee_id=_officer(db,c.target_scope,c.target_province,body.assignee_id)
        if body.due_date is not None: m["due_date"]=_date(body.due_date,True)
        _date(m["due_date"],True)
        if not c.assignee_id: raise HTTPException(422,"Select a receiving officer")
        _officer(db,c.target_scope,c.target_province,c.assignee_id)
        if c.assignee_id==m.get("approver_id"): raise HTTPException(422,"Choose an independent reviewer")
        m["stage"]="ASSIGNED"
    elif a=="ACCEPT":
        _need(perms["accept"])
        if c.assignee_id is None: c.assignee_id=user.id
        m["stage"]="INVESTIGATING"
    elif a=="RETURN":
        _need(perms["accept"]); note=_note(body);m["stage"]="DRAFT"
    elif a=="PROPERTIES":
        _need(coord and stage not in ("RESOLVED","APPROVED","SUBMITTED"))
        note=_note(body)
        if body.priority is not None: m["priority"]=body.priority
        if body.due_date is not None and body.due_date!=m["due_date"]: m["due_date"]=_date(body.due_date,stage!="DRAFT")
        if "approver_id" in body.model_fields_set:
            reviewer=_officer(db,c.target_scope,c.target_province,body.approver_id,approver=True)
            if reviewer and reviewer==c.assignee_id: raise HTTPException(422,"Choose an independent reviewer")
            m["approver_id"]=reviewer
    elif a=="REASSIGN":
        _need(coord and stage in ("DRAFT","ASSIGNED","INVESTIGATING","INFORMATION","REVISION"))
        note=_note(body)
        if not body.assignee_id: raise HTTPException(422,"Choose a receiving officer")
        c.assignee_id=_officer(db,c.target_scope,c.target_province,body.assignee_id)
        if c.assignee_id==m.get("approver_id"): raise HTTPException(422,"Choose an independent reviewer")
        if stage!="DRAFT":
            m["stage"]="ASSIGNED";m["information"]=None
    elif a=="CHECK":
        _need(worker and stage in WORKING)
        i=body.action_index
        if i is None or not 0<=i<len(m["actions"]): raise HTTPException(422,"Invalid checklist item")
        if body.done: note=_note(body)
        m["actions"][i].update(done=body.done,note=note)
    elif a=="NOTE":
        _need(worker and stage in WORKING+("INFORMATION",));note=_note(body)
        m["worknotes"].append({"note":note,"actor_id":user.id,"at":datetime.utcnow().isoformat()})
        m["worknotes"]=m["worknotes"][-100:]
    elif a=="REQUEST_INFO":
        _need(worker and stage in WORKING);note=_note(body)
        m["information"]={"request":note,"return_stage":stage,"due_date":_date(body.due_date) if body.due_date else ""}
        m["stage"]="INFORMATION"
    elif a=="RESPOND":
        _need(worker and stage=="INFORMATION");note=_note(body)
        m["information"]["response"]=note;m["stage"]=m["information"].get("return_stage","INVESTIGATING")
    elif a in ("SAVE_REPORT","SUBMIT"):
        _need(worker and stage in WORKING)
        if not body.report: raise HTTPException(422,"Enter report details")
        r=body.report
        if a=="SUBMIT" and (not all(x["done"] for x in m["actions"]) or not r.findings.strip() or not r.verification_notes.strip()):
            raise HTTPException(422,"Complete the checklist, findings and verification notes before submission")
        if not report or report.status!="DRAFT" or report.created_by!=user.id:
            report=cw.CaseReport(case_id=c.id,created_by=user.id,title=r.title,status="DRAFT",
                source_snapshot_json=json.dumps({"evidence":m["evidence"],"origin":m["origin"]},ensure_ascii=False))
            db.add(report)
        for key in ("title","executive_summary","findings","verification_notes","recommendations"):
            setattr(report,key,getattr(r,key))
        report.updated_at=datetime.utcnow()
        if a=="SUBMIT": report.status="SUBMITTED";m["stage"]="SUBMITTED"
        db.flush()
    elif a in ("APPROVE","REVISION"):
        _need(stage=="SUBMITTED" and perms["reviewer"] and report.status=="SUBMITTED")
        if a=="REVISION": note=_note(body)
        report.status="APPROVED" if a=="APPROVE" else "RETURNED";report.reviewed_by=user.id
        report.review_comment=note;report.updated_at=datetime.utcnow();m["stage"]="APPROVED" if a=="APPROVE" else "REVISION"
    elif a=="RESOLVE":
        _need(perms["resolve"]);note=_note(body)
        if not body.outcome.strip(): raise HTTPException(422,"Record an operational outcome")
        m["resolution"]={"outcome":body.outcome.strip(),"summary":note,"at":datetime.utcnow().isoformat(),"actor_id":user.id};m["stage"]="RESOLVED"
    elif a=="REOPEN":
        _need(perms["reopen"]);note=_note(body)
        if not c.assignee_id: raise HTTPException(422,"Receiving officer required")
        _officer(db,c.target_scope,c.target_province,c.assignee_id)
        if m.get("origin"):
            for key in sorted(m["origin"]["evidence_ids"]):
                cid,rid=key.split(":");cw._lock_assignment_source(db,{"source_type":"SOCIAL","campaign_id":int(cid),"source_id":rid})
            if _visible_active_origin(db,p,user.id,m.get("origin_key"),c.id): raise HTTPException(409,"Another active assignment exists for this priority")
        else:
            src=m["evidence"][0]
            cw._lock_assignment_source(db,src)
            existing=cw._authorized_cases_query(db,p,user.id).filter(
                cw.CaseAssignment.id!=c.id,cw.CaseAssignment.source_type==src["source_type"],
                cw.CaseAssignment.campaign_id==src["campaign_id"],cw.CaseAssignment.source_id==src["source_id"],
                cw.CaseAssignment.status!="CLOSED").first()
            if existing: raise HTTPException(409,"Another active assignment exists for this source")
        m["due_date"]=_date(body.due_date,True);m["stage"]="ASSIGNED";m["report_floor"]=report.id if report else m.get("report_floor",0)
        m["resolution"]=None;m["information"]=None
        for item in m["actions"]: item.update(done=False,note="")
    c.status={"DRAFT":"OPEN","ASSIGNED":"ASSIGNED","INFORMATION":"NEEDS_INFORMATION","RESOLVED":"CLOSED"}.get(m["stage"],"IN_REVIEW")
    _event(db,c,p,user.id,a,m,note)
    return {"case_id":c.id,"stage":m["stage"]}
