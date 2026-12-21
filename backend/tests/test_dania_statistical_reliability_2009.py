"""Build 200.9: official direct discovery, historical evidence, chart payload and scope."""
import uuid
from types import SimpleNamespace
from app.dania import statistical_leads as leads, statistical_archive as archive, bawaslu_violation_series as b, charts, web

TODAY="2026-12-17"
Q="How many electoral violations were recorded by BAWASLU during the 2024 General Election? Categorize the cases by violation type and present the results in a bar chart."
TREND="Compare the number of electoral violations recorded by BAWASLU in Pemilu 2019 and 2024. Explain the trend in a line chart."
PIE="What percentage of BAWASLU electoral violation cases were registered versus not registered during the 2024 General Election? Present a pie chart."
BAD="What percentage of reported electoral violations were registered, investigated, and followed up by BAWASLU in the 2024 General Election? Present a pie chart."

def public(rows=(),status="NO_READABLE_PAGES"):
    return {"status":status,"sources":list(rows),"as_of":TODAY,"attempts":[{"phase":"initial","status":"TIMEOUT","discovered":0}]}

def test_historical_question_not_current_but_explicit_latest_still_current():
    assert web.historical_statistics(Q,TODAY)
    assert web.historical_statistics(TREND,TODAY)
    assert not web.historical_statistics(Q+" latest revision",TODAY)
    assert not web.historical_statistics(Q.replace("2024","2026"),TODAY)
    assert not web.historical_statistics("Explain BAWASLU regulation number 2 of 2024",TODAY)

def test_direct_official_xlsx_pdf_and_catalogue_not_search_only(monkeypatch):
    items=leads.leads(Q)
    assert any(i["url"].endswith(".xlsx") for i in items)
    assert any(i["url"].endswith("#page=14") for i in items)
    assert any("/dataset/detail/" in i["url"] for i in items)
    observed=[]
    def read(items,*a):
        observed.extend(items)
        return [{**i,"type":"PUBLIC_OFFICIAL","read_status":"INACCESSIBLE","excerpt":""} for i in items]
    monkeypatch.setattr(web,"_read_batch",read)
    monkeypatch.setattr(web,"scoped_discover",lambda *_:{"status":"TIMEOUT","rows":[]})
    monkeypatch.setattr(web,"evaluate_coverage",lambda dims,*_:[{"name":d["name"],"status":"GAP","reason":"Synthetic unavailable"} for d in dims])
    out=web.research(Q,"synthetic","model","https://example.invalid",TODAY,recent=False)
    assert observed and any(i.get("page_hints")==[14] for i in observed)
    assert out["status"]=="NO_READABLE_PAGES"
    assert any(a["phase"]=="official entry points" for a in out["attempts"])

def test_original_failure_recovered_from_real_publication_not_model_or_guesses():
    p=b.augment(public(),Q,TODAY)
    assert p["status"]=="PRIOR_READ_SNAPSHOT"
    assert len(p["sources"])==2 and all(s["basis"]==archive.BASIS for s in p["sources"])
    a,c=b.recover(p["sources"],Q,"English")
    assert c["type"]=="bar" and [x["value"] for x in c["points"]]==[510,465,279,245]
    assert len({x["source_id"] for x in c["points"]})==1
    assert all(x in a["body"] for x in ("1,459","1,499","365","465"))
    assert len(a["source_ids"])==2
    archive.note(a,p["sources"],"English")
    assert "not presented as a live retrieval today" in a["body"]
    # Disputed totals cannot become a misleading pie; preserve the valid bar.
    assert b.recover(p["sources"],Q.replace("bar chart","pie chart"),"English")[1]["type"]=="bar"

def test_trend_registration_denominator_and_language():
    for q,typ,expected in ((TREND,"line",[18564,1459]),(PIE,"doughnut",[2805,1740])):
        p=b.augment(public(),q,TODAY)
        a,c=b.recover(p["sources"],q,"English")
        assert c["type"]==typ and [x["value"] for x in c["points"]]==expected
        assert a["body"] and all(x["source_id"] in a["source_ids"] for x in c["points"])
    q="Berapa jumlah pelanggaran Pemilu 2024 berdasarkan data Bawaslu menurut jenis pelanggaran? Buat grafik batang."
    p=b.augment(public(),q,TODAY)
    a,c=b.recover(p["sources"],q,"Indonesian")
    assert "1.459" in a["body"] and c["points"][0]["label"]=="Pelanggaran kode etik"

def test_live_table_selected_no_archive_substitution():
    s=b.augment(public(),Q,TODAY)["sources"][0]
    live={**s,"id":"WEB-LIVE","read_status":"READ","basis":"LIVE_PUBLIC_LOOKUP","excerpt":s["excerpt"].replace(" | ","    ")}
    out=b.augment(public([live],"READ_SOURCES_AVAILABLE"),Q,TODAY)
    assert len(out["sources"])==1 and not out.get("statistical_archive_used")
    assert b.recover(out["sources"],Q,"English")[1]["points"][0]["source_id"]=="WEB-LIVE"
    assert not b.table({**live,"type":"SAVED_RADAR_SUMMARY"})
    assert not b.table({**live,"read_status":"SNIPPET_ONLY"})
    assert not b.table({**live,"url":"https://example.com","resolved_url":"https://example.com"})
    assert not b.table({**live,"excerpt":live["excerpt"].replace("Pemilu 2024","Pemilihan 2024")})

def test_scope_guard_and_diagnostics():
    for q in (BAD,Q+" money politics",Q+" latest",Q+" province",Q.replace("General Election","Pilkada"),Q.replace("2024","2025"),Q+" social media"):
        assert not leads.violation_request(q)
        assert not b.augment(public(),q,TODAY)["sources"]
    for status in b.BLOCKED:
        assert not b.augment(public(status=status),Q,TODAY)["sources"]
    assert "did not complete" in web.statistical_shortfall(public(status="TIMEOUT"),"English")
    assert "could not be read" in web.statistical_shortfall(public([{"read_status":"INACCESSIBLE"}]),"English")
    assert web.statistical_shortfall(public(status="READ_SOURCES_AVAILABLE"),"English") is None

def test_api_repeated_zero_source_failure_and_all_chart_types(monkeypatch):
    from app.dania import api,engine,state
    from app.dania.knowledge import api as kd
    grant={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *_:grant)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(kd,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic")
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    seen=[]
    def research(*args):
        seen.append(args[0]);assert args[-1] is False
        return public()
    monkeypatch.setattr(web,"research",research)
    def fail_model(*a):raise AssertionError("The verified data must survive provider/synthesis failure")
    monkeypatch.setattr(engine,"generate",fail_model)
    for index,(q,typ,n) in enumerate(((Q,"bar",4),(Q,"bar",4),(TREND,"line",2),(PIE,"doughnut",2))):
        user=SimpleNamespace(id=927009+index);cid=str(uuid.uuid4())
        result=api.chat({"question":q,"sourceMode":"WEB_ONLY","conversationId":cid},user,object())
        a=result["answer"]
        assert a["visual_primary"] and a["hide_statistical_table"]
        assert a["charts"][0]["type"]==typ and len(a["charts"][0]["points"])==n
        assert "[[WEB-ARCHIVE-" in a["body"] and "not presented as a live retrieval today" in a["body"]
        assert "No verified current public sources" not in a["body"]
        turn=state.get_turn(user,cid,grant,result["turn_id"])
        assert turn["answer"]["charts"]==a["charts"]
    assert len(seen)==4

def test_satu_data_catalogue_official_download_selection():
    from app.dania import statistical_reader as reader
    target=leads._BAWASLU_VIOLATION_XLSX["types"][0]
    intake=leads._BAWASLU_VIOLATION_XLSX["intake"][0]
    raw=f'<a href="{target}">Unduh</a><a href="{intake}">Unduh</a><a href="https://evil.example/uploads/datasets/Jenis_Pelanggaran.xlsx">Ignore</a>'.encode()
    assert reader._satu_data_download(raw,leads._BAWASLU_DATASET,Q)==target
    assert reader._satu_data_download(raw,leads._BAWASLU_DATASET,"show data") is None
    assert reader._satu_data_download(raw,"https://example.com/dataset/detail/a",Q) is None

def test_workbook_live_explicit_total_wins_no_provincial_partial_sum():
    src={"id":"WEB-LIVE-XLSX","type":"PUBLIC_OFFICIAL","read_status":"READ","url":leads._BAWASLU_VIOLATION_XLSX["types"][0],
         "document_type":"PUBLIC_STATISTICAL_XLSX_PARTIAL","excerpt":
          "[Sheet1 row 1] Province | Pelanggaran Administrasi | Kode Etik | Tindak Pidana | Pelanggaran Peraturan Perundang-undangan Lainnya\n"
          "[Sheet1 row 2] Province | Pelanggaran Administrasi | Kode Etik | Tindak Pidana | Pelanggaran Peraturan Perundang-undangan Lainnya :: Aceh | 11 | 22 | 33 | 44\n"
          "[Sheet1 row 40] Province | Pelanggaran Administrasi | Kode Etik | Tindak Pidana | Pelanggaran Peraturan Perundang-undangan Lainnya :: Indonesia | 400 | 500 | 200 | 300"}
    assert b.workbook(src)=={"Administratif":400,"Kode Etik":500,"Tindak Pidana":200,"Pelanggaran Peraturan Perundang-undangan Lainnya":300}
    assert not b.workbook({**src,"excerpt":src["excerpt"].rsplit("\n",1)[0]})
    p=b.augment(public([src],"READ_SOURCES_AVAILABLE"),Q,TODAY)
    assert len(p["sources"])==1
    a,c=b.recover(p["sources"],Q,"English")
    assert [x["value"] for x in c["points"]]==[500,400,300,200]
    assert "1,400" in a["body"] and "not verified" in a["body"]
