import io
from copy import deepcopy
from app.dania import charts,engine,export
from docx import Document
from pypdf import PdfReader


def public(sid="WEB-STATS-1",excerpt="2024 data: East: 120 cases, West: 75 cases.",status="READ"):
    return {"id":sid,"type":"PUBLIC_REPORT","read_status":status,"excerpt":excerpt,
            "title":"Synthetic statistical report","url":"https://example.invalid/"+sid}

def sample():
    source=public()
    answer={"title":"Synthetic case data","body":"The 2024 data shows the recorded cases were higher in East: 120 cases, West: 75 cases. [[WEB-STATS-1]]","table":{}}
    proposed={"type":"bar","title":"2024 cases","unit":"cases","period":"2024","points":[
        {"label":"East","value":120,"source_id":source["id"],"quote":"East: 120 cases"},
        {"label":"West","value":75,"source_id":source["id"],"quote":"West: 75 cases"}]}
    return source,answer,proposed

def test_schema_and_public_chart_grounded_and_no_quote_exposure():
    s,a,c=sample()
    assert "charts" not in engine._schema()["properties"]
    assert "charts" not in engine._schema()["required"]
    result=charts.build(a,[s],"Compare 2024 case data",candidates=[c])
    assert len(result)==1 and result[0]["type"]=="bar"
    assert result[0]["period"]=="2024"
    assert [p["value"] for p in result[0]["points"]]==[120,75]
    assert all(p["source_id"]==s["id"] and "quote" not in p for p in result[0]["points"])

def test_wrong_values_and_uncited_or_unread_sources_never_plotted():
    s,a,c=sample()
    c["points"][0]["value"]=75
    c["points"][0]["quote"]="East: 120 cases, West: 75 cases"
    result=charts.build(a,[s],"Compare case data",candidates=[c])
    assert all(not (p["label"]=="East" and p["value"]==75) for chart in result for p in chart["points"])
    a["body"]=a["body"].replace("[[WEB-STATS-1]]","")
    assert charts.build(a,[s],"Compare case data",candidates=[c])==[]
    s,a,c=sample();s["read_status"]="SNIPPET_ONLY"
    assert charts.build(a,[s],"Compare case data",candidates=[c])==[]
    s,a,c=sample();s["duplicate_of"]="WEB-OTHER"
    assert charts.build(a,[s],"Compare case data",candidates=[c])==[]

def test_no_charts_legal_numbers_hypotheticals_or_without_statistics():
    s=public(excerpt="Article 5: 3 working days. Article 6: 7 working days.")
    a={"body":"The regulation sets different statutory deadlines: Article 5: 3 working days; Article 6: 7 working days. [[WEB-STATS-1]]"}
    c={"type":"bar","title":"Article deadlines","unit":"working days","period":"","points":[{"label":"Article 5","value":3,"source_id":s["id"],"quote":"Article 5: 3 working days"},{"label":"Article 6","value":7,"source_id":s["id"],"quote":"Article 6: 7 working days"}]}
    assert charts.build(a,[s],"Explain the legal procedures and compare deadlines",candidates=[c])==[]
    s,a,c=sample()
    assert charts.build(a,[s],"Compare data without charts",candidates=[c])==[]
    assert charts.build(a,[s],"Give a hypothetical scenario",candidates=[c])==[]
    assert charts.build({"body":"A qualitative answer that does not explain any measured statistics. [[WEB-STATS-1]]"},[s],"Explain",candidates=[c])==[]

def test_temporal_order_and_doughnut_integrity():
    s=public(excerpt="Recorded data: 2022: 30 cases, 2023: 45 cases, 2024: 60 cases.")
    a={"body":"The reported data shows rising cases from 2022: 30 cases, 2023: 45 cases, 2024: 60 cases. [[WEB-STATS-1]]"}
    pts=[{"label":str(y),"value":n,"source_id":s["id"],"quote":f"{y}: {n} cases"} for y,n in [(2022,30),(2023,45),(2024,60)]]
    c={"type":"line","title":"Reported cases","unit":"cases","period":"","points":pts}
    assert charts.build(a,[s],"Show trend",candidates=[c])[0]["type"]=="line"
    c["points"]=list(reversed(pts))
    assert charts.build(a,[s],"Show trend",candidates=[c])[0]["type"]=="bar"
    s=public(excerpt="Survey complete distribution: Positive: 25%, Neutral: 30%, Negative: 45%. Total 100%.")
    a={"body":"The survey complete distribution is Positive: 25%, Neutral: 30%, Negative: 45%. Total 100%. [[WEB-STATS-1]]"}
    c={"type":"doughnut","title":"Survey distribution","unit":"%","period":"","points":[{"label":label,"value":n,"source_id":s["id"],"quote":f"{label}: {n}%"} for label,n in [("Positive",25),("Neutral",30),("Negative",45)]]}
    assert charts.build(a,[s],"Explain the sentiment percentages",candidates=[c])[0]["type"]=="doughnut"
    c["points"]=c["points"][:2]
    assert charts.build(a,[s],"Explain the sentiment percentages",candidates=[c])[0]["type"]=="bar"

def test_radar_uses_saved_summary_labels_not_web_or_allegations():
    s={"id":"RADAR-SUMMARY-1","type":"SAVED_RADAR_SUMMARY","read_status":"SAVED_SNAPSHOT",
       "excerpt":"Publication dates: 2026-01-01 to 2026-01-31. Recorded sentiment distribution (matched source groups, not public-opinion polling): NEGATIVE: 229, POSITIVE: 48, NEUTRAL: 151. Flagged issue labels: none recorded."}
    a={"body":"The recorded sentiment counts of matched source groups are Negatif: 229, Positif: 48, Netral: 151. These are not confirmed violations. [[RADAR-SUMMARY-1]]"}
    result=charts.build(a,[s],"Analisis sentimen SmartRadar","Indonesian")
    assert result[0]["type"]=="bar" and result[0]["monitoring"]
    assert result[0]["unit"]=="Kelompok sumber yang cocok"
    assert [p["value"] for p in result[0]["points"]]==[229,48,151]
    assert result[0]["period"]=="2026-01-01 – 2026-01-31"
    a["body"]=a["body"].replace("Negatif: 229","Negatif: 999")
    result=charts.build(a,[s],"Analisis sentimen SmartRadar","Indonesian")
    assert all(p["value"]!=999 for c in result for p in c["points"])
    s["type"]="SAVED_SOCIAL"
    assert charts.build(a,[s],"Analisis sentimen SmartRadar","Indonesian")==[]

def test_private_chart_permission_scope_and_safe_metadata():
    result={"response_language":"English","sources":[{"id":"D1","group":"DOCUMENTS","excerpt":"2024 case data: East: 120 cases, West: 75 cases."}],
       "presentation_findings":[{"text":"The data records these cases: East: 120 cases, West: 75 cases. The regions differ in their reported counts.","evidence":[{"id":"D1"}]}]}
    visual=charts.private(result,"Compare case data in example.pdf")
    assert visual and {p["source_id"] for p in visual[0]["points"]}=={"D1"}
    result["owner_private_draft"]=True
    assert charts.private(result,"Compare data")==[]
    result.pop("owner_private_draft")
    result["presentation_findings"][0]["evidence"]=[{"id":"D2"}]
    assert charts.private(result,"Compare data")==[]

def test_pdf_word_chart_images_and_hyperlinks_retained():
    s,a,c=sample()
    a["charts"]=charts.build(a,[s],"Compare 2024 case data",candidates=[c])
    turn={"answer":a,"sources":[s],"turn_id":"a"*32}
    pdf=PdfReader(io.BytesIO(export.create_pdf(turn)))
    assert any(list(p.images) for p in pdf.pages)
    assert any("2024 cases" in (p.extract_text() or "") for p in pdf.pages)
    doc=Document(io.BytesIO(export.create_docx(turn)))
    assert len(doc.inline_shapes)==1
    assert any("2024 cases" in p.text for p in doc.paragraphs)
    assert any(r.target_ref==s["url"] for r in doc.part.rels.values() if r.is_external)
    # A chart never carries over to an edited or unmatched evidence snapshot.
    turn["sources"]=[]
    doc=Document(io.BytesIO(export.create_docx(turn)))
    assert len(doc.inline_shapes)==0

def test_table_comparison_fallback_requires_row_citations():
    s=public(excerpt="Reported cases: East: 120 cases, West: 75 cases.")
    a={"body":"The following comparison shows the distribution of cases across the reported regions. [[WEB-STATS-1]]",
       "table":{"title":"Reported cases","columns":["Region","cases","Source"],"rows":[["East","120","[[WEB-STATS-1]]"],["West","75","[[WEB-STATS-1]]"]]}}
    result=charts.build(a,[s],"Compare case data")
    assert result and len(result[0]["points"])==2
    a["table"]["rows"][1][2]=""
    assert charts.build(a,[s],"Compare case data")==[]

def test_radar_publication_trend_counts_real_dated_groups_without_zero_fill():
    from app.dania import radar
    def group(i,day):
        return {"date":day,"sentiments":{"NEUTRAL"},"topics":set(),"flagged":False,
                "issues":set(),"contexts":{"Project: synthetic"},"relations":set(),
                "captures":{str(i)},"relevant":True,"reviews":set()}
    rows=[group(1,"2026-01-01"),group(2,"2026-01-01"),group(3,"2026-01-03"),group(4,"")]
    s=radar._summary(rows,4,[],"Analyze trend",1,0)
    assert s["chart_metrics"]["dated_groups"]==3
    assert s["chart_metrics"]["matched_groups"]==4
    assert s["chart_metrics"]["publication_counts"]==[{"label":"2026-01-01","value":2},{"label":"2026-01-03","value":1}]
    packet=engine.model_sources({"question":"Analyze trend"},[s])
    assert packet[0]["chart_metrics"]==s["chart_metrics"]
    a={"body":"The recorded publication trend was 2026-01-01: 2 groups and 2026-01-03: 1 group. One group has no known date. [["+s["id"]+"]]"}
    visual=charts.build(a,[s],"Analyze the saved publication trend")
    assert visual and visual[0]["type"]=="line" and visual[0]["monitoring_time"]
    assert [p["label"] for p in visual[0]["points"]]==["2026-01-01","2026-01-03"]

def test_chart_metadata_in_general_chat_and_saved_turn(monkeypatch):
    import uuid
    from types import SimpleNamespace
    from app.dania import api,state
    from app.dania.knowledge import api as knowledge_api
    s,a,c=sample()
    grant={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *_:grant)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","")
    monkeypatch.setattr(api.web,"research",lambda *args:{"status":"READ_SOURCES_AVAILABLE","sources":[s],"as_of":"2024-12-31","attempts":[]})
    # Reuse actual request orchestration but substitute only the selected
    # public research and answer generation (no network/paid model).
    monkeypatch.setattr(engine,"generate",lambda *args:({**a,"source_ids":[s["id"]],"charts":[c]},"COMPLETE"))
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*args:(raw,status,[]))
    user=SimpleNamespace(id=927003);cid=str(uuid.uuid4())
    reply=api.chat({"question":"Compare 2024 case data","sourceMode":"WEB_ONLY","conversationId":cid},user,object())
    assert not reply["answer"].get("charts")
    assert s["id"] in reply["answer"]["source_ids"]
    turn=state.get_turn(user,cid,grant,reply["turn_id"])
    assert turn["answer"]["source_ids"]==reply["answer"]["source_ids"]
    assert "quote" not in str(turn["answer"])
