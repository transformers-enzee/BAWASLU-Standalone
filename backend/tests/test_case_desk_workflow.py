"""Persistent Kanban stage guards; isolated database only, no provider calls."""
from datetime import timedelta
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app import case_desk as desk, casework as cw
from app.models import User
from app.access import profile
from test_casework_workflow import dataset

@pytest.fixture
def db():
    session=dataset()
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
    denied(db,cid,3,"DRAFT","SEND",due_date=due())
    assert act(db,cid,1,"DRAFT","SEND",due_date=due())["stage"]=="ASSIGNED"
    denied(db,cid,1,"ASSIGNED","ACCEPT")
    assert act(db,cid,4,"ASSIGNED","ACCEPT")["stage"]=="INVESTIGATING"
    denied(db,cid,4,"ASSIGNED","ACCEPT") # stale stage
    report={"title":"Investigation outcome","findings":"Source checked","verification_notes":"Original reviewed"}
    denied(db,cid,4,"INVESTIGATING","SUBMIT",report=report)
    denied(db,cid,1,"INVESTIGATING","CHECK",action_index=0,done=True,note="Not assigned")
    act(db,cid,4,"INVESTIGATING","CHECK",action_index=0,done=True,note="Original reviewed")
    act(db,cid,4,"INVESTIGATING","REQUEST_INFO",note="Need corroboration")
    act(db,cid,4,"INFORMATION","RESPOND",note="Additional evidence checked")
    assert act(db,cid,4,"INVESTIGATING","SUBMIT",report=report)["stage"]=="SUBMITTED"
    denied(db,cid,4,"SUBMITTED","APPROVE")
    denied(db,cid,1,"SUBMITTED","RESOLVE",outcome="Follow-up completed",note="Summary")
    assert act(db,cid,1,"SUBMITTED","REVISION",note="Clarify evidence")["stage"]=="REVISION"
    act(db,cid,4,"REVISION","SUBMIT",report=report)
    assert act(db,cid,1,"SUBMITTED","APPROVE")["stage"]=="APPROVED"
    assert act(db,cid,1,"APPROVED","RESOLVE",outcome="Follow-up completed",note="Reviewed report")["stage"]=="RESOLVED"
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
        cid=prepare(db,origin=origin,evidence_keys=["90:11"],send=True)["case_id"]
        links=desk.links(user(db,1),db)["links"]
        assert any(l["case_id"]==cid and l["origin"]["domain"]==domain and l["stage"]=="ASSIGNED" for l in links)
        assert prepare(db,origin=origin,evidence_keys=["90:11"])["case_id"]==cid
    with pytest.raises(HTTPException) as exc:
        prepare(db,origin={"domain":"electoral","signature":"b"*64,"card_index":0},evidence_keys=["90:11"])
    assert exc.value.status_code==409
    snap.evidence["90:11"]["source_stage"]="AI_PRIORITY_REVIEW_REQUIRED"
    with pytest.raises(HTTPException) as exc:
        prepare(db,origin={"domain":"electoral","signature":sig,"card_index":0},evidence_keys=["90:11"])
    assert exc.value.status_code==422
