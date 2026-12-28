"""Persistent Kanban stage guards; isolated database only, no provider calls."""
from datetime import timedelta
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app import case_desk as desk, casework as cw
from app.models import User, AccessGrant
from app.access import default_permissions
import json
import base64
from app.access import profile
from test_casework_workflow import dataset

@pytest.fixture
def db():
    session=dataset()
    grant=session.query(AccessGrant).filter_by(user_id=4).one()
    grant.access_role="National Analyst"
    grant.permissions_json=json.dumps({**default_permissions("National Analyst"),"manage_social_listening":False,"manage_watchlist":False})
    session.add(User(id=5,email="coordinator-b@test.invalid",full_name="Coordinator B",password_hash="unused"))
    session.add(AccessGrant(user_id=5,access_role="National Administrator",geographic_scope="Nationwide",province="",status="Active",permissions_json=json.dumps(default_permissions("National Administrator"))))
    session.add(User(id=6,email="officer-b@test.invalid",full_name="Officer B",password_hash="unused"))
    session.add(AccessGrant(user_id=6,access_role="National Analyst",geographic_scope="Nationwide",province="",status="Active",permissions_json=json.dumps(default_permissions("National Analyst"))))
    session.commit()
    try:
        yield session
    finally:
        session.close()

def user(db,uid):
    return db.get(User,uid)

def due():
    return (desk.wib_today()+timedelta(days=5)).isoformat()

def act(db,cid,uid,stage,action,**kwargs):
    return desk.action(cid,desk.DeskAction(action=action,expected_stage=stage,**kwargs),user(db,uid),db)

def denied(db,cid,uid,stage,action,**kwargs):
    with pytest.raises(HTTPException):
        act(db,cid,uid,stage,action,**kwargs)
    db.rollback()

def prepare(db,**kwargs):
    data=dict(source_type="SOCIAL",source_id="11",campaign_id=90,title="Review source",
              objective="Check original source",department="Pengawasan",target_scope="NATIONAL",
              assignee_id=4,approver_id=1,due_date=due(),actions=["Check original source"])
    data.update(kwargs)
    return desk.prepare(desk.PrepareCase(**data),user(db,1),db)

def test_draft_accept_investigate_approve_resolve_and_reopen(db):
    cid=prepare(db)["case_id"]
    assert prepare(db)["case_id"]==cid
    assert desk.detail(cid,user(db,1),db)["case"]["stage"]=="DRAFT"
    assert not desk.detail(cid,user(db,1),db)["history"]
    assert not desk.board(user(db,4),db)["cases"]
    denied(db,cid,3,"DRAFT","SEND",due_date=due())
    assert act(db,cid,1,"DRAFT","SEND",due_date=due())["stage"]=="ASSIGNED"
    denied(db,cid,1,"ASSIGNED","ACCEPT")
    assert act(db,cid,4,"ASSIGNED","ACCEPT")["stage"]=="INVESTIGATING"
    denied(db,cid,4,"ASSIGNED","ACCEPT") # stale stage
    report={"title":"Investigation outcome","executive_summary":"Reviewed source context","findings":"Source checked","verification_notes":"Original reviewed"}
    denied(db,cid,4,"INVESTIGATING","SUBMIT",report=report,outcome="Preventive or service follow-up")
    denied(db,cid,1,"INVESTIGATING","CHECK",action_index=0,done=True,note="Not assigned")
    act(db,cid,4,"INVESTIGATING","CHECK",action_index=0,done=True,note="Original reviewed")
    act(db,cid,4,"INVESTIGATING","REQUEST_INFO",note="Need corroboration")
    act(db,cid,4,"INFORMATION","RESPOND",note="Additional evidence checked")
    assert act(db,cid,4,"INVESTIGATING","SUBMIT",report=report,outcome="Preventive or service follow-up")["stage"]=="SUBMITTED"
    denied(db,cid,4,"SUBMITTED","APPROVE")
    denied(db,cid,1,"SUBMITTED","RESOLVE",outcome="Follow-up completed",note="Summary")
    assert act(db,cid,1,"SUBMITTED","REVISION",note="Clarify evidence")["stage"]=="REVISION"
    act(db,cid,4,"REVISION","SUBMIT",report=report,outcome="Preventive or service follow-up")
    assert act(db,cid,5,"SUBMITTED","APPROVE",outcome="Follow-up completed",note="Reviewed report")["stage"]=="RESOLVED"
    assert desk.detail(cid,user(db,1),db)["metadata"]["resolution"]["actor_id"]==5
    assert desk.board(user(db,1),db)["cases"][0]["stage"]=="RESOLVED"
    assert not desk.board(user(db,3),db)["cases"]
    assert act(db,cid,1,"RESOLVED","REOPEN",due_date=due(),note="New evidence")["stage"]=="ASSIGNED"
    d=desk.detail(cid,user(db,1),db)
    assert d["current_report_id"] is None and not d["metadata"]["actions"][0]["done"]
    assert len(d["reports"])==2
    with pytest.raises(HTTPException):
        cw._require_legacy_case(db,cid)

def test_priority_current_signature_and_nonblocking_review_status(db,monkeypatch):
    from app import command_centre_reviewed, electoral_ai_briefing, bawaslu_ai_briefing
    monkeypatch.setenv("BAWASLU_INBOX_GATE1_READ_ENABLED","1")
    # Production request sessions disable autoflush. Exercise the real read-only
    # scan boundary so a mocked summary cannot hide pending assignment writes.
    db.autoflush=False
    sig="a"*64
    card={"title":{"en":"A source-backed priority","id":"Prioritas"},"evidence_ids":["90:11"]}
    snap=SimpleNamespace(signature=sig,evidence={"90:11":{"source_stage":"OFFICER_REVIEWED","officer_review":{"relevance":"RELEVANT"},"ai_relevance":"RELEVANT"}})
    concurrent_case_id=None
    def scan(session,*args,**kwargs):
        command_centre_reviewed._release_read_connection(session)
        if concurrent_case_id is not None:
            # A second coordinator may save changes while the compact scan
            # has released its read transaction. Do not send a stale draft.
            from sqlalchemy.orm import Session
            with Session(session.get_bind()) as other:
                case=other.get(cw.CaseAssignment,concurrent_case_id)
                case.title="Changed by another coordinator"
                meta=desk.latest_metadata(other,[case.id])[case.id]
                desk._event(other,case,profile(other,user(other,5)),5,"SAVE_DRAFT",meta)
        inputs=kwargs.get("briefing_input",kwargs.get("bawaslu_briefing_input"))
        inputs.update(snapshot=snap,selection={})
        return {"complete":True}
    monkeypatch.setattr(command_centre_reviewed,"reviewed_summary",scan)
    for module in (electoral_ai_briefing,bawaslu_ai_briefing):
        monkeypatch.setattr(module,"state",lambda *args,**kwargs:{"status":"CURRENT","result":{"output":{"priorities":[card]}}})
    for domain in ("electoral","reputation"):
        origin={"domain":domain,"signature":sig,"card_index":0}
        before=db.query(cw.CaseAssignment).count()
        request=desk.PreparePreview(origin=origin)
        preview=desk.prepare_preview(request,user(db,1),db)
        assert db.query(cw.CaseAssignment).count()==before
        assert preview["sources"][0]["key"]=="90:11"
        assert preview["options"]["can_create"]
        assert any(o["id"]==4 and o["can_receive"] for o in preview["options"]["officers"])
        with pytest.raises(HTTPException):
            desk.prepare_preview(request,user(db,4),db)
        sent=domain=="electoral"
        result=prepare(db,origin=origin,evidence_keys=["90:11"],send=sent,**({} if sent else {"title":"","department":"","assignee_id":None,"due_date":""}))
        cid=result["case_id"]
        assert not result["existing"]
        links=desk.links(user(db,1),db)["links"]
        assert any(l["case_id"]==cid and l["origin"]["domain"]==domain and l["stage"]==("ASSIGNED" if sent else "DRAFT") for l in links)
        officer_ids=[c["id"] for c in desk.board(user(db,4),db)["cases"]]
        assert (cid in officer_ids)==sent
        duplicate=prepare(db,origin=origin,evidence_keys=["90:11"])
        assert duplicate["case_id"]==cid and duplicate["existing"] is True and duplicate["created_at"]==result["created_at"]
    with pytest.raises(HTTPException) as exc:
        prepare(db,origin={"domain":"electoral","signature":"b"*64,"card_index":0},evidence_keys=["90:11"])
    assert exc.value.status_code==409
    # Review state remains incomplete: new internal case assignments do not
    # create or alter a Human Review decision or confirm incident jurisdiction.
    from app.models import AuditEvent, SocialListeningResult, CampaignEvidence, EvidenceAssessment
    from app.inbox_gate_integrity import GATE1_AUDIT_SUBJECT
    snap.evidence["90:11"].update(source_stage="AI_PRIORITY_REVIEW_REQUIRED",officer_review=None,province="Riau")
    card["title"]["en"]="A new unreviewed priority"
    for rid in (12,13,14):
        db.add(SocialListeningResult(id=rid,run_id=2,platform="instagram",
                text_content="Reported issue for verification",canonical_url=f"https://example.test/post/{rid}",published_at="2026-11-05"))
        db.add(CampaignEvidence(campaign_id=90,result_id=rid))
        db.add(EvidenceAssessment(campaign_id=90,result_id=rid,assessment_version=1,relevance_label="RELEVANT"))
        snap.evidence[f"90:{rid}"]={"source_stage":"AI_PRIORITY_REVIEW_REQUIRED","officer_review":None,"province":""}
    db.commit()
    card["evidence_ids"]=[f"90:{rid}" for rid in (11,12,13,14)]
    count=db.query(cw.CaseAssignment).count()
    review_count=db.query(AuditEvent).filter_by(subject_type=GATE1_AUDIT_SUBJECT).count()
    for domain in ("electoral","reputation"):
        origin={"domain":domain,"signature":sig,"card_index":0}
        preview=desk.prepare_preview(desk.PreparePreview(origin=origin),user(db,1),db)
        assert preview["blocked_reason"] is None and len(preview["sources"])==4
        assert all(r["review_required"] and r["verified_province"]=="" for r in preview["sources"])
        assert preview["sources"][0]["key"]=="90:11" and preview["options"]["can_create"]
        with pytest.raises(HTTPException) as empty_error:
            prepare(db,origin=origin,evidence_keys=[],send=False)
        assert empty_error.value.status_code==422
        with pytest.raises(HTTPException) as uncited:
            prepare(db,origin=origin,evidence_keys=["90:999"],send=True)
        assert uncited.value.status_code==422
        with pytest.raises(HTTPException) as no_jurisdiction:
            prepare(db,origin=origin,evidence_keys=["90:11"],send=True,target_scope="PROVINCE",target_province="Riau",assignee_id=2)
        assert no_jurisdiction.value.status_code==422
        # Reproduce the UI path: save an incomplete draft, then send with
        # assignment properties filled in, including the receiving officer.
        result=prepare(db,origin=origin,evidence_keys=card["evidence_ids"],send=False,
                       title="",department="",assignee_id=None,due_date="")
        assert not result["existing"]
        cid=result["case_id"]
        assert desk.detail(cid,user(db,1),db)["case"]["stage"]=="DRAFT"
        if domain=="electoral":
            concurrent_case_id=cid
            with pytest.raises(HTTPException) as conflict:
                act(db,cid,1,"DRAFT","SEND",title="Stale title",
                    department="Pengawasan",assignee_id=4,due_date=due())
            assert conflict.value.status_code==409
            concurrent_case_id=None
            db.rollback()
            current=desk.detail(cid,user(db,1),db)
            assert current["case"]["title"]=="Changed by another coordinator"
            assert current["case"]["stage"]=="DRAFT" and not current["history"]
            assert cid not in [c["id"] for c in desk.board(user(db,4),db)["cases"]]
        assert act(db,cid,1,"DRAFT","SEND",title="Verify reported issue",
                   department="Pengawasan",assignee_id=4,due_date=due(),priority="Urgent")["stage"]=="ASSIGNED"
        detail=desk.detail(cid,user(db,4),db)
        assert detail["case"]["stage"]=="ASSIGNED"
        assert detail["case"]["title"]=="Verify reported issue"
        assert detail["case"]["assignee_id"]==4
        assert detail["case"]["due_date"]==due()
        assert detail["case"]["priority"]=="Urgent"
        assert [e["action"] for e in detail["history"]]==["DESK_SEND"]
        assert len(detail["metadata"]["evidence"])==4 and all(r["review_required"] for r in detail["metadata"]["evidence"])
    assert db.query(cw.CaseAssignment).count()==count+2
    assert db.query(AuditEvent).filter_by(subject_type=GATE1_AUDIT_SUBJECT).count()==review_count


def test_return_reassign_visibility_documents_and_role_guards(db):
    cid=prepare(db,title="",department="",assignee_id=None,due_date="")["case_id"]
    denied(db,cid,1,"DRAFT","SEND")
    denied(db,cid,1,"DRAFT","SAVE_DRAFT",assignee_id=5)
    assert act(db,cid,1,"DRAFT","SAVE_DRAFT",title="Review source",department="Pengawasan",assignee_id=4,due_date=due())["stage"]=="DRAFT"
    act(db,cid,1,"DRAFT","SEND")
    assert desk.board(user(db,4),db)["cases"][0]["id"]==cid
    assert not desk.board(user(db,6),db)["cases"]
    denied(db,cid,6,"ASSIGNED","ACCEPT")
    act(db,cid,4,"ASSIGNED","RETURN",note="Outside current capacity")
    assert not desk.board(user(db,4),db)["cases"]
    denied(db,cid,4,"DRAFT","ACCEPT")
    info=desk.detail(cid,user(db,5),db)
    assert info["case"]["assignee_id"] is None and info["metadata"]["returned"]["actor_id"]==4
    assert [e["action"] for e in info["history"]]==["DESK_SEND","DESK_RETURN"]
    denied(db,cid,5,"DRAFT","SAVE_DRAFT",title="Changed title")
    act(db,cid,5,"DRAFT","SEND",assignee_id=6)
    assert desk.board(user(db,6),db)["cases"][0]["id"]==cid
    act(db,cid,6,"ASSIGNED","ACCEPT")
    denied(db,cid,5,"INVESTIGATING","CHECK",action_index=0,note="Not an investigator",done=True)
    denied(db,cid,6,"INVESTIGATING","CHECK",action_index=0,task_status="blocked",note="Waiting")
    act(db,cid,6,"INVESTIGATING","CHECK",action_index=0,task_status="blocked",note="Waiting",blocked_reason="Source offline")
    act(db,cid,6,"INVESTIGATING","CHECK",action_index=0,task_status="done",note="Verified",document_name="note.txt",document_data=base64.b64encode(b"verification").decode())
    details=desk.detail(cid,user(db,1),db)
    doc=details["metadata"]["actions"][0]["documents"][0]
    assert "data" not in doc
    assert desk.document(cid,doc["id"],user(db,6),db).body==b"verification"
    with pytest.raises(HTTPException):
        desk.document(cid,doc["id"],user(db,4),db)
    assert all(e["action"]!="CASE_DOCUMENT" for e in details["history"])


def test_priority_catalog_saved_periods_review_required_and_scope(db,monkeypatch):
    from app import command_centre_reviewed as reviewed, electoral_ai_briefing as ea
    from app.models import ElectoralBriefingCache
    monkeypatch.setenv("BAWASLU_INBOX_GATE1_READ_ENABLED","1")
    p=profile(db,user(db,1))
    today=desk.wib_today()
    # Only a 7-day result from yesterday and a 90-day result today exist.
    scopes=[]
    for days,age in [(7,1),(90,0)]:
        end=today-timedelta(days=age)
        start=end-timedelta(days=days-1)
        selection={"date_from":start.isoformat(),"date_to":end.isoformat(),"topic":"","region":"","region_basis":"either"}
        scopes.append((selection,days))
        db.add(ElectoralBriefingCache(key=ea.selection_key(p,selection),signature="a"*64,payload_json="{}"))
    db.commit()
    card={"title":{"en":"Reviewed priority","id":"Prioritas ditinjau"},"evidence_ids":["90:11"],"actions":[{"en":"Verify source","id":"Verifikasi sumber"}]}
    blocked={"title":{"en":"Review required priority","id":"Perlu tinjauan"},"evidence_ids":["90:12"],"actions":[]}
    scan_calls=[]
    def scan(db,p,date_from,date_to,**kwargs):
        scan_calls.append((date_from,date_to))
        selection={"date_from":date_from or "","date_to":date_to or "","topic":"","region":"","region_basis":"either"}
        snap=SimpleNamespace(signature="a"*64,evidence={"90:11":{"source_stage":"OFFICER_REVIEWED","officer_review":{"relevance":"RELEVANT"},"ai_relevance":"RELEVANT","province":"Riau"},
                    "90:12":{"source_stage":"AI_PRIORITY_REVIEW_REQUIRED","province":"","officer_review":None}})
        kwargs["briefing_input"].update(snapshot=snap,selection=selection)
        return {"complete":True}
    monkeypatch.setattr(reviewed,"reviewed_summary",scan)
    monkeypatch.setattr(ea,"state",lambda *a,**kw:{"status":"CURRENT","result":{"output":{"priorities":[card,blocked],"fyi":[{"title":{"en":"FYI only"},"evidence_ids":["90:11"]}]}}})
    count=db.query(cw.CaseAssignment).count()
    catalog=desk.available_priorities("electoral",user(db,1),db)
    assert catalog["status"]=="READY"
    assert len(scan_calls)==2
    assert len(catalog["priorities"])==2 # deduplicated across periods; FYI excluded
    first,second=catalog["priorities"]
    assert first["period_days"]==7 and first["origin"]["date_to"]==scopes[0][0]["date_to"]
    assert first["sources"][0]["key"]=="90:11" and first["locations"]==["Riau"]
    assert first["review_required"] is False and first["actions"]==card["actions"]
    assert second["review_required"] is True and second["sources"][0]["key"]=="90:12"
    assert second["sources"][0]["review_required"] and second["sources"][0]["verified_province"]==""
    with pytest.raises(HTTPException) as exc:
        prepare(db,origin=second["origin"],evidence_keys=[],send=False)
    assert exc.value.status_code==422
    assert db.query(cw.CaseAssignment).count()==count
    with pytest.raises(HTTPException) as exc:
        desk.available_priorities("electoral",user(db,4),db)
    assert exc.value.status_code==403
    # Stale output must not be displayed as current.
    monkeypatch.setattr(ea,"state",lambda *a,**kw:{"status":"UPDATED_DATA","result":None})
    assert desk.available_priorities("electoral",user(db,1),db)=={"priorities":[],"status":"REFRESH_REQUIRED"}
    provincial={"geographic_scope":"Province","province":"Bali"}
    row=desk._catalog_row(provincial,desk.PriorityOrigin(domain="electoral",signature="a"*64),"Test","",[],"",1,first["sources"],7)
    assert row["scope_blocked"] and not row["review_required"] and not row["sources"]


def test_priority_catalog_candidate_multiple_periods_and_review_required(db,monkeypatch):
    from app import candidate_intelligence_landscape as ci
    from datetime import datetime
    item={"id":"priority-1","title_en":"Candidate priority","title_id":"Prioritas kandidat","evidence_ids":["11"],"action_en":"Verify original post","action_id":"Verifikasi unggahan"}
    row=SimpleNamespace(updated_at=datetime(2026,12,24),result_json=json.dumps({"version":ci.VERSION,"headline_en":"Test","headline_id":"Test","summary_en":"Test","summary_id":"Test","briefing_evidence_ids":["11"],"priorities":[item]}))
    monkeypatch.setattr(ci,"_scope",lambda db,p,data:([],{"period_days":data["period_days"]},str(data["period_days"])))
    monkeypatch.setattr(ci,"_get_row",lambda db,p,key:(row,None) if key=="90" else (None,None))
    calls=[]
    def sources(db,p,origin,keys,*,list_eligible=False,catalog=False):
        calls.append((origin.period_days,list_eligible,catalog))
        return [],{"title_en":item["title_en"]},{}
    monkeypatch.setattr(desk,"_candidate_sources",sources)
    response=desk.available_priorities("candidate",user(db,1),db)
    assert calls==[(90,True,True)]
    assert response["status"]=="READY" and len(response["priorities"])==1
    action=response["priorities"][0]
    assert action["origin"]["period_days"]==90 and action["review_required"] and not action["sources"]
    assert action["actions"][0]["en"]=="Verify original post"
    assert db.query(cw.CaseAssignment).count()==0


def test_candidate_citations_can_be_assigned_before_human_review(db,monkeypatch):
    from app import candidate_intelligence_landscape as ci
    from app.models import AuditEvent
    from app.inbox_gate_integrity import GATE1_AUDIT_SUBJECT
    from datetime import datetime
    item={"id":"priority-1","title_en":"Candidate verification","title_id":"Verifikasi kandidat",
          "evidence_ids":["11"],"action_en":"Verify original post","action_id":"Verifikasi unggahan"}
    row=SimpleNamespace(updated_at=datetime(2026,12,24),result_json=json.dumps(
        {"version":ci.VERSION,"headline_en":"Test","headline_id":"Test","summary_en":"Test","summary_id":"Test",
         "briefing_evidence_ids":["11"],"priorities":[item]}))
    monkeypatch.setattr(ci,"_scope",lambda db,p,data:([],{"period_days":data["period_days"]},"test"))
    monkeypatch.setattr(ci,"_get_row",lambda *a:(row,None))
    monkeypatch.setattr(ci,"_cited_authorized_evidence",lambda *a,**k:[{"id":"11"}])
    origin={"domain":"candidate","signature":row.updated_at.isoformat()+"Z","priority_id":"priority-1"}
    preview=desk.prepare_preview(desk.PreparePreview(origin=origin),user(db,1),db)
    assert preview["blocked_reason"] is None
    assert preview["sources"][0]["key"]=="11" and preview["sources"][0]["review_required"]
    count=db.query(AuditEvent).filter_by(subject_type=GATE1_AUDIT_SUBJECT).count()
    cid=prepare(db,origin=origin,evidence_keys=["11"],send=False,
                title="",department="",assignee_id=None,due_date="")["case_id"]
    assert not desk.board(user(db,4),db)["cases"]
    # A stale or unauthorized candidate citation must still block dispatch
    # without partially saving any of the assignment form.
    with monkeypatch.context() as stale:
        stale.setattr(ci,"_cited_authorized_evidence",lambda *a,**k:[])
        with pytest.raises(HTTPException):
            act(db,cid,1,"DRAFT","SEND",title="Candidate verification",
                department="Pengawasan",assignee_id=4,due_date=due())
    db.rollback()
    assert desk.detail(cid,user(db,1),db)["case"]["stage"]=="DRAFT"
    assert act(db,cid,1,"DRAFT","SEND",title="Candidate verification",
               department="Pengawasan",assignee_id=4,due_date=due())["stage"]=="ASSIGNED"
    detail=desk.detail(cid,user(db,4),db)
    assert detail["metadata"]["evidence"][0]["review_required"]
    assert detail["case"]["title"]=="Candidate verification"
    assert [e["action"] for e in detail["history"]]==["DESK_SEND"]
    ref=detail["metadata"]["origin"]
    changed={**ref,"evidence_ids":["91:11"]}
    assert desk._visible_active_origin(db,profile(db,user(db,1)),1,desk._origin_key(changed),origin=changed)==cid
    assert db.query(AuditEvent).filter_by(subject_type=GATE1_AUDIT_SUBJECT).count()==count
    # The source must still be present in the freshly authorized candidate feed.
    monkeypatch.setattr(ci,"_cited_authorized_evidence",lambda *a,**k:[])
    assert desk.prepare_preview(desk.PreparePreview(origin=origin),user(db,1),db)["blocked_reason"]=="NO_AUTHORIZED_EVIDENCE"
    with pytest.raises(HTTPException):
        prepare(db,origin=origin,evidence_keys=["11"],send=True)


def _notifications(db,uid,**kwargs):
    from app.case_desk_notifications import notification_feed
    return notification_feed(db,profile(db,user(db,uid)),uid,**kwargs)


def _notice(db,uid,kind,cid,**kwargs):
    return next(n for n in _notifications(db,uid,**kwargs)["notifications"]
                if n["kind"]==kind and n["case_id"]==cid)


def _read_notices(db,uid,*keys):
    return desk.notifications_read(desk.NotificationRead(ids=list(keys)),user(db,uid),db)


def test_notifications_role_routing_receipts_and_case_history(db):
    from app.models import AuditEvent
    from app.case_desk_notifications import RECEIPT
    cid=prepare(db,title="",department="",assignee_id=None,due_date="")["case_id"]
    assert all(not _notifications(db,uid)["notifications"] for uid in (1,4,5,6))
    act(db,cid,1,"DRAFT","SAVE_DRAFT",title="Verify source",department="Pengawasan",assignee_id=4,due_date=due())
    assert not _notifications(db,4)["notifications"]  # saving is not dispatch
    act(db,cid,1,"DRAFT","SEND")
    msg=_notice(db,4,"NEW_ASSIGNMENT",cid)
    assert msg["requires_action"] and not msg["read"] and msg["actor_name"]
    assert _notifications(db,4)["unread_count"]==1
    assert not _notifications(db,5)["notifications"] and not _notifications(db,6)["notifications"]
    _read_notices(db,6,msg["id"])  # guessed notification from another officer
    assert not db.query(AuditEvent).filter_by(subject_type=RECEIPT,subject_id="case-notification-user:6").count()
    before=desk.detail(cid,user(db,1),db)
    _read_notices(db,4,msg["id"]);_read_notices(db,4,msg["id"])
    assert _notice(db,4,"NEW_ASSIGNMENT",cid)["read"] and _notifications(db,4)["unread_count"]==0
    assert db.query(AuditEvent).filter_by(subject_type=RECEIPT,subject_id="case-notification-user:4").count()==1
    assert desk.detail(cid,user(db,1),db)["history"]==before["history"]
    assert desk.detail(cid,user(db,1),db)["case"]["updated_at"]==before["case"]["updated_at"]
    # Verify another DB session sees the same read receipt.
    from sqlalchemy.orm import Session
    with Session(db.get_bind()) as other:
        assert _notice(other,4,"NEW_ASSIGNMENT",cid)["read"]

    act(db,cid,1,"ASSIGNED","PROPERTIES",priority="Urgent",due_date=due(),note="Prioritize review")
    assert _notice(db,4,"ASSIGNMENT_UPDATED",cid)["requires_action"]
    act(db,cid,4,"ASSIGNED","RETURN",note="Outside capacity")
    assert not _notifications(db,4)["notifications"]  # no longer assigned
    returned=_notice(db,1,"ASSIGNMENT_RETURNED",cid)
    assert returned["requires_action"] and _notice(db,5,"ASSIGNMENT_RETURNED",cid)["id"]==returned["id"]
    _read_notices(db,1,returned["id"])
    assert _notice(db,1,"ASSIGNMENT_RETURNED",cid)["read"]
    assert not _notice(db,5,"ASSIGNMENT_RETURNED",cid)["read"]  # per user
    act(db,cid,5,"DRAFT","SEND",assignee_id=6)
    assert _notice(db,1,"ASSIGNMENT_RETURNED",cid)["handled"]
    assert _notice(db,5,"ASSIGNMENT_RETURNED",cid)["handled"]
    assert not _notifications(db,4)["notifications"]
    new=_notice(db,6,"NEW_ASSIGNMENT",cid)
    assert new["id"]!=msg["id"] and new["requires_action"]
    assert not any(n["kind"]=="ASSIGNMENT_UPDATED" for n in _notifications(db,6)["notifications"])
    act(db,cid,6,"ASSIGNED","ACCEPT")
    assert _notice(db,5,"ASSIGNMENT_ACCEPTED",cid)["kind"]=="ASSIGNMENT_ACCEPTED"
    assert _notice(db,6,"NEW_ASSIGNMENT",cid)["handled"]
    act(db,cid,6,"INVESTIGATING","REQUEST_INFO",recipient="Regional Coordination",note="Need corroboration")
    assert _notice(db,1,"INFORMATION_REQUESTED",cid)["requires_action"]
    assert _notice(db,5,"INFORMATION_REQUESTED",cid)["requires_action"]
    assert not any(n["kind"]=="INFORMATION_REQUESTED" for n in _notifications(db,6)["notifications"])
    act(db,cid,6,"INFORMATION","RESPOND",note="Regional team replied")
    assert _notice(db,1,"INFORMATION_REQUESTED",cid)["handled"]
    assert _notice(db,5,"INFORMATION_RECEIVED",cid)
    assert not any(n["kind"]=="INFORMATION_AVAILABLE" for n in _notifications(db,6)["notifications"])
    count=len(_notifications(db,1)["notifications"])
    act(db,cid,6,"INVESTIGATING","CHECK",action_index=0,done=True,note="Reviewed evidence")
    act(db,cid,6,"INVESTIGATING","NOTE",note="Note for report")
    assert len(_notifications(db,1)["notifications"])==count
    report={"title":"Outcome","executive_summary":"Source checked","findings":"Checked","verification_notes":"Verification recorded"}
    act(db,cid,6,"INVESTIGATING","SUBMIT",report=report,outcome="Preventive or service follow-up")
    assert _notice(db,1,"APPROVAL_REQUIRED",cid)["requires_action"]
    assert _notice(db,5,"APPROVAL_REQUIRED",cid)["requires_action"]
    act(db,cid,5,"SUBMITTED","REVISION",note="Clarify the source")
    assert _notice(db,1,"APPROVAL_REQUIRED",cid)["handled"]
    assert _notice(db,6,"REVISION_REQUIRED",cid)["requires_action"]
    act(db,cid,6,"REVISION","SUBMIT",report=report,outcome="Preventive or service follow-up")
    assert _notice(db,1,"REPORT_RESUBMITTED",cid)["requires_action"]
    assert _notice(db,5,"REPORT_RESUBMITTED",cid)["requires_action"]
    assert _notice(db,6,"REVISION_REQUIRED",cid)["handled"]
    act(db,cid,1,"SUBMITTED","APPROVE",outcome="Follow-up completed",note="Report reviewed")
    assert _notice(db,5,"CASE_RESOLVED",cid) and _notice(db,5,"REPORT_RESUBMITTED",cid)["handled"]
    assert _notice(db,6,"REPORT_APPROVED",cid)
    assert not any(n["kind"]=="CASE_RESOLVED" for n in _notifications(db,1)["notifications"])
    act(db,cid,1,"RESOLVED","REOPEN",due_date=due(),note="New evidence")
    assert _notice(db,6,"CASE_REOPENED",cid)["requires_action"]
    assert not any(n["kind"] in {"REPORT_APPROVED","NEW_ASSIGNMENT","REVISION_REQUIRED"} for n in _notifications(db,6)["notifications"])


def test_notification_deadline_stable_keys_and_role_scope(db):
    from datetime import datetime,time
    today=desk.wib_today()
    cid=prepare(db,send=True,due_date=today.isoformat())["case_id"]
    approaching=_notice(db,4,"DUE_APPROACHING",cid)
    assert approaching["requires_action"] and not approaching["read"]
    assert not _notifications(db,1)["notifications"]  # no CC reminders before overdue
    _read_notices(db,4,approaching["id"])
    assert _notice(db,4,"DUE_APPROACHING",cid)["read"]
    future=datetime.combine(today+timedelta(days=1),time(10),desk.WIB)
    overdue=_notice(db,4,"ASSIGNMENT_OVERDUE",cid,now=future)
    assert overdue["id"]!=approaching["id"] and not overdue["read"]
    assert _notice(db,4,"ASSIGNMENT_OVERDUE",cid,now=future+timedelta(hours=4))["id"]==overdue["id"]
    assert _notice(db,1,"CASE_OVERDUE",cid,now=future)["requires_action"]
    assert not _notifications(db,6,now=future)["notifications"]
    # An action-specific reminder must not tell the submitting officer they
    # are overdue while waiting for a coordinator's approval.
    act(db,cid,4,"ASSIGNED","ACCEPT")
    act(db,cid,4,"INVESTIGATING","CHECK",action_index=0,done=True,note="Reviewed")
    report={"title":"Outcome","executive_summary":"Checked","findings":"Checked","verification_notes":"Verified"}
    act(db,cid,4,"INVESTIGATING","SUBMIT",report=report,outcome="Preventive or service follow-up")
    assert not any(n["kind"]=="ASSIGNMENT_OVERDUE" for n in _notifications(db,4,now=future)["notifications"])
    assert _notice(db,1,"CASE_OVERDUE",cid,now=future)["requires_action"]


def test_notifications_respect_jurisdiction_and_inactive_grant(db):
    for uid,province in [(7,"Riau"),(8,"Bali")]:
        db.add(User(id=uid,email=f"cc-{uid}@test.invalid",full_name=f"CC {province}",password_hash="unused"))
        db.add(AccessGrant(user_id=uid,access_role="Provincial Administrator",geographic_scope="Province",province=province,status="Active",permissions_json=json.dumps(default_permissions("Provincial Administrator"))))
    db.commit()
    from test_casework_workflow import confirmed
    confirmed(db)
    cid=prepare(db,send=True,target_scope="PROVINCE",target_province="Riau",assignee_id=2)["case_id"]
    assert _notice(db,2,"NEW_ASSIGNMENT",cid)
    assert not _notifications(db,3)["notifications"]
    act(db,cid,2,"ASSIGNED","RETURN",note="Need replacement")
    notice=_notice(db,7,"ASSIGNMENT_RETURNED",cid)
    assert _notice(db,1,"ASSIGNMENT_RETURNED",cid)
    assert not _notifications(db,8)["notifications"]
    _read_notices(db,8,notice["id"])
    assert not _notifications(db,8)["notifications"]
    grant=db.query(AccessGrant).filter_by(user_id=7).one()
    grant.status="Inactive";db.commit()
    with pytest.raises(HTTPException) as exc:
        _notifications(db,7)
    assert exc.value.status_code==403



def test_notification_receipts_excluded_from_workspace_activity(db, monkeypatch):
    from app import domain
    from app.models import AuditEvent
    from app.case_desk_notifications import RECEIPT
    monkeypatch.setattr(domain, "list_intelligence", lambda *_: [SimpleNamespace(id=4)])
    # Receipts must neither collide with intelligence IDs nor crowd events out
    # of the general activity query's bounded window.
    db.add(AuditEvent(external_id="visible-activity", subject_type="IntelligenceItem",
                      subject_id="4", action="UPDATE", actor_id="1",
                      actor_name="Coordinator", changes_json="{}", occurred_at="2026-12-28T00:00:00Z"))
    for i in range(101):
        db.add(AuditEvent(external_id=f"receipt-test-{i}", subject_type=RECEIPT,
                          subject_id="4", action="READ", actor_id="4",
                          actor_name="Officer", changes_json="{}", occurred_at="2026-12-28T00:00:00Z"))
    db.commit()
    result=domain.intelligence_action(db, profile(db,user(db,1)), "activity", {})
    assert len(result["events"])==1
    assert result["events"][0]["action"]=="UPDATE"
