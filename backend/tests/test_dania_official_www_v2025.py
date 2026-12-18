"""Dev3 202.5: automatic BAWASLU official-source retrieval for normal WWW questions.

All external pages and provider replies are offline fixtures. No live WWW,
AI-5, Knowledge Depository, or saved SmartRadar records are used.
"""
from app.dania import web, adaptive_www as adaptive, www_response_quality as quality


QUESTION=(
    "Bagaimana Bawaslu mengawasi kampanye Pemilu di media sosial "
    "untuk mencegah penyebaran hoaks, ujaran kebencian, dan pelanggaran kampanye?"
)
GENERAL="How does coastal drainage help reduce flooding in cities?"


def test_bawaslu_questions_need_no_explicit_source_request():
    assert web.bawaslu_official_question(QUESTION)
    assert web.bawaslu_official_question("Apa tugas Bawaslu?")
    assert web.bawaslu_official_question(
        "Bagaimana pengawasan kampanye pemilu di media sosial?")
    assert quality.depth(QUESTION)>=1
    assert not web.bawaslu_official_question(GENERAL)


def test_default_official_sources_are_real_topic_specific_leads():
    rows=web.bawaslu_official_entry_points(QUESTION)
    assert len(rows)==3
    assert "patroli-siber" in rows[0]["url"]
    assert all(web.safe_url(row["url"]) for row in rows)
    assert all(web.indonesian_publisher(row["url"]) for row in rows)
    assert any("siber" in row["url"] for row in rows[:2])
    assert web.bawaslu_official_entry_points("Apa tugas Bawaslu?")[0]["url"]==web._BAWASLU_OFFICIAL_MANDATE_URL


def test_explicit_alternative_sources_and_unrelated_worldwide_topics_are_respected():
    assert not web.bawaslu_official_question(
        "Apa tugas Bawaslu? Use only independent news sources.")
    assert not web.bawaslu_official_question(
        "Explain BAWASLU duties without official sources.")
    assert not web.bawaslu_official_question("What are Malaysia election laws?")
    assert not web.bawaslu_official_question(
        "Situasi pelanggaran pemilu Indonesia dibandingkan negara tetangga")
    assert not web.bawaslu_official_entry_points(
        "Situasi pelanggaran pemilu Indonesia dibandingkan negara tetangga")
    assert not web.bawaslu_official_question("Jelaskan tugas Bawaslu menurut Kompas.")
    assert not web.bawaslu_official_question("Explain BAWASLU rules using Reuters.")
    assert web.bawaslu_official_entry_points(GENERAL)==[]


def test_research_reads_original_bawaslu_sources_even_when_provider_finds_none(monkeypatch):
    opened=[]
    searched=[]
    monkeypatch.setattr(web,"plan_dimensions",lambda *a,**k:
        [{"name":"Full question","query":QUESTION}])
    monkeypatch.setattr(web,"scoped_discover",lambda q,*a,**k:
        searched.append(q) or {"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    monkeypatch.setattr(web,"evaluate_coverage",
        lambda dims,pages,*a:[
            {"name":d["name"],"status":"COVERED" if any(
                p.get("read_status")=="READ" for p in pages) else "MISSING",
             "reason":""} for d in dims])
    def reader(items,*args):
        opened.extend(row["url"] for row in items)
        return [{**row,"read_status":"READ","excerpt":(
            "Bawaslu melakukan pengawasan kampanye Pemilu dan "
            "menangani dugaan pelanggaran sesuai kewenangan. " * 6),
            "type":"PUBLIC_OFFICIAL","reason":"Source content retrieved and parsed"}
            for row in items]
    monkeypatch.setattr(web,"_read_batch",reader)
    result=web._research(QUESTION,"test-key","model",
                         "https://api.example.invalid/v1","2026-12-18")
    assert result["status"]=="READ_SOURCES_AVAILABLE"
    assert result["read_count"]>=2
    assert "patroli-siber" in result["sources"][0]["url"]
    assert any("site:bawaslu.go.id" in q for q in searched)
    assert all(row["read_status"]=="READ" for row in result["sources"])
    assert all(row["id"].startswith("WEB-") for row in result["sources"])
    assert len(opened)>=2


def test_unread_official_page_is_never_promoted_to_evidence(monkeypatch):
    monkeypatch.setattr(web,"plan_dimensions",lambda *a,**k:
        [{"name":"Full question","query":QUESTION}])
    monkeypatch.setattr(web,"scoped_discover",lambda *a,**k:
        {"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    monkeypatch.setattr(web,"evaluate_coverage",lambda dims,*a:[
        {"name":d["name"],"status":"MISSING","reason":"No readable page"}
        for d in dims])
    monkeypatch.setattr(web,"_read_batch",lambda items,*args:[
        {**row,"read_status":"INACCESSIBLE","excerpt":"",
         "type":"PUBLIC_OFFICIAL","reason":"HTTP 403"}
        for row in items])
    result=web._research(QUESTION,"test-key","model",
                         "https://api.example.invalid/v1","2026-12-18")
    assert result["read_count"]==0
    assert result["status"]=="NO_READABLE_PAGES"
    assert all(s["read_status"]!="READ" for s in result["sources"])


def test_no_verified_sources_yields_honest_indonesian_status_not_generic_advice():
    cfg={"question":QUESTION,"mode":"GENERAL_RESEARCH",
         "source_mode":"WEB_ONLY","response_language":"Indonesian",
         "today":"2026-12-18"}
    before={"body":"Telaah pertanyaan dengan mengidentifikasi publikasi primer",
            "source_ids":[],"draft":"","table":{}}
    result,status,trace=adaptive.finalize(before,cfg,
        {"status":"NO_READABLE_PAGES","sources":[]},[],
        "PARTIAL",("", "", ""))
    assert trace["type"]=="GENERAL_GUIDANCE"
    assert trace["evidence_status"]=="NO_READABLE_WWW_EVIDENCE"
    assert trace["original_synthesis_status"]=="PARTIAL"
    assert status=="PARTIAL"
    assert result["source_ids"]==[]
    assert "Telaah pertanyaan" not in result["body"]
    assert "belum berhasil membaca" in result["body"].lower()


def test_source_mode_scope_is_preserved():
    from app.dania import ai5_brain
    cfg={"question":QUESTION,"mode":"GENERAL_RESEARCH",
         "source_mode":"WEB_ONLY","_dania_ai5_brain_active":True}
    assert "prefer substantive original BAWASLU" in ai5_brain.prompt(cfg)
    assert ai5_brain.prompt({**cfg,"source_mode":"WEB_SMARTRADAR"})==""
    assert ai5_brain.prompt({**cfg,"mode":"BAWASLU_ACTION"})==""
