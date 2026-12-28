"""Independent AI6 claim-to-READ-source alignment regressions.

These synthetic fixtures never request WWW, mutate source material,
modify AI5/DANIA, publish a Docker image, or substitute a verification pass.
"""
import json

from app.ai5 import engine
from app.ai6 import verification


def source(sid, passage, **extra):
    return {"id": sid, "type": "PUBLIC_OFFICIAL", "read_status": "READ",
            "excerpt": passage, "url": "https://example.org/report/" + sid,
            "title": "Headline is not evidence", **extra}


def result(body):
    return {"title": "Summary", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-LONG", "WEB-OTHER"]}


def long_report():
    return ("A generic report introduction about monitoring. " * 39
            + "Supervisors recorded 47 regional checks during March. "
            + "Unrelated intermediate observations on procedures. " * 46
            + "Reviewers documented 83 follow-up records during August. "
            + "General background about administrative workflows. " * 45
            + "The committee recorded 19 final dispositions during December. "
            + "Further unrelated discussion about monitoring instruments. " * 20)


def test_long_report_claims_preserve_distant_supporting_passages():
    report = long_report()
    lines = [
        "Supervisors recorded 47 regional checks during March. [[WEB-LONG]]",
        "Reviewers documented 83 follow-up records during August. [[WEB-LONG]]",
        "The committee recorded 19 final dispositions during December. [[WEB-LONG]]",
    ]
    chosen = verification.claim_aligned_excerpt(
        source("WEB-LONG", report), lines)
    assert len(chosen) <= 3300
    for fact in ("47 regional checks", "83 follow-up records",
                 "19 final dispositions"):
        assert fact in chosen
    for segment in chosen.split(" […] "):
        assert segment in report


def test_unrelated_citation_lines_do_not_affect_other_source_alignment():
    report = long_report()
    lines = [
        "47 regional checks during March. [[WEB-LONG]]",
        "999 unrelated records. [[WEB-OTHER]]",
        "83 follow-up records during August. [[WEB-LONG]]",
    ]
    chosen = verification.claim_aligned_excerpt(
        source("WEB-LONG", report), lines)
    assert "47 regional checks" in chosen
    assert "83 follow-up records" in chosen
    assert "999 unrelated records" not in chosen


def test_mixed_public_and_unread_citations_fail_closed():
    public = source("WEB-LONG", "Public report with readable evidence. " * 7)
    private = source("WEB-OTHER", "Confidential draft is not public. " * 7,
                     type="PRIVATE_INTERNAL")
    checked = verification.review(result(
        "Evidence from these sources. [[WEB-LONG]][[WEB-OTHER]]"),
        [public, private], "Explain the evidence", "key", "model", "https://mock.invalid")
    assert checked["status"] == "NO_READABLE_CITED_SOURCE"
    assert checked["unread_cited_source_count"] == 1


def test_duplicate_only_source_cannot_be_independently_audited():
    duplicate = source("WEB-LONG", "Same public report text. " * 12,
                       duplicate_of="WEB-OLD")
    checked = verification.review(result(
        "Recorded monitoring observations. [[WEB-LONG]]"),
        [duplicate], "What was observed?", "key", "model", "https://mock.invalid")
    assert checked["status"] == "NO_READABLE_CITED_SOURCE"


def test_many_claims_to_one_long_source_get_full_balanced_batches(monkeypatch):
    original = verification.review
    sizes = []
    def count_batches(candidate, sources, *args):
        n = len(verification.claims_to_check(candidate))
        if n <= 4:
            sizes.append(n)
            return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": [],
                    "examined_claims": n}
        return original(candidate, sources, *args)
    monkeypatch.setattr(verification, "review", count_batches)
    value = result("\n".join(
        "Observation %d was documented. [[WEB-LONG]]" % number
        for number in range(1, 10)))
    reviewed = count_batches(value, [source("WEB-LONG", long_report())],
                             "Explain observations", "key", "model",
                             "https://mock.invalid")
    assert reviewed["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert reviewed["examined_claims"] == 9
    assert reviewed["reviewed_batches"] == 3
    assert sizes == [4, 4, 1]


def test_claim_indices_link_to_exact_cited_source(monkeypatch):
    captured = {}
    class FakeResponse:
        status_code = 200
        def json(self):
            return {"status": "completed"}
    class FakeClient:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return None
        def post(self, url, json=None, headers=None):
            captured["request"] = json
            return FakeResponse()
    monkeypatch.setattr(verification.httpx, "Client", FakeClient)
    monkeypatch.setattr(engine, "_text",
                        lambda _: json.dumps({"issues": []}))
    a = source("WEB-LONG", "The report documents 47 checks in March. " * 7)
    b = source("WEB-OTHER", "The second report covers 83 assessments. " * 7)
    reviewed = verification.review(result(
        "47 checks in March. [[WEB-LONG]]\n"
        "83 assessments in the second report. [[WEB-OTHER]]"),
        [a, b], "What are the observations?", "key", "model",
        "https://mock.invalid")
    assert reviewed["status"] == "MODEL_REVIEW_NO_ISSUES"
    items = json.loads(captured["request"]["input"][1]["content"])
    by_id = {item["id"]: item for item in items["source_passages"]}
    assert by_id["WEB-LONG"]["cited_line_indices"] == [0]
    assert by_id["WEB-OTHER"]["cited_line_indices"] == [1]
    assert by_id["WEB-LONG"]["read_excerpt"] in a["excerpt"]
    assert by_id["WEB-OTHER"]["read_excerpt"] in b["excerpt"]


def test_approved_primary_law_excerpt_exception_is_unchanged():
    from app.ai6 import law_sources
    allowlisted_url = next(iter(law_sources.PRIMARY_PDF_URLS))
    legal = source(
        "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-15-17",
        "Official enacted legal provision. " * 180,
        document_type="PDF_VERIFIED_PLENARY_ARTICLE_PAGES")
    legal["url"] = allowlisted_url
    assert verification.claim_aligned_excerpt(
        legal, ["Legal article [[WEB-AI6-PERBAWASLU-7-2022-ARTICLES-15-17]]"]
    ) == legal["excerpt"][:12000]
