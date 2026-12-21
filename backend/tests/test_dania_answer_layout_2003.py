"""Presentation-only QA with fictional examples; no real election facts."""
import re

from app.dania import engine
from app.dania.knowledge import orchestrator as o


def test_current_question_priority_guidance_applies_to_general_and_document_answers():
    from app.ai5 import engine as ai5
    assert engine.SYSTEM == ai5.SYSTEM.replace("You are AI-5:", "You are DANIA AI:", 1)
    for prompt in (engine.SYSTEM,o.ANSWER_SYSTEM,o.PRESENTATION_SYSTEM):
        assert prompt.startswith(engine.SYSTEM)
        assert "current question" in prompt.lower()
        assert "source" in prompt.lower()
    assert "Reject unrelated historical material" in o.PRESENTATION_REVIEW_SYSTEM
    assert not o.QUERY_EXPANSION_SYSTEM.startswith(engine.SYSTEM)


def test_large_general_answer_breaks_at_existing_citations_without_deleting_or_reordering():
    first="**Prioritas keamanan.** "+("Pengawas memeriksa kondisi akses lokasi dan mencatat kebutuhan koordinasi. "*12)+"[[WEB-001]] [[WEB-002]]"
    second="**Prioritas logistik.** "+("Pengawas memeriksa kesiapan perlengkapan dan mencatat hasil pemeriksaan. "*10)+"[[WEB-003]]"
    body=first+" "+second
    out=engine._readable_cited_prose(body)
    assert out==first+"\n\n"+second
    assert re.sub(r"\s+"," ",out)==re.sub(r"\s+"," ",body)
    assert engine.SOURCE_TAG.findall(out)==engine.SOURCE_TAG.findall(body)
    assert engine._readable_cited_prose(out)==out


def test_short_uncited_or_structured_content_is_preserved():
    short="Evidence must be recorded. [[WEB-001]] A second point. [[WEB-002]]"
    long=("A fictional report describes a condition. "*40).strip()
    for text in (short,long,"1. "+long+" [[WEB-001]] "+long,
                 "~~~\n"+long+" [[WEB-001]] "+long+"\n~~~",
                 "| Category | Value |\n|---|---|\n| "+long+" | 12 |"):
        assert engine._readable_cited_prose(text)==text


def test_physical_layout_does_not_move_or_invent_verified_sources():
    body=("**Risk.** "+("A fictional example supports an operational check. "*18)
          +"[[WEB-001]] [[WEB-999]] "+("A second fictional example explains the remaining checks. "*12)+"[[WEB-002]]")
    sources=[{"id":"WEB-001","read_status":"READ"},{"id":"WEB-002","read_status":"READ"}]
    cfg={"question":"How should this fictional scenario be handled?","recent":False,"response_language":"English"}
    answer=engine.sanitize({"body":body,"source_ids":["WEB-001","WEB-999","WEB-002"]},sources,cfg,"READ_SOURCES_AVAILABLE")
    assert "WEB-999" not in answer["body"]
    assert engine.SOURCE_TAG.findall(answer["body"])==["WEB-001","WEB-002"]
    assert answer["source_ids"]==["WEB-001","WEB-002"]
