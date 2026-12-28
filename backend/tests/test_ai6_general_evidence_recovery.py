"""General AI6 source-audit recovery. No network, Docker or model calls."""
import pytest

from app.ai6 import ai5_replica, recovery, verification


Q1 = ("How does Bawaslu use technology to detect and prevent "
      "election violations in Indonesia? Explain with real examples "
      "and reliable sources.")
Q2 = ("What are the main limitations of these technologies, "
      "and how can Bawaslu improve them?")


def public_source(sid="WEB-DIGITAL-01", *, index=1, status="READ",
                  kind="PUBLIC_OFFICIAL", passage=None, url=None):
    sentences = passage or (
        "Bawaslu uses Siwaslu digital systems to monitor election "
        "activities and record oversight reports during voting periods. "
        "Bawaslu applies digital technology for monitoring election "
        "activities, while officers review the collected evidence. "
        "Information about digital election monitoring can also help "
        "the oversight organisation identify risks for further review.")
    return {
        "id": sid, "type": kind, "read_status": status,
        "title": "Bawaslu operational systems",
        "url": url or f"https://www.bawaslu.go.id/report/{index}",
        "excerpt": sentences,
    }


def limits_source(sid="WEB-LIMITS-02"):
    return public_source(sid=sid, index=2, passage=(
        "Bawaslu reported that Siwaslu technology faces challenges "
        "during peak election periods and requires improvements "
        "to reporting infrastructure. "
        "Bawaslu identified obstacles to its digital systems and "
        "outlined improvements for election monitoring operations."
    ))


def model_answer(body):
    return {
        "title": "Election oversight", "body": body, "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": ["WEB-DIGITAL-01"],
    }


def config(question=Q1):
    return {
        "question": question, "today": "2026-12-24",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "recent": False,
        "source_support_audit_required": True,
    }


@pytest.mark.parametrize("question,source", [(Q1, public_source()),
                                             (Q2, limits_source())])
def test_broad_questions_have_relevant_direct_read_passages(question, source):
    answer = recovery.bounded_read_excerpts(question, [source], "English")
    assert answer is not None
    assert answer["source_ids"] == [source["id"]]
    assert "Partial answer" in answer["body"]
    assert "[[" + source["id"] + "]]" in answer["body"]
    assert "independently verified conclusions" in answer["body"]
    assert "Evidence-limited answer" not in answer["title"]
    assert not verification.has_invalid_citation_marker(answer)



def test_recovery_keeps_read_evidence_when_question_facets_span_sentences():
    """The previous sentence-level gate discarded relevant READ paragraphs."""
    passage = (
        "An election oversight authority uses a digital reporting platform "
        "during elections to document field observations. "
        "Officers monitor activity with the collected reports and "
        "manually review evidence for suspected violations."
    )
    page = public_source(passage=passage)
    result = recovery.bounded_read_excerpts(Q1, [page], "English")
    assert result is not None
    assert result["source_ids"] == [page["id"]]
    assert "digital reporting platform" in result["body"]
    assert "[[WEB-DIGITAL-01]]" in result["body"]


def test_general_science_question_recovers_public_read_paragraph():
    """Recovery must not require the Bawaslu-specific keyword dictionary."""
    question = ("How do earthquake sensors detect ground motion "
                "and help researchers assess seismic risk?")
    page = public_source(
        passage=(
            "Researchers use sensors and signal processing to measure "
            "small changes in ground motion during seismic events. "
            "Scientists review earthquake signals and compare their "
            "measurements to assess possible risks."
        ))
    result = recovery.bounded_read_excerpts(question, [page], "English")
    assert result is not None
    assert "ground motion" in result["body"]


def test_unrelated_read_page_still_cannot_create_factual_recovery():
    """A read page without genuine topic support must not be promoted."""
    question = "Explain how ocean currents influence marine ecosystems."
    page = public_source(passage=(
        "The museum offers guided tours of its collection each morning. "
        "Visitors can review the opening hours and purchase tickets."
    ))
    assert recovery.bounded_read_excerpts(question, [page], "English") is None

def test_three_dimensions_required_not_just_bawaslu_or_source_title():
    shallow = public_source(passage=(
        "Bawaslu supervises elections across the region. "
        "Bawaslu has responsibilities for maintaining public "
        "supervision in the election process."))
    assert recovery.bounded_read_excerpts(Q1, [shallow], "English") is None
    title_only = public_source(passage="General website navigation and services. " * 8)
    assert recovery.bounded_read_excerpts(Q1, [title_only], "English") is None


@pytest.mark.parametrize("kind,status", [
    ("SAVED_INTERNAL", "READ"),
    ("PUBLIC_OFFICIAL", "SNIPPET_ONLY"),
    ("PUBLIC_OFFICIAL", "INACCESSIBLE"),
    ("PUBLIC_OFFICIAL", "ERROR"),
])
def test_unread_or_private_evidence_never_promoted(kind, status):
    assert recovery.bounded_read_excerpts(
        Q1, [public_source(kind=kind, status=status)], "English") is None


def test_url_only_source_and_malformed_source_id_fail_closed():
    bad = public_source()
    del bad["excerpt"]
    assert recovery.bounded_read_excerpts(Q1, [bad], "English") is None
    bad2 = public_source(sid="NOT A REAL [[ID]]")
    assert recovery.bounded_read_excerpts(Q1, [bad2], "English") is None
    bad3 = public_source(url="http://example.org/not-https")
    assert recovery.bounded_read_excerpts(Q1, [bad3], "English") is None


def test_no_unsupported_sentences_clipped_from_long_text():
    long_text = (
        "Bawaslu uses Siwaslu digital systems and its election technology "
        "for monitoring purposes, but this sentence contains an extended "
        "series of clauses and statements without any verified final decision "
        "and without a reliable completion until the full passage ends "
        "after far more than twenty four words in one single claim.")
    long_page = public_source(passage=long_text * 4)
    assert recovery.bounded_read_excerpts(Q1, [long_page], "English") is None


def test_deduplicates_sources_and_quotes_without_rewriting_source_text():
    primary = public_source()
    duplicate = public_source(sid="WEB-DIGITAL-02", index=1)
    another = limits_source()
    answer = recovery.bounded_read_excerpts(Q1, [primary, duplicate, another], "English")
    assert answer is not None
    assert "WEB-DIGITAL-01" in answer["source_ids"]
    assert "WEB-DIGITAL-02" not in answer["source_ids"]
    # Every quoted line must be a complete, exact source sentence.
    for line in answer["body"].splitlines():
        if line.startswith("“"):
            sid = line.rsplit("[[", 1)[-1].split("]]")[0]
            source = primary if sid == primary["id"] else another
            sentence = line.split("”", 1)[0][1:]
            assert sentence in source["excerpt"]
            assert len(sentence.split()) <= 24


@pytest.mark.parametrize("language,expected", [
    ("English", "Partial answer"),
    ("Indonesian", "Jawaban parsial"),
    ("Malay", "Jawapan separa"),
])
def test_recovery_explains_uncertainty_in_correct_answer_language(language, expected):
    reply = recovery.bounded_read_excerpts(Q1, [public_source()], language)
    assert reply is not None
    assert expected in reply["body"]


def test_first_audited_draft_survives_when_revision_drops_all_citations(monkeypatch):
    unsupported = "Bawaslu automatically convicts every suspect. [[WEB-DIGITAL-01]]"
    supported = (
        "Bawaslu uses Siwaslu digital systems to monitor election activities "
        "and record oversight reports during voting periods. "
        "[[WEB-DIGITAL-01]]")
    original = model_answer(unsupported + "\n\n" + supported)
    revised = model_answer("Uncited replacement with unsupported speculation.")
    generated = [original, revised]
    monkeypatch.setattr(
        ai5_replica, "_generate_request",
        lambda *a: (generated.pop(0), "COMPLETE"))
    calls = []
    def auditor(candidate, *a):
        calls.append(candidate["body"])
        if len(calls) == 1:
            return {"status": "UNSUPPORTED_CLAIMS",
                    "issues": [{"line_index": 0, "statement": unsupported,
                                "reason": "No legal power for conviction."}]}
        if len(calls) == 2:
            return {"status": "NO_CITED_CLAIMS", "issues": []}
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", auditor)
    cfg = config()
    answer, result = ai5_replica.synthesize(
        cfg, [public_source()], "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://model.invalid")
    assert result == "COMPLETE"
    assert supported in answer["body"]
    assert "convicts" not in answer["body"]
    assert "uncited replacement" not in answer["body"]
    assert len(calls) == 3
    assert cfg["source_verification"]["recovered_from_initial_audited_draft"]
    assert cfg["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"


def test_two_failed_drafts_with_many_read_sources_show_real_excerpts_not_warning(
        monkeypatch):
    source_list = [
        public_source(f"WEB-DIGITAL-{i:02d}", index=i)
        for i in range(1, 16)]
    bad = model_answer(
        "Bawaslu's system achieved a fabricated 99% detection rate. "
        "[[WEB-DIGITAL-01]]")
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *a: (bad, "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "UNSUPPORTED_CLAIMS",
        "issues": [{"line_index": 0,
                    "statement": "fabricated 99% claim",
                    "reason": "No measurement exists."}]})
    cfg = config()
    answer, result = ai5_replica.synthesize(
        cfg, source_list, "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://model.invalid")
    assert result == "COMPLETE"
    assert cfg["source_verification"]["status"] == (
        "DIRECT_READ_EXCERPTS_UNAUDITED")
    assert cfg["source_verification"]["independently_model_verified"] is False
    assert "fabricated 99%" not in str(answer)
    assert "Bawaslu uses Siwaslu digital systems" in answer["body"]
    assert answer["source_ids"]
    assert all(sid in {s["id"] for s in source_list}
               for sid in answer["source_ids"])


def test_no_recovery_without_topical_read_source_keeps_existing_fail_closed(
        monkeypatch):
    bad = model_answer(
        "Bawaslu automatically convicts every suspect. [[WEB-DIGITAL-01]]")
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *a: (bad, "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "UNSUPPORTED_CLAIMS",
        "issues": [{"line_index": 0, "statement": "automatic conviction",
                    "reason": "No readable support."}]})
    cfg = config()
    no_usable = public_source(passage="General website navigation and services. " * 8)
    answer, result = ai5_replica.synthesize(
        cfg, [no_usable], "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://model.invalid")
    assert result == "COMPLETE"
    assert not answer["source_ids"]
    assert cfg["source_verification"]["status"] == "EVIDENCE_LIMITED"
