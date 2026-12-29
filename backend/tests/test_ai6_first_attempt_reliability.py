"""AI6 first-request evidence reliability: general follow-ups and bounded retry.

Synthetic offline tests. No external network or use of another AI service.
A retry is never a substitute for an independent claim-to-READ-source audit.
"""
import pytest
from app.ai6 import chat, context


def row(sid, url, *, status="READ", kind="PUBLIC_OFFICIAL"):
    return {"id": sid, "url": url, "type": kind, "read_status": status,
            "title": "Synthetic public article", "excerpt":
            "A published source passage about election oversight with "
            "a specifically documented appointment and dated work."}


def answer(body):
    return {"title": "Answer", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": []}


@pytest.mark.parametrize("question", [
    "Among the locations you mentioned, which were planned in 2023 "
    "and which remain active in 2026, using the same sources?",
    "Of the sites you listed, which were historical and which are current?",
    "Antara lokasi yang awak sebut tadi, mana yang dahulu dan terkini?",
    "Di antara lokasi yang anda sebut sebelumnya, mana yang dirancang?",
])
def test_referring_to_previous_read_public_answer_keeps_topic(question):
    previous = {"question":
                "Does Bawaslu have election supervisory offices outside Indonesia?",
                "sources": [row("WEB-A", "https://example.org/a")]}
    query, matched = context.research_query(question, [previous])
    assert matched is previous
    assert "Bawaslu election supervision in Indonesia" in query
    assert previous["question"] not in query


def test_independent_topics_do_not_inherit_public_history():
    previous = {"question":
                "What are Bawaslu's responsibilities in Indonesia?",
                "sources": [row("WEB-A", "https://example.org/a")]}
    for q in ("How does quantum computing work?",
              "Switch topic: examine mortgage interest.",
              "Compare election monitoring in Malaysia and Singapore."):
        assert context.research_query(q, [previous]) == (q, None)


def test_hist_citation_collision_is_remapped_and_never_proves_current():
    prior = {"sources": [
        row("WEB-1", "https://example.org/appointment-2023"),
        row("WEB-SECRET", "https://example.org/private", kind="PRIVATE"),
        row("WEB-UNREAD", "https://example.org/unread", status="SNIPPET_ONLY")]}
    fresh = [row("WEB-1", "https://example.org/status-2026")]
    merged = context.append_prior_public_sources(
        fresh, prior, historical_only=True, remap_collisions=True)
    assert len(merged) == 2
    assert merged[0]["id"] == "WEB-1"
    assert merged[1]["id"].startswith("WEB-AI6-READ-")
    assert merged[1]["basis"] == "PRIOR_HISTORICAL_PUBLIC_READ_NOT_CURRENT_PROOF"
    assert "SECRET" not in str(merged)
    assert all(s["read_status"] == "READ" for s in merged)


def test_second_public_research_merges_only_new_actual_read_passages():
    first = [row("WEB-1", "https://example.org/original")]
    second = [row("WEB-1", "https://example.org/new"),
              row("WEB-2", "https://example.org/original"),
              row("WEB-PRIVATE", "https://example.org/secret", kind="PRIVATE"),
              row("WEB-UNREAD", "https://example.org/no", status="NOT_READ")]
    merged = context.append_supplemental_public_sources(first, second)
    assert len(merged) == 2
    assert merged[1]["url"] == "https://example.org/new"
    assert merged[1]["id"] != merged[0]["id"]


def test_in_request_failed_audit_can_research_then_pass(monkeypatch):
    cfg = {"question": "How do temporary public monitoring teams work?",
           "today": "2026-12-28", "source_verification": {
               "status": "EVIDENCE_LIMITED",
               "initial_audit_status": "UNSUPPORTED_CLAIMS",
               "post_correction_audit_status": "UNSUPPORTED_CLAIMS"}}
    initial = answer("Evidence-limited answer — source verification needed")
    prior = [row("WEB-1", "https://example.org/old")]
    calls = []
    def researcher(q, **kwargs):
        calls.append(("web", q))
        return {"status": "READ", "sources": [
            row("WEB-1", "https://example.org/new")]}
    def synth(c, sources, status, scope, key, model, base, *, history):
        calls.append(("synthesis", [s["id"] for s in sources]))
        c["source_verification"] = {"status": "MODEL_REVIEW_NO_ISSUES"}
        return answer("The newly read primary passage supports this finding."), "COMPLETE"
    result, status, used = chat._recover_initial_evidence(
        cfg, initial, "COMPLETE", prior,
        "How do temporary public monitoring teams work?", "READ",
        {}, "key", "model", "base", [], researcher=researcher,
        synthesizer=synth)
    assert status == "COMPLETE"
    assert result["body"].startswith("The newly read")
    assert len(used) == 2
    assert [x[0] for x in calls] == ["web", "synthesis"]
    assert cfg["first_attempt_recovery"]["verified_after_retry"] is True
    assert "Evidence-limited" not in str(calls)


@pytest.mark.parametrize("verdict", ["MODEL_REVIEW_NO_ISSUES", "PARTIAL_SOURCED_ANSWER"])
def test_verified_answer_never_needs_second_request(verdict):
    cfg = {"question": "Any topic", "today": "2026-12-28",
           "source_verification": {"status": verdict}}
    original = answer("Verified content.")
    def forbidden(*args, **kwargs):
        raise AssertionError("Should never call WWW or synth")
    out, status, sources = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", [row("WEB-1", "https://example.org/a")],
        "Any topic", "READ", {}, "key", "model", "base", [],
        researcher=forbidden, synthesizer=forbidden)
    assert out is original and len(sources) == 1 and status == "COMPLETE"
    assert cfg["first_attempt_recovery"]["attempted"] is False


def test_reviewer_outage_stays_fail_closed_without_costly_search():
    cfg = {"question": "Any topic", "today": "2026-12-28",
           "source_verification": {
               "status": "EVIDENCE_LIMITED",
               "initial_audit_status": "AUDIT_UNAVAILABLE"}}
    original = answer("Original limitation.")
    def forbidden(*args, **kwargs):
        raise AssertionError("Reviewer outage must not trigger retrieval")
    out, _, _ = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", [row("WEB-1", "https://example.org/a")],
        "Any topic", "READ", {}, "key", "model", "base", [],
        researcher=forbidden, synthesizer=forbidden)
    assert out is original
    assert cfg["first_attempt_recovery"]["reason"] == (
        "REVIEWER_UNAVAILABLE_NO_RESEARCH_RETRY")


def test_supplemental_search_cannot_promote_snippets_or_old_model_draft():
    cfg = {"question": "How is this policy supported?", "today": "2026-12-28",
           "source_verification": {
               "status": "EVIDENCE_LIMITED", "initial_audit_status": "UNSUPPORTED_CLAIMS"}}
    original = answer("Rejected unverified statement XYZ123.")
    seen = []
    def researcher(q, **kwargs):
        seen.append(q)
        return {"sources": [row("WEB-X", "https://example.org/no", status="SNIPPET_ONLY")]}
    def forbidden(*args, **kwargs):
        raise AssertionError("Cannot synthesize from an unread new page")
    out, _, sources = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", [row("WEB-1", "https://example.org/a")],
        "How is this policy supported?", "READ", {}, "key", "model",
        "base", [], researcher=researcher, synthesizer=forbidden)
    assert out is original and len(sources) == 1
    assert all("XYZ123" not in q for q in seen)
    assert cfg["first_attempt_recovery"]["added_read_sources"] == 0


def test_primary_law_specialist_is_not_modified_by_generic_retry():
    cfg = {"question": "Jelaskan bagaimana Bawaslu menangani laporan dugaan "
                      "pelanggaran Pemilu dari tahap penerimaan hingga "
                      "tindak lanjut. Sertakan dasar hukum dan contoh kasus.",
           "today": "2026-12-28",
           "source_verification": {"status": "EVIDENCE_LIMITED"}}
    original = answer("Specialist path preserved.")
    def forbidden(*args, **kwargs):
        raise AssertionError("Protected QA04 path must be untouched")
    out, _, sources = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", [row("WEB-1", "https://example.org/a")],
        cfg["question"], "READ", {}, "key", "model", "base", [],
        researcher=forbidden, synthesizer=forbidden)
    assert out is original
    assert len(sources) == 1



def test_live_source_bounded_partial_triggers_first_turn_www_recovery():
    """Replay the observed AI6 source_verification metadata, not just a toy status."""
    cfg = {
        "question": ("Does BAWASLU have election supervisory offices outside "
                     "Indonesia? Which countries and cities have them, "
                     "what are their responsibilities, and are these permanent offices?"),
        "today": "2026-12-29",
        "source_verification": {
            "status": "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
            "reason": "UNSUPPORTED_CLAIMS",
            "recovery_scope_review": "GAPS_FOUND",
            "remaining_scope_count": 2,
            "requested_part_evidence_count": 4,
            "requested_part_missing_evidence_count": 0,
            "initial_audit_status": "UNSUPPORTED_CLAIMS",
            "post_correction_audit_status": "UNSUPPORTED_CLAIMS",
        },
    }
    old = [row("WEB-1", "https://bawaslu.go.id/initial")]
    seen = {}
    def research(q, **kwargs):
        seen["query"] = q
        return {"status": "READ", "sources": [
            row("WEB-1", "https://antaranews.com/news/appointment", kind="PUBLIC_REPORT"),
            row("WEB-2", "https://bawaslu.go.id/new-appointment"),
            row("WEB-3", "https://example.org/unread", status="SNIPPET_ONLY")]}
    def synth(cfg, sources, *_args, history=()):
        seen["source_urls"] = {s["url"] for s in sources}
        seen["revision"] = cfg["answer_revision"]
        cfg["source_verification"] = {
            "status": "MODEL_REVIEW_NO_ISSUES",
            "ai5_scope_review": "COVERED",
            "independently_model_verified": True}
        return answer("Named locations with valid citations."), "COMPLETE"
    a, status, used = chat._recover_initial_evidence(
        cfg, answer("Partial description."), "COMPLETE", old,
        cfg["question"], "READ_SOURCES_AVAILABLE", {}, "key", "model",
        "https://example.invalid", [], researcher=research, synthesizer=synth)
    assert status == "COMPLETE"
    assert a["body"] == "Named locations with valid citations."
    assert len(used) == 3
    assert "https://antaranews.com/news/appointment" in seen["source_urls"]
    assert "https://bawaslu.go.id/new-appointment" in seen["source_urls"]
    assert "https://example.org/unread" not in seen["source_urls"]
    assert "countries" in seen["query"] and "locations" in seen["query"]
    assert "wider public WWW" in seen["query"]
    assert "Never require every" in seen["query"]
    assert "Partial description" not in seen["query"]
    assert cfg["first_attempt_recovery"]["attempted"] is True
    assert cfg["first_attempt_recovery"]["verified_after_retry"] is True
    assert cfg["first_attempt_recovery"]["reason"] == "VERIFIED_RECOVERY"
    assert "answer_revision" not in cfg


def test_when_no_additional_urls_scope_gaps_allow_one_existing_evidence_rewrite():
    cfg = {"question": "Which locations operate temporarily?",
           "today": "2026-12-29",
           "source_verification": {
               "status": "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
               "reason": "UNSUPPORTED_CLAIMS",
               "recovery_scope_review": "GAPS_FOUND",
               "remaining_scope_count": 2}}
    old = [row("WEB-1", "https://example.org/already-read")]
    called = []
    def research(*args, **kwargs):
        called.append("web")
        return {"sources": [row("WEB-2", "https://example.org/already-read")]}
    def synth(c, sources, *args, history=()):
        called.append("second_synthesis")
        c["source_verification"] = {
            "status": "MODEL_REVIEW_NO_ISSUES",
            "ai5_scope_review": "COVERED"}
        return answer("Supported locations and status."), "COMPLETE"
    result, _, used = chat._recover_initial_evidence(
        cfg, answer("Partial"), "COMPLETE", old, cfg["question"], "READ",
        {}, "key", "model", "base", [],
        researcher=research, synthesizer=synth)
    assert result["body"] == "Supported locations and status."
    assert len(used) == 1
    assert called == ["web", "second_synthesis"]
    assert cfg["first_attempt_recovery"]["added_read_sources"] == 0


def test_second_pass_unsupported_claims_cannot_replace_partial_original():
    cfg = {"question": "How do public agencies document activities?",
           "today": "2026-12-29",
           "source_verification": {
               "status": "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
               "reason": "UNSUPPORTED_CLAIMS",
               "recovery_scope_review": "GAPS_FOUND",
               "remaining_scope_count": 2}}
    old = [row("WEB-1", "https://example.org/original")]
    original = answer("Safely bounded but incomplete.")
    def research(*args, **kwargs):
        return {"sources": [row("WEB-2", "https://example.org/new")]}
    def synth(c, sources, *args, history=()):
        c["source_verification"] = {"status": "UNSUPPORTED_CLAIMS"}
        return answer("A convincing but unsupported answer."), "COMPLETE"
    result, status, src = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", old, cfg["question"], "READ", {},
        "key", "model", "base", [], researcher=research, synthesizer=synth)
    assert status == "COMPLETE"
    assert result is original
    assert src is old
    assert cfg["source_verification"]["status"] == "SOURCE_BOUNDED_PARTIAL_UNAUDITED"
    assert cfg["first_attempt_recovery"]["attempted"] is True
    assert cfg["first_attempt_recovery"]["verified_after_retry"] is False


def test_incomplete_no_reviewer_issues_does_not_trigger_unnecessary_search():
    cfg = {"question": "What locations?", "today": "2026-12-29",
           "source_verification": {
               "status": "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
               "reason": "UNSUPPORTED_CLAIMS",
               "recovery_scope_review": "COVERED",
               "remaining_scope_count": 0}}
    original = answer("A source-bounded response.")
    def forbidden(*args, **kwargs):
        raise AssertionError("No source gaps; no extra research")
    result, _, _ = chat._recover_initial_evidence(
        cfg, original, "COMPLETE",
        [row("WEB-1", "https://example.org/one")],
        cfg["question"], "READ", {}, "key", "model", "base", [],
        researcher=forbidden, synthesizer=forbidden)
    assert result is original
    assert cfg["first_attempt_recovery"]["attempted"] is False


def test_non_bawaslu_question_uses_general_public_sources_without_bawaslu_bias():
    cfg = {"question": "How do coastal stations report rainfall?",
           "today": "2026-12-29",
           "source_verification": {
               "status": "EVIDENCE_LIMITED", "reason": "UNSUPPORTED_CLAIMS"}}
    original = answer("Insufficient evidence.")
    old = [row("WEB-1", "https://example.org/initial")]
    captured = []
    def research(q, **kw):
        captured.append(q)
        return {"sources": [row("WEB-2", "https://example.org/new")]}
    def synth(c, sources, *args, history=()):
        c["source_verification"] = {"status": "MODEL_REVIEW_NO_ISSUES"}
        return answer("Read evidence supports the summary."), "COMPLETE"
    result, _, _ = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", old, cfg["question"], "READ",
        {}, "key", "model", "base", [], researcher=research, synthesizer=synth)
    assert result["body"].startswith("Read evidence")
    assert "independently credible public WWW" in captured[0]
    assert "Prioritize RELEVANT BAWASLU" not in captured[0]


def test_retry_with_same_number_of_scope_gaps_keeps_original_answer():
    cfg = {"question": "Which locations and duties?", "today": "2026-12-29",
           "source_verification": {
               "status": "SOURCE_BOUNDED_PARTIAL_UNAUDITED",
               "reason": "UNSUPPORTED_CLAIMS",
               "recovery_scope_review": "GAPS_FOUND",
               "remaining_scope_count": 2}}
    original = answer("Previously established source-bound facts.")
    old = [row("WEB-1", "https://example.org/original")]
    def research(*args, **kwargs):
        return {"sources": [row("WEB-2", "https://example.org/extra")]}
    def synth(c, sources, *args, history=()):
        c["source_verification"] = {
            "status": "MODEL_REVIEW_NO_ISSUES",
            "ai5_scope_review": "GAPS_FOUND",
            "remaining_scope_parts": ["locations", "duties"]}
        return answer("Verified but equally incomplete."), "COMPLETE"
    result, _, _ = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", old, cfg["question"], "READ",
        {}, "key", "model", "base", [], researcher=research, synthesizer=synth)
    assert result is original
    assert cfg["first_attempt_recovery"]["reason"] == "NO_COVERAGE_IMPROVEMENT"
