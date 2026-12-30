"""C7.1 discovery and entrypoint closure: ten required scenarios, offline end to end.

The gap this milestone closes is that C7 could retrieve a page but not find one. Every test here
therefore goes through the production entrypoint (``assessment_c7_runner_20261230.assess``) and the
engine's own bounded discovery (``assessment_c7_discovery_20261230``). The only fakes are the two
that must be fakes: the search transport and the HTTP client, both injected through the same
arguments a live deployment would use.

What a pass shows: an authorized assessment discovers, retrieves and validates an event-specific
authoritative reference without a caller supplying a URL, refuses a headquarters page, refuses a
look-alike event, refuses an unapproved or unsafe candidate, withholds contradicting references,
keeps source-only and enriched fields apart, and leaves the C6 record untouched whenever discovery
is unauthorized, unavailable or unnecessary. It is not evidence about the live web, and no provider
is called.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import test_c5_unified_pipeline_20261229 as T
import test_c7_contextual_enrichment_20261230 as C7
from app import assessment_c6_runner_20261230 as c6_runner
from app import assessment_c7_contract_20261230 as c7
from app import assessment_c7_discovery_20261230 as discovery
from app import assessment_c7_eligibility_20261230 as eligibility
from app import assessment_c7_enrichment_20261230 as enrichment
from app import assessment_c7_geography_20261230 as geo
from app import assessment_c7_offline_replay_20261230 as replay
from app import assessment_c7_retrieval_20261230 as retrieval
from app import assessment_c7_runner_20261230 as runner

RETRIEVAL_AUTH = {"matter_id": "MATTER-C7-DISCOVERY-1",
                  "approved_by": "OFFLINE_TEST_AUTHORIZATION",
                  "retrieval_authorized": True, "max_requests": 4, "timeout_s": 5}
DISCOVERY_AUTH = {"matter_id": "MATTER-C7-DISCOVERY-1",
                  "approved_by": "OFFLINE_TEST_AUTHORIZATION",
                  "discovery_authorized": True, "max_queries": 2, "max_results": 4}

OFFICIAL_URL = "https://www.mkri.id/berita/sidang-pendahuluan"
OFFICIAL_TITLE = "Mahkamah Konstitusi gelar sidang pemeriksaan pendahuluan"
PAGE = {"html": C7.MK_PAGE, "published": "2026-10-05"}


def official_search(rows=None, match="mahkamah konstitusi"):
    return replay.FixtureSearch({match: rows if rows is not None else
                                 [{"url": OFFICIAL_URL, "title": OFFICIAL_TITLE, "snippet": ""}]})


def run(search, *, pages=None, case=None, retrieval_auth=RETRIEVAL_AUTH,
        discovery_auth=DISCOVERY_AUTH, **kwargs):
    item = case or C7.mk_case()
    return runner.assess(
        item["post"], T.answer(item), candidate_rows=T.ROWS,
        enrichment_authorization=retrieval_auth, discovery_authorization=discovery_auth,
        search=search, fetch=replay.fixture_fetch(pages if pages is not None else {OFFICIAL_URL: PAGE}),
        **kwargs)


def block_of(out):
    return out["enrichment"]


def findings_for(out, field):
    return [row for row in block_of(out)["findings"] if row["field"] == field]


def c6_only(case=None):
    item = case or C7.mk_case()
    return c6_runner.assess(item["post"], T.answer(item), candidate_rows=T.ROWS)


# --- 1. a hearing with no stated venue, verified from an official source ------------------------

def test_authorized_discovery_finds_the_record_and_verifies_the_venue():
    search = official_search()
    out = run(search)
    runner.validate(out)
    block = block_of(out)
    assert block["status"] == c7.ENRICHED
    finding = findings_for(out, "location.event_venue")[0]
    assert finding["role"] == geo.HEARING_VENUE
    assert finding["place"]["regency_city"] == "Kota Administrasi Jakarta Pusat"
    assert finding["reference"]["url"] == OFFICIAL_URL
    assert finding["reference"]["publisher"] == "Mahkamah Konstitusi Republik Indonesia"
    assert len(finding["reference"]["digest"]) == 64
    # The URL was discovered, not supplied: one authorized query, one allowlisted candidate.
    assert block["discovery"]["status"] == discovery.DISCOVERED
    assert len(block["discovery"]["queries"]) == 1
    assert block["discovery"]["candidates"][0]["url"] == OFFICIAL_URL
    assert block["discovery"]["queries"][0]["query"]
    assert search.calls and search.calls[0]["domains"] == list(discovery.web.OFFICIAL)
    assert block["provenance"]["discovery"]["live_search_executed"] is False


def test_discovery_query_is_built_from_the_assessment_not_from_a_supplied_url():
    item = C7.mk_case()
    consolidated = c6_only(item)
    plan = eligibility.plan(consolidated)
    request = discovery.request_for(
        next(row for row in plan["targets"] if row["target"] == "LOCATION_EVENT"),
        event_date="2026-10-05", allowlist=("mkri.id",))
    assert request["subject"].startswith("Mahkamah Konstitusi")
    assert "Mahkamah Konstitusi" in request["entities"]
    assert request["event_date"] == "2026-10-05"
    assert request["requested_fact"] == c7.TARGETS["LOCATION_EVENT"]["question"]
    assert request["domains"] == ["mkri.id"]
    assert request["queries"][0].startswith("Mahkamah Konstitusi")
    assert request["queries"][-1].endswith("2026-10-05")
    assert request["provider_calls_required"] is False


# --- 2. a source that describes only the institution's seat ------------------------------------

def test_headquarters_page_never_establishes_the_venue():
    out = run(official_search(), pages={OFFICIAL_URL: {"html": C7.SEAT_PAGE,
                                                       "published": "2026-10-05"}})
    runner.validate(out)
    assert not findings_for(out, "location.event_venue")
    assert "INSTITUTION_HEADQUARTERS_ONLY" in [row["code"] for row in block_of(out)["rejected"]]
    hypothesis = block_of(out)["hypotheses"][0]
    assert hypothesis["basis"] == c7.INFERRED and hypothesis["presented_as_verified"] is False
    assert block_of(out)["final_unchanged"] is True


# --- 3. look-alike events sharing a name -------------------------------------------------------

def test_the_event_specific_candidate_is_the_one_retrieved():
    look_alike = {"url": "https://www.mkri.id/berita/sidang-perkara-2019",
                  "title": "Sidang perkara nomor 12/PHPU/2019", "snippet": "sidang terdahulu"}
    search = replay.FixtureSearch({"mahkamah konstitusi": [look_alike,
                                                          {"url": OFFICIAL_URL,
                                                           "title": OFFICIAL_TITLE,
                                                           "snippet": ""}]})
    pages = {"https://www.mkri.id/berita/sidang-perkara-2019": {"html": C7.OTHER_MATTER_PAGE,
                                                               "published": "2026-10-05"},
             OFFICIAL_URL: PAGE}
    out = run(search, pages=pages)
    runner.validate(out)
    fetched = block_of(out)["requests"][0]["reference"]["resolved_url"]
    assert fetched == OFFICIAL_URL
    assert findings_for(out, "location.event_venue")


def test_a_reference_to_another_matter_is_rejected_without_a_retry():
    search = official_search()
    out = run(search, pages={OFFICIAL_URL: {"html": C7.OTHER_MATTER_PAGE,
                                            "published": "2026-10-05"}})
    runner.validate(out)
    assert not findings_for(out, "location.event_venue")
    assert "EVENT_NOT_MATCHED" in [row["code"] for row in block_of(out)["rejected"]]
    assert len(search.calls) == 1


# --- 4. an unrelated or unapproved source ------------------------------------------------------

def test_unapproved_unsafe_and_duplicate_candidates_are_refused():
    rows = [
        {"url": "https://berita-contoh.example.org/sidang", "title": OFFICIAL_TITLE},
        {"url": "http://www.mkri.id/insecure", "title": OFFICIAL_TITLE},
        {"url": "https://www.mkri.id/berita/sidang-pendahuluan", "title": OFFICIAL_TITLE},
        {"url": "https://www.mkri.id/berita/sidang-pendahuluan/", "title": OFFICIAL_TITLE},
    ]
    out = run(replay.FixtureSearch({"mahkamah konstitusi": rows}))
    runner.validate(out)
    codes = [row["code"] for row in block_of(out)["discovery"]["rejected"]]
    assert "DOMAIN_NOT_ALLOWLISTED" in codes
    assert "UNSAFE_OR_INVALID_URL" in codes
    assert "DUPLICATE_SOURCE" in codes
    assert [row["url"] for row in block_of(out)["discovery"]["candidates"]] == [OFFICIAL_URL]
    assert findings_for(out, "location.event_venue")[0]["reference"]["url"] == OFFICIAL_URL


def test_no_candidate_at_all_leaves_the_gap_unresolved():
    search = replay.FixtureSearch({"mahkamah konstitusi": [
        {"url": "https://berita-contoh.example.org/sidang", "title": OFFICIAL_TITLE}]})
    out = run(search, pages={})
    runner.validate(out)
    assert block_of(out)["discovery"]["status"] == discovery.NO_ALLOWLISTED_SOURCE
    assert not findings_for(out, "location.event_venue")
    assert block_of(out)["final_unchanged"] is True


# --- 5. conflicting official sources -----------------------------------------------------------

def test_conflicting_discovered_references_are_withheld():
    item = C7.mk_case()
    consolidated = c6_only(item)
    plan = eligibility.plan(consolidated)
    auth = retrieval.authorization_block(RETRIEVAL_AUTH)
    requests = []
    for page in (C7.MK_PAGE, C7.BANDUNG_PAGE):
        channel, _block = discovery.channel(plan, authorization=DISCOVERY_AUTH,
                                            search=official_search(), allowlist=auth["allowlist"])
        result = retrieval.retrieve(
            plan, authorization=auth, discovery=channel,
            fetch=replay.fixture_fetch({OFFICIAL_URL: {"html": page, "published": "2026-10-05"}}))
        requests.extend(result["requests"])
    assert all(row["status"] == c7.RETRIEVED for row in requests)
    merged = {"status": c7.RETRIEVED, "authorization": auth, "requests": requests}
    block = enrichment.enrich(consolidated, plan, merged)
    assert block["status"] == c7.CONFLICTING
    assert not block["findings"]
    assert block["conflicts"][0]["field"] == "location.event_venue"
    assert block["final_unchanged"] is True


# --- 6. an ambiguous R02 administrative location -----------------------------------------------

def test_ambiguous_administrative_place_is_never_forced():
    out = run(official_search(), pages={OFFICIAL_URL: {"html": C7.AMBIGUOUS_PAGE,
                                                       "published": "2026-10-05"}})
    runner.validate(out)
    finding = findings_for(out, "location.event_venue")[0]
    assert finding["place"]["administrative_status"] == c7.UNRESOLVED
    assert finding["place"]["regency_city"] is None
    assert finding["place"]["province"] == "Jawa Barat"
    assert finding["reference"]["verification"] == c7.PARTIALLY_VERIFIED
    assert block_of(out)["source_only"]["geography"]["attribution"]["province"] is None


# --- 7. discovery unavailable or unauthorized --------------------------------------------------

def test_missing_discovery_authorization_changes_nothing():
    search = official_search()
    out = run(search, discovery_auth=None)
    runner.validate(out)
    assert search.calls == []
    assert block_of(out)["status"] == c7.UNAVAILABLE
    assert "NO_DISCOVERY_CHANNEL" in [row["reason"] for row in block_of(out)["unresolved"]]
    assert c7.digest(c6_only()["final"]) == c7.digest(out["final"])


def test_unestablished_discovery_authorization_is_recorded_and_never_searches():
    search = official_search()
    out = run(search, discovery_auth={"matter_id": "MATTER-C7-DISCOVERY-1",
                                      "approved_by": "OFFLINE_TEST_AUTHORIZATION",
                                      "discovery_authorized": False})
    runner.validate(out)
    assert search.calls == []
    assert block_of(out)["discovery"]["status"] == discovery.NOT_AUTHORIZED
    assert "discovery_authorized" in block_of(out)["discovery"]["reason"]
    assert c7.digest(c6_only()["final"]) == c7.digest(out["final"])


def test_a_missing_transport_and_a_failing_transport_both_fail_closed():
    unavailable = run(None)
    runner.validate(unavailable)
    assert block_of(unavailable)["discovery"]["status"] == discovery.NO_SEARCH_CHANNEL
    assert not findings_for(unavailable, "location.event_venue")

    def broken(query, domains):
        raise OSError("no route to host")

    failed = run(broken)
    runner.validate(failed)
    assert block_of(failed)["discovery"]["status"] == discovery.SEARCH_FAILED
    assert not findings_for(failed, "location.event_venue")
    assert c7.digest(c6_only()["final"]) == c7.digest(failed["final"])


def test_discovery_never_authorizes_a_paid_search():
    auth = discovery.authorization_block(dict(DISCOVERY_AUTH, live_search_authorized=True,
                                              paid_provider_request_authorized=True))
    assert auth["paid_provider_request_authorized"] is False
    block = {"status": discovery.NOT_STARTED, "authorization": auth, "requests": [],
             "queries": [], "candidates": [], "paid_provider_request_authorized": True}
    with pytest.raises(ValueError):
        discovery.validate(block)


def test_an_unapproved_domain_in_the_authorization_is_dropped():
    auth = discovery.authorization_block(dict(DISCOVERY_AUTH,
                                              allowlist=["example.org", "mkri.id"]))
    assert auth["rejected_domains"] == ["example.org"]
    assert auth["allowlist"] == ["mkri.id"]
    out = run(official_search(), discovery_auth=dict(DISCOVERY_AUTH, allowlist=["mkri.id"]))
    runner.validate(out)
    assert findings_for(out, "location.event_venue")


# --- 8. source-only and enriched findings stay separate ----------------------------------------

def test_source_only_fields_and_enriched_fields_never_merge():
    out = run(official_search())
    runner.validate(out)
    baseline = c6_only()
    block = block_of(out)
    assert c7.digest(baseline["final"]) == c7.digest(out["final"])
    assert baseline["phase1_record_digest"] == out["phase1_record_digest"]
    assert block["source_only"]["final_digest"] == c7.digest(out["final"])
    assert block["source_only"]["geography"]["locations"] == \
        len((out["final"].get("geography") or {}).get("locations") or [])
    assert all(not row["field"].startswith("province_regency") for row in block["findings"])
    assert all(row["role"] != geo.INCIDENT_LOCATION for row in block["places"])
    assert out["final"]["automatic_referral"] is False
    assert out["final"]["human_review_module_touched"] is False


def test_a_venue_is_never_written_into_the_incident_jurisdiction():
    out = run(official_search())
    assert not findings_for(out, "location.incident_jurisdiction")
    attribution = block_of(out)["source_only"]["geography"]["attribution"]
    assert attribution["attribution"] == "UNRESOLVED_MULTIPLE_OR_ABSENT"
    assert attribution["province"] is None


# --- 9. C6 is unchanged when C7 is skipped -----------------------------------------------------

def test_c6_assessment_is_unchanged_when_c7_is_skipped():
    baseline = c6_only()
    skipped = run(official_search(), retrieval_auth=None, discovery_auth=None)
    runner.validate(skipped)
    assert c7.digest(baseline["final"]) == c7.digest(skipped["final"])
    assert baseline["phase1_record_digest"] == skipped["phase1_record_digest"]
    assert baseline["phase2_execution"]["status"] == skipped["phase2_execution"]["status"]
    assert block_of(skipped)["status"] == c7.NOT_AUTHORIZED
    assert block_of(skipped)["requests"] == []
    assert "enrichment" not in baseline


def test_a_post_with_no_contextual_gap_is_never_searched():
    search = official_search()
    out = run(search, case=C7.venue_case())
    runner.validate(out)
    block = block_of(out)
    # The post states its own venue, so the venue is never researched.
    assert not [row for row in block["discovery"]["queries"] if row["target"] == "LOCATION_EVENT"]
    assert not findings_for(out, "location.event_venue")
    # Only a gap the plan marked eligible is ever queried.
    eligible = eligibility.plan(c6_only(C7.venue_case()))["eligible_targets"]
    assert all(row["target"] in eligible for row in block["discovery"]["queries"])
    # A plan with nothing eligible never queries at all.
    skipped = {"targets": [{"target": "LOCATION_EVENT", "field": "location.event_venue",
                            "status": c7.SKIPPED, "query": "", "anchor_tokens": []}]}
    channel, empty = discovery.channel(skipped, authorization=DISCOVERY_AUTH, search=search)
    assert channel("Mahkamah Konstitusi") == []
    assert empty["status"] == c7.NO_TARGETS


# --- 10. bounded work --------------------------------------------------------------------------

def test_the_query_budget_bounds_discovery():
    plan = {"targets": [
        {"target": "LOCATION_EVENT", "field": "location.event_venue", "status": c7.ELIGIBLE,
         "query": "Mahkamah Konstitusi sidang", "anchor_tokens": ["Mahkamah Konstitusi"]},
        {"target": "OFFICIAL_DOCUMENT", "field": "reference.document", "status": c7.ELIGIBLE,
         "query": "Mahkamah Konstitusi putusan", "anchor_tokens": ["Mahkamah Konstitusi"]}]}
    search = official_search(match="mahkamah konstitusi")
    channel, block = discovery.channel(plan, authorization=dict(DISCOVERY_AUTH, max_queries=1),
                                       search=search)
    channel("Mahkamah Konstitusi sidang")
    channel("Mahkamah Konstitusi putusan")
    discovery.refresh(block)
    assert len(search.calls) == 1
    assert block["budget"]["spent"] == 1
    assert block["status"] == discovery.DISCOVERED
    discovery.validate(block)


def test_two_targets_sharing_a_query_search_once():
    plan = {"targets": [
        {"target": "CLAIM_NATURE", "field": "claim.nature", "status": c7.ELIGIBLE,
         "query": "Mahkamah Konstitusi", "anchor_tokens": ["Mahkamah Konstitusi"]},
        {"target": "OFFICIAL_DOCUMENT", "field": "reference.document", "status": c7.ELIGIBLE,
         "query": "Mahkamah Konstitusi", "anchor_tokens": ["Mahkamah Konstitusi"]}]}
    search = official_search(match="mahkamah konstitusi")
    channel, block = discovery.channel(plan, authorization=DISCOVERY_AUTH, search=search)
    first = channel("Mahkamah Konstitusi")
    second = channel("Mahkamah Konstitusi")
    assert first == second
    assert len(search.calls) == 1
    assert len(block["requests"]) == 2


def test_discovery_results_are_capped():
    rows = [{"url": "https://www.mkri.id/berita/%d" % index, "title": OFFICIAL_TITLE}
            for index in range(20)]
    usable, rejected = discovery.filter_candidates(
        rows, allowlist=["mkri.id"], max_results=3, anchor_tokens=["Mahkamah Konstitusi"])
    assert len(usable) == 3
    assert rejected == []


# --- 11. the actual entrypoint, run as the application runs it ---------------------------------

def test_the_integrated_entrypoint_produces_a_valid_final_record(tmp_path):
    case = C7.mk_case()
    payload = {"post": case["post"], "answer": T.answer(case), "candidates": T.ROWS}
    fixtures = {"enrichment_authorization": RETRIEVAL_AUTH,
                "discovery_authorization": DISCOVERY_AUTH,
                "discovery": [{"match": "mahkamah konstitusi",
                               "rows": [{"url": OFFICIAL_URL, "title": OFFICIAL_TITLE,
                                         "snippet": ""}]}],
                "pages": {OFFICIAL_URL: {"html": C7.MK_PAGE, "published": "2026-10-05"}},
                "reference_date": "2026-10-05"}
    input_path = tmp_path / "post.json"
    c7_path = tmp_path / "c7.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    c7_path.write_text(json.dumps(fixtures), encoding="utf-8")
    backend = Path(__file__).resolve().parents[1]
    completed = subprocess.run(
        [sys.executable, "-m", "scripts.c6_unified_assessment", str(input_path),
         "--c7", str(c7_path)],
        cwd=str(backend), capture_output=True, text=True, timeout=180)
    assert completed.returncode == 0, completed.stderr[-2000:]
    out = json.loads(completed.stdout)
    runner.validate(out)
    block = block_of(out)
    assert block["status"] == c7.ENRICHED
    assert block["discovery"]["status"] == discovery.DISCOVERED
    finding = findings_for(out, "location.event_venue")[0]
    assert finding["reference"]["url"] == OFFICIAL_URL
    assert finding["reference"]["publisher"] == "Mahkamah Konstitusi Republik Indonesia"
    assert out["versions"]["c7_discovery"] == discovery.VERSION


def test_the_entrypoint_without_c7_still_produces_the_c6_record(tmp_path):
    case = C7.mk_case()
    payload = {"post": case["post"], "answer": T.answer(case), "candidates": T.ROWS}
    input_path = tmp_path / "post.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    backend = Path(__file__).resolve().parents[1]
    completed = subprocess.run(
        [sys.executable, "-m", "scripts.c6_unified_assessment", str(input_path)],
        cwd=str(backend), capture_output=True, text=True, timeout=180)
    assert completed.returncode == 0, completed.stderr[-2000:]
    out = json.loads(completed.stdout)
    c6_runner.validate(out)
    assert "enrichment" not in out
    assert c7.digest(out["final"]) == c7.digest(c6_only()["final"])


# --- 12. no live network, no paid call, no private material ------------------------------------

def test_the_discovery_path_makes_no_network_call_of_its_own():
    import inspect
    source = inspect.getsource(discovery)
    for client in ("import httpx", "import requests", "urllib.request", "import aiohttp",
                   "import socket"):
        assert client not in source
    assert discovery.authorization_block(DISCOVERY_AUTH)["paid_provider_request_authorized"] is False


def test_discovery_diagnostics_carry_no_post_text():
    diagnostics = []
    out = run(official_search(), diagnostics=diagnostics)
    dumped = json.dumps(diagnostics, ensure_ascii=False)
    assert C7.MK_POST not in dumped
    assert "Mahkamah Konstitusi menggelar" not in dumped
    assert any(row["code"].startswith("C7_DISCOVERY_") for row in diagnostics)
