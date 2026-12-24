"""AI6 cross-topic follow-ups: public-source continuity without context leakage.

Offline and model-free. Verifies English, Indonesian, Malay, owner-scoped
antecedents, topic switches, freshness, non-READ evidence and old-source reuse.
No changes to AI5, DANIA, UI, prompts, or persistence schema.
"""
import pytest

from app.ai6 import context


def turn(question, *, kind="PUBLIC_REPORT", read="READ",
         sid="WEB-TECH-01", excerpt=None, url=None):
    return {
        "question": question,
        "sources": [{
            "id": sid, "type": kind, "read_status": read,
            "url": url or "https://www.bawaslu.go.id/id/berita/teknologi-pengawasan",
            "title": "Public election-supervision technology report",
            "excerpt": excerpt if excerpt is not None else (
                "Bawaslu supervised digital election monitoring systems, "
                "online reporting and supporting evidence verification."),
        }],
        "answer": {
            "body": "Digital tools for election observation [[WEB-TECH-01]]",
            "source_ids": ["WEB-TECH-01"],
        },
    }


ORIGINAL = (
    "How does Bawaslu use technology to detect and prevent "
    "election violations in Indonesia?"
)


@pytest.mark.parametrize("followup", [
    "What are the main limitations of these technologies, and how can Bawaslu improve them?",
    "What are the main limitations of these technologies, and how can they be improved?",
    "What are the limitations of those systems?",
    "How can we improve them?",
    "Which of those improvements should be prioritized?",
    "What can we learn from these findings?",
    "Bagaimana kelemahan teknologi tersebut dan cara memperbaikinya?",
    "Apakah kekurangan sistem ini dalam pengawasan?",
    "Bagaimana sistem tersebut boleh ditambah baik?",
    "Apakah yang boleh dipelajari daripada data tersebut?",
    "Berdasarkan contoh tadi, bagaimana cara menanganinya?",
])
def test_explicit_referential_followups_reuse_only_owner_public_context(followup):
    query, previous = context.research_query(followup, [turn(ORIGINAL)])
    assert previous is not None
    assert query.startswith(followup)
    assert "Bawaslu election supervision in Indonesia" in query
    assert "digital election-monitoring tools" in query
    assert ORIGINAL not in query  # original user text never sent to WWW
    assert len(query) < 1100


def test_multiturn_followup_chain_uses_immediate_eligible_source_not_old_answer():
    q2 = "What are the limitations of these technologies?"
    q3 = "Which of those improvements should be prioritized?"
    prior = [
        turn(ORIGINAL, sid="WEB-OLD-01"),
        turn(q2, sid="WEB-LATER-02", excerpt="READ public source from later turn.")
    ]
    query, current = context.research_query(q3, prior)
    assert current is prior[-1]  # do not reach past immediate source snapshot
    assert "digital election-monitoring tools" in query
    assert "READ public source from later turn" not in query
    combined = context.append_prior_public_sources([], current)
    assert [s["id"] for s in combined] == ["WEB-LATER-02"]


@pytest.mark.parametrize("question", [
    "Explain how carbon capture works.",
    "What are the latest policies for Thailand?",
    "How do these technologies work in Malaysia?",
    "Switch topic: what are these systems?",
    "Can you explain Bawaslu law in a new independent case?",
])
def test_independent_topic_or_new_geography_does_not_inherit_source(question):
    query, matched = context.research_query(question, [turn(ORIGINAL)])
    assert matched is None
    assert query == question


@pytest.mark.parametrize("source", [
    {"kind": "SAVED_INTERNAL", "read": "READ"},
    {"kind": "PUBLIC_REPORT", "read": "SNIPPET_ONLY"},
    {"kind": "PUBLIC_REPORT", "read": "INACCESSIBLE"},
    {"kind": "PUBLIC_REPORT", "read": "READ", "excerpt": ""},
])
def test_unread_private_or_empty_previous_evidence_not_reused(source):
    prior = [turn(ORIGINAL, **source)]
    q = "What are the main limitations of these technologies?"
    query, previous = context.research_query(q, prior)
    assert query == q
    assert previous is None


def test_no_matching_bawaslu_root_and_no_topic_bleed_after_standalone_switch():
    q = "What are the limitations of these technologies?"
    irrelevant = turn("How do electric vehicles work?", sid="WEB-EV-01")
    assert context.research_query(q, [irrelevant]) == (q, None)
    prior = [
        turn(ORIGINAL, sid="WEB-OLD-01"),
        turn("Explain customer retention strategies", sid="WEB-NEW-02"),
    ]
    assert context.research_query(q, prior) == (q, None)


def test_source_continuity_prefers_fresh_read_evidence_and_filters_untrusted_rows():
    first = turn(ORIGINAL)["sources"][0]
    fresh = {**first, "id": "WEB-FRESH-02",
             "url": "https://www.bawaslu.go.id/id/berita/evaluasi"}
    result = context.append_prior_public_sources([fresh], turn(ORIGINAL))
    assert [s["id"] for s in result] == ["WEB-FRESH-02", "WEB-TECH-01"]
    assert "excerpt" in result[1] and result[1]["read_status"] == "READ"
    assert context.append_prior_public_sources([fresh], None) == [fresh]
    assert context.append_prior_public_sources(
        [fresh], turn(ORIGINAL, read="INACCESSIBLE")) == [fresh]


def test_same_url_avoids_duplicate_general_evidence_but_not_legal_provisions():
    old = turn(ORIGINAL)["sources"][0]
    curr = {**old, "id": "WEB-UPDATED-02", "excerpt": "Newly read content."}
    result = context.append_prior_public_sources(
        [curr], {"sources": [old]})
    assert [s["id"] for s in result] == ["WEB-UPDATED-02"]


def test_no_previous_user_question_or_non_public_history_is_externalized():
    q = "What are the limitations of these technologies?"
    assert context.research_query(q, []) == (q, None)
    assert context.research_query(q, [{"sources": turn(ORIGINAL)["sources"]}]) == (q, None)
    assert context.research_query(
        q, [turn(ORIGINAL + " SECRET PRIVATE INTERNAL ARCHIVE")])[0].find(
            "SECRET PRIVATE INTERNAL ARCHIVE") < 0


def test_specific_legal_followup_contract_remains_independent():
    old = turn(
        "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran Pemilu "
        "dari tahap penerimaan sampai tindak lanjut.",
        sid="WEB-LEGAL-READ")
    legal_q = ("Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat "
               "pleno hasil kajian awal dan rapat pleno hasil pemeriksaan? "
               "Jelaskan berdasarkan Perbawaslu Nomor 7 Tahun 2022.")
    query, matched = context.research_query(legal_q, [old])
    assert matched is old
    assert query.startswith(legal_q)
    assert "Bawaslu election supervision in Indonesia" in query
