"""Regression for missed public charts, conflicting publications and measured timelines."""
from app.dania import charts, public_chart_recovery as r

Q="How many electoral violations were recorded by BAWASLU during the 2024 General Election? Categorize the cases by violation type and present the results in a bar chart."
A="WEB-DETAIL"; B="WEB-OTHER"
def src(sid,excerpt,title="Official report"):
    return {"id":sid,"title":title,"type":"PUBLIC_OFFICIAL","url":"https://cimahikota.bawaslu.go.id/berita/"+sid,"read_status":"READ","excerpt":excerpt}
source=src(A,"Pada Pemilu 2019, pelanggaran administrasi 16.134 kasus. Pada Pemilu Serentak tahun 2024, jumlah perkara yang dapat dikategorikan sebagai pelanggaran sebanyak 1.459 kasus. Pada Pemilu Serentak tahun 2024, rincian pelanggaran: pelanggaran kode etik mencapai 510 kasus, disusul pelanggaran administrasi sebanyak 365 kasus, pelanggaran peraturan perundang-undangan lainnya sebanyak 279 kasus, dan pelanggaran tindak pidana sebanyak 245 kasus. Pada Pemilihan Serentak tahun 2024, pelanggaran administrasi sebanyak 749 kasus.")
other=src(B,source["excerpt"].replace("365 kasus","465 kasus"),"Alternative official report")
# Mirrors the user's noun-first / number-first wording and separate citation
# ownership of the selected series rather than relying on the old fixture.
BODY="BAWASLU recorded 1,459 cases classified as electoral violations during Indonesia’s 2024 General Election. [[WEB-OTHER]]\n\nThe published category figures are not internally consistent. One publication reports 510 ethical violations, 365 administrative violations, 279 violations of other laws, and 245 criminal violations. A second BAWASLU publication reports 465 administrative violations instead of 365. [[WEB-DETAIL]] [[WEB-OTHER]]\n\nOn that reported breakdown, ethical violations were the largest category at 510 cases, followed by administrative violations at 365, violations of other laws at 279, and criminal violations at 245. [[WEB-DETAIL]]"
def test_exact_reported_failure_choose_selected_publication():
    charts_out=r.recover({"body":BODY},[other,source],Q)
    assert len(charts_out)==1 and charts_out[0]["type"]=="bar"
    assert [p["value"] for p in charts_out[0]["points"]]==[510,365,279,245]
    assert {p["source_id"] for p in charts_out[0]["points"]}=={A}

def test_ambiguity_does_not_mix_sources():
    body=BODY.rsplit("\n\n",1)[0]
    out=r.recover({"body":body},[other,source],Q)
    assert out and len(out)==2
    assert all(c["type"]=="bar" and len({p["source_id"] for p in c["points"]})==1 for c in out)
    assert {sum(p["value"] for p in c["points"]) for c in out}=={1399,1499}

def test_generic_prose_chart_without_model_metadata():
    row=src("WEB-LIST","2024 case breakdown by region: North recorded 120 cases, West recorded 75 cases, East recorded 50 cases.")
    a={"body":"The 2024 cases by region were North (120 cases), West (75 cases), East (50 cases). [[WEB-LIST]]"}
    c=r.recover(a,[row],"Compare cases by region in 2024 in a bar chart")[0]
    assert c["type"]=="bar" and [p["value"] for p in c["points"]]==[120,75,50]

def test_monthly_line_from_source_rows_without_model_chart():
    row=src("WEB-MONTH","[Table 1 row 2] Month | Reported cases 2024 :: January | 20\n[Table 1 row 3] Month | Reported cases 2024 :: February | 35\n[Table 1 row 4] Month | Reported cases 2024 :: March | 18","2024 monitoring statistics")
    a={"body":"Reported cases in 2024: January (20 cases), February (35 cases), March (18 cases). [[WEB-MONTH]]"}
    q="Show the monthly trend of reported cases in 2024 on a timeline."
    out=r.recover(a,[row],q)
    assert out and out[0]["type"]=="line"
    assert [p["label"] for p in out[0]["points"]]==["January","February","March"]
    assert [p["value"] for p in out[0]["points"]]==[20,35,18]
    assert r.recover(a,[row],q.replace("2024","2023"))==[]
    assert r.recover(a,[dict(row,read_status="SNIPPET_ONLY")],q)==[]

def test_source_native_translation_of_measured_timeline():
    row=src("WEB-TIME","Laporan kasus tahun 2024: Januari 2024 mencapai 20 kasus. Februari 2024 mencapai 35 kasus. Maret 2024 mencapai 18 kasus.")
    a={"body":"In 2024, January 2024 (20 cases), February 2024 (35 cases), March 2024 (18 cases). The number of cases peaked in February. [[WEB-TIME]]"}
    pts=[{"label":label,"source_label":native,"source_unit":"kasus","value":v,"source_id":"WEB-TIME","quote":f"{native} mencapai {v} kasus"} for label,native,v in [("January 2024","Januari 2024",20),("February 2024","Februari 2024",35),("March 2024","Maret 2024",18)]]
    candidate={"type":"line","title":"Monthly reported cases","unit":"cases","period":"2024","points":pts}
    result=r.recover(a,[row],"Show the 2024 monthly cases on a timeline",candidates=[candidate])
    assert result and result[0]["type"]=="line"
    assert [p["value"] for p in result[0]["points"]]==[20,35,18]
    bad={**candidate,"points":[{**pts[0],"value":999},*pts[1:]]}
    assert not r.recover(a,[row],"Show the 2024 monthly cases on a timeline",candidates=[bad])

def test_native_category_and_measure_are_validated():
    row=src("WEB-WEIGHT","2024: Kayu sebanyak 120 ton, Batu sebanyak 70 ton.")
    a={"body":"In 2024, Wood (120 tonnes), Stone (70 tonnes). [[WEB-WEIGHT]]"}
    p=[{"label":x,"source_label":y,"source_unit":"ton","value":v,"source_id":"WEB-WEIGHT","quote":f"{y} sebanyak {v} ton"} for x,y,v in [("Wood","Kayu",120),("Stone","Batu",70)]]
    c={"type":"bar","title":"Material weights","unit":"tonnes","period":"2024","points":p}
    q="Compare material weights in 2024 using a bar chart."
    out=r.recover(a,[row],q,candidates=[c])
    assert out and [v["value"] for v in out[0]["points"]]==[120,70]
    bad={**c,"points":[p[0],{**p[1],"source_unit":"people"}]}
    assert not r.recover(a,[row],q,candidates=[bad])
    assert not r.recover({"body":a["body"].replace("70 tonnes","71 tonnes")},[row],q,candidates=[c])

def test_pie_with_complete_percentages_and_no_fabricated_segment():
    row=src("WEB-PIE","2024 mutually exclusive survey categories: Yes: 65%, No: 35%, total 100%.")
    a={"body":"In 2024, Yes (65%), No (35%), total 100%. [[WEB-PIE]]"}
    q="Show the 2024 survey distribution in a pie chart."
    out=r.recover(a,[row],q)
    assert out and out[0]["type"]=="doughnut"
    incomplete=dict(row,excerpt=row["excerpt"].replace("35%","30%"))
    bad={"body":a["body"].replace("35%","30%")}
    assert r.recover(bad,[incomplete],q)[0]["type"]=="bar"

def test_no_visual_when_user_says_no_or_source_is_unauthorized():
    assert not r.recover({"body":BODY},[source,other],Q+" No chart")
    assert not r.recover({"body":BODY},[dict(source,type="SAVED_SOCIAL")],Q)
    assert not r.recover({"body":BODY},[source,other],"Explain the BAWASLU supervision duties.")

def test_chat_exact_user_request_keeps_source_links(monkeypatch):
    import uuid
    from types import SimpleNamespace
    from app.dania import api,engine,state
    from app.dania.knowledge import api as knowledge_api
    grant={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *_:grant)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","")
    monkeypatch.setattr(api.web,"research",lambda *_:{"status":"READ_SOURCES_AVAILABLE","sources":[other,source],"as_of":"2024-12-31","attempts":[]})
    raw={"title":"2024 electoral violations","body":BODY,"source_ids":[A,B],"charts":[]}
    monkeypatch.setattr(engine,"generate",lambda *_:(raw,"COMPLETE"))
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*_:(raw,status,[]))
    user=SimpleNamespace(id=927008);cid=str(uuid.uuid4())
    reply=api.chat({"question":Q,"sourceMode":"WEB_ONLY","conversationId":cid},user,object())
    assert reply["answer"]["visual_primary"]
    assert [p["value"] for p in reply["answer"]["charts"][0]["points"]]==[510,365,279,245]
    assert {p["source_id"] for p in reply["answer"]["charts"][0]["points"]}=={A}
    turn=state.get_turn(user,cid,grant,reply["turn_id"])
    assert turn["answer"]["charts"]==reply["answer"]["charts"]

def test_large_verified_category_breakdown_not_dropped_at_twelve():
    names=[f"Province {i:02d}" for i in range(1,39)]
    source_rows="\n".join(f"[Table 1 row {i+2}] Province | Cases 2024 :: {name} | {i+10}" for i,name in enumerate(names))
    row=src("WEB-PROVINCES",source_rows,"Official cases 2024")
    a={"body":"Cases in 2024 by province: "+", ".join(f"{name} ({i+10} cases)" for i,name in enumerate(names))+". [[WEB-PROVINCES]]"}
    out=r.recover(a,[row],"Compare the 2024 cases by province in a bar chart.")
    assert out and out[0]["public_statistical"] and len(out[0]["points"])==38
    assert [p["value"] for p in out[0]["points"]]==list(range(10,48))

def test_model_native_row_binding_translated_label_source_table():
    row=src("WEB-TABLE","[Table 1 row 2] Kategori | Ton 2024 :: Kayu | 120\n[Table 1 row 3] Kategori | Ton 2024 :: Batu | 70","Material weights 2024")
    a={"body":"In 2024, Wood (120 tonnes), Stone (70 tonnes). [[WEB-TABLE]]"}
    candidate={"type":"bar","title":"Material weights","unit":"tonnes","period":"2024","points":[{"label":x,"source_label":y,"source_unit":"ton","value":v,"source_id":"WEB-TABLE","quote":f"Kategori | Ton 2024 :: {y} | {v}"} for x,y,v in [("Wood","Kayu",120),("Stone","Batu",70)]]}
    out=r.recover(a,[row],"Compare materials in 2024 using a bar chart",candidates=[candidate])
    assert out and [p["label"] for p in out[0]["points"]]==["Wood","Stone"]
