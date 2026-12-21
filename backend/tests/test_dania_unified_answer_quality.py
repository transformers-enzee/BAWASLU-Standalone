"""Regression checks for document-led synthesis and public publisher scope."""
from app.dania import web
from app.dania.knowledge import orchestrator


def test_indonesian_publisher_scope_and_explicit_override():
    assert web.indonesian_publisher("https://jdih.bawaslu.go.id/peraturan/1")
    assert web.indonesian_publisher("https://www.mkri.id/")
    assert web.indonesian_publisher("https://nasional.kompas.com/article")
    assert not web.indonesian_publisher("https://kompas.com.foreign.example/article")
    assert not web.indonesian_publisher("https://www.bbc.com/news")
    # Shared KD helper keeps its original conservative contract. General WWW
    # has a separate open worldwide policy in a Web Only context.
    assert not web.international_sources_requested("Compare elections in Indonesia and Malaysia")
    assert web.general_www_sources_allowed("Compare elections in Indonesia and Malaysia")
    assert web.international_sources_requested("Use sources from Malaysia")
    assert web.international_sources_requested("Gunakan sumber internasional")
    assert not web.international_sources_requested("Avoid foreign sources")
    assert not web.international_sources_requested("Use Indonesian sources only, not foreign sources")


def test_discovery_filters_publisher_and_resolved_destination(monkeypatch):
    rows=[{"url":"https://www.bbc.com/news","title":"Foreign"},
          {"url":"https://www.kompas.com/article","title":"Indonesian reporting"},
          {"url":"https://www.kpu.go.id/article","title":"Official"}]
    payload={"output":[{"type":"web_search_call","status":"completed",
                        "action":{"sources":rows}}]}
    class Response:
        status_code=200
        def json(self):return payload
    class Client:
        def __init__(self,*args,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,*args,**kwargs):return Response()
    monkeypatch.setattr(web.httpx,"Client",Client)
    # Worldwide questions now retain eligible international primary sources.
    out=web.scoped_discover("Public election procedure","k","m","https://example.com","2026-12-09",False,web.general_www_sources_allowed("Public election procedure"))
    assert [x["url"] for x in out["rows"]]==[row["url"] for row in rows]
    assert all(not x["indonesia_only"] for x in out["rows"])
    foreign=web.discover("Use foreign sources","k","m","https://example.com","2026-12-09")
    assert len(foreign["rows"])==3
    # A specifically Indonesian election question remains Indonesia-first.
    local=web.scoped_discover("What are election violations in Indonesia?","k","m","https://example.com","2026-12-09",False,web.general_www_sources_allowed("What are election violations in Indonesia?"))
    assert [x["url"] for x in local["rows"]]==[
        rows[2]["url"],rows[1]["url"],rows[0]["url"]]
    assert all(not x["indonesia_only"] for x in local["rows"])
    restricted=web.discover("What are election violations in Indonesia? "
        "Use Indonesian sources only.","k","m","https://example.com","2026-12-09")
    assert [x["url"] for x in restricted["rows"]]==[
        rows[2]["url"],rows[1]["url"]]
    assert all(x["indonesia_only"] for x in restricted["rows"])
    candidates=web._select_candidates([("topic",restricted["rows"])],set(),5)
    monkeypatch.setattr(web,"read_page",lambda item:dict(item,resolved_url=rows[0]["url"] if item["url"]==rows[1]["url"] else item["url"],read_status="READ"))
    assert [x["url"] for x in web._read_batch(candidates)]==[rows[2]["url"]]


def test_public_topic_is_specific_and_does_not_copy_private_metadata():
    from app.dania.knowledge import chat
    filename="BAWASLU_Pengawasan_Pemungutan_Suara_Example-123.pdf"
    topic=chat.default_pdf_topic("Summarize "+filename,[{"filename":filename}])
    assert topic==chat.VOTING_TOPIC_EN
    assert "Example-123" not in topic and ".pdf" not in topic
    public=chat.public_research_request(topic,"Use sources from Malaysia")
    assert web.international_sources_requested(public)
    assert filename not in public


def test_integrated_answer_is_audited_and_preserves_sources():
    sources=[{"id":"D1","group":"DOCUMENTS","excerpt":"Record the event time."},
             {"id":"W1","group":"WEB","excerpt":"A checklist helps record required information."}]
    findings=[{"group":s["group"],"text":s["excerpt"],
               "evidence":[{"id":s["id"],"quote":s["excerpt"]}]} for s in sources]
    original={"status":"COMPLETE","mixed_sections":True,"findings":findings,
              "sources":sources,"limitations":[]}
    combined={"group":"COMPARISON",
              "text":"**Record the event time.** A checklist can help record required information.",
              "evidence":[e for f in findings for e in f["evidence"]]}
    def model(system,packet,schema,name,creds):
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_combined_dania_unified_answer":
            assert packet["verified_findings"]==findings
            assert "document is the primary reference" in packet["answer_scope"]
            return {"findings":[combined],"limitations":[]}
        if name=="dania_combined_dania_unified_review":return {"supported":True,"reason":"fixture"}
        raise AssertionError(name)
    result=orchestrator.integrate_verified_sources(original,"What should I record?",model,("k","m","b"))
    assert result["findings"]==[combined]
    assert orchestrator.has_document_evidence(result["findings"][0])
    assert {e["id"] for e in result["findings"][0]["evidence"]}=={"D1","W1"}
    def reject(system,packet,schema,name,creds):
        if name=="dania_combined_dania_unified_review":return {"supported":False,"reason":"fixture"}
        return model(system,packet,schema,name,creds)
    fallback=orchestrator.integrate_verified_sources(original,"What should I record?",reject,("k","m","b"))
    assert fallback["findings"]==findings


def test_combination_rejects_unverified_or_missing_document_citations():
    sources=[{"id":"D1","group":"DOCUMENTS","excerpt":"First requirement is mandatory."},
             {"id":"D2","group":"DOCUMENTS","excerpt":"Second requirement is mandatory."},
             {"id":"W1","group":"WEB","excerpt":"A public checklist may help."}]
    findings=[{"group":s["group"],"text":s["excerpt"],
               "evidence":[{"id":s["id"],"quote":s["excerpt"]}]} for s in sources]
    original={"status":"COMPLETE","mixed_sections":True,"findings":findings,
              "sources":sources,"limitations":[]}
    def model(system,packet,schema,name,creds):
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_combined_dania_unified_answer":
            return {"findings":[{"group":"COMPARISON","text":"First requirement and public checklist.",
                "evidence":[findings[0]["evidence"][0],findings[2]["evidence"][0]]}],"limitations":[]}
        if name=="dania_combined_dania_unified_review":return {"supported":True,"reason":"fixture"}
        raise AssertionError(name)
    result=orchestrator.integrate_verified_sources(original,"What are both requirements?",model,("k","m","b"))
    assert result["findings"]==findings



def _report_presentation_fixture():
    rows=[
        ("D1","DOCUMENTS","Reports must record the report number, receipt date, incident time and location, parties and supporting materials."),
        ("D2","DOCUMENTS","Every follow-up action must have an assigned officer, target date, status and outcome note."),
        ("D3","DOCUMENTS","Administrative closure does not establish that a violation occurred."),
        ("W1","WEB","An authorized officer receives reports; a checklist can support report intake and verification."),
        ("W2","WEB","Supervision includes prevention and enforcement throughout the election."),
        ("W3","WEB","Assigned follow-up actions should be tracked and verified before closure."),
    ]
    sources=[{"id":i,"group":g,"excerpt":t} for i,g,t in rows]
    findings=[{"group":g,"text":t,"evidence":[{"id":i,"quote":t}]} for i,g,t in rows]
    return {"status":"COMPLETE","mixed_sections":True,"sources":sources,
            "findings":[findings[0],findings[0],*findings[1:]],"limitations":[]}


def test_report_answer_presentation_integrates_web_by_topic_with_bold_and_server_citations():
    result=_report_presentation_fixture()
    question="What information should be included in an election supervision report, and how should officers manage follow-up actions?"
    calls=[]
    def model(system,packet,schema,name,creds):
        calls.append(name)
        if name=="dania_answer_presentation":
            assert packet["language"]=="English"
            assert "source_ids" in packet["verified_findings"][0]
            assert "quote" not in packet["verified_findings"][0]
            return {"paragraphs":[
                {"text":"**Report contents** should include the report number, receipt date, incident time and location, parties and supporting materials, with an authorized receiving officer and a checklist to support intake and verification.","finding_ids":["F1","F2","F5"],"source_ids":["D1","W1"],"paragraph":1},
                {"text":"**Follow-up management** requires assigning an officer, target date, status and outcome note to each action and tracking and verifying actions before closure.","finding_ids":["F3","F7"],"source_ids":["D2","W3"],"paragraph":2},
                {"text":"**Administrative closure** does not establish that a violation occurred.","finding_ids":["F4"],"source_ids":["D3"],"paragraph":3}]}
        assert name=="dania_answer_presentation_review"
        assert len(packet["answer"])==3
        assert all(e["quote"] for f in packet["answer"] for e in f["evidence"])
        return {"supported":True,"reason":"fixture"}
    out=orchestrator.present_document_answer(result,question,model,("k","m","b"))
    shown=out["presentation_findings"]
    assert len(shown)==3 and all("**" in f["text"] for f in shown)
    assert [f["group"] for f in shown]==["COMPARISON","COMPARISON","DOCUMENTS"]
    assert {e["id"] for e in shown[0]["evidence"]}=={"D1","W1"}
    assert {e["id"] for e in shown[1]["evidence"]}=={"D2","W3"}
    assert not any(e["id"]=="W2" for f in shown for e in f["evidence"])
    assert out["findings"]==result["findings"]
    assert calls==["dania_answer_presentation","dania_answer_presentation_review"]


def test_report_fallback_is_topic_ordered_deduplicated_and_bold():
    result=_report_presentation_fixture()
    question="What should be recorded in reports and follow-up actions?"
    shown=orchestrator.present_document_answer(result,question,lambda *a:None,("k","m","b"))["presentation_findings"]
    ids=[f["evidence"][0]["id"] for f in shown]
    assert ids.count("D1")==1
    assert ids.index("D1")<ids.index("W1")<ids.index("D2")
    assert ids.index("D2")<ids.index("W3")
    assert "W2" not in ids
    assert all("**" not in f["text"] for f in shown)
    assert all(f["text"].replace("**","")==next(o["text"] for o in result["findings"] if o["evidence"]==f["evidence"]) for f in shown)


def test_presentation_rejects_invented_finding_ids_and_unsupported_rewrite():
    result=_report_presentation_fixture()
    q="What should officers record?"
    for forged in (True,False):
        def model(system,packet,schema,name,creds):
            if name=="dania_answer_presentation":
                return {"paragraphs":[{"text":"**Invented deadline.** File within 24 hours.","finding_ids":["F999" if forged else "F1"],"source_ids":["D1"],"paragraph":1}]}
            assert name=="dania_answer_presentation_review"
            return {"supported":False,"reason":"unsupported"}
        shown=orchestrator.present_document_answer(result,q,model,("k","m","b"))["presentation_findings"]
        assert not any("24 hours" in f["text"] for f in shown)
        assert {"D1","D2","D3"}.issubset({e["id"] for f in shown for e in f["evidence"]})


def test_presentation_rejects_mixed_language_and_preserves_distinct_conditions():
    result=_report_presentation_fixture()
    def model(system,packet,schema,name,creds):
        if name=="dania_answer_presentation":
            return {"paragraphs":[{"text":"**Laporan pengawasan** hendaklah dicatat dengan bukti yang sesuai dan lengkap untuk pemeriksaan.","finding_ids":["F1"],"source_ids":["D1"],"paragraph":1}]}
        raise AssertionError("Wrong-language answer must not reach review")
    shown=orchestrator.present_document_answer(result,"What should officers record?",model,("k","m","b"))["presentation_findings"]
    assert all("hendaklah" not in f["text"] for f in shown)
    distinct=[{"group":"DOCUMENTS","text":"An action must be closed.","evidence":[{"id":"D1","quote":"An action must be closed."}]},
              {"group":"DOCUMENTS","text":"An action must not be closed.","evidence":[{"id":"D1","quote":"An action must not be closed."}]}]
    assert len(orchestrator._presentation_fallback({"findings":distinct},"What should we do?"))==2


def test_report_question_selects_specific_public_topic_without_filename():
    from app.dania.knowledge import chat
    filename="BAWASLU_Pengurusan_Laporan_dan_Tindakan_Susulan.pdf"
    question="Based on "+filename+", what information should be included in an election supervision report, and how should officers manage follow-up actions?"
    topic=chat.pdf_public_query(question,[{"filename":filename}])
    assert topic.startswith("Indonesian public election supervision report intake")
    assert "follow-up action tracking" in topic
    assert filename not in topic



def test_1973_language_follows_question_not_filename_or_prior_context():
    assert orchestrator.response_language("Based on BAWASLU_Pengurusan_Laporan.pdf, what should officers record?")=="English"
    assert orchestrator.response_language("Bagaimana petugas harus mengelola tindak lanjut laporan?")=="Indonesian"
    assert orchestrator.response_language("Bagaimanakah pegawai perlu mengurus tindakan susulan laporan?")=="Malay"
    assert orchestrator.response_language("Explain in Malay")=="Malay"
    assert orchestrator.wrong_language("Record the incident. Pegawai hendaklah merekodkan maklumat dan tarikh.", "English")
    assert orchestrator.wrong_language("Petugas harus mencatat tanggal dan informasi.", "Malay")
    assert orchestrator.wrong_language("Pegawai hendaklah mencatat maklumat dan tarikh.", "Indonesian")


def test_1973_claim_citations_are_not_inherited_from_entire_paragraph():
    result=_report_presentation_fixture()
    def model(system,packet,schema,name,creds):
        if name=="dania_answer_presentation":
            return {"paragraphs":[
                {"text":"**Record the incident time and location** with accessible supporting materials and use a checklist to support verification.","finding_ids":["F1","F5"],"source_ids":["D1","W1"],"paragraph":1},
                {"text":"An authorized officer receives reports.","finding_ids":["F5"],"source_ids":["W1"],"paragraph":1},
                {"text":"**Assign each follow-up action** to an officer with a target date, status and outcome note, and track verification before closure.","finding_ids":["F3","F7"],"source_ids":["D2","W3"],"paragraph":2},
                {"text":"Administrative closure does not establish that a violation occurred.","finding_ids":["F4"],"source_ids":["D3"],"paragraph":2}]}
        assert name=="dania_answer_presentation_review"
        assert [f["paragraph"] for f in packet["answer"]]==[1,1,2,2]
        return {"supported":True,"reason":"fixture"}
    shown=orchestrator.present_document_answer(result,"What should officers record?",model,("k","m","b"))["presentation_findings"]
    assert [{e["id"] for e in f["evidence"]} for f in shown]==[{"D1","W1"},{"W1"},{"D2","W3"},{"D3"}]
    assert [f["paragraph"] for f in shown]==[1,1,2,2]


def test_1973_fallback_groups_relevant_claims_without_falsely_merging_citations():
    result=_report_presentation_fixture()
    shown=orchestrator.present_document_answer(result,"What should officers record?",lambda *a:None,("k","m","b"))["presentation_findings"]
    by_id={f["evidence"][0]["id"]:f for f in shown}
    assert by_id["D1"]["paragraph"]==by_id["W1"]["paragraph"]
    assert by_id["D2"]["paragraph"]==by_id["W3"]["paragraph"]
    assert all(len({e["id"] for e in f["evidence"]})==1 for f in shown)


def test_1973_wrong_language_fallback_does_not_expose_untranslated_claim():
    result=_report_presentation_fixture()
    shown=orchestrator.present_document_answer(result,"Bagaimanakah pegawai perlu mengurus tindakan susulan?",lambda *a:None,("k","m","b"))
    assert shown["response_language"]=="Malay"
    assert shown["presentation_language_gap"]
    assert not any(orchestrator.wrong_language(f["text"],"Malay") for f in shown["presentation_findings"])



def test_1974_actual_indonesian_fragment_is_rejected_in_english():
    text=("Setiap tindakan lanjut harus memiliki penanggung jawab, tenggat waktu, status, dan catatan hasil. "
          "Tindakan dapat berupa meminta klarifikasi, memverifikasi sumber, memeriksa dokumen, atau merujuk perkara kepada unit terkait. "
          "Status, seperti Baru, Dalam Peninjauan, Menunggu Informasi, Dirujuk, atau Ditutup, harus diperbarui setiap kali terjadi perubahan.")
    q="Based on BAWASLU_Pengurusan_Laporan_dan_Tindakan_Susulan.pdf, what information should be included in an election supervision report, and how should officers manage follow-up actions?"
    assert orchestrator.response_language(q)=="English"
    assert orchestrator.wrong_language(text,"English")
    assert not orchestrator.wrong_language("Every follow-up action must have a responsible officer, target date, status and documented outcome.","English")
    assert orchestrator.wrong_language("Record the report number. "+text,"English")
    assert orchestrator.wrong_language("Tindakan dapat berupa meminta klarifikasi.","English")
    result=_report_presentation_fixture()
    result["findings"][3]=dict(result["findings"][3],text=text)
    out=orchestrator.present_document_answer(result,q,lambda *a:None,("k","m","b"))
    assert out["presentation_language_gap"]
    assert not any("Setiap tindakan lanjut" in f["text"] for f in out["presentation_findings"])


def test_1974_format_prose_not_artificial_numbering():
    q="What information should be included in an election supervision report?"
    assert orchestrator._presentation_prose("1. Reports must include the incident time.",q)=="Reports must include the incident time."
    assert orchestrator._presentation_prose("2. **Eligible reporters.** Record the report.",q)=="**Eligible reporters.** Record the report."
    assert orchestrator._presentation_prose("1. Record evidence.\n2. Review evidence.",q)=="1. Record evidence.\n2. Review evidence."
    assert orchestrator._presentation_prose("1. Record evidence.","List the steps.")=="1. Record evidence."


def test_1974_presentation_repairs_invalid_language_and_accepts_topic_headings():
    result=_report_presentation_fixture()
    q="What should officers include in an election supervision report and how should they manage follow-up actions?"
    calls=[]
    def model(system,packet,schema,name,creds):
        calls.append(name)
        if name=="dania_answer_presentation":
            if "repair_instruction" not in packet:
                return {"paragraphs":[{"text":"Setiap tindakan lanjut harus memiliki penanggung jawab, tenggat waktu, status, dan catatan hasil.","finding_ids":["F3"],"source_ids":["D2"],"paragraph":1,"heading":""}]}
            return {"paragraphs":[
                {"text":"**Reports must record the incident time, location, parties and supporting materials**, together with a report number and receipt date; a checklist supports intake and verification.","finding_ids":["F1","F5"],"source_ids":["D1","W1"],"paragraph":1,"heading":""},
                {"text":"**Assign each action** to an officer with a target date, status and outcome note, and verify actions before closure.","finding_ids":["F3","F7"],"source_ids":["D2","W3"],"paragraph":2,"heading":"Managing follow-up actions"},
                {"text":"Administrative closure does not establish that a violation occurred.","finding_ids":["F4"],"source_ids":["D3"],"paragraph":2,"heading":""}]}
        assert name=="dania_answer_presentation_review"
        return {"supported":True,"reason":"fixture"}
    shown=orchestrator.present_document_answer(result,q,model,("k","m","b"))["presentation_findings"]
    assert calls==["dania_answer_presentation","dania_answer_presentation","dania_answer_presentation_review"]
    assert shown[1]["heading"]=="Managing follow-up actions"
    assert all(not orchestrator.wrong_language(f["text"],"English") for f in shown)
    assert {e["id"] for e in shown[0]["evidence"]}=={"D1","W1"}


def test_1974_report_management_omits_unrequested_filing_deadline_in_fallback():
    result=_report_presentation_fixture()
    result["findings"].append({"group":"WEB","text":"Eligible reporters must submit within 7 calendar days.","evidence":[{"id":"W4","quote":"Eligible reporters must submit within 7 calendar days."}]})
    q="What should be included in an election supervision report and how should officers manage follow-up actions?"
    shown=orchestrator._presentation_fallback(result,q)
    assert not any("7 calendar days" in f["text"] for f in shown)



def test_1974_general_answer_translation_preserves_claims_and_citations(monkeypatch):
    from app.dania import engine
    raw={"body":"Setiap tindakan lanjut harus memiliki penanggung jawab, tenggat waktu, status, dan catatan hasil. [[WEB-TEST-1]]",
         "title":"","draft":"","table":{"title":"","columns":[],"rows":[]},"source_ids":["WEB-TEST-1"],"open_questions":[],"follow_up_suggestions":[]}
    translated=dict(raw,body="Each follow-up action must have a responsible officer, target date, status and outcome note. [[WEB-TEST-1]]")
    calls=[]
    def model(system,packet,schema,name,credentials):
        calls.append(name)
        if name=="dania_general_language_repair":return translated
        assert name=="dania_general_language_review"
        return {"supported":True,"reason":"fixture"}
    monkeypatch.setattr(orchestrator,"_call",model)
    out=engine.repair_answer_language(raw,{"question":"What should officers record?"},"k","m","b")
    assert out==translated
    assert calls==["dania_general_language_repair","dania_general_language_review"]
    monkeypatch.setattr(orchestrator,"_call",lambda *a:None)
    out=engine.repair_answer_language(raw,{"question":"What should officers record?"},"k","m","b")
    assert "Setiap tindakan" not in out["body"]
    assert "available evidence" in out["body"]



def test_1974_document_fallback_translates_and_keeps_verified_citations():
    result=_report_presentation_fixture()
    original=result["findings"][2]
    result["findings"][2]=dict(original,text="Setiap tindakan lanjut harus memiliki penanggung jawab, tenggat waktu, status, dan catatan hasil.")
    def model(system,packet,schema,name,creds):
        if name=="dania_answer_presentation":return None
        if name=="dania_response_translation":return {"text":original["text"]}
        assert name=="dania_response_translation_review"
        return {"supported":True,"reason":"fixture"}
    out=orchestrator.present_document_answer(result,"What should officers record?",model,("k","m","b"))
    assert not out["presentation_language_gap"]
    actions=[f for f in out["presentation_findings"] if f["group"]=="DOCUMENTS" and f["evidence"]==original["evidence"]]
    assert len(actions)==1 and actions[0]["text"].replace("**","")==original["text"]



def test_1975_source_markers_removed_without_changing_legal_numbers():
    q="What should officers include in an election supervision report?"
    assert orchestrator._presentation_prose("Do not fill gaps based on assumptions. (2)",q)=="Do not fill gaps based on assumptions."
    assert orchestrator._presentation_prose("Identify the online source. (4) Supporting evidence must be accessible.",q)=="Identify the online source. Supporting evidence must be accessible."
    legal="Article 4(2) and Pasal 5 ayat (3) refer to two (2) documents."
    assert orchestrator._presentation_prose(legal,q)==legal
    assert orchestrator._presentation_prose("1. Record evidence.\n2. Verify evidence.","List the steps.")=="1. Record evidence.\n2. Verify evidence."
    assert len(orchestrator._sentence_units("Record the incident. Verify the evidence."))==2


def test_1975_reject_web_first_and_repair_with_document_first():
    result=_report_presentation_fixture()
    q="What information should be included in an election supervision report and how should officers manage follow-up actions?"
    calls=[]
    def model(system,packet,schema,name,creds):
        calls.append(name)
        if name=="dania_answer_presentation":
            if "repair_instruction" not in packet:
                return {"paragraphs":[{"text":"An authorized officer receives reports.","finding_ids":["F5"],"source_ids":["W1"],"paragraph":1,"heading":""}]}
            return {"paragraphs":[
                {"text":"**Record the report number**, receipt date, incident time and location, parties and supporting materials, using a checklist to support intake and verification. (2)","finding_ids":["F1","F5"],"source_ids":["D1","W1"],"paragraph":1,"heading":""},
                {"text":"**Assign an officer**, target date, status and outcome note to every action, tracking and verifying actions before closure.","finding_ids":["F3","F7"],"source_ids":["D2","W3"],"paragraph":2,"heading":"Managing follow-up actions"},
                {"text":"Administrative closure does not establish that a violation occurred.","finding_ids":["F4"],"source_ids":["D3"],"paragraph":2,"heading":""}]}
        assert name=="dania_answer_presentation_review"
        assert packet["answer"][0]["text"].endswith("verification.")
        return {"supported":True,"reason":"fixture"}
    out=orchestrator.present_document_answer(result,q,model,("k","m","b"))
    assert calls==["dania_answer_presentation","dania_answer_presentation","dania_answer_presentation_review"]
    assert {e["id"] for e in out["presentation_findings"][0]["evidence"]}=={"D1","W1"}
    assert "(2)" not in out["presentation_findings"][0]["text"]


def test_1975_fallback_keeps_single_source_citations_at_sentence_boundaries():
    result={"findings":[{"group":"DOCUMENTS","text":"Record the incident time. Verify supporting evidence. (4)","evidence":[{"id":"D1","quote":"Record the incident time. Verify supporting evidence."}]}],
            "sources":[{"id":"D1","group":"DOCUMENTS","excerpt":"Record the incident time. Verify supporting evidence."}]}
    out=orchestrator.present_document_answer(result,"What should officers record?",lambda *a:None,("k","m","b"))
    assert [f["text"].replace("**","") for f in out["presentation_findings"]]==["Record the incident time.","Verify supporting evidence."]
    assert all(f["evidence"][0]["id"]=="D1" for f in out["presentation_findings"])


def test_1976_natural_multi_sentence_paragraph_and_optional_title():
    result=_report_presentation_fixture()
    def model(system,packet,schema,name,creds):
        if name=="dania_answer_presentation":
            return {"paragraphs":[
                {"text":"Reports must record the report number, receipt date, incident time and location, parties and supporting materials.","finding_ids":["F1"],"source_ids":["D1"],"paragraph":1,"heading":"Election supervision reports"},
                {"text":"An authorized officer receives reports; a checklist can support report intake and verification.","finding_ids":["F5"],"source_ids":["W1"],"paragraph":1,"heading":""},
                {"text":"Every follow-up action must have an assigned officer, target date, status and outcome note.","finding_ids":["F3"],"source_ids":["D2"],"paragraph":2,"heading":""},
                {"text":"Assigned follow-up actions should be tracked and verified before closure.","finding_ids":["F7"],"source_ids":["W3"],"paragraph":2,"heading":""},
                {"text":"Administrative closure does not establish that a violation occurred.","finding_ids":["F4"],"source_ids":["D3"],"paragraph":3,"heading":""}]}
        assert name=="dania_answer_presentation_review"
        return {"supported":True,"reason":"fixture"}
    out=orchestrator.present_document_answer(result,"What should officers record and how should they manage follow-up actions?",model,("k","m","b"))
    rows=out["presentation_findings"]
    assert len(rows)==5 and rows[0]["heading"]=="Election supervision reports"
    assert [r["paragraph"] for r in rows]==[1,1,2,2,3]
    assert all(len(orchestrator._sentence_units(r["text"]))==1 for r in rows)
    assert [{e["id"] for e in r["evidence"]} for r in rows]==[{"D1"},{"W1"},{"D2"},{"W3"},{"D3"}]
    assert all("**" not in f["text"] for f in rows)
    assert not out["presentation_language_gap"]


# Exact live question from the 9 December screenshot. The provider responses
# below are synthetic QA fixtures, not claims about Indonesian electoral law.
GR_1981_QUESTION=("As a BAWASLU officer responsible for election supervision, what are the key responsibilities I need to carry out before, during, and after an election? "
                  "Explain the procedures, important things I should monitor, potential violations, and the actions I should take if I identify a suspected violation.")

def _gr_1981_payload(body):
    return {"body":body,"title":"","draft":"","table":{"title":"","columns":[],"rows":[]},"source_ids":["WEB-TEST-1"],"open_questions":[],"follow_up_suggestions":[]}

def test_1981_sparse_indonesian_outline_is_detected_for_exact_english_question():
    from app.dania import engine
    cfg={"question":GR_1981_QUESTION,"mode":"GENERAL_RESEARCH"}
    raw=_gr_1981_payload("## 1. Dasar mandat dan batas kewenangan\n\nBedakan tiga hal berikut\n\n## 2. Tanggung jawab sebelum hari pemungutan suara\n\n### A. Menyusun rencana pengawasan\n\nSebelum turun ke lapangan, Anda perlu:\n\n1. Memetakan tahapan, jadwal, wilayah, TPS, peserta, kelompok rentan, dan isu berisiko tinggi.\n\n### B. Memantau pemilih dan pencalonan\n\n### C. Memantau kampanye, dana kampanye, dan netralitas\n\nPeriksa antara lain:")
    assert engine.general_response_language(cfg)=="English"
    assert engine.general_wrong_language("Dasar mandat dan batas kewenangan","English")
    assert engine.general_wrong_language("Bedakan tiga hal berikut","English")
    issues=engine.general_quality_issues(raw,cfg)
    assert "answer language differs from the user's question" in issues
    assert "heading without explanatory content" in issues
    assert "unfinished list introduction" in issues

def test_1981_regenerates_complete_answer_instead_of_returning_translated_outline(monkeypatch):
    from app.dania import engine
    cfg={"question":GR_1981_QUESTION,"mode":"GENERAL_RESEARCH"}
    broken=_gr_1981_payload("## Dasar mandat dan batas kewenangan\n\nBedakan tiga hal berikut:\n\n## Menyusun rencana pengawasan")
    translated=_gr_1981_payload("## Mandate and authority\n\nConsider the following:\n\n## Preparing an oversight plan")
    expected=_gr_1981_payload("Your priority is to **document observations and verify evidence**. [[WEB-TEST-1]]\n\n## Before the election\n\nPrepare a supervision plan and identify risks. [[WEB-TEST-1]]\n\n## During the election\n\nObserve procedures and document potential violations. [[WEB-TEST-1]]\n\n## After the election\n\nReview records and track follow-up actions. [[WEB-TEST-1]]\n\n## Suspected violations\n\n1. Record the incident.\n2. Verify the evidence.\n3. Refer to an authorized officer. [[WEB-TEST-1]]\n\nThese are practical recommendations; confirm the applicable official rules.")
    calls=[]
    def repair(system,packet,schema,name,credentials):
        if name=="dania_general_language_repair":return translated
        if name=="dania_general_language_review":return {"supported":True}
        return None
    def regenerate(new_cfg,history,sources,*args):
        calls.append(new_cfg)
        assert new_cfg["question"]==GR_1981_QUESTION
        assert new_cfg["answer_quality_requirements"]
        assert sources[0]["id"]=="WEB-TEST-1"
        return expected,"COMPLETE"
    monkeypatch.setattr(orchestrator,"_call",repair)
    monkeypatch.setattr(engine,"generate",regenerate)
    result,status,issues=engine.ensure_general_answer_quality(broken,"COMPLETE",cfg,[],[{"id":"WEB-TEST-1"}],"READ_SOURCES_AVAILABLE",{},"k","m","b")
    assert result==expected and status=="COMPLETE" and not issues and len(calls)==1
    assert not engine.general_quality_issues(result,cfg)

def test_1981_failed_recovery_never_leaves_empty_headings_or_broken_list():
    from app.dania import engine
    cfg={"question":GR_1981_QUESTION,"mode":"GENERAL_RESEARCH"}
    raw=_gr_1981_payload("## Before the election\n\nPrepare a plan.\n\n## During the election\n\nConsider the following:\n\n## After the election\n\nReview records.\n\n1. Verify the evidence.\n3. Record the result.")
    result,status,issues=engine.ensure_general_answer_quality(raw,"COMPLETE",cfg,[],[],"READ_SOURCES_AVAILABLE",{},"","","")
    assert issues and "During the election" not in result["body"]
    assert "Consider the following:" not in result["body"]
    assert "- Verify the evidence." in result["body"] and "- Record the result." in result["body"]
    assert "available evidence" in result["body"]
    assert not engine.general_quality_issues(result,cfg)

def test_1981_user_language_and_complete_body_survive_sanitization():
    from app.dania import engine
    questions=[(GR_1981_QUESTION,"English"),("Sebagai petugas, bagaimana saya harus melakukan pengawasan pemungutan suara?","Indonesian"),("Sebagai pegawai, apakah yang perlu saya lakukan semasa pilihan raya?","Malay")]
    for q,lang in questions:
        assert engine.general_response_language({"question":q})==lang
    cfg={"question":GR_1981_QUESTION,"response_language":"English","recent":False}
    text=("A complete evidence-supported paragraph.\n\n"*450)+"The final section is complete. [[WEB-TEST-1]]"
    raw=_gr_1981_payload(text)
    rows=[{"id":"WEB-TEST-1","read_status":"READ","url":"https://example.org/guidance"}]
    result=engine.sanitize(raw,rows,cfg,"READ_SOURCES_AVAILABLE")
    assert len(result["body"])>14000 and result["body"].endswith("The final section is complete. [[WEB-TEST-1]]")
    assert engine.general_response_language(dict(cfg,question="Pengawasan pemungutan suara"))=="English"


def test_1984_non_pdf_document_default_web_support_and_private_boundary():
    from app.dania.knowledge import chat
    for ext in ("docx","xlsx","csv"):
        filename="DANIA_KD_QA_SOP."+ext
        rows=[{"filename":filename,"title":"Private QA SOP KD-ORCHID-731"}]
        q="Based on "+filename+", summarize the main procedures provided in this document."
        topic=chat.pdf_public_query(q,rows)
        assert topic==chat.PUBLIC_SOP_TOPIC
        assert filename not in topic and "KD-ORCHID-731" not in topic
        assert chat.safe_for_public(topic)
        prior={"question":q,"web_topic":topic,"findings":["private test value"]}
        for follow in ("What is the QA verification code and escalation deadline?","Can you explain the escalation procedure in more detail?","Based on this document, what actions should an officer take?"):
            assert chat.pdf_public_query(follow,rows,prior)==topic
        assert chat.pdf_public_query(q+" Use only the document.",rows) is None
        assert chat.pdf_public_query("Explain confidential details in "+filename,rows) is None
        assert chat.pdf_public_query("Tell me more.",rows,dict(prior,web_enrichment_blocked=True)) is None
    assert chat.pdf_public_query("Summarize Policy.docx",[{"filename":"Policy.docx"}])==chat.PUBLIC_PDF_TOPIC
