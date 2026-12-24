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
    grant.permissions_json=json.dumps(default_permissions("National Analyst"))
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

def test_priority_current_signature_and_review_gate(db,monkeypatch):
    from app import command_centre_reviewed, electoral_ai_briefing, bawaslu_ai_briefing
    monkeypatch.setenv("BAWASLU_INBOX_GATE1_READ_ENABLED","1")
    sig="a"*64
    card={"title":{"en":"A source-backed priority","id":"Prioritas"},"evidence_ids":["90:11"]}
    snap=SimpleNamespace(signature=sig,evidence={"90:11":{"source_stage":"OFFICER_REVIEWED","officer_review":{"relevance":"RELEVANT"},"ai_relevance":"RELEVANT"}})
    def scan(*args,**kwargs):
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
    snap.evidence["90:11"]["source_stage"]="AI_PRIORITY_REVIEW_REQUIRED"
    count=db.query(cw.CaseAssignment).count()
    blocked=desk.prepare_preview(desk.PreparePreview(origin={"domain":"electoral","signature":sig,"card_index":0}),user(db,1),db)
    assert blocked["sources"]==[] and blocked["blocked_reason"]=="NO_REVIEWED_EVIDENCE"
    assert blocked["options"]["can_create"] and db.query(cw.CaseAssignment).count()==count
    with pytest.raises(HTTPException) as empty_error:
        prepare(db,origin={"domain":"electoral","signature":sig,"card_index":0},evidence_keys=[],send=False)
    assert empty_error.value.status_code==422
    with pytest.raises(HTTPException) as exc:
        prepare(db,origin={"domain":"electoral","signature":sig,"card_index":0},evidence_keys=["90:11"])
    assert exc.value.status_code==422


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
