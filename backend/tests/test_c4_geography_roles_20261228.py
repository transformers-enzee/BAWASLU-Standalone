"""C4 geographic-role clarification and warning-only evidence checks. Offline only.

Twelve synthetic Indonesian posts with hand-written location rows, run through the frozen C4
validator, the frozen geographic resolver and ``C4_GEO_CHECKS_20261228_1``. No provider,
database or network IO.

**These fixtures are not evidence of model accuracy.** Every post is synthetic and every
context block is written by hand. A pass says the checks report what they are meant to report
and that no role, bucket or province is changed by them - nothing about how well a model reads
a post.

The V5-079 control is separate and skipped when the frozen reference is not mounted: it asserts
that the recorded canary's own geographic role is *reported* as inconsistent and left exactly as
the model gave it. The old prediction is therefore still wrong; it is only visible now.
"""
import json
from pathlib import Path

import pytest

from app import ai_test_set_c4_20261225 as testset
from app import assessment_context_c3_20261225 as c3
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c4_20261225 as c4l

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures"
ROLES = FIXTURES / "c4_geography_role_fixtures_20261228.json"
# Outside the repository: the frozen V5-079 reference lives in the private uploads tree, so a
# checkout without it skips the two frozen checks instead of failing.
FROZEN_V5_079 = Path("/data/uploads/v5-review/v5_frozen_V5-079.json")

SUMMARY = {"summary_en": "Synthetic fixture summary.",
           "summary_id": "Ringkasan fixture sintetis."}
GEO_VERSION = "C4_GEO_CHECKS_20261228_3"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


CASES = load(ROLES)["cases"]
BY_KEY = {case["key"]: case for case in CASES}


def context_of(case, locations=None):
    """The case's context, optionally with different location rows (the wrong-role controls)."""
    context = case["context"] if "context" in case else {"locations": []}
    return {"locations": locations if locations is not None else context["locations"],
            "activities": context.get("activities") or [],
            "dates": context.get("dates") or [],
            "event_anchor": context.get("event_anchor"),
            "anchor_status": context.get("anchor_status", "NO_QUALIFYING_SUBSTANTIVE_EVENT"),
            "anchor_note": context.get("anchor_note") or "", **SUMMARY}


def validated(post, locations=None, case=None):
    """(context, diagnostics) for a post and its location rows, offline."""
    case = case or {"post": post}
    context = context_of(case, locations)
    diagnostics = []
    out = c4.validate_context_c4(context, post, True, diagnostics)
    return out, diagnostics


def place(mention, quote, role):
    return {"mention": mention, "quote": quote, "role": role, "province": ""}


def codes(diagnostics):
    return [row.get("code") for row in diagnostics]


def geo_codes(context):
    return [row["code"] for row in context["geo_checks"]]


# --- fixture hygiene ---------------------------------------------------------------------

def test_the_fixture_set_is_marked_synthetic_and_complete():
    document = load(ROLES)
    assert document["evidence_status"] == "SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE"
    assert document["contract"] == "PHASE1_CONTEXT_20261225_C4"
    # The fixture was authored under the earlier geographic checks. ``GEO_CHECKS_20261228_2``
    # changed only how an unsupported province claim is handled, never a role check, so the
    # fixture's expectations still hold and its own recorded version is left as written.
    assert document["geo_checks"] == "C4_GEO_CHECKS_20261228_1"
    assert len(document["cases"]) == 12
    assert len({case["key"] for case in document["cases"]}) == 12
    assert document["note"].strip()


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_every_quote_is_verbatim_in_its_own_post(case):
    for row in case["context"]["locations"]:
        assert row["quote"] in case["post"]
        assert row["mention"] in row["quote"]


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_the_registry_derived_geography_matches_the_fixture(case):
    context, _ = validated(case["post"], case=case)
    geography = context["geography"]
    assert {"event": geography["event_provinces"],
            "affected": geography["affected_provinces"],
            "activity": geography["activity_provinces"],
            "jurisdiction": geography["jurisdiction_provinces"]} == case["expect"]["buckets"]
    assert geography["unknown_locations"] == case["expect"]["unknown_locations"]
    resolved = {row["mention"]: row for row in geography["locations"]}
    for mention, expected in case["expect"]["resolved"].items():
        row = resolved[mention]
        assert row["province_code"] == expected["code"]
        assert row["basis"] == expected["basis"]
        assert row["regency_city"] == expected["regency"]
        if "derived_from" in expected:
            assert row["derived_from"] == expected["derived_from"]


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_a_correctly_attributed_fixture_raises_no_finding(case):
    context, diagnostics = validated(case["post"], case=case)
    assert geo_codes(context) == case["expect"]["geo_codes"]
    assert codes(diagnostics) == []


# --- positive controls: the failures the checks exist for --------------------------------

def test_a_constituency_without_an_incident_place_is_reported():
    """The V5-079 shape: the district whose votes were affected, given as the incident place."""
    case = BY_KEY["GR-02"]
    context, diagnostics = validated(
        case["post"], [place("Jawa Timur VI", "daerah pemilihan (dapil) Jawa Timur VI",
                             "INCIDENT_LOCATION")])
    assert geo_codes(context) == ["CONSTITUENCY_AS_INCIDENT"]
    assert "C4_GEO_CONSTITUENCY_AS_INCIDENT" in codes(diagnostics)
    # Nothing is corrected: the role is the answer's, and the bucket still follows it.
    row = context["locations"][0]
    assert row["role"] == "INCIDENT_LOCATION" and row["role_raw"] == "INCIDENT_LOCATION"
    assert context["geography"]["event_provinces"] == ["35"]
    assert context["geography"]["affected_provinces"] == []


def test_a_minimal_quote_cannot_hide_the_constituency():
    """A quote reduced to the place name alone still carries the constituency in its sentence."""
    case = BY_KEY["GR-02"]
    context, _ = validated(case["post"], [place("Jawa Timur VI", "Jawa Timur VI",
                                                "INCIDENT_LOCATION")])
    assert geo_codes(context) == ["CONSTITUENCY_AS_INCIDENT"]


def test_a_hearing_venue_given_as_the_conduct_place_is_reported():
    case = BY_KEY["GR-04"]
    context, diagnostics = validated(
        case["post"], [place("Pengadilan Negeri Jakarta Pusat",
                             "Sidang digelar di Pengadilan Negeri Jakarta Pusat, Selasa",
                             "INCIDENT_LOCATION")])
    assert geo_codes(context) == ["VENUE_AS_INCIDENT"]
    assert "C4_GEO_VENUE_AS_INCIDENT" in codes(diagnostics)
    assert context["locations"][0]["role"] == "INCIDENT_LOCATION"


def test_an_institution_given_as_the_incident_place_is_reported():
    case = BY_KEY["GR-05"]
    context, diagnostics = validated(
        case["post"], [place("Bawaslu Kabupaten Bogor",
                             "Bawaslu Kabupaten Bogor menggelar rapat koordinasi",
                             "INCIDENT_LOCATION")])
    assert geo_codes(context) == ["INSTITUTION_AS_INCIDENT"]
    assert "C4_GEO_INSTITUTION_AS_INCIDENT" in codes(diagnostics)


def test_a_role_with_no_evidence_of_its_own_is_reported():
    post = "Warga Kota Surakarta melaporkan dugaan pelanggaran kampanye. Laporan itu diteruskan."
    context, diagnostics = validated(
        post, [place("Kota Surakarta", "Warga Kota Surakarta melaporkan", "PUBLISHER")])
    assert geo_codes(context) == ["ROLE_UNSUPPORTED"]
    assert "C4_GEO_ROLE_UNSUPPORTED" in codes(diagnostics)
    assert context["locations"][0]["role"] == "PUBLISHER"


def test_nested_mentions_with_different_roles_are_reported():
    post = ("Dugaan politik uang terjadi di Kota Surabaya, sementara perolehan suara di "
            "Surabaya ikut terdampak.")
    context, _ = validated(post, [
        place("Kota Surabaya", "di Kota Surabaya", "INCIDENT_LOCATION"),
        place("Surabaya", "di Surabaya", "AFFECTED_LOCATION")])
    assert geo_codes(context) == ["ROLES_CONFLATED"]
    assert context["locations"][1]["role"] == "AFFECTED_LOCATION"


# --- negative controls: what the checks must not report ---------------------------------

def test_an_incident_inside_a_named_regency_of_the_constituency_is_not_reported():
    """A constituency stays eligible for INCIDENT_LOCATION when the conduct is placed there."""
    post = ("Dugaan politik uang di daerah pemilihan (dapil) Jawa Timur VI terjadi di "
            "Kabupaten Sidoarjo pada 12 Januari 2024.")
    context, diagnostics = validated(
        post, [place("Jawa Timur VI", "daerah pemilihan (dapil) Jawa Timur VI",
                     "INCIDENT_LOCATION")])
    assert geo_codes(context) == [] and codes(diagnostics) == []
    assert context["geography"]["event_provinces"] == ["35"]


def test_a_venue_in_another_clause_never_touches_a_real_incident_place():
    post = ("Pelanggaran terjadi di Kota Medan, dan perkara disidangkan di Pengadilan Negeri "
            "Jakarta Pusat.")
    context, _ = validated(post, [place("Kota Medan", "di Kota Medan", "INCIDENT_LOCATION")])
    assert geo_codes(context) == []


def test_a_province_level_incident_claim_is_not_reported():
    post = "Dugaan pelanggaran kampanye terjadi di Jawa Timur pada 12 Januari 2024."
    context, _ = validated(post, [place("Jawa Timur", "di Jawa Timur", "INCIDENT_LOCATION")])
    assert geo_codes(context) == []


def test_a_nested_office_and_institution_are_not_a_conflation():
    case = BY_KEY["GR-05"]
    context, _ = validated(case["post"], case=case)
    assert geo_codes(context) == []


# --- the checks never change a role -----------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_no_check_changes_a_role_or_a_bucket(case):
    context, _ = validated(case["post"], case=case)
    given = [row["role"] for row in case["context"]["locations"]]
    assert [row["role"] for row in context["locations"]] == given
    assert [row["role_raw"] for row in context["locations"]] == given
    for finding in context["geo_checks"]:
        assert finding["result"] == "WARN"
        assert finding["role"] == finding["role_raw"]


def test_every_finding_is_a_warning_and_the_checks_are_versioned():
    case = BY_KEY["GR-02"]
    context, _ = validated(
        case["post"], [place("Jawa Timur VI", "daerah pemilihan (dapil) Jawa Timur VI",
                             "INCIDENT_LOCATION")])
    assert context["geo_checks_version"] == GEO_VERSION
    assert all(row["result"] == "WARN" for row in context["geo_checks"])


def test_an_irrelevant_post_keeps_no_geographic_finding():
    """The finding is real first, then the out-of-scope rule removes the rows and the finding."""
    post = "Harga cabai naik di daerah pemilihan (dapil) Jawa Timur VI bulan ini."
    context, _ = validated(post, [place("Jawa Timur VI",
                                       "daerah pemilihan (dapil) Jawa Timur VI",
                                       "INCIDENT_LOCATION")])
    assert context["geo_checks"] != []
    out = c4.reject_out_of_scope_context(context, "IRRELEVANT", post, [])
    assert out["locations"] == [] and out["geo_checks"] == []
    assert out["geo_checks_version"] == GEO_VERSION
    assert [row["field"] for row in out["rejected_unsupported"]] == ["locations"]


# --- the frozen V5-079 control ----------------------------------------------------------

def frozen_post():
    if not FROZEN_V5_079.exists():
        pytest.skip("frozen V5-079 reference is not mounted")
    document = load(FROZEN_V5_079)
    row = next(item for item in document["tests"] if item.get("key") == "V5-079")
    return row["snapshot"]["text_content"]


def test_the_recorded_v5_079_role_is_reported_and_left_as_the_model_gave_it():
    """The old prediction is still the old prediction: it is flagged, never corrected."""
    post = frozen_post()
    context, diagnostics = validated(post, [
        place("Jawa Timur VI", "daerah pemilihan (dapil) Jawa Timur VI", "INCIDENT_LOCATION"),
        place("Jakarta", "Kantor Bawaslu RI, Jakarta", "ACTIVITY_LOCATION")])
    assert geo_codes(context) == ["CONSTITUENCY_AS_INCIDENT"]
    assert "C4_GEO_CONSTITUENCY_AS_INCIDENT" in codes(diagnostics)
    assert [row["role"] for row in context["locations"]] == ["INCIDENT_LOCATION",
                                                             "ACTIVITY_LOCATION"]
    # The canary's recorded buckets are unchanged: this milestone reports, it does not fix.
    assert context["geography"]["event_provinces"] == ["35"]
    assert context["geography"]["affected_provinces"] == []
    assert [(row["province_code"], row["basis"])
            for row in context["geography"]["provinces"]] == [("31", "EXPLICIT"),
                                                              ("35", "EXPLICIT")]


def test_the_frozen_reference_roles_raise_no_finding():
    post = frozen_post()
    context, diagnostics = validated(post, [
        place("Jawa Timur VI", "daerah pemilihan (dapil) Jawa Timur VI", "AFFECTED_LOCATION"),
        place("Jakarta", "Kantor Bawaslu RI, Jakarta", "ACTIVITY_LOCATION")])
    assert geo_codes(context) == [] and codes(diagnostics) == []
    assert context["geography"]["affected_provinces"] == ["35"]
    assert context["geography"]["event_provinces"] == []


# --- versions and prompt ----------------------------------------------------------------

def test_the_geo_checks_are_their_own_version():
    assert c4.GEO_CHECKS_VERSION == GEO_VERSION
    assert c4.identifiers()["geo_checks"] == GEO_VERSION
    assert c4.identifiers()["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert c4l.EXPECTED_GEO_CHECKS == GEO_VERSION
    identity = testset.cache_identity()
    assert identity["geo_checks"] == GEO_VERSION
    assert identity["date_checks"] == c4.DATE_CHECKS_VERSION
    assert identity["prompt_version"] == "LAYER1_PROMPT_20261225_10"


def test_the_preflight_reports_the_new_versions_and_the_geo_note():
    report = c4l.preflight()
    assert report["problems"] == []
    assert report["loaded"]["geo_checks"] == GEO_VERSION
    assert report["loaded"]["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert report["loaded"]["prompt_has_geo_note"] is True
    assert testset.preflight()["problems"] == []


def test_the_geo_note_is_in_the_c4_prompt_and_c3_is_untouched():
    prompt = c4.system_prompt()
    assert c4.GEO_NOTE.splitlines()[0] in prompt
    # It must reach the model: the note travels in the user message the layer builds.
    sent = c4l.build_messages("preflight probe")[1]["content"]
    assert c4.GEO_NOTE.splitlines()[0] in sent
    assert "GEOGRAPHIC ROLE EVIDENCE (context.locations[].role)" in sent
    assert "AFFECTED_LOCATION is a place or an electoral constituency" in prompt
    assert "Do not assign INCIDENT_LOCATION only because an electoral constituency" in prompt
    # C3 keeps its own prompt and its own version: the clarification is C4-local.
    assert c3.PROMPT_VERSION == "LAYER1_PROMPT_20261225_7"
    assert "proposed, planned, recommended or potential" in c3.ROLE_NOTE
    assert c3.ROLE_NOTE not in c4.GEO_NOTE
