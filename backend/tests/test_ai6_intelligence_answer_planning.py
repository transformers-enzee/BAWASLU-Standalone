"""AI6 evidence-led explanations: model-free general regression, strict audit.

These tests exercise subject-neutral public evidence selection, cross-language
questions, direct explanations, and failure-safe re-audits. They intentionally
do not change AI5, DANIA, the frozen brain, or retrieval permissions.
"""
import copy

import pytest

from app.ai6 import ai5_replica, evidence_guidance, verification


Q_TECH = ("How does Bawaslu use technology to detect and prevent election "
          "violations in Indonesia? Explain with real examples and reliable "
          "sources.")
Q_LIMITS = ("What are the main limitations of these technologies, and how "
            "can Bawaslu improve them?")
Q_SCIENCE = ("How does satellite technology help scientists monitor "
             "coastal flooding, and what are its limitations?")


def row(sid, text, *, kind="PUBLIC_OFFICIAL", read="READ",
        index=1, duplicate=None):
    return {
        "id": sid,
        "type": kind, "read_status": read,
        "title": "Research document " + sid,
        "url": "https://www.bawaslu.go.id/report/" + str(index),
        "excerpt": text,
        "duplicate_of": duplicate,
    }


def sources():
    return [
        row("WEB-SYSTEM-01", (
            "Bawaslu menggunakan teknologi Siwaslu dan sistem pelaporan "
            "digital untuk mendukung pemantauan pemilu. Petugas mencatat "
            "hasil pengawasan dan memeriksa laporan yang diterima."
        ), index=1),
        row("WEB-REPORT-02", (
            "Bawaslu menghadirkan aplikasi SigapLapor bagi masyarakat "
            "untuk melaporkan dugaan pelanggaran pemilu secara digital. "
            "Laporan akan ditelaah oleh petugas berdasarkan bukti yang ada."
        ), index=2),
        row("WEB-CYBER-03", (
            "Bawaslu menggunakan pengawasan siber untuk memantau konten "
            "pelanggaran pemilu pada media sosial. Temuan awal perlu "
            "diperiksa lebih lanjut oleh pengawas."
        ), index=3),
        row("WEB-LIMITS-04", (
            "Bawaslu mengakui adanya kendala jaringan dan keterbatasan "
            "infrastruktur digital dalam kegiatan pengawasan. "
            "Perbaikan kualitas data dan dukungan teknis menjadi prioritas."
        ), index=4),
        row("WEB-IMPROVE-05", (
            "Bawaslu melakukan pengembangan aplikasi dan evaluasi sistem "
            "untuk meningkatkan kualitas laporan pemilu dan pengawasan "
            "digital. Pelatihan operator membantu memperbaiki proses kerja."
        ), index=5),
        row("WEB-PRIVACY-06", (
            "Bawaslu memperkuat keamanan data pribadi dan sistem digital "
            "melalui pelatihan serta pengawasan keamanan informasi. "
            "Perlindungan data menjadi bagian dari mitigasi risiko."
        ), index=6),
    ]


def config(question=Q_TECH):
    return {
        "question": question, "today": "2026-12-28",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "recent": False,
        "source_support_audit_required": True
    }


def answer(body):
    return {
        "title": "Evidence-backed explanation", "body": body,
        "draft": "", "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": ["WEB-SYSTEM-01", "WEB-REPORT-02", "WEB-CYBER-03"],
    }


def substantive_answer():
    return answer(
        "Bawaslu's Siwaslu and digital reporting systems support "
        "election monitoring; human officers review the reports. "
        "[[WEB-SYSTEM-01]]\n\n"
        "SigapLapor gives the public a digital channel to report suspected "
        "election violations. Those reports remain allegations until "
        "their evidence has been assessed. [[WEB-REPORT-02]]\n\n"
        "The cyber-monitoring team can flag potentially relevant election "
        "content, while supervisors still examine whether the material "
        "supports a particular finding. [[WEB-CYBER-03]]\n\n"
        "**Practical implication:** These are mechanisms for collecting and "
        "reviewing information. The cited documents do not establish a "
        "measured improvement in legal outcomes."
    )


@pytest.mark.parametrize("question,expected", [
    (Q_TECH, ["WEB-SYSTEM-01", "WEB-REPORT-02"]),
    (Q_LIMITS, ["WEB-LIMITS-04", "WEB-IMPROVE-05"]),
    ("Bagaimana Bawaslu menggunakan teknologi digital dalam "
     "pemantauan pemilu?", ["WEB-SYSTEM-01"]),
    ("Apakah kekangan teknologi tersebut dan cara penambahbaikan?",
     ["WEB-LIMITS-04", "WEB-IMPROVE-05"]),
])
def test_evidence_focus_uses_question_specific_read_passages(question, expected):
    focused = evidence_guidance.focus(question, sources())
    assert focused
    ids = {x["id"] for x in focused}
    for sid in expected:
        assert sid in ids
    for item in focused:
        original = next(row for row in sources() if row["id"] == item["id"])
        assert item["read_excerpt"] in original["excerpt"]
        assert item["source_role"] == "READ_PUBLIC_PASSAGE_NOT_A_VERIFICATION"
    plan = evidence_guidance.answer_plan(question, focused)
    assert plan["status"] == "GUIDANCE_NOT_INDEPENDENT_EVIDENCE"
    assert "do not dump quotations" in plan["goal"]


def test_evidence_focus_not_hardcoded_to_bawaslu_or_elections():
    pages = [
        row("WEB-SCIENCE-01", "Satellite technology is used by scientists "
            "to monitor coastal flooding over large areas. Data from "
            "satellite images support repeated coastal observations.", index=7),
        row("WEB-SCIENCE-02", "Coastal flooding can be hard to monitor "
            "because clouds limit optical satellite imagery. Additional "
            "sensors can improve coverage.", index=8),
    ]
    focus = evidence_guidance.focus(Q_SCIENCE, pages)
    assert {x["id"] for x in focus} == {"WEB-SCIENCE-01", "WEB-SCIENCE-02"}


def test_non_read_private_duplicate_and_title_only_rows_are_never_evidence():
    valid = sources()[0]
    fake = [
        row("WEB-NO-01", valid["excerpt"], read="SNIPPET_ONLY", index=7),
        row("WEB-NO-02", valid["excerpt"], kind="SAVED_INTERNAL", index=8),
        row("WEB-NO-03", valid["excerpt"], read="INACCESSIBLE", index=9),
        row("WEB-NO-04", "Search result headline, no content.", index=10),
        row("WEB-NO-05", valid["excerpt"], index=11, duplicate="WEB-SYSTEM-01"),
    ]
    selected = evidence_guidance.focus(Q_TECH, [valid] + fake)
    assert {x["id"] for x in selected} == {"WEB-SYSTEM-01"}


def test_initial_synthesis_receives_read_passages_and_explanatory_contract(
        monkeypatch):
    captured = []
    def generate(context, *args):
        captured.append(copy.deepcopy(context))
        return substantive_answer(), "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = config()
    result, status = ai5_replica.synthesize(
        cfg, sources(), "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://mock.invalid")
    assert status == "COMPLETE"
    assert "SigapLapor" in result["body"]
    assert len(captured) == 1
    packet = captured[0]
    assert len(packet["read_passage_focus_not_independent_evidence"]) >= 3
    assert packet["source_grounded_answer_plan"]
    assert "lead" in " ".join(
        packet["source_grounded_answer_plan"]["composition"]).lower()


def test_two_failed_drafts_rebuilds_intelligent_answer_with_new_evidence(
        monkeypatch):
    fake = answer(
        "Bawaslu automatically convicts everyone reported online. "
        "[[WEB-SYSTEM-01]]")
    generated = [fake, fake, substantive_answer()]
    recorded = []
    monkeypatch.setattr(
        ai5_replica, "_generate_request",
        lambda context, *args: (
            recorded.append(copy.deepcopy(context)) or generated.pop(0),
            "COMPLETE"
        ))
    def review(candidate, *_args):
        if "automatically convicts" in candidate["body"]:
            return {"status": "UNSUPPORTED_CLAIMS", "issues": [{
                "line_index": 0,
                "statement": "Automatic conviction",
                "reason": "No cited law supports it."
            }]}
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", review)
    cfg = config()
    final, status = ai5_replica.synthesize(
        cfg, sources(), "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://mock.invalid")
    assert status == "COMPLETE"
    assert len(recorded) == 3
    assert "SigapLapor" in final["body"]
    assert "automatically convicts" not in str(final)
    assert "Direct evidence from readable public sources" not in str(final)
    assert cfg["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert cfg["source_verification"]["evidence_first_rebuild"] is True
    assert recorded[2]["prior_failed_drafts_not_evidence"] is True
    assert recorded[2]["attempt_reason"] == "EVIDENCE_FIRST_CLAIM_SUPPORT_RECOVERY"


def test_model_source_rebuild_failure_never_bypasses_independent_audit(
        monkeypatch):
    fake = answer(
        "Bawaslu automatically convicts everyone reported online. "
        "[[WEB-SYSTEM-01]]")
    attempts = []
    def gen(*args):
        attempts.append(True)
        return fake, "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", gen)
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "UNSUPPORTED_CLAIMS", "issues": [{
            "line_index": 0, "statement": "Unsupported conviction",
            "reason": "No supporting passage."
        }]})
    cfg = config()
    final, status = ai5_replica.synthesize(
        cfg, sources(), "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://mock.invalid")
    # Phase 4.4 adds one final evidence-constrained explanation attempt.
    # All four model drafts must still fail the SAME independent audit;
    # no unsupported content is allowed through to the user.
    assert len(attempts) == 4
    assert status == "COMPLETE"
    assert "automatically convicts" not in str(final)
    assert cfg["source_verification"]["status"] != "MODEL_REVIEW_NO_ISSUES"
    assert cfg["source_verification"]["independently_model_verified"] is False
    assert cfg["explanatory_recovery"]["attempted"] is True
    assert cfg["explanatory_recovery"]["audit_status"] == "UNSUPPORTED_CLAIMS"


def test_auditor_outage_does_not_promote_unverified_rebuild(monkeypatch):
    fake = answer("An unsupported claim. [[WEB-SYSTEM-01]]")
    attempts = []
    def gen(*args):
        attempts.append(True)
        return fake, "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", gen)
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    cfg = config()
    final, status = ai5_replica.synthesize(
        cfg, sources(), "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://mock.invalid")
    assert len(attempts) == 2  # never do third speculative generation on outage
    assert status == "COMPLETE"
    assert "An unsupported claim." not in str(final)
    assert cfg["source_verification"]["status"] != "MODEL_REVIEW_NO_ISSUES"



def test_locked_plenary_synthesis_input_does_not_gain_general_evidence_guidance(
        monkeypatch):
    """Specialized approved QA04B input is unaffected by new general pathway."""
    captured = []
    def generate(context, *args):
        captured.append(context)
        return substantive_answer(), "COMPLETE"
    monkeypatch.setattr(ai5_replica, "_generate_request", generate)
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    # The synthetic generator below speaks English; use an English
    # specialist question so this test isolates input compatibility rather
    # than testing the separate language-enforcement contract.
    cfg = config("What is the difference between the initial review plenary "
                 "and the later substantive plenary for Bawaslu reports?")
    cfg["qa04_plenary_comparison"] = True
    result, status = ai5_replica.synthesize(
        cfg, sources(), "READ_SOURCES_AVAILABLE", {},
        "test-key", "test-model", "https://mock.invalid")
    assert status == "COMPLETE"
    assert result["body"]
    assert "read_passage_focus_not_independent_evidence" not in captured[0]
    assert "source_grounded_answer_plan" not in captured[0]
