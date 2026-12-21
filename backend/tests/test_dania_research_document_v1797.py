"""v179.7 DANIA AI: real-question research coverage and PDF parity (offline fixtures).

These deliberately replay the wording of an actual pilot question. Provider
responses and source passages are synthetic, never evidence of real-world claims.
No OpenAI credits, Supabase writes, or live public websites are required.
"""
import io
import uuid
from pypdf import PdfReader
from app.dania import api,engine,export,state,web
from app.dania import attachments as attachments

GRANT={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide",
       "permissions":{"view_intelligence":True}}
QUESTION=("what is the situation of election commission in Indonesia "
          "comparing with its neighboring countries")
OTHER=("Compare flood resilience, hospital access and housing affordability "
       "in three coastal metropolitan regions, and explain the trade-offs.")


def _user():
    return type("User",(),{"id":882})()


def _source(name,detail,uri,id="WEB-FIX-1"):
    return {"id":id,"title":name,"excerpt":detail,"read_status":"READ",
            "published_at":"2022-04-08","type":"PUBLIC_REPORT",
            "url":uri,"basis":"LIVE_PUBLIC_LOOKUP","duplicate_of":""}


def _access(monkeypatch):
    attachments.STORES.clear()
    monkeypatch.setattr(api,"profile",lambda *_:GRANT)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setenv("OPENAI_API_KEY","offline-fixture-key")


def _read_pdf(answer,sources,question,trace=None,include_trail=False):
    t={"answer":answer,"sources":sources,"question":question,
       "research_trace":trace or {}, "turn_id":"2"*32}
    pdf=export.create_pdf(t,include_research_trail=include_trail)
    assert pdf[:5]==b"%PDF-"
    reader=PdfReader(io.BytesIO(pdf))
    text="\n".join(p.extract_text() or "" for p in reader.pages)
    urls=set()
    for page in reader.pages:
        for obj in page.get("/Annots",[]) or []:
            annot=obj.get_object()
            action=annot.get("/A")
            if action and action.get("/URI"):
                urls.add(str(action["/URI"]))
    return text,urls,pdf


def test_actual_indonesia_question_searches_missing_aspects_before_final_answer(monkeypatch):
    _access(monkeypatch)
    dims=[{"name":"Institutional design","query":"Indonesia neighbors election bodies design"},
          {"name":"Independence and appointments","query":"regional election commissions appointment"},
          {"name":"Present-day performance","query":"regional electoral performance"},
          {"name":"Practical comparative lessons","query":"regional election governance lessons"}]
    monkeypatch.setattr(web,"plan_dimensions",lambda *_:dims)
    calls=[]
    def search(query,*args):
        calls.append(query)
        if "independent primary evidence" in query:
            rows=[{"url":"https://example.org/study","title":"Historical design study",
                    "excerpt":""},
                  {"url":"https://example.org/assessment","title":"Performance monitoring",
                    "excerpt":""}]
        else:
            rows=[{"url":"https://example.org/constitution","title":"Constitutional outline",
                    "excerpt":""}]
        return {"status":"FOUND","rows":rows,"queries":[query]}
    monkeypatch.setattr(web,"discover",search)
    def reader(row):
        record={"Constitutional outline":("Institutional design: constitutional "
                        "commission structures can differ."),
                "Historical design study":("Independence and appointments: "
                        "historical appointments study, not current performance."),
                "Performance monitoring":("Present-day performance and Practical "
                        "comparative lessons require separate observed measures.")}[row["title"]]
        return {"url":row["url"],"title":row["title"],"excerpt":record,
                "read_status":"READ","published_at":"2022-04-08",
                "type":"PUBLIC_REPORT","duplicate_of":""}
    monkeypatch.setattr(web,"read_page",reader)
    def audit(dims,pages,*args):
        content=" ".join(r.get("excerpt") or "" for r in pages if
                         r.get("read_status")=="READ").lower()
        return [{"name":d["name"],
                 "status":"COVERED" if d["name"].lower() in content else "MISSING",
                 "reason":"fixture readable evidence" if d["name"].lower() in content
                          else "no readable evidence"} for d in dims]
    monkeypatch.setattr(web,"evaluate_coverage",audit)
    seen={}
    def model(cfg,hist,sources,*args):
        seen["source_titles"]=[x["title"] for x in sources if x.get("read_status")=="READ"]
        seen["coverage"]=cfg.get("research_coverage")
        ids=[x["id"] for x in sources if x.get("read_status")=="READ"]
        return {"title":"Regional electoral institutions",
          "body":("## Institutional design\nIndonesia has several electoral "
                  "institutions in this synthetic comparison. [["+ids[0]+"]]\n\n"
                  "## Independence and appointments\nThe historical study "
                  "documents historical design, not modern effectiveness. [["+
                  ids[-2]+"]]\n\n## Present-day performance\nPresent-day "
                  "performance requires observed comparable indicators. [["+
                  ids[-1]+"]]\n\n## Practical comparative lessons\n"
                  "Separating roles can improve checks but complicate coordination."),
          "table":{"title":"","columns":[],"rows":[]},"draft":"",
          "open_questions":["Which outcomes are currently measured comparably?"],
          "source_ids":ids},"COMPLETE"
    monkeypatch.setattr(api.engine,"generate",model)
    monkeypatch.setattr(api.engine,"review_scope",lambda *args:{
        "status":"COVERED","items":[],"missing_requests":[]})
    result=api.chat({"conversationId":str(uuid.uuid4()),"question":QUESTION,
                     "mode":"GENERAL_RESEARCH","sourceMode":"WEB_ONLY"},
                     _user(),object())
    assert result["synthesis_status"]=="COMPLETE"
    assert any(a["phase"]=="gap follow-up" for a in result["research_trail"]["attempts"])
    assert all(x["status"]=="COVERED" for x in seen["coverage"])
    assert "Performance monitoring" in seen["source_titles"]
    body=result["answer"]["body"]
    assert all(term in body for term in ("Institutional design","Independence",
                       "Present-day performance","Practical comparative lessons"))
    saved=state.get_turn(_user(),result["conversation_id"],GRANT,result["turn_id"])
    text,urls,_=_read_pdf(saved["answer"],saved["sources"],QUESTION,
                          saved["research_trace"],include_trail=True)
    assert all(x in text for x in ("Institutional design","Independence",
                                    "Present-day performance","Practical comparative lessons"))
    assert "Constitutional outline (2022-04-08)" in text
    assert "https://example.org/constitution" in urls
    assert "[WEB-" not in text
    assert "Research Trail" in text


def test_unrelated_question_has_answer_audit_gap_rescue_full_pdf_parity(monkeypatch):
    _access(monkeypatch)
    first=_source("Flood infrastructure historical review",
                  "Historic flood infrastructure design.",
                  "https://example.org/flood")
    later=_source("Urban hospital accessibility study",
                  "Hospital access varies by population.",
                  "https://example.org/hospitals",id="WEB-FIX-2")
    research={"status":"READ_SOURCES_AVAILABLE","sources":[first],
              "as_of":"2026-11-24","attempts":[],"dimensions":[
                  {"name":"Flood resilience","query":"coastal flood resilience"},
                  {"name":"Hospital access","query":"coastal hospital access"},
                  {"name":"Housing affordability","query":"coastal housing affordability"}],
              "coverage":[{"name":"Flood resilience","status":"COVERED"},
                          {"name":"Hospital access","status":"MISSING"},
                          {"name":"Housing affordability","status":"MISSING"}]}
    monkeypatch.setattr(api.web,"research",lambda *args:research.copy())
    gaps=[]
    def recovery(q,missing,*args):
        gaps.extend(missing)
        return {"sources":[later],"attempts":[{"phase":"answer gap follow-up",
          "status":"FOUND","query":"coastal hospital access","discovered":1}]}
    monkeypatch.setattr(api.web,"fill_answer_gaps",recovery)
    model_runs=[]
    def model(cfg,history,sources,*args):
        model_runs.append([x["id"] for x in sources])
        if len(model_runs)==1:
            body="## Flood resilience\nThe historical flood review covers only infrastructure. [[WEB-FIX-1]]"
        else:
            body=("## Flood resilience\nHistoric infrastructure does not show current outcomes. [[WEB-FIX-1]]\n\n"
                  "## Hospital access\nThe study discusses hospital accessibility. [[WEB-FIX-2]]\n\n"
                  "## Housing affordability\nNo comparable housing data were retrieved; a ranking "
                  "would be unsupported.\n\n## Trade-offs\nA response should contrast access and cost.")
        return {"title":"Coastal city comparisons","body":body,"draft":"",
                "table":{"title":"","columns":[],"rows":[]},
                "open_questions":["Housing affordability remains unquantified"],
                "source_ids":["WEB-FIX-1","WEB-FIX-2"]},"COMPLETE"
    monkeypatch.setattr(api.engine,"generate",model)
    audit_calls=[]
    def check(*args):
        audit_calls.append(1)
        if len(audit_calls)==1:
            return {"status":"GAPS_FOUND","items":[],"missing_requests":[
                "Hospital access","Housing affordability","Trade-offs"]}
        return {"status":"COVERED","items":[],"missing_requests":[]}
    monkeypatch.setattr(api.engine,"review_scope",check)
    result=api.chat({"conversationId":str(uuid.uuid4()),"question":OTHER,
                     "sourceMode":"WEB_ONLY"},_user(),object())
    assert len(model_runs)==2 and len(audit_calls)==2
    assert "Hospital access" in gaps and "Housing affordability" in gaps
    assert result["research_trail"]["answer_audit"]["status"]=="COVERED"
    assert "WEB-FIX-2" in result["research_trail"]["model_source_ids"]
    saved=state.get_turn(_user(),result["conversation_id"],GRANT,result["turn_id"])
    text,urls,_=_read_pdf(saved["answer"],saved["sources"],OTHER,
                          saved["research_trace"])
    for label in ("Flood resilience","Hospital access","Housing affordability","Trade-offs"):
        assert label in result["answer"]["body"] and label in text
    assert "Urban hospital accessibility study (2022-04-08)" in text
    assert "https://example.org/hospitals" in urls


def test_pdf_retains_structured_comparison_and_clickable_sources():
    first=_source("Official Election Commission", "Historical record.",
                  "https://example.org/commission")
    answer={"title":"Comparative report",
            "body":"# Overview\n**Institutional design** and current performance differ. [[WEB-FIX-1]]\n"
                   "## Implications\nHistorical design does not prove recent success.",
            "draft":"","table":{"title":"Country comparison",
                  "columns":["Country","Structure","Limits"],
                  "rows":[["A","Commission [[WEB-FIX-1]]","Historical data"],
                          ["B","Separate bodies","Current performance unknown"]]},
            "open_questions":[]}
    text,urls,data=_read_pdf(answer,[first],"Compare institutions")
    for fragment in ("Overview","Implications","Country comparison",
                     "Historical data","Current performance unknown",
                     "Official Election Commission (2022-04-08)"):
        assert fragment in text
    assert "https://example.org/commission" in urls
    assert "[WEB-FIX-1]" not in text
    assert len(data)>1000


def test_generation_contract_distinguishes_history_and_current_outcomes():
    assert "Historical findings describe their own period" in engine.SYSTEM
    assert "institutional design" in engine.SYSTEM.lower()
    assert "readable evidence" in engine.SYSTEM
    assert callable(engine.review_scope)
    assert callable(web.fill_answer_gaps)


def test_word_and_excel_keep_readable_linked_source_names():
    from zipfile import ZipFile
    from openpyxl import load_workbook
    source=_source("Official election reference","Historical source.",
                   "https://example.org/electoral-law")
    answer={"title":"Citation QA","body":"## Review\nA supported observation [[WEB-FIX-1]].",
            "draft":"","table":{"title":"Options","columns":["Country","Finding"],
                                "rows":[["A","Observation [[WEB-FIX-1]]"]]},
            "open_questions":[]}
    turn={"answer":answer,"sources":[source],"turn_id":"3"*32,
          "question":"Compare a historical and a current system"}
    word=export.create_docx(turn)
    with ZipFile(io.BytesIO(word)) as archive:
        xml=archive.read("word/document.xml").decode("utf-8")
        rels=archive.read("word/_rels/document.xml.rels").decode("utf-8")
    assert "Official election reference (2022-04-08)" in xml
    assert "w:hyperlink" in xml
    assert "https://example.org/electoral-law" in rels
    assert "WEB-FIX-1" not in xml
    workbook=load_workbook(io.BytesIO(export.create_xlsx(turn)))
    assert "Official election reference (2022-04-08)" in str(
        workbook["Analysis"].cell(2,2).value)
    assert workbook["Sources"].cell(2,2).hyperlink.target==(
        "https://example.org/electoral-law")


def test_long_comparison_begins_on_first_pdf_page():
    source=_source("Institutional review","Historical reading.",
                   "https://example.org/overview")
    paragraph=("Institutional arrangements establish the election body's "
               "powers and appointment process. Historical comparisons should "
               "not be mistaken for evidence of current performance.")
    answer={"title":"Comparative election study",
            "body":"Institutional analysis, evidence periods and current gaps.",
            "draft":"","table":{"title":"Country comparison",
                    "columns":["Country","Institution","Strength","Evidence limit"],
                    "rows":[[name,paragraph,paragraph,paragraph] for name in
                            ("Indonesia","Philippines","Malaysia","Thailand",
                             "Timor-Leste","Singapore","Papua New Guinea")]},
            "open_questions":[]}
    turn={"answer":answer,"sources":[source],"turn_id":"4"*32}
    reader=PdfReader(io.BytesIO(export.create_pdf(turn)))
    first=reader.pages[0].extract_text() or ""
    assert "Country comparison" in first
    assert "Indonesia" in first, "Table must begin below its heading, not on a mostly blank second page"


def test_exact_original_comparing_question_activates_planning_and_current_evidence(monkeypatch):
    assert web.BROAD.search(QUESTION), "Comparing must not bypass scope planning"
    assert web.needs_recent(QUESTION), "Situation implies a present-day assessment"
    monkeypatch.setattr(web,"_provider_json",lambda *args,**kwargs:None)
    dims=web.plan_dimensions(QUESTION,"offline-key","model","base")
    assert len(dims)>=3, "When planning fails, a comparison still needs distinct searches"
    assert any("current" in d["query"].lower() for d in dims)
    assert any("comparison" in d["query"].lower() for d in dims)
    assert not web.needs_recent(
        "Describe the situation of election commissions in Indonesia in 2019")


def test_comparative_prefix_variations_trigger_full_scope():
    for q in ("Compare election commissions","Comparing election commissions",
              "Comparison of election commissions",
              "How do the commissions compare across countries?",
              "Bandingkan sistem pemilihan Indonesia dan Malaysia"):
        assert web.BROAD.search(q),q


# Export-only fixture using the exact QA Test 3 question and a structured
# synthetic response. No live AI generation or source retrieval is invoked.
def test_1982_pdf_word_export_preserves_content_and_restarts_numbering():
    from docx import Document
    from docx.oxml.ns import qn
    from zipfile import ZipFile
    question="Berdasarkan PERATURAN BAWASLU 2.pdf, apakah tujuan utama pengawasan logistik pilihan raya?"
    source=_source("Synthetic official guidance","Synthetic evidence.","https://example.org/export-qa")
    body=("Tujuan utama ialah memastikan **bahan pilihan raya tersedia**. [[WEB-FIX-1]]\n\n"
          "## Sebelum pilihan raya\n\n1. Semak kuantiti bahan.\n2. Sahkan keadaan bahan.\n\n"
          "## Semasa pilihan raya\n\n3. Catat sebarang kekurangan.\n4. Simpan bukti sokongan.\n\n"
          "## Selepas pilihan raya\n\n1. Semak hasil tindakan.\n2. Simpan rekod akhir.\n\n"
          "Rujuk *panduan* dan [sumber rasmi](https://example.org/export-qa).")
    turn={"turn_id":"8"*32,"question":question,"sources":[source],
          "answer":{"title":"Pengawasan logistik pilihan raya","body":body,"draft":"",
                    "table":{},"open_questions":[]}}
    before=__import__("copy").deepcopy(turn)
    pdf=PdfReader(io.BytesIO(export.create_pdf(turn)))
    pdf_text="\n".join(page.extract_text() or "" for page in pdf.pages)
    for fragment in ("bahan pilihan raya tersedia","Sebelum pilihan raya","Semasa pilihan raya","Selepas pilihan raya","Catat sebarang kekurangan.","Simpan rekod akhir."):
        assert fragment in pdf_text
    assert pdf_text.count("1.")>=3 and pdf_text.count("2.")>=3
    assert "3. Catat" not in pdf_text and "4. Simpan" not in pdf_text
    urls=[a.get_object().get("/A",{}).get("/URI") for page in pdf.pages for a in page.get("/Annots",[])]
    assert "https://example.org/export-qa" in urls
    word=export.create_docx(turn);doc=Document(io.BytesIO(word))
    assert any(r.bold and r.text=="bahan pilihan raya tersedia" for p in doc.paragraphs for r in p.runs)
    assert any(r.italic and r.text=="panduan" for p in doc.paragraphs for r in p.runs)
    groups=[p._p.pPr.numPr.numId.val for p in doc.paragraphs if p._p.pPr is not None and p._p.pPr.numPr is not None]
    assert len(groups)==6 and groups[0]==groups[1] and groups[2]==groups[3] and groups[4]==groups[5]
    assert len(set(groups))==3
    assert abs(doc.sections[0].page_width.mm-210)<0.05
    with ZipFile(io.BytesIO(word)) as z:
        assert b"https://example.org/export-qa" in z.read("word/_rels/document.xml.rels")
        assert b"w:hyperlink" in z.read("word/document.xml")
    assert turn==before


def test_1982_full_export_body_and_legacy_excel_outline_unchanged():
    from docx import Document
    body=("A complete retained paragraph. "*15+"\n\n")*55+"Final answer content must remain."
    turn={"turn_id":"9"*32,"sources":[],"answer":{"title":"Long answer","body":body,"draft":"","table":{},"open_questions":[]}}
    assert len(body)>21000
    pdf=PdfReader(io.BytesIO(export.create_pdf(turn)))
    assert "Final answer content must remain." in "\n".join(p.extract_text() or "" for p in pdf.pages)
    doc=Document(io.BytesIO(export.create_docx(turn)))
    assert any("Final answer content must remain." in p.text for p in doc.paragraphs)
    assert len(export._outline(turn)[0])==21000


def test_1982_markdown_table_and_bold_section_preserve_export_structure():
    from docx import Document
    body=("**1. Preparation**\n\n1. Record the details.\n2. Review the evidence.\n\n"
          "**2. Follow-up**\n\n3. Check the record.\n4. Close the action.\n\n"
          "| Item | Result |\n| --- | --- |\n| A | **Complete** |\n| B | *Pending* |")
    turn={"turn_id":"a"*32,"sources":[],"answer":{"title":"Formatting fixture","body":body,"draft":"","table":{},"open_questions":[]}}
    blocks=list(export._export_blocks(body))
    assert [x[4] for x in blocks if x[0]=="number"]==[1,2,1,2]
    assert [x[1] for x in blocks if x[0]=="heading"]==["1. Preparation","2. Follow-up"]
    pdf=PdfReader(io.BytesIO(export.create_pdf(turn)))
    text="\n".join(p.extract_text() or "" for p in pdf.pages)
    assert "Complete" in text and "Pending" in text and "| --- |" not in text
    doc=Document(io.BytesIO(export.create_docx(turn)))
    assert len(doc.tables)==1 and doc.tables[0].cell(1,1).text=="Complete"
    assert doc.tables[0].cell(1,1).paragraphs[0].runs[0].bold
