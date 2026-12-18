"""Build 201.6: implicit intent, evidence recovery and mode isolation."""
import uuid
from types import SimpleNamespace

import pytest
from app.dania import api, charts, engine, public_chart_recovery, statistics, web
from app.dania.knowledge import api as kd

IMPLICIT="Identify the most frequently discussed concerns regarding election integrity in Indonesia using recent public discussions and news coverage."
RANK="Which concerns were the most frequently reported during Indonesia's election monitoring?"
COMPARE="Compare the regional breakdown of election monitoring concerns in 2024."
WEAK="Compare the regions in 2024."
PUBLIC={"id":"WEB-2016-QA","type":"PUBLIC_OFFICIAL","read_status":"READ",
        "title":"Synthetic regional monitoring concerns 2024","url":"https://example.go.id/monitoring",
        "excerpt":"[Table 1 row 2] Region | Reports 2024 :: East | 24\n[Table 1 row 3] Region | Reports 2024 :: West | 12"}
SAVE={"id":"RADAR-SUMMARY-QA2016","type":"SAVED_RADAR_SUMMARY","read_status":"SAVED_SNAPSHOT",
      "title":"Authorized synthetic saved monitoring summary",
      "excerpt":"Publication dates: 2024-01-01 to 2024-02-01. Recurring saved topics: Neutrality: 18, Transparency: 7. These are matched source groups, not unique posts.",
      "monitoring_stats":{"matched_groups":25,"relevant_groups":25}}
PUBLIC_BODY="In 2024, East recorded 24 reports and West recorded 12 reports. These figures are reported monitoring concerns, not proven electoral offences. [[WEB-2016-QA]]"
SAVED_BODY="In the authorized saved monitoring sample, recurring topics were Neutrality: 18 and Transparency: 7 matched source groups, not confirmed violations. [[RADAR-SUMMARY-QA2016]]"
TABLE={"title":"Regional reports 2024","columns":["Region","Reports 2024"],"rows":[["East","24 [[WEB-2016-QA]]"],["West","12 [[WEB-2016-QA]]"]]}
GRANT={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}

@pytest.mark.parametrize("q",[IMPLICIT,RANK,"Rank the top 10 provinces by recorded electoral violations.",
    "Apakah isu yang paling sering dibahas dalam percakapan mengenai Pemilu?",
    "Apakah jenis pelanggaran yang paling banyak dilaporkan?",
    "What proportion of cases were registered?"])
def test_implicit_opt_in_is_request_scoped(q):
    assert not statistics.requested(q)
    with statistics.general_intent():
        assert statistics.requested(q)
        assert statistics.evidence_comparison(q)
    assert not statistics.requested(q)

@pytest.mark.parametrize("q",["What are the most important duties of BAWASLU?",
    "Which law is most frequently cited in the legal procedures?", "Explain BAWASLU's responsibilities.",
    "Describe the different types of election violations."])
def test_no_implicit_trigger_for_qualitative_questions(q):
    with statistics.general_intent():
        assert not statistics.requested(q)

def test_scope_resets_even_after_exception():
    with pytest.raises(RuntimeError):
        with statistics.general_intent():
            assert statistics.requested(IMPLICIT)
            raise RuntimeError("test")
    assert not statistics.requested(IMPLICIT)

def test_implicit_recovery_requires_cited_read_comparable_values():
    a={"body":PUBLIC_BODY,"table":TABLE}
    with statistics.general_intent():
        c=public_chart_recovery.recover(a,[PUBLIC],IMPLICIT)
        assert c and [p["value"] for p in c[0]["points"]]==[24,12]
        assert not public_chart_recovery.recover(a,[dict(PUBLIC,read_status="SNIPPET_ONLY")],IMPLICIT)
        assert not public_chart_recovery.recover(a,[dict(PUBLIC,excerpt=PUBLIC["excerpt"].replace("West | 12","West | 99"))],IMPLICIT)
        assert not public_chart_recovery.recover({"body":PUBLIC_BODY.replace("[[WEB-2016-QA]]","")},[PUBLIC],IMPLICIT)
        assert not public_chart_recovery.recover(a,[PUBLIC],IMPLICIT+" Do not show a chart.")

def test_weaker_comparison_only_recovers_with_evidence_and_opt_in():
    a={"body":PUBLIC_BODY,"table":TABLE}
    assert not public_chart_recovery.recover(a,[PUBLIC],WEAK,evidence_driven=True)
    with statistics.general_intent():
        assert not statistics.requested(WEAK)
        assert public_chart_recovery.recover(a,[PUBLIC],WEAK,evidence_driven=True)
        assert not public_chart_recovery.recover(a,[PUBLIC],WEAK,evidence_driven=False)
        assert not public_chart_recovery.recover(a,[PUBLIC],"Compare the legal procedures.",evidence_driven=True)

def setup(monkeypatch):
    monkeypatch.setattr(api,"profile",lambda *_:GRANT)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(kd,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic")
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*a:(raw,status,[]))
    monkeypatch.setattr(engine,"general_quality_issues",lambda *a:[])
    monkeypatch.setattr(engine,"review_scope",lambda *a:{"status":"COMPLETE","items":[],"missing_requests":[]})
    monkeypatch.setattr(engine,"repair_answer_language",lambda raw,*a:raw)
    calls=[]
    def research(q,*a):
        calls.append(("web",q,statistics.requested(q)))
        return {"status":"READ_SOURCES_AVAILABLE","sources":[PUBLIC],"attempts":[],"as_of":"2026-12-18"}
    def saved(db,grant,q,*a):
        calls.append(("saved",q,statistics.requested(q)))
        return [SAVE],[]
    def generate(cfg,history,sources,*a):
        calls.append(("model",cfg["chart_first"],cfg["chart_intent"]))
        ids={r["id"] for r in sources}
        body="\n\n".join(b for sid,b in [(PUBLIC["id"],PUBLIC_BODY),(SAVE["id"],SAVED_BODY)] if sid in ids)
        return {"body":body,"source_ids":list(ids),"table":TABLE if PUBLIC["id"] in ids else {},"charts":[]},"COMPLETE"
    monkeypatch.setattr(web,"research",research)
    monkeypatch.setattr(api,"saved_research",saved)
    monkeypatch.setattr(engine,"generate",generate)
    return calls

def run(mode,q=RANK):
    return api.chat({"question":q,"sourceMode":mode,"conversationId":str(uuid.uuid4())},SimpleNamespace(id=927016),object())

@pytest.mark.parametrize("mode,expected",[("WEB_ONLY",{"WEB-2016-QA"}),
    ("WEB_SMARTRADAR",{"WEB-2016-QA","RADAR-SUMMARY-QA2016"}),
    ("SMARTRADAR_ONLY",{"RADAR-SUMMARY-QA2016"})])
def test_api_implicit_chart_across_modes_without_source_leak(monkeypatch,mode,expected):
    calls=setup(monkeypatch)
    answer=run(mode,RANK if mode=="WEB_ONLY" else IMPLICIT)["answer"]
    assert answer.get("charts"),answer
    actual=[{p["source_id"] for p in c["points"]} for c in answer["charts"]]
    assert all(len(owners)==1 for owners in actual)
    assert set().union(*actual)==expected
    assert ("web" in [c[0] for c in calls])== (mode!="SMARTRADAR_ONLY")
    assert ("saved" in [c[0] for c in calls])== (mode!="WEB_ONLY")
    assert answer["hide_statistical_table"] and answer["body"]
    assert all(c[2] for c in calls if c[0] in ("web","saved"))
    assert not statistics.requested(IMPLICIT) # no leakage into next request/KD

def test_api_weak_question_uses_actual_cited_evidence_but_not_for_incidental_numbers(monkeypatch):
    setup(monkeypatch)
    assert run("WEB_ONLY",WEAK)["answer"].get("charts")
    assert not run("WEB_ONLY","Explain the role of BAWASLU in election oversight.")["answer"].get("charts")
    assert not run("WEB_ONLY",RANK+" Do not show a chart.")["answer"].get("charts")

def test_api_no_verified_source_has_no_chart(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setattr(web,"research",lambda *a:{"status":"NO_READABLE_PAGES","sources":[],"attempts":[],"as_of":None})
    answer=run("WEB_ONLY")["answer"]
    assert not answer.get("charts")
    assert not answer.get("source_ids")

def test_dispute_lead_and_live_table_recovery():
    from app.dania import statistical_leads as leads
    q="Compare the number of election-process dispute applications received by BAWASLU during the 2019 and 2024 General Elections."
    synthetic={"id":"WEB-DISPUTE","type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://ppidapp.bawaslu.go.id/report.pdf#page=16",
        "excerpt":"Tabel 9 Rekapitulasi Hasil Penyelesaian Sengketa Proses Pemilu\nKategori | Klasifikasi | Pemilu 2019 | Pemilu 2024\nPermohonan | Jumlah | 73 | 29\nTabel 10"}
    answer={"body":"BAWASLU recorded 73 election-process dispute applications in 2019 and 29 applications in 2024. These are applications, not necessarily resolved cases. [[WEB-DISPUTE]]"}
    assert not leads.dispute_request(q)
    with statistics.general_intent():
        assert leads.leads(q)[0]["url"].endswith("#page=16")
        visual=public_chart_recovery.recover(answer,[synthetic],q)
        assert visual and visual[0]["unit"]=="Applications"
        assert [p["value"] for p in visual[0]["points"]]==[73,29]
        assert not public_chart_recovery.recover(answer,[dict(synthetic,excerpt=synthetic["excerpt"].replace("73 | 29","74 | 29"))],q)
        assert not public_chart_recovery.recover(answer,[dict(synthetic,read_status="SNIPPET_ONLY")],q)
        assert not public_chart_recovery.recover(answer,[synthetic],q.replace("applications received","resolved disputes"))

def test_implicit_proportion_uses_verified_complete_registration_distribution():
    from app.dania import bawaslu_violation_series as b
    q="What proportion of electoral violation cases recorded by BAWASLU during the 2024 General Election were registered and not registered?"
    with statistics.general_intent():
        assert statistics.requested(q) and charts.distribution_requested(q)
        sources=b.augment({"status":"TIMEOUT","sources":[],"attempts":[]},q,"2026-12-18")["sources"]
        assert sources
        a,c=b.recover(sources,q,"English")
        assert c["type"]=="doughnut" and sum(p["value"] for p in c["points"])==4545
        assert not charts.distribution_requested(q+" Present in a bar chart.")
