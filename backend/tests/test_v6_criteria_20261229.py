"""Offline tests for the deterministic ER/BR criterion proposals.

Every post here is synthetic. What is checked is the rule the review page depends on: a criterion
is proposed YES only with a verbatim span from the post, NO only from a verified absence that the
proposal states, and UNDETERMINED - never a silent NO - when the post simply does not resolve it.
"""
import pytest

from app import v6_criteria_20261229 as criteria

REGISTRY = {
    "ER01": {"label": "Electoral Processes", "definition": "Substantive electoral procedure"},
    "ER02": {"label": "Electoral Activities", "definition": "Electoral or campaign activity"},
    "ER03": {"label": "Electoral Regulations & Governance", "definition": "Rules or disputes"},
    "ER04": {"label": "Electoral Violations & Integrity", "definition": "Misconduct"},
    "ER05": {"label": "Electoral Public Concerns", "definition": "Public concerns"},
    "ER06": {"label": "Electoral Information & Announcements", "definition": "Schedules"},
    "BR01": {"label": "BAWASLU Operations", "definition": "Supervision or complaint handling"},
    "BR02": {"label": "BAWASLU Decisions & Policies", "definition": "Official decisions"},
    "BR03": {"label": "BAWASLU Performance", "definition": "Effectiveness"},
    "BR04": {"label": "BAWASLU Public Reputation", "definition": "Public trust"},
    "BR05": {"label": "BAWASLU Personnel & Official Conduct", "definition": "Personnel"},
    "BR06": {"label": "BAWASLU Public Engagement", "definition": "Outreach"},
}

INSTITUTIONAL = ("KPU Kota Contoh menetapkan jadwal pemungutan suara pada 27 November. "
                 "Bawaslu Kota Contoh menyatakan pengawasan akan dilakukan di setiap TPS. "
                 "Masyarakat mempertanyakan keterbukaan rekapitulasi penghitungan suara.")

CAMPAIGN_ONLY = ("Tim kampanye menggelar rapat umum di lapangan Kota Contoh. "
                 "Konvoi kendaraan membawa baliho dan spanduk pasangan calon. "
                 "Warga menyaksikan orasi dari panggung utama.")


def _case(text, r03=None):
    return {"text": text,
            "proposed_reference": {"r03_categories": {"proposed": {"proposed": r03 or []}}}}


def _all(text, r03=None, authored=None):
    return criteria.derive_all(_case(text, r03), REGISTRY, authored or {})


def test_every_criterion_receives_an_explicit_state():
    proposals = _all(INSTITUTIONAL)
    assert set(proposals) == set(REGISTRY)
    for code, proposal in proposals.items():
        assert proposal["state"] in criteria.STATES
        assert proposal["status"] == criteria.PROPOSED
        assert proposal["justification"].strip()


def test_a_yes_always_carries_a_verbatim_span_from_the_post():
    proposals = _all(INSTITUTIONAL)
    for code, proposal in proposals.items():
        if proposal["state"] != criteria.YES:
            continue
        assert proposal["evidence"], code
        for span in proposal["evidence"]:
            assert span.strip("…").strip() in INSTITUTIONAL, code


def test_an_institution_criterion_is_no_only_when_no_election_body_is_named():
    proposals = _all(CAMPAIGN_ONLY)
    for code in criteria.INSTITUTION_CRITERIA:
        assert proposals[code]["state"] == criteria.NO
        assert proposals[code]["basis"] == criteria.ABSENCE
        assert proposals[code]["requires_developer_judgment"] is True
        assert "names no election body" in proposals[code]["justification"]


def test_an_institution_criterion_is_undetermined_when_the_body_is_named_but_silent():
    text = "Bawaslu Kota Contoh hadir dalam acara terbuka bersama warga setempat."
    proposals = _all(text)
    assert criteria.institution_present(text) is True
    assert proposals["BR06"]["state"] == criteria.UNDETERMINED
    assert proposals["BR06"]["basis"] == criteria.UNRESOLVED
    assert proposals["BR06"]["requires_developer_judgment"] is True


def test_an_electoral_criterion_is_never_proposed_no_from_a_missing_cue():
    proposals = _all("Warga berkumpul di balai kota membahas harga pasar.")
    for code in criteria.ELECTORAL_CRITERIA:
        assert proposals[code]["state"] == criteria.UNDETERMINED, code
        assert proposals[code]["settling_evidence"]


def test_an_authored_yes_or_no_is_kept_as_authored():
    proposals = _all(CAMPAIGN_ONLY, authored={"ER01": {"state": "NO", "note": "authored read"},
                                              "ER02": {"state": "YES"}})
    assert proposals["ER01"]["state"] == criteria.NO
    assert proposals["ER01"]["basis"] == criteria.AUTHORED
    assert proposals["ER01"]["justification"] == "authored read"
    assert proposals["ER02"]["basis"] == criteria.AUTHORED


def test_an_authored_undetermined_does_not_hide_a_span_the_post_supplies():
    proposals = _all(CAMPAIGN_ONLY, authored={"ER02": {"state": "UNDETERMINED"}})
    assert proposals["ER02"]["state"] == criteria.YES
    assert proposals["ER02"]["basis"] == criteria.TEXT
    assert "left this criterion open" in proposals["ER02"]["corroboration"][0]


def test_a_recorded_r03_read_supports_the_integrity_criterion():
    text = "Pernyataan itu disampaikan di balai kota pada siang hari."
    proposals = _all(text, r03=[{"code": "V24", "evidence": "synthetic recorded evidence"}])
    assert proposals["ER04"]["state"] == criteria.YES
    assert proposals["ER04"]["basis"] == criteria.PIPELINE
    assert proposals["ER04"]["evidence"] == ["synthetic recorded evidence"]


def test_counts_separate_affirmative_support_from_verified_absence():
    proposals = _all(INSTITUTIONAL)
    tally = criteria.counts(proposals)
    assert tally["total"] == 12
    assert tally["supported"] == tally["affirmative"] + tally["verified_absence"]
    assert tally["supported"] + tally["undetermined"] == 12
    assert tally["from_text_evidence"] + tally["from_authored_proposal"] \
        + tally["from_pipeline_read"] + tally["from_verified_absence"] \
        + tally["from_unresolved"] == 12


def test_an_undetermined_criterion_names_the_evidence_that_would_settle_it():
    proposals = _all(INSTITUTIONAL)
    for code, proposal in proposals.items():
        if proposal["state"] == criteria.UNDETERMINED:
            assert proposal["settling_evidence"], code
            assert proposal["unresolved"] is True


@pytest.mark.parametrize("code", list(REGISTRY))
def test_no_criterion_falls_through_without_a_basis(code):
    proposal = _all(INSTITUTIONAL)[code]
    assert proposal["basis"] in (criteria.AUTHORED, criteria.TEXT, criteria.PIPELINE,
                                criteria.ABSENCE, criteria.UNRESOLVED)
