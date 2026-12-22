"""Build 201.0 regression: actual natural-language prompts and monthly evidence."""
import uuid
from types import SimpleNamespace
from app.dania import statistical_leads as leads, monthly_series as monthly, bawaslu_violation_series as violations

TODAY="2026-12-17"
PIE="What percentage of electoral violation cases recorded by BAWASLU during the 2024 General Election were registered and not registered? Explain the findings and present the percentage distribution in a pie chart using official BAWASLU statistics."
LINE="Analyze the monthly trend of election violations monitored by BAWASLU from January to December 2024. Identify the peak and lowest months, explain the significant changes, and present the statistics in a line chart using official BAWASLU data."
BAD="What percentage of reported electoral violations were registered, investigated, and followed up by BAWASLU in the 2024 General Election? Present a pie chart."

def fixture(values,*,title="Rekap Nasional Pelanggaran Pemilu 2024",header="Bulan | Jumlah Pelanggaran Pemilu",sid="WEB-SYNTHETIC-MONTHLY"):
    # Synthetic parser/renderer QA values only; not actual Bawaslu statistics.
    return {"id":sid,"type":"PUBLIC_OFFICIAL","url":"https://bawaslu.go.id/synthetic-test-fixture","title":title,"read_status":"READ","basis":"LIVE_PUBLIC_LOOKUP","excerpt":"\n".join(f"[Table 1 row {i}] {header} :: {m} | {v}" for i,(m,v) in enumerate(values,2))}

def public(rows=(),status="TIMEOUT"):
    return {"status":status,"sources":list(rows),"as_of":TODAY,"attempts":[],"dimensions":[],"coverage":[]}

def test_actual_percentage_prompt_and_denominator():
    assert leads.violation_request(PIE)=="registration"
    assert leads.violation_request(BAD) is None
    assert leads.violation_request(PIE+" compare reports and findings") is None
    p=violations.augment(public(),PIE,TODAY)
    a,c=violations.recover(p["sources"],PIE,"English")
    assert c["type"]=="doughnut" and [p["value"] for p in c["points"]]==[2805,1740]
    assert all(x in a["body"] for x in ("61.72%","38.28%","4,545"))
    assert all(p["source_id"] in a["source_ids"] for p in c["points"])
    assert violations.recover(p["sources"],PIE.replace("in a pie chart",""),"English")[1]["type"]=="doughnut"

def test_monthly_scope_and_research_leads():
    assert leads.monthly_request(LINE)==("violations","2024",1,12)
    assert not leads.violation_request(LINE+" General Election")
    assert not leads.bawaslu_prevention_request(LINE.replace("election violations monitored","monitoring activities conducted")+" General Election")
    assert not leads.monthly_request(LINE+" Pilkada")
    assert not leads.monthly_request(LINE+" province")
    assert not leads.monthly_request(LINE+" money politics")
    assert any("dataset/detail" in row["url"] for row in leads.leads(LINE))
    assert all("per bulan" in d["query"] and "2024" in d["query"] for d in leads.monthly_dimensions(LINE))
    from app.dania import statistical_reader as reader
    annual=leads._BAWASLU_VIOLATION_XLSX["intake"][0]
    raw=f'<a href="{annual}">Unduh</a>'.encode()
    assert reader._satu_data_download(raw,leads._BAWASLU_DATASET,LINE) is None
    url="https://satudata.bawaslu.go.id/uploads/datasets/synthetic_bulanan.xlsx"
    assert reader._satu_data_download(raw+f'<a href="{url}">Unduh</a>'.encode(),leads._BAWASLU_DATASET,LINE)==url

def test_full_monthly_chart_and_analysis():
    s=fixture([(f"2024-{i:02d}",i*3) for i in range(12,0,-1)])
    a,c=monthly.recover([s],LINE,"English")
    assert c["type"]=="line" and c["monthly_series"] and not c["missing_periods"]
    assert [p["label"] for p in c["points"]]==[f"2024-{i:02d}" for i in range(1,13)]
    assert [p["value"] for p in c["points"]]==[3*i for i in range(1,13)]
    assert "12 of 12" in a["body"] and "highest was 36 (2024-12)" in a["body"]
    assert all(p["source_id"] in a["source_ids"] for p in c["points"])
    assert monthly.recover([s],LINE.replace("line chart","bar chart"),"English")[1]["type"]=="bar"

def test_partial_monthly_and_conflicting_sources_never_fill_missing():
    s=fixture([("April",2),("Januari",7),("Februari",0),("2023-03",99)])
    a,c=monthly.recover([s],LINE,"English")
    assert len(c["points"])==3 and c["points"][1]["value"]==0
    assert "2024-03" in c["missing_periods"] and len(c["missing_periods"])==9
    assert "not zero" in a["body"] and "only to observed months" in a["body"]
    alt=fixture([("Januari",9)],sid="WEB-OTHER")
    assert [p["label"] for p in monthly.recover([s,alt],LINE,"English")[1]["points"]]==["2024-02","2024-04"]
    assert monthly.recover([fixture([("Januari",3)])],LINE,"English") is None
    for invalid in ({"read_status":"SNIPPET_ONLY"},{"type":"KNOWLEDGE_DOCUMENT"},{"url":"https://example.org/statistics"},{"title":"Rekap Kabupaten Pelanggaran Pemilu 2024"},{"title":"Rekap Nasional Pelanggaran Pemilu 2024 kumulatif"},{"title":"Rekap Nasional Pilkada 2024"}):
        assert monthly.recover([{**s,**invalid}],LINE,"English") is None

def test_pdf_table_and_election_period_totals_are_not_monthly():
    s=fixture([])
    s["excerpt"]="[Page 1]\nTabel nasional Pemilu 2024\nBulan   Jumlah Pelanggaran Pemilu\nJanuari   5\nFebruari   8"
    assert [p["value"] for p in monthly.recover([s],LINE,"English")[1]["points"]]==[5,8]
    annual=violations.augment(public(),PIE,TODAY)["sources"]
    assert monthly.recover(annual,LINE,"English") is None

def test_real_prompt_api_payload_with_synthetic_monthly_source(monkeypatch):
    from app.dania import api,engine,state,web
    from app.dania.knowledge import api as kd
    grant={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *_:grant)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(kd,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic")
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    sample=fixture([("Januari",13),("Februari",25),("April",18)])
    monkeypatch.setattr(web,"research",lambda q,*a:public([sample],"READ_SOURCES_AVAILABLE") if "monthly" in q else public())
    called=[]
    def original_model(cfg,history,sources,*_):
        called.append(cfg["question"])
        ids=[s["id"] for s in sources if s.get("read_status")=="READ" and s.get("id")]
        body=("The supplied source records the observed monthly counts. [["+ids[0]+"]]"
              if ids else "No independently read public source supports a numerical distribution.")
        return {"body":body,"source_ids":ids,"table":{}},"COMPLETE"
    monkeypatch.setattr(engine,"generate",original_model)
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*_:(raw,status,[]))
    for i,q in enumerate((PIE,LINE)):
        user=SimpleNamespace(id=927010+i);cid=str(uuid.uuid4())
        result=api.chat({"question":q,"sourceMode":"WEB_ONLY","conversationId":cid},user,object())
        a=result["answer"]
        assert a["body"] and not a.get("charts")
        assert not a.get("visual_primary")
        assert state.get_turn(user,cid,grant,result["turn_id"])["answer"]["body"]==a["body"]
    assert called==[PIE,LINE]
