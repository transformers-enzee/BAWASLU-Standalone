"""Isolated Rapid Response regression tests. No provider or production data writes."""
from datetime import timedelta
import base64
import json

import pytest
from fastapi import HTTPException
from sqlalchemy import inspect
from app import rapid_response as rr
from app.access import default_permissions
from app.models import (AccessGrant, CampaignEvidence, EvidenceAssessment,
                        SocialListeningResult, SocialListeningRun, User)
from test_casework_workflow import dataset


@pytest.fixture(params=["dedicated", "protected-startup"])
def system(monkeypatch, request):
    db = dataset()
    if request.param == "protected-startup":
        # Replicate the DEV2 Docker default, where startup skips schema creation.
        monkeypatch.setenv("BAWASLU_STARTUP_READ_ONLY","1")
        # No new Rapid Response tables exist on the protected database.
        for table in reversed((rr.RapidIssue.__table__,rr.RapidEvent.__table__,rr.RapidRead.__table__)):
            table.drop(db.get_bind())
        assert not any(inspect(db.get_bind()).has_table(name) for name in rr.TABLES)
    else:
        monkeypatch.delenv("BAWASLU_STARTUP_READ_ONLY",raising=False)
    officer = db.query(AccessGrant).filter_by(user_id=4).one()
    officer.access_role = "National Analyst"
    officer.permissions_json = json.dumps({**default_permissions("National Analyst"),
        "manage_social_listening":False, "manage_watchlist":False})
    fixed = rr.dt(rr.ms(rr.utcnow()) // rr.STEP * rr.STEP)
    monkeypatch.setattr(rr, "utcnow", lambda: fixed)
    db.add(SocialListeningRun(id=2,query_json='{"province":"Riau"}'))
    seed = db.get(SocialListeningResult, 11)
    seed.collected_at = fixed-timedelta(hours=1)
    seed.engagement_json = '{"engagement_total":72}'
    db.query(EvidenceAssessment).filter_by(result_id=11).one().sentiment = "NEGATIVE"
    db.commit()
    def sources(session,p,origin,keys,**kwargs):
        return ([{"campaign_id":90,"source_id":"11","verified_province":"Riau","review_required":True}],
                {"title_en":"Source-backed priority"}, {"intelligence":{"en":"Verify source context"},
                "actions":[{"en":"Verify source"}]})
    monkeypatch.setattr(rr,"_priority_sources",sources)
    yield db,fixed
    if request.param == "protected-startup":
        assert not any(inspect(db.get_bind()).has_table(name) for name in rr.TABLES)
    db.close()


def user(db,i):
    return db.get(User,i)


def start(db,uid=1,domain="electoral"):
    return rr.start(rr.StartBody(origin=rr.PriorityOrigin(domain=domain,signature="current")),user(db,uid),db)


def action(db,ref,uid,version,kind,**kwargs):
    return rr.act(ref,rr.ActionBody(version=version,action=kind,**kwargs),user(db,uid),db)


def rejected(db,fn,code):
    with pytest.raises(HTTPException) as err:
        fn()
    assert err.value.status_code == code
    db.rollback()


def test_shared_live_monitoring_scope_and_persistence(system):
    db,now=system
    assert rr.board(user(db,1),db)["items"] == []
    assert rr.count(user(db,1),db)["active"] == 0
    ref=start(db)["id"]
    assert start(db,4)=={"id":ref,"existing":True}
    first=rr.board(user(db,4),db)["items"][0]
    assert first["source"]["title"]=="Source-backed priority"
    assert first["records"]==[]
    assert first["series"]==[{"t":rr.ms(now),"m":1,"g":72,"g_count":1,
        "sentiment":{"positive":0,"neutral":0,"negative":1}}]
    assert rr.board(user(db,3),db)["items"]==[]
    rejected(db,lambda:start(db,3),422)
    rejected(db,lambda:action(db,ref,3,1,"end",notes="Outside scope"),404)
    assert rr.count(user(db,4),db)["active"]==1
    assert rr.board(user(db,1),db)["coordinator"]
    assert not rr.board(user(db,4),db)["coordinator"]
    assert rr.board(user(db,4),db)["can_write"]


def test_outcome_transitions_archive_resume_and_document(system):
    db,now=system
    ref=start(db)["id"]
    action(db,ref,4,1,"response",response_type="Platform report / takedown request",
        outcome="Request submitted — confirmation pending",notes="Request recorded")
    record=rr.board(user(db,1),db)["items"][0]["records"][0]
    assert record["pending"] and record["actor"]=="review"
    rejected(db,lambda:action(db,ref,1,1,"end",notes="Stale"),409)
    rejected(db,lambda:action(db,ref,1,2,"end",notes="Pending"),422)
    rejected(db,lambda:action(db,ref,1,2,"outcome",outcome="Content removal confirmed",notes="No ref"),422)
    body=b"Document proof"
    action(db,ref,1,2,"outcome",outcome="Content removal confirmed",notes="Confirmed",
        reference="Provider reference",attachment_name="proof.txt",attachment_b64=base64.b64encode(body).decode())
    item=rr.board(user(db,4),db)["items"][0]
    assert len(item["records"])==2 and not item["records"][-1]["pending"]
    assert rr.download(ref,item["records"][-1]["id"],user(db,4),db).body==body
    rejected(db,lambda:rr.download(ref,item["records"][-1]["id"],user(db,3),db),404)
    rejected(db,lambda:action(db,ref,1,3,"outcome",outcome="Content remains available",notes="Duplicate"),409)
    action(db,ref,4,3,"end",notes="Monitoring complete")
    assert rr.count(user(db,1),db)["active"]==0
    assert rr.board(user(db,1),db)["items"][0]["archived"]
    action(db,ref,1,4,"resume")
    item=rr.board(user(db,4),db)["items"][0]
    assert not item["archived"]
    assert [e["label"] for e in item["history"]]==["Monitoring ended","Monitoring resumed"]
    assert len(item["records"])==2


def test_collection_updates_and_unknown_sentiment(system,monkeypatch):
    db,now=system
    ref=start(db)["id"]
    seed=db.get(SocialListeningResult,11)
    db.add(SocialListeningResult(id=12,run_id=2,platform="instagram",text_content=seed.text_content,
        canonical_url="https://example.test/new",engagement_json='{"engagement_total":121}',
        collected_at=now+timedelta(hours=1)))
    db.add(CampaignEvidence(campaign_id=90,result_id=12))
    db.add(SocialListeningResult(id=13,run_id=2,platform="instagram",text_content="An unrelated discussion",
        canonical_url="https://example.test/unrelated",collected_at=now+timedelta(hours=1)))
    db.add(CampaignEvidence(campaign_id=90,result_id=13))
    db.commit()
    monkeypatch.setattr(rr,"utcnow",lambda:now+timedelta(hours=2))
    rows=rr.board(user(db,1),db)["items"][0]["series"]
    assert len(rows)==2 and rows[-1]["m"]==1 and rows[-1]["g"]==121
    assert sum(rows[-1]["sentiment"].values())==0
    ref2=start(db,domain="candidate")["id"]
    assert ref2!=ref
    assert rr.count(user(db,1),db)["active"]==2
    alert_id=ref+"-test"
    rr.mark_read(rr.ReadBody(ids=[alert_id]),user(db,4),db)
    assert alert_id in rr.board(user(db,4),db)["reads"]
    assert alert_id not in rr.board(user(db,1),db)["reads"]


def test_monitor_issue_catalog_and_permissions(system,monkeypatch):
    db,now=system
    def priorities(session,p,domain):
        return {"priorities":[{"title":{"en":"Source-backed priority"},"locations":["Riau"],
          "origin":{"domain":domain,"signature":"current"},"sources":[{"key":"90:11"}]}]}
    monkeypatch.setattr(rr,"priority_catalog",priorities)
    for uid in (1,4):
        data=rr.board(user(db,uid),db)
        assert data["can_write"] is True
        catalog=rr.catalog("electoral",user(db,uid),db)["sources"]
        assert len(catalog)==1 and catalog[0]["existing_id"] is None
    ref=start(db)["id"]
    assert rr.catalog("electoral",user(db,4),db)["sources"][0]["existing_id"]==ref
    grant=db.query(AccessGrant).filter_by(user_id=4).one()
    grant.permissions_json=json.dumps({**default_permissions("National Analyst"),"add_intelligence":False})
    db.commit()
    assert rr.board(user(db,4),db)["can_write"] is False
    rejected(db,lambda:rr.catalog("electoral",user(db,4),db),403)
    rejected(db,lambda:action(db,ref,4,1,"end",notes="Not authorized"),403)


def test_read_only_demo_is_not_an_operational_account():
    p={"role":"National Administrator","status":"Active","permissions":default_permissions("National Administrator"),"read_only_demo":True}
    with pytest.raises(HTTPException) as err:
        rr.require(p)
    assert err.value.status_code==403


def test_monitor_persists_across_requests(system):
    from sqlalchemy.orm import Session
    db,_=system
    ref=start(db)["id"]
    action(db,ref,4,1,"response",response_type="Information verification",
           outcome="Information verified",notes="Verified in isolated QA")
    with Session(db.get_bind()) as fresh:
        result=rr.board(user(fresh,1),fresh)
        assert result["can_write"]
        assert result["items"][0]["id"]==ref
        assert result["items"][0]["records"][0]["outcome"]=="Information verified"
        assert result["items"][0]["version"]==2
        if rr.audit_storage(fresh):
            rows=fresh.query(rr.AuditEvent).filter_by(subject_type=rr.AUDIT_STORE).all()
            assert rows and all(row.subject_id.startswith("RR-") for row in rows)
