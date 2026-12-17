"""Synthetic evidence and cited answers for the DANIA chart recovery path."""
from app.dania import charts, public_chart_recovery as recovery

Q="What were the total reported electoral violations in Indonesia during the 2024 General Election, categorized by violation type? Present the findings in a bar chart."
SID="WEB-TEST-2024"
SOURCE={"id":SID,"type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://example.bawaslu.go.id/berita/statistics",
        "excerpt":"Bawaslu mengklasifikasi pelanggaran dalam empat jenis. Pada Pemilu 2019, pelanggaran administrasi mencapai 16.134 kasus. Pada Pemilu Serentak tahun 2024, jumlah perkara yang dapat dikategorikan sebagai pelanggaran sebanyak 1.459 kasus. Pada Pemilu Serentak tahun 2024, rincian jenis pelanggaran: pelanggaran kode etik mencapai 510 kasus, pelanggaran administrasi sebanyak 365 kasus, pelanggaran peraturan perundang-undangan lainnya sebanyak 279 kasus, dan pelanggaran tindak pidana sebanyak 245 kasus. Pada Pemilihan Serentak tahun 2024, pelanggaran administrasi sebanyak 749 kasus."}
BODY="Bawaslu reported 1,459 cases classified as electoral violations in Indonesia's 2024 General Election. By violation type, ethical-code violations were highest at 510 cases, followed by administrative violations (365), other statutory violations (279), and criminal violations (245). [[WEB-TEST-2024]]\n\nThe four published category figures total 1,399, 60 fewer than the reported overall total. The difference cannot be assigned to any category. [[WEB-TEST-2024]]"

def test_translated_official_prose_without_model_chart():
    a={"body":BODY}
    assert not charts.build(a,[SOURCE],Q)
    result=recovery.recover(a,[SOURCE],Q)
    assert len(result)==1 and result[0]["type"]=="bar"
    assert [x["value"] for x in result[0]["points"]]==[510,365,279,245]
    assert result[0]["period"]=="2024"
    assert all(p["source_id"]==SID for p in result[0]["points"])
    assert sum(p["value"] for p in result[0]["points"])==1399

def test_recovery_denies_missing_source_wrong_scope_and_wrong_number():
    for source in [dict(SOURCE,read_status="SNIPPET_ONLY"),dict(SOURCE,type="SAVED_SOCIAL"),dict(SOURCE,duplicate_of="WEB-OTHER"),dict(SOURCE,excerpt=SOURCE["excerpt"].replace("365 kasus","999 kasus")),dict(SOURCE,excerpt=SOURCE["excerpt"].replace("Pemilu Serentak tahun 2024, rincian","Pemilihan Serentak tahun 2024, rincian"))]:
        assert not recovery.recover({"body":BODY},[source],Q)
    for answer in [BODY.replace("[[WEB-TEST-2024]]",""),BODY.replace("(365)","(999)")]:
        assert not recovery.recover({"body":answer},[SOURCE],Q)
    for question in [Q.replace("2024","2020"),Q+" Money politics only",Q+" No chart",Q+" for Kabupaten Bandung",Q+" hypothetical"]:
        assert not recovery.recover({"body":BODY},[SOURCE],question)
    assert not recovery.recover({"body":BODY},[],Q)

def test_pie_requires_complete_distribution_and_never_fills_gap():
    q=Q.replace("bar chart","pie chart")
    assert recovery.recover({"body":BODY},[SOURCE],q)[0]["type"]=="bar"
    complete=dict(SOURCE,excerpt=SOURCE["excerpt"].replace("1.459 kasus","1.399 kasus"))
    ans={"body":BODY.replace("1,459","1,399").split("\n\n")[0]}
    c=recovery.recover(ans,[complete],q)[0]
    assert c["type"]=="doughnut" and sum(p["value"] for p in c["points"])==1399
    assert not recovery.recover({"body":BODY},[SOURCE],"What percentage of reported electoral violations were registered, investigated, and followed up by BAWASLU? Pie chart")

def test_generic_prose_counts_and_common_unit():
    q="Compare the number of cases by category in 2024 in a bar chart."
    src={"id":"WEB-LIST","type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://example.go.id/report","excerpt":"2024 breakdown: East: 120 kasus, West: 75 kasus."}
    a={"body":"The 2024 cases show a difference: East (120 cases), West (75 cases). [[WEB-LIST]]"}
    result=recovery.recover(a,[src],q)
    assert result and [p["value"] for p in result[0]["points"]]==[120,75]
    assert not recovery.recover(a,[dict(src,excerpt=src["excerpt"].replace("75 kasus","75 people"))],q)
    assert not recovery.recover(a,[dict(src,excerpt=src["excerpt"].replace("2024","2023"))],q)
    assert not recovery.recover(a,[dict(src,excerpt=src["excerpt"].replace("75 kasus","175 kasus"))],q)

def test_generic_exhaustive_counts_pie_and_unsupported_pie_bars():
    q="Show the 2024 distribution of survey responses in a pie chart."
    src={"id":"WEB-SURVEY","type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://example.gov/survey","excerpt":"2024 mutually exclusive survey responses: Yes: 60 responses, No: 40 responses, total 100 responses."}
    a={"body":"In 2024, Yes (60 responses), No (40 responses), out of 100 survey responses. [[WEB-SURVEY]]"}
    c=recovery.recover(a,[src],q)[0]
    assert c["type"]=="doughnut"
    for excerpt in [src["excerpt"].replace("mutually exclusive ",""),src["excerpt"].replace("total 100","total 110")]:
        assert recovery.recover(a,[dict(src,excerpt=excerpt)],q)[0]["type"]=="bar"

def test_models_original_source_quotes_with_unit_translation():
    q="Compare 2024 cases in a bar chart."
    src={"id":"WEB-ORIGINAL","type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://example.go.id/report","excerpt":"Untuk tahun 2024, North mencapai 120 kasus dan South mencapai 75 kasus."}
    a={"body":"The 2024 cases compare North at 120 cases with South at 75 cases. [[WEB-ORIGINAL]]"}
    c={"type":"bar","title":"Cases by region","unit":"cases","period":"2024","points":[{"label":"North","value":120,"source_id":"WEB-ORIGINAL","quote":"North mencapai 120 kasus"},{"label":"South","value":75,"source_id":"WEB-ORIGINAL","quote":"South mencapai 75 kasus"}]}
    assert not charts.build(a,[src],q,candidates=[c])
    r=recovery.recover(a,[src],q,candidates=[c])
    assert r and r[0]["type"]=="bar"
    bad=dict(src,excerpt=src["excerpt"].replace("2024","2023"))
    assert not recovery.recover(a,[bad],q,candidates=[c])

def test_no_charts_for_ordinary_nonstatistical_questions():
    assert not recovery.recover({"body":BODY},[SOURCE],"Explain the role of an election supervisor")

def test_public_chat_recovers_chart_after_final_answer(monkeypatch):
    import uuid
    from types import SimpleNamespace
    from app.dania import api,engine,state
    from app.dania.knowledge import api as knowledge_api
    grant={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *_:grant)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","")
    source=dict(SOURCE,title="Official statistical report")
    monkeypatch.setattr(api.web,"research",lambda *_:{"status":"READ_SOURCES_AVAILABLE","sources":[source],"as_of":"2024-12-31","attempts":[]})
    raw={"title":"2024 electoral violations","body":BODY,"source_ids":[SID],"charts":[]}
    monkeypatch.setattr(engine,"generate",lambda *_:(raw,"COMPLETE"))
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*_:(raw,status,[]))
    user=SimpleNamespace(id=927007);cid=str(uuid.uuid4())
    reply=api.chat({"question":Q,"sourceMode":"WEB_ONLY","conversationId":cid},user,object())
    assert reply["answer"]["visual_primary"] and reply["answer"]["hide_statistical_table"]
    assert [p["value"] for p in reply["answer"]["charts"][0]["points"]]==[510,365,279,245]
    assert "60 fewer" in reply["answer"]["body"]
    turn=state.get_turn(user,cid,grant,reply["turn_id"])
    assert turn["answer"]["charts"]==reply["answer"]["charts"]
