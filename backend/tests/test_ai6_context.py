"""Focused AI-6 Stage A offline regressions: scoped public research and citations."""
from app.ai6.context import append_prior_public_sources, research_query

QUESTION1 = (
    "How does Bawaslu detect, prevent and handle election violations "
    "on social media in Indonesia?"
)
QUESTION3 = (
    "Can you explain further how artificial intelligence can improve "
    "the detection of election violations on social media?"
)


def source(sid, url="https://bawaslu.go.id/official"):
    return {"id": sid, "type": "PUBLIC_REPORT", "read_status": "READ",
            "title": "Public evidence", "url": url,
            "excerpt": "An official public page was read."}


def test_explicit_followup_focuses_earlier_bawaslu_topic():
    old = {"question": QUESTION1, "sources": [source("WEB-OLD")]}
    query, anchor = research_query(QUESTION3, [old])
    assert anchor is old
    assert query.startswith(QUESTION3)
    assert "Bawaslu election supervision in Indonesia" in query
    assert QUESTION1 not in query


def test_independent_questions_and_other_countries_are_not_rewritten():
    old = {"question": QUESTION1, "sources": [source("WEB-OLD")]}
    for question in (
        "Compare election oversight in Malaysia and Hong Kong.",
        "Explain election-monitoring law in Singapore.",
        "Can you explain further how quantum physics works?",
    ):
        query, anchor = research_query(question, [old])
        assert query == question and anchor is None


def test_short_followup_uses_only_immediately_previous_topic():
    unrelated = {"question": "Explain public transport policy.", "sources": []}
    query, anchor = research_query("Why?", [{"question": QUESTION1}, unrelated])
    assert query == "Why?" and anchor is None


def test_followup_reuses_only_previous_independently_read_public_evidence():
    prior = {"question": QUESTION1, "sources": [
        source("WEB-OLD"),
        {**source("WEB-PRIVATE"), "type": "SAVED_REPORT",
         "excerpt": "SECRET PRIVATE MATERIAL"},
        {**source("WEB-UNREAD"), "read_status": "NOT_READ"},
        source("WEB-DUP-URL", url="https://current.example/read"),
    ]}
    current = [source("WEB-CURRENT", url="https://current.example/read")]
    merged = append_prior_public_sources(current, prior)
    assert [s["id"] for s in merged] == ["WEB-CURRENT", "WEB-OLD"]
    assert "SECRET" not in str(merged)
    assert append_prior_public_sources(current, None) == current


def test_short_deictic_followup_retains_immediate_bawaslu_context():
    old = {"question": QUESTION1, "sources": [source("WEB-OLD")]}
    query, anchor = research_query("Why?", [old])
    assert anchor is old
    assert "Bawaslu election supervision in Indonesia" in query


def test_substantive_topic_switch_never_inherits_bawaslu_focus():
    old = {"question": QUESTION1, "sources": [source("WEB-OLD")]}
    for question in (
        "Can you explain further how quantum physics works?",
        "Can you explain further how mortgage interest works?",
        "Please explain further how software deployments work?",
    ):
        query, anchor = research_query(question, [old])
        assert query == question
        assert anchor is None
