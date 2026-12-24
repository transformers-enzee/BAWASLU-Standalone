"""AI6 Stage B source audit and controlled correction, no real model calls."""
import json

import httpx

from app.ai5 import engine
from app.ai6 import presentation, verification
from app.ai6.reasoning import synthesize


def page(sid="WEB-YES"):
    return {"id": sid, "type": "PUBLIC_OFFICIAL", "read_status": "READ",
            "title": "Official Bawaslu reference",
            "url": "https://bawaslu.go.id/example",
            "excerpt": ("Bawaslu supervises election stages and receives reports "
                        "of alleged election violations. The source does not "
                        "say that Bawaslu makes criminal convictions.")}


def answer(body):
    return {"title": "Election supervision", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-YES"]}


def cfg():
    return {"question": "Explain Bawaslu election supervision and its powers.",
            "today": "2026-12-23", "mode": "GENERAL_RESEARCH",
            "action_mode": "OPERATIONAL", "source_mode": "WEB_ONLY",
            "recent": False, "source_support_audit_required": True}


def fake_client(monkeypatch, answers):
    posts = []

    class Response:
        status_code = 200

        def __init__(self, raw):
            self.raw = raw

        def json(self):
            return {"raw": self.raw}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            posts.append(json)
            return Response(answers.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    return posts


def test_source_audit_uses_actual_excerpt_not_url_only(monkeypatch):
    captured = {}

    class Response:
        status_code = 200

        def json(self):
            return {"raw": {"issues": [{"line_index": 0,
                                       "statement": "Bawaslu convicts people",
                                       "reason": "The read excerpt only says reports."}]}}

    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def post(self, url, json, headers):
            captured["payload"] = json
            return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    result = verification.review(
        answer("Bawaslu convicts people. [[WEB-YES]]"), [page()],
        "Explain Bawaslu powers", "fixture-key", "fixture-model",
        "https://example.invalid/v1")
    assert result["status"] == "UNSUPPORTED_CLAIMS"
    data = json.loads(captured["payload"]["input"][1]["content"])
    assert "Bawaslu supervises election stages" in data["source_passages"][0]["read_excerpt"]
    assert data["source_passages"][0]["id"] == "WEB-YES"
    assert data["cited_answer_lines"][0]["line_index"] == 0
    assert "https://bawaslu.go.id" not in json.dumps(data)


def test_uncited_and_unread_answers_not_marked_verified():
    uncited = verification.review(answer("A statement without sources."),
                                  [page()], "Explain powers", "fixture-key",
                                  "fixture-model", "https://example.invalid/v1")
    assert uncited["status"] == "NO_CITED_CLAIMS"
    unread = verification.review(
        answer("Statement. [[WEB-YES]]"),
        [{**page(), "read_status": "SNIPPET_ONLY"}],
        "Explain powers", "fixture-key", "fixture-model",
        "https://example.invalid/v1")
    assert unread["status"] == "NO_READABLE_CITED_SOURCE"


def test_unsupported_claim_gets_one_grounded_rewrite(monkeypatch):
    bad = answer("Bawaslu independently convicts suspects. [[WEB-YES]]")
    corrected = answer("Bawaslu receives reports about alleged violations. [[WEB-YES]]")
    posts = fake_client(monkeypatch, [bad, corrected])
    calls = []

    def reviewer(ans, sources, question, key, model, base):
        calls.append(ans["body"])
        if len(calls) == 1:
            return {"status": "UNSUPPORTED_CLAIMS",
                    "issues": [{"line_index": 0,
                                "statement": "Bawaslu independently convicts suspects",
                                "reason": "Not supported by cited passage."}]}
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "receives reports" in result["body"]
    assert len(posts) == 2 and len(calls) == 2
    assert options["source_verification"]["correction_attempted"] is True
    correction = json.loads(posts[1]["input"][1]["content"])
    assert correction["independent_source_audit"]["issues"]
    assert "source" in correction["correction_instruction"].lower()


def test_unverified_answer_is_not_exposed_and_turn_can_continue(monkeypatch):
    bad = answer("Bawaslu independently convicts suspects. [[WEB-YES]]")
    fake_client(monkeypatch, [bad, bad])
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "UNSUPPORTED_CLAIMS", "issues": [
            {"line_index": 0, "statement": "Bawaslu independently convicts suspects",
             "reason": "Not in cited passage"}]})
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "independently convicts" not in result["body"]
    assert result["source_ids"] == []
    assert options["source_verification"]["status"] == "EVIDENCE_LIMITED"


def test_audit_unavailable_is_not_mislabeled_as_verified(monkeypatch):
    posts = fake_client(monkeypatch, [
        answer("Bawaslu receives reports. [[WEB-YES]]")])
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE" and result["body"]
    assert options["source_verification"]["status"] == "AUDIT_UNAVAILABLE"
    assert len(posts) == 1



def test_precise_second_audit_removes_only_unsupported_cited_line(monkeypatch):
    disputed = "Bawaslu independently convicts people. [[WEB-YES]]"
    supported = ("For public information monitoring, Bawaslu receives reports "
                 "of alleged election violations and officers can review "
                 "their supporting evidence before any official decision. "
                 "[[WEB-YES]]")
    mixed = answer(disputed + "\n" + supported)
    fake_client(monkeypatch, [mixed, mixed])
    reviews = []
    def reviewer(*args):
        reviews.append(args[0]["body"])
        if len(reviews) == 3:
            return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
        return {"status": "UNSUPPORTED_CLAIMS", "issues": [{
            "line_index": 0, "statement": disputed,
            "reason": "The source does not support convictions"}],
            "total_cited_claims": 2}
    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    response, status = synthesize(options, [page()],
                                  "READ_SOURCES_AVAILABLE", {}, "offline-key",
                                  "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "independently convicts" not in response["body"]
    assert supported in response["body"]
    assert response["source_ids"] == ["WEB-YES"]
    assert options["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"
    assert options["source_verification"]["removed_cited_sections"] == 1
    assert options["source_verification"]["post_prune_review"] == "MODEL_REVIEW_NO_ISSUES"
    assert len(reviews) == 3
    assert "**Source note:**" in response["body"]
    assert "1 unsupported cited section(s)" not in response["body"]


def test_review_rejects_unlocatable_issue_index(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return {"raw": {"issues": [{
                "line_index": 999, "statement": "Something unsupported",
                "reason": "Incorrect"}]}}

    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def post(self, *args, **kwargs): return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    outcome = verification.review(
        answer("Unverified statement. [[WEB-YES]]"), [page()],
        "Explain Bawaslu", "offline-key", "offline-model",
        "https://example.invalid/v1")
    assert outcome["status"] == "AUDIT_UNAVAILABLE"


def test_claim_aligned_audit_reads_relevant_late_passage():
    row = {**page(), "excerpt": (
        "Introduction to public monitoring. " + ("Other background. " * 300)
        + "Election officers receive reports and verify evidence before decisions.")}
    selected = verification.claim_aligned_excerpt(
        row, ["Election officers receive reports and verify evidence. [[WEB-YES]]"])
    assert "verify evidence" in selected
    assert len(selected) <= 3300



def test_qa3_recovery_repairs_gaps_without_losing_technical_depth(monkeypatch):
    disputed = ("Bawaslu deployed a system with confirmed 99% accuracy. "
                "[[WEB-YES]]")
    explanation = (
        "The system should produce a reason for review, such as repeated "
        "wording, a fabricated voting-date claim, or unusual posting "
        "patterns. Human officers would check context before drawing "
        "any legal conclusion."
    )
    body = (
        "AI could support early warning and review. [[WEB-YES]]\n\n"
        "### 1. Finding potentially relevant content\n\n"
        "Bawaslu may examine alleged violations and reports. [[WEB-YES]]\n\n"
        "### 2. Detecting possible risk patterns\n\n"
        + disputed + "\n\n" + explanation + "\n\n"
        "### 3. Managing evidence\n\n"
        "An officer should preserve links and supporting records."
    )
    fake_client(monkeypatch, [answer(body), answer(body)])
    reviews = []

    def reviewer(candidate, *args):
        reviews.append(candidate["body"])
        if len(reviews) == 3:
            return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
        return {"status": "UNSUPPORTED_CLAIMS", "issues": [{
            "line_index": 2, "statement": disputed,
            "reason": "No verified source demonstrates that accuracy."
        }]}

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    options["question"] = (
        "Can you explain further how artificial intelligence can improve "
        "detection of election violations on social media?")
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE",
                                {}, "offline-key", "offline-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "99%" not in result["body"]
    assert "### 2. Detecting possible risk patterns\n\n" + explanation in result["body"]
    assert "\n\n\n" not in result["body"]
    assert "### 3. Managing evidence" in result["body"]
    assert "[[WEB-YES]]" in result["body"]
    assert len(reviews) == 3
    assert options["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"
    assert "1 unsupported cited section(s)" not in result["body"]


def test_post_prune_audit_failure_exposes_only_safe_limited_reply(monkeypatch):
    disputed = "Bawaslu independently convicts offenders. [[WEB-YES]]"
    safe = ("Bawaslu receives reports and officers can examine allegations. "
            "[[WEB-YES]]")
    fake_client(monkeypatch, [answer(disputed + "\n\n" + safe)] * 2)
    reviews = []

    def reviewer(candidate, *args):
        reviews.append(candidate["body"])
        if len(reviews) == 3:
            return {"status": "AUDIT_UNAVAILABLE", "issues": []}
        return {"status": "UNSUPPORTED_CLAIMS", "issues": [
            {"line_index": 0, "statement": disputed,
             "reason": "The cited document does not establish convictions."}]}

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    result, status = synthesize(options, [page()], "READ_SOURCES_AVAILABLE",
                                {}, "offline-key", "offline-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "independently convicts" not in result["body"]
    assert result["source_ids"] == []
    assert options["source_verification"]["status"] == "EVIDENCE_LIMITED"
    assert len(reviews) == 3


def test_qa03_integrated_pruned_example_marks_partial_without_inventing(monkeypatch):
    unsupported = "2. Bawaslu automatically convicts a suspect. [[WEB-YES]]"
    body = (
        "### Practical example: hypothetical election report\n\n"
        "1. Bawaslu receives a report of an alleged violation. [[WEB-YES]]\n"
        + unsupported + "\n"
        "3. Bawaslu examines the reported allegation. [[WEB-YES]]"
    )
    fake_client(monkeypatch, [answer(body), answer(body)])
    reviews = []

    def reviewer(candidate, *args):
        reviews.append(candidate["body"])
        if len(reviews) == 3:
            return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
        return {
            "status": "UNSUPPORTED_CLAIMS",
            "issues": [{
                "line_index": 1,
                "statement": unsupported,
                "reason": "The public source does not support criminal conviction."
            }]
        }

    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    options["question"] = (
        "How does Bawaslu handle an alleged election violation "
        "from the initial report until the final decision? "
        "Include a practical example."
    )
    result, status = synthesize(
        options, [page()], "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1"
    )
    assert status == "COMPLETE"
    assert "automatically convicts" not in result["body"]
    assert "**Illustration limitation:**" in result["body"]
    assert "1. Bawaslu receives" in result["body"]
    assert "2. Bawaslu examines" in result["body"]
    assert result["body"].count("[[WEB-YES]]") == 2
    assert result["source_ids"] == ["WEB-YES"]
    assert options["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"
    assert len(reviews) == 3



# QA04B / QA05B: source-correction must repair evidence, not just hide warnings.

def test_qa05b_model_invented_citation_is_rewritten_before_support_audit(
        monkeypatch):
    invented = (
        "Bawaslu decides a criminal conviction. [[WEB-NONEXISTENT-ID]]")
    valid = (
        "Bawaslu receives alleged election violation reports and may "
        "examine the evidence before any official determination. [[WEB-YES]]")
    first = answer(valid + "\n\n" + invented)
    corrected = answer(
        "Bawaslu receives reports of alleged violations and reviews "
        "evidence before a determination. [[WEB-YES]]")
    posts = fake_client(monkeypatch, [first, corrected])
    examined = []

    def reviewer(candidate, *args):
        examined.append(candidate["body"])
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}

    monkeypatch.setattr(verification, "review", reviewer)
    config = cfg()
    config["question"] = (
        "Apa dasar hukumnya dan siapa yang memutuskan penghentian tersebut?")
    result, status = synthesize(
        config, [page()], "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert result["body"] == corrected["body"]
    assert "unverified citation removed" not in str(result)
    assert "conviction" not in result["body"]
    assert len(posts) == 2
    # The contaminated first draft is never treated as independently audited.
    assert examined == [corrected["body"]]
    assert config["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert config["source_verification"]["correction_attempted"] is True


def test_qa05b_repeated_invalid_citation_removes_entire_unsafe_line(
        monkeypatch):
    supported = (
        "Bawaslu supervises election stages and receives reports of "
        "alleged election violations. Officers review these reports as "
        "part of the official supervisory process. [[WEB-YES]]")
    false_claim = (
        "Bawaslu directly convicts a reported individual of a crime. "
        "[[WEB-UNREAD-INVENTED]]")
    contaminated = answer(supported + "\n\n" + false_claim)
    posts = fake_client(monkeypatch, [contaminated, contaminated])
    examined = []

    def reviewer(candidate, *args):
        examined.append(candidate["body"])
        assert "directly convicts" not in candidate["body"]
        assert "unverified citation removed" not in candidate["body"]
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}

    monkeypatch.setattr(verification, "review", reviewer)
    config = cfg()
    result, status = synthesize(
        config, [page()], "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert supported in result["body"]
    assert "directly convicts" not in result["body"]
    assert "unverified citation removed" not in str(result)
    assert config["source_verification"]["status"] == "PARTIAL_SOURCED_ANSWER"
    assert config["source_verification"]["removed_cited_sections"] == 1
    assert config["source_verification"]["post_prune_review"] == "MODEL_REVIEW_NO_ISSUES"
    assert len(posts) == 2
    assert examined == [supported]


def test_qa05b_invalid_citation_with_no_surviving_evidence_fails_closed(
        monkeypatch):
    invented = answer(
        "Bawaslu directly convicts a suspect. [[WEB-MADE-UP-LAW]]")
    posts = fake_client(monkeypatch, [invented, invented])
    config = cfg()
    result, status = synthesize(
        config, [page()], "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "directly convicts" not in result["body"]
    assert "unverified citation removed" not in str(result)
    assert config["source_verification"]["status"] != "MODEL_REVIEW_NO_ISSUES"
    assert len(posts) == 2


def test_qa05b_invalid_citations_in_tables_and_drafts_not_accepted():
    contaminated = answer(
        "A well-evidenced explanation of Bawaslu's public role. [[WEB-YES]]")
    contaminated["draft"] = (
        "A claimed legal verdict. [[WEB-MADE-UP-LAW]]")
    assert verification.has_invalid_citation_marker({
        **contaminated,
        "draft": "A claimed legal verdict. [unverified citation removed]"})
    sanitized = {
        **contaminated,
        "draft": "A claimed legal verdict. [unverified citation removed]"}
    assert verification.invalid_citation_report(sanitized)["status"] == (
        "INVALID_CITATION_REFERENCE")
    sanitized["table"] = {
        "title": "Other proceedings", "columns": ["Claim"],
        "rows": [["Invented verdict [unverified citation removed]"]]}
    pruned = verification.prune_invalid_citation_lines(sanitized)
    assert pruned is not None
    answer_out, removed = pruned
    assert removed == 2
    assert not verification.has_invalid_citation_marker(answer_out)
    assert "[[WEB-YES]]" in answer_out["body"]


def test_qa04b_primary_pdf_citation_audit_keeps_all_bounded_provisions():
    from app.ai6 import law_sources
    legal_text = (
        "Pasal 36\n" + ("Kajian hasil pemeriksaan, bukti, dan analisis. " * 95)
        + "\nPasal 37\n" + ("Kategori hasil kajian. " * 95)
        + "\nPasal 48\n" + ("Penghentian diputuskan melalui pleno. " * 45)
        + "\nPasal 49\nRekomendasi kepada instansi lain melalui pleno.")
    assert 3300 < len(legal_text) < 12000
    official = {
        "id": law_sources.FOLLOWUP_SOURCE_ID,
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "url": law_sources.JDIH_PDF,
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "excerpt": legal_text,
    }
    line = "Pasal 49 mengatur rekomendasi. [[" + official["id"] + "]]"
    selected = verification.claim_aligned_excerpt(official, [line])
    assert selected == legal_text
    assert "Pasal 49" in selected
    generic = {**official, "id": "WEB-GENERIC-HTML",
               "document_type": "HTML"}
    assert len(verification.claim_aligned_excerpt(generic, [line])) <= 3300
    unverified = {**official, "read_status": "SNIPPET_ONLY"}
    assert len(verification.claim_aligned_excerpt(unverified, [line])) <= 3300


def test_qa04b_source_anchored_repair_before_partial_warning(monkeypatch):
    from app.ai6 import law_sources
    early = {
        "id": law_sources.SOURCE_ID,
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "url": law_sources.OFFICIAL_PDF,
        "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
        "title": "Perbawaslu 7/2022 Pasal 15-17",
        "excerpt": (
            "Pasal 15 kajian awal memeriksa syarat formal dan materiil. "
            "Pasal 16 hasil kajian awal diputuskan melalui rapat pleno. "
            "Pasal 17 laporan yang memenuhi syarat diregistrasi."),
    }
    late = {
        "id": law_sources.FOLLOWUP_SOURCE_ID,
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "url": law_sources.JDIH_PDF,
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "title": "Perbawaslu 7/2022 Pasal 36 37 48 49",
        "excerpt": (
            "Pasal 36 kajian hasil pemeriksaan diputuskan rapat pleno. "
            "Pasal 37 mengatur kategori hasil. Pasal 48 penghentian "
            "laporan yang tidak terbukti diputuskan dalam rapat pleno. "
            "Pasal 49 rekomendasi pelanggaran hukum lain ditetapkan "
            "melalui rapat pleno."),
    }
    bad = answer(
        "Bawaslu RI automatically convicts alleged offenders. [["
        + early["id"] + "]]")
    good = answer(
        "Pada tahap awal, kajian awal dinilai dalam rapat pleno "
        "sebelum registrasi. [[" + early["id"] + "]]\n\n"
        "Setelah pemeriksaan, kajian diputuskan dalam rapat pleno. "
        "Hasil kajian dapat mencakup penghentian karena tidak terbukti, "
        "yang diputuskan melalui rapat pleno yang berwenang. "
        "[[" + late["id"] + "]]")
    assert presentation.plenary_comparison_missing_parts(good) == []
    posts = fake_client(monkeypatch, [bad, bad, good])
    audits = []

    def reviewer(candidate, *args):
        audits.append(candidate["body"])
        if len(audits) < 3:
            return {"status": "UNSUPPORTED_CLAIMS", "issues": [{
                "line_index": 0, "statement": "invented conviction",
                "reason": "No cited provision supports conviction"}]}
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}

    monkeypatch.setattr(verification, "review", reviewer)
    config = cfg()
    config["question"] = (
        "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat "
        "pleno hasil kajian awal dan rapat pleno hasil pemeriksaan? "
        "Jelaskan fungsi, waktu pelaksanaan, dan hasil masing-masing tahap "
        "berdasarkan Perbawaslu Nomor 7 Tahun 2022.")
    config["qa04_plenary_comparison"] = True
    result, status = synthesize(
        config, [early, late], "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(posts) == 3
    assert len(audits) == 3
    assert "###" not in result["body"] or "Catatan sumber" not in result["body"]
    assert "Catatan sumber" not in result["body"]
    assert "convicts" not in result["body"]
    assert "registrasi" in result["body"]
    assert config["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert config["source_verification"]["source_anchored_rewrite"] is True
    assert config["source_verification"]["correction_attempted"] is True



def test_qa04b_content_gate_rejects_timing_only_in_heading():
    from app.ai6 import presentation, law_sources
    early = "[[" + law_sources.SOURCE_ID + "]]"
    later = "[[" + law_sources.FOLLOWUP_SOURCE_ID + "]]"
    answer_text = {
        "body": (
            "### 1. Pleno kajian awal\n\n"
            "Hasil kajian awal menentukan registrasi. "
            "Pleno awal diputuskan sebelum registrasi. " + early + "\n\n"
            "### 2. Pleno kajian dugaan pelanggaran setelah pemeriksaan\n\n"
            "Kajian ini memuat bukti dan kesimpulan. Hasil kajian "
            "dapat berupa penghentian atau rekomendasi. " + later)
    }
    gaps = presentation.plenary_comparison_missing_parts(answer_text)
    assert "later_relative_timing" in gaps
    corrected = {
        "body": answer_text["body"] +
                "\n\nRapat pleno kedua dilaksanakan setelah pemeriksaan "
                "dan klarifikasi selesai. " + later
    }
    assert presentation.plenary_comparison_missing_parts(corrected) == []


def test_qa04b_both_verified_ids_needed_to_accept_complete_comparison():
    from app.ai6 import presentation, law_sources
    early = "[[" + law_sources.SOURCE_ID + "]]"
    late = "[[" + law_sources.FOLLOWUP_SOURCE_ID + "]]"
    body = (
        "Hasil kajian awal diputuskan pleno sebelum registrasi. " + early
        + "\n\nSetelah pemeriksaan, kajian dugaan pelanggaran dibahas "
        "dalam pleno dan hasil kajian dapat berupa penghentian. " + late)
    assert presentation.plenary_comparison_missing_parts({"body": body}) == []
    gaps = presentation.plenary_comparison_missing_parts({
        "body": body.replace(late, early)})
    assert "cited_later_plenary" in gaps


def test_qa04b_complete_sources_but_one_stage_triggers_grounded_rewrite(
        monkeypatch):
    from app.ai6 import law_sources, presentation
    early = {
        "id": law_sources.SOURCE_ID, "type": "PUBLIC_OFFICIAL",
        "read_status": "READ", "url": law_sources.OFFICIAL_PDF,
        "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
        "excerpt": "Pasal 15 kajian awal. Pasal 16 pleno. Pasal 17 registrasi."}
    late = {
        "id": law_sources.FOLLOWUP_SOURCE_ID, "type": "PUBLIC_OFFICIAL",
        "read_status": "READ", "url": law_sources.JDIH_PDF,
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "excerpt": "Pasal 36 kajian dan pleno. Pasal 37 hasil kajian. "
                   "Pasal 48 penghentian; Pasal 49 rekomendasi."}
    abbreviated = answer(
        "Hasil kajian awal diputuskan melalui pleno sebelum registrasi. "
        "[[" + early["id"] + "]]")
    completed = answer(
        "Hasil kajian awal diputuskan dalam pleno sebelum registrasi. "
        "[[" + early["id"] + "]]\n\n"
        "Setelah pemeriksaan, pleno kajian dugaan pelanggaran "
        "menetapkan hasil kajian dan kemungkinan penghentian. "
        "[[" + late["id"] + "]]")
    requests = fake_client(monkeypatch, [abbreviated, completed])
    audits = []
    def reviewer(candidate, *args):
        audits.append(candidate["body"])
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", reviewer)
    options = cfg()
    options["question"] = (
        "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno "
        "hasil kajian awal dan rapat pleno hasil pemeriksaan? Jelaskan "
        "fungsi, waktu pelaksanaan, dan hasil masing-masing tahap "
        "berdasarkan Perbawaslu Nomor 7 Tahun 2022.")
    options["qa04_plenary_comparison"] = True
    result, status = synthesize(
        options, [early, late], "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert result["body"] == completed["body"]
    assert presentation.plenary_comparison_missing_parts(result) == []
    assert options["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert options["source_verification"]["correction_attempted"] is True
    assert len(requests) == 2
    assert len(audits) == 2


def test_qa04b_missing_stage_after_rewrites_fails_closed(monkeypatch):
    from app.ai6 import law_sources
    early = {
        "id": law_sources.SOURCE_ID, "type": "PUBLIC_OFFICIAL",
        "read_status": "READ", "url": law_sources.OFFICIAL_PDF,
        "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
        "excerpt": "Pasal 15 kajian awal. Pasal 16 pleno. Pasal 17 registrasi."}
    late = {
        "id": law_sources.FOLLOWUP_SOURCE_ID, "type": "PUBLIC_OFFICIAL",
        "read_status": "READ", "url": law_sources.JDIH_PDF,
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "excerpt": "Pasal 36 kajian dan pleno. Pasal 37 hasil kajian. "
                   "Pasal 48 penghentian; Pasal 49 rekomendasi."}
    abbreviated = answer(
        "Hasil kajian awal diputuskan pleno sebelum registrasi. "
        "[[" + early["id"] + "]]")
    calls = fake_client(monkeypatch, [abbreviated] * 3)
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    options = cfg()
    options["question"] = (
        "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno "
        "hasil kajian awal dan rapat pleno hasil pemeriksaan berdasarkan "
        "Perbawaslu Nomor 7 Tahun 2022?")
    options["qa04_plenary_comparison"] = True
    result, status = synthesize(
        options, [early, late], "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "Hasil kajian awal diputuskan" not in result["body"]
    assert options["source_verification"]["status"] == "EVIDENCE_LIMITED"
    assert len(calls) == 3
