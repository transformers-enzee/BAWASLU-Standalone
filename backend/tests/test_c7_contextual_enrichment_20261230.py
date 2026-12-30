"""C7 contextual enrichment: the fourteen required scenarios, offline and end to end.

Every case runs the production C6 runner and then the production C7 path. The only fakes are the
two that must be fakes: the discovery channel that would return candidate URLs and the HTTP client
that would fetch them. Both are injected through the same arguments the live transport uses, so the
code under test is the code that would run, and no request leaves the process.

What a pass shows: C7 researches only a gap the post genuinely leaves, accepts a venue only from an
event-specific authorized reference, never turns a venue into the location of an alleged violation,
and leaves the source-only record and the Phase 2 corrections byte-identical. It is not evidence of
retrieval accuracy against the live web, and no provider is called.
"""
import copy
import json

import pytest

import test_c5_unified_pipeline_20261229 as T
from app import assessment_c6_contract_20261230 as c6_contract
from app import assessment_c6_runner_20261230 as c6_runner
from app import assessment_c7_contract_20261230 as c7
from app import assessment_c7_eligibility_20261230 as eligibility
from app import assessment_c7_enrichment_20261230 as enrichment
from app import assessment_c7_geography_20261230 as geo
from app import assessment_c7_retrieval_20261230 as retrieval
from app import assessment_c7_runner_20261230 as runner
from app import v6_reference_rules_20261230 as v6

AUTH = {"matter_id": "MATTER-C7-OFFLINE-1", "approved_by": "OFFLINE_TEST_AUTHORIZATION",
        "retrieval_authorized": True, "max_requests": 4, "timeout_s": 5}
PUBLIC_IP = "93.184.216.34"

# --- synthetic posts ----------------------------------------------------------------------------

# A proceeding the post describes without ever saying where it was held.
MK_POST = ("Mahkamah Konstitusi menggelar sidang pemeriksaan pendahuluan atas perkara "
           "perselisihan hasil pemilihan pada Senin (5/10/2026). Ketua Mahkamah Konstitusi "
           "memimpin sidang dan menjadwalkan sidang lanjutan pada Rabu (7/10/2026).")

# The same proceeding, with the venue stated in the post itself.
VENUE_POST = ("Mahkamah Konstitusi menggelar sidang pemeriksaan pendahuluan atas perkara "
              "perselisihan hasil pemilihan di Ruang Sidang Pleno Mahkamah Konstitusi, Jakarta "
              "Pusat, pada Senin (5/10/2026). Ketua Mahkamah Konstitusi memimpin sidang.")


def mk_case(post=None):
    """The Phase 1 answer for the synthetic hearing post, in the C4 wire shape C5 accepts."""
    return {"key": "C7-MK-01", "post": post or MK_POST,
            "relevance": {
                "ER01": {"state": "Y", "quote": "sidang pemeriksaan pendahuluan"},
                "ER02": {"state": "Y", "quote": "perkara perselisihan hasil pemilihan"}},
            "screening": {}, "others": "NNN",
            "context": {
                "locations": [],
                "activities": [{"mention": "sidang pemeriksaan pendahuluan",
                                "quote": "sidang pemeriksaan pendahuluan",
                                "activity_type": "HEARING"}],
                "dates": [{"value": "5 Oktober 2026", "quote": "Senin (5/10/2026)",
                           "kind": "EVENT_DATE"}],
                "event_anchor": {"value": "sidang pemeriksaan pendahuluan",
                                 "quote": "sidang pemeriksaan pendahuluan",
                                 "anchor_class": "FORMAL_ELECTORAL_ADMIN_EVENT"},
                "anchor_status": "ANCHORED",
                "anchor_note": "a hearing is a substantive proceeding",
                "summary_en": "The Constitutional Court held a preliminary hearing.",
                "summary_id": "Mahkamah Konstitusi menggelar sidang pendahuluan.", "clues": []},
            "c5": {"actors": [], "type_claims": [],
                   "confidence": {"relevance": "MEDIUM", "geography": "MEDIUM",
                                  "screening": "LOW", "actors": "LOW"}}}


def venue_case():
    """The same post, but with the venue in the source text."""
    case = mk_case(VENUE_POST)
    case["context"]["locations"] = [{
        "mention": "Jakarta Pusat",
        "quote": "di Ruang Sidang Pleno Mahkamah Konstitusi, Jakarta Pusat",
        "role": "ACTIVITY_LOCATION"}]
    return case


# --- mocked network -----------------------------------------------------------------------------

MK_PAGE = """<html><head>
<title>Sidang Pemeriksaan Pendahuluan Perkara Perselisihan Hasil Pemilihan</title>
<meta property="article:published_time" content="2026-10-05T09:00:00+07:00">
</head><body>
<p>Mahkamah Konstitusi menggelar sidang pemeriksaan pendahuluan atas perkara perselisihan hasil
pemilihan pada Senin, 5 Oktober 2026.</p>
<p>Sidang digelar di Ruang Sidang Pleno Mahkamah Konstitusi, Jakarta Pusat, dan dipimpin langsung
oleh Ketua Mahkamah Konstitusi.</p>
<p>Majelis hakim mendengarkan keterangan para pihak, lalu menjadwalkan sidang lanjutan pada Rabu,
7 Oktober 2026.</p>
</body></html>"""

# The failure mode this milestone exists to prevent: the institution's own address offered as if it
# were the venue of this hearing.
SEAT_PAGE = """<html><head><title>Alamat Kantor Mahkamah Konstitusi</title>
<meta property="article:published_time" content="2026-10-05">
</head><body>
<p>Sidang pemeriksaan pendahuluan digelar di kantor pusat Mahkamah Konstitusi, Jalan Medan Merdeka
Barat, Jakarta Pusat, menurut keterangan resmi lembaga tersebut.</p>
<p>Kantor pusat Mahkamah Konstitusi beralamat di Jalan Medan Merdeka Barat dan dibuka pada hari
kerja untuk layanan informasi publik.</p>
</body></html>"""

AMBIGUOUS_PAGE = """<html><head><title>Sidang di Pengadilan Negeri Bogor</title>
<meta property="article:published_time" content="2026-10-05">
</head><body>
<p>Mahkamah Konstitusi menggelar sidang pemeriksaan pendahuluan atas perkara perselisihan hasil
pemilihan pada Senin, 5 Oktober 2026.</p>
<p>Sidang digelar di Ruang Sidang Pengadilan Negeri, Bogor, dan majelis hakim mendengarkan
keterangan para pihak sebelum menjadwalkan sidang lanjutan.</p>
</body></html>"""

OTHER_MATTER_PAGE = """<html><head><title>Rapat Koordinasi KPU</title>
<meta property="article:published_time" content="2026-10-05">
</head><body>
<p>Komisi Pemilihan Umum menggelar rapat koordinasi di Jakarta pada Senin, 5 Oktober 2026 untuk
membahas kesiapan logistik pemungutan suara.</p>
<p>Rapat itu dihadiri perwakilan daerah dan membahas jadwal distribusi perlengkapan pemungutan
suara ke seluruh wilayah.</p>
</body></html>"""

BANDUNG_PAGE = """<html><head><title>Sidang Pemeriksaan Pendahuluan</title>
<meta property="article:published_time" content="2026-10-05">
</head><body>
<p>Mahkamah Konstitusi menggelar sidang pemeriksaan pendahuluan atas perkara perselisihan hasil
pemilihan pada Senin, 5 Oktober 2026.</p>
<p>Sidang digelar di Ruang Sidang Pengadilan Negeri Bandung, Jawa Barat, menurut keterangan resmi
yang disampaikan kepada wartawan.</p>
</body></html>"""


DATE_PAGE = """<html><head><title>Putusan Perkara Dugaan Politik Uang</title>
<meta property="article:published_time" content="2026-12-10">
</head><body>
<p>Pengadilan Negeri Surabaya memutus perkara dugaan politik uang dengan amar bahwa tim kampanye
terbukti melakukan politik uang pada pemilihan Wali Kota Surabaya.</p>
<p>Putusan dibacakan pada Kamis, 10 Desember 2026, dan salinan putusan diserahkan kepada para pihak
pada hari yang sama.</p>
</body></html>"""


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b""):
        self.status_code = status
        self.headers = headers or {}
        self.body = body
        self.closed = False

    def iter_bytes(self, chunk_size=8192):
        for index in range(0, len(self.body), chunk_size):
            yield self.body[index:index + chunk_size]

    def close(self):
        self.closed = True


class FakeClient:
    """The httpx.Client surface ``fetch_reference`` uses, answering from a fixture."""

    def __init__(self, response):
        self.response = response
        self.requests = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def build_request(self, method, url, headers=None, extensions=None):
        row = {"method": method, "url": url, "headers": headers or {}}
        self.requests.append(row)
        return row

    def send(self, request, stream=True, follow_redirects=False):
        return self.response


def page_factory(page, *, published="2026-10-05", status=200,
                 content_type="text/html; charset=utf-8"):
    def factory():
        return FakeClient(FakeResponse(status, {"content-type": content_type,
                                               "location": ""},
                                       page.encode("utf-8")))
    return factory


def fetch_for(page, **kwargs):
    """A fetch callable that runs the real adapter against a fixture instead of the network."""
    def call(url):
        return retrieval.fetch_reference(url, client_factory=page_factory(page, **kwargs),
                                         resolver=lambda host: [PUBLIC_IP],
                                         allowlist=AUTH["allowlist"] if "allowlist" in AUTH
                                         else None)
    return call


class Discovery:
    """The candidate channel, standing in for a provider search."""

    def __init__(self, urls):
        self.urls = list(urls)
        self.calls = []

    def __call__(self, query):
        self.calls.append(query)
        return [{"url": url, "title": "Fixture source", "snippet": ""} for url in self.urls]


def run(case=None, **kwargs):
    item = case or mk_case()
    return runner.assess(item["post"], T.answer(item), candidate_rows=T.ROWS, **kwargs)


def enriched(page=MK_PAGE, **kwargs):
    out = run(enrichment_authorization=AUTH,
              discovery=Discovery(["https://www.mkri.id/berita/sidang-pendahuluan"]),
              fetch=fetch_for(page), **kwargs)
    runner.validate(out)
    return out


def block_of(out):
    return out["enrichment"]


def findings_for(out, field):
    return [row for row in block_of(out)["findings"] if row["field"] == field]


# --- 1. the source states the location ----------------------------------------------------------

def test_source_stated_venue_is_never_researched():
    out = run(case=venue_case(), enrichment_authorization=AUTH,
              discovery=Discovery(["https://www.mkri.id/berita/sidang"]), fetch=fetch_for(MK_PAGE))
    runner.validate(out)
    plan = block_of(out)["plan"]
    target = next(row for row in plan["targets"] if row["target"] == "LOCATION_EVENT")
    assert target["status"] == c7.SKIPPED
    assert target["code"] == "VENUE_ALREADY_STATED"
    assert not findings_for(out, "location.event_venue")


# --- 2. an authorized official reference establishes the venue -----------------------------------

def test_authorized_reference_establishes_the_event_venue():
    out = enriched()
    assert block_of(out)["status"] == c7.ENRICHED
    finding = findings_for(out, "location.event_venue")[0]
    assert finding["basis"] == c7.EXTERNALLY_VERIFIED
    assert finding["role"] == geo.HEARING_VENUE
    assert finding["place"]["regency_city"] == "Kota Administrasi Jakarta Pusat"
    assert finding["place"]["province"] == "DKI Jakarta"
    reference = finding["reference"]
    for key in c7.REQUIRED_REFERENCE:
        assert reference[key], key
    assert reference["publisher"] == "Mahkamah Konstitusi Republik Indonesia"
    assert reference["published_at"] == "2026-10-05"
    assert len(reference["digest"]) == 64
    assert block_of(out)["provenance"]["paid_provider_request_authorized"] is False


def test_event_date_is_enriched_from_an_official_reference():
    case = next(item for item in T.CASES if item["key"] == "C5-10")
    out = runner.assess(T.base(case)["post"], T.answer(case), candidate_rows=T.ROWS,
                        enrichment_authorization=AUTH,
                        discovery=Discovery(["https://www.mahkamahagung.go.id/putusan/1"]),
                        fetch=fetch_for(DATE_PAGE))
    runner.validate(out)
    finding = findings_for(out, "event.date")[0]
    assert finding["value"] == "2026-12-10"
    assert finding["reference"]["publisher"] == "Mahkamah Agung Republik Indonesia"
    assert finding["basis"] == c7.EXTERNALLY_VERIFIED


# --- 3. an institution's headquarters is not the venue of one event -------------------------------

def test_institution_headquarters_is_rejected_and_kept_as_a_hypothesis():
    out = enriched(page=SEAT_PAGE)
    assert not findings_for(out, "location.event_venue")
    codes = [row["code"] for row in block_of(out)["rejected"]]
    assert "INSTITUTION_HEADQUARTERS_ONLY" in codes
    hypotheses = block_of(out)["hypotheses"]
    assert hypotheses and hypotheses[0]["presented_as_verified"] is False
    assert hypotheses[0]["basis"] == c7.INFERRED


# --- 4. a hearing venue is not an electoral violation location -----------------------------------

def test_hearing_venue_never_becomes_the_violation_location():
    out = enriched()
    finding = findings_for(out, "location.event_venue")[0]
    assert finding["role"] != geo.INCIDENT_LOCATION
    assert not findings_for(out, "location.incident_jurisdiction")
    attribution = block_of(out)["source_only"]["geography"]["attribution"]
    assert attribution["province"] is None
    assert attribution["attribution"] == "UNRESOLVED_MULTIPLE_OR_ABSENT"
    assert all(row["role"] != geo.INCIDENT_LOCATION for row in block_of(out)["places"])


def test_venue_reference_cannot_establish_the_incident_jurisdiction():
    request = {"target": "LOCATION_INCIDENT_JURISDICTION",
               "field": "location.incident_jurisdiction",
               "anchor_tokens": ["Mahkamah Konstitusi", "sidang pemeriksaan pendahuluan"],
               "reference": {"excerpt": ("Mahkamah Konstitusi menggelar sidang pemeriksaan "
                                         "pendahuluan pada 5 Oktober 2026. Sidang digelar di "
                                         "Ruang Sidang Pleno Mahkamah Konstitusi, Jakarta "
                                         "Pusat."),
                             "url": "https://www.mkri.id/a", "publisher": "MK",
                             "published_at": "2026-10-05", "retrieved_at": "2026-10-06T00:00:00Z",
                             "digest": c7.digest("x"), "subject": "sidang"}}
    finding, refusal, _ = enrichment._incident_jurisdiction(request)
    assert finding is None
    assert refusal["code"] == "VENUE_AS_JURISDICTION"


# --- 5. a non-electoral event location is not an electoral jurisdiction --------------------------

def test_non_electoral_venue_never_becomes_the_electoral_attribution():
    rows = [{"mention": "Jakarta Pusat", "role": geo.HEARING_VENUE,
             "quote": "Sidang digelar di Ruang Sidang Pleno, Jakarta Pusat."},
            {"mention": "Jakarta", "role": geo.INSTITUTION_NAME,
             "quote": "Kantor pusat Mahkamah Konstitusi beralamat di Jakarta."}]
    reading = geo.attribution(rows)
    assert reading["province"] is None
    assert reading["attribution"] == "UNRESOLVED_MULTIPLE_OR_ABSENT"


# --- 6. references that contradict each other ---------------------------------------------------

def test_contradicting_references_are_withheld():
    consolidated = c6_runner.assess(mk_case()["post"], T.answer(mk_case()), candidate_rows=T.ROWS)
    plan = eligibility.plan(consolidated)
    jakarta = fetch_for(MK_PAGE)("https://www.mkri.id/a")
    bandung = fetch_for(BANDUNG_PAGE)("https://www.mkri.id/b")
    jakarta.update(target="LOCATION_EVENT", field="location.event_venue", subject="sidang")
    bandung.update(target="LOCATION_EVENT", field="location.event_venue", subject="sidang")
    tokens = next(row for row in plan["targets"]
                  if row["target"] == "LOCATION_EVENT")["anchor_tokens"]
    retrieval_block = {
        "status": c7.RETRIEVED, "authorization": retrieval.authorization_block(AUTH),
        "requests": [
            {"request_id": "a", "target": "LOCATION_EVENT", "field": "location.event_venue",
             "status": c7.RETRIEVED, "reference": jakarta, "anchor_tokens": tokens},
            {"request_id": "b", "target": "LOCATION_EVENT", "field": "location.event_venue",
             "status": c7.RETRIEVED, "reference": bandung, "anchor_tokens": tokens}]}
    block = enrichment.enrich(consolidated, plan, retrieval_block)
    c7.validate(block)
    assert block["status"] == c7.CONFLICTING
    assert block["findings"] == []
    assert block["conflicts"][0]["field"] == "location.event_venue"
    assert len(block["conflicts"][0]["values"]) == 2


# --- 7. no authoritative reference is available -------------------------------------------------

def test_no_allowlisted_reference_leaves_the_assessment_untouched():
    discovery = Discovery([])
    out = run(enrichment_authorization=AUTH, discovery=discovery, fetch=fetch_for(MK_PAGE))
    runner.validate(out)
    assert block_of(out)["status"] == c7.UNAVAILABLE
    assert block_of(out)["findings"] == []
    assert any(row["reason"] == "NO_ALLOWLISTED_SOURCE" for row in block_of(out)["unresolved"])
    assert block_of(out)["final_unchanged"] is True


# --- 8. retrieval is unauthorized ---------------------------------------------------------------

def test_unauthorized_retrieval_never_touches_the_network():
    discovery = Discovery(["https://www.mkri.id/berita/sidang"])
    out = run(enrichment_authorization={"matter_id": "M-1", "approved_by": "APPROVER"},
              discovery=discovery, fetch=fetch_for(MK_PAGE))
    runner.validate(out)
    assert block_of(out)["status"] == c7.NOT_AUTHORIZED
    assert discovery.calls == []
    assert block_of(out)["requests"] == []


def test_live_transport_is_refused_without_its_own_authorization():
    out = run(enrichment_authorization=AUTH,
              discovery=Discovery(["https://www.mkri.id/berita/sidang"]))
    runner.validate(out)
    assert block_of(out)["status"] == c7.UNAVAILABLE
    reasons = [row["reason"] for row in block_of(out)["unresolved"]]
    assert "LIVE_RETRIEVAL_NOT_AUTHORIZED" in reasons
    assert block_of(out)["provenance"]["live_retrieval_executed"] is False


# --- 9. the retrieved evidence is about a different event ---------------------------------------

def test_unrelated_reference_is_rejected_as_event_mismatch():
    out = enriched(page=OTHER_MATTER_PAGE)
    assert not findings_for(out, "location.event_venue")
    assert "EVENT_NOT_MATCHED" in [row["code"] for row in block_of(out)["rejected"]]
    assert block_of(out)["final_unchanged"] is True


# --- 10. R02 cannot attribute the place unambiguously -------------------------------------------

def test_ambiguous_administrative_resolution_stays_unresolved():
    out = enriched(page=AMBIGUOUS_PAGE)
    finding = findings_for(out, "location.event_venue")[0]
    assert finding["place"]["administrative_status"] == c7.UNRESOLVED
    assert finding["place"]["regency_city"] is None
    assert finding["place"]["province"] == "Jawa Barat"
    assert finding["reference"]["verification"] == c7.PARTIALLY_VERIFIED


# --- 11. Phase 1 and Phase 2 share one role vocabulary ------------------------------------------

def test_phase2_accepts_every_role_the_phase1_rules_emit():
    assert set(v6.GEOGRAPHY_ROLES) <= set(c6_contract.GEOGRAPHY_ROLES)
    assert geo.HEARING_VENUE in c6_contract.GEOGRAPHY_ROLES
    assert "PUBLISHER" in c6_contract.GEOGRAPHY_ROLES
    from app import assessment_phase2_exec_20261230 as phase2
    for role in (geo.HEARING_VENUE, geo.INSTITUTION_NAME, "PUBLISHER_LOCATION"):
        assert role in phase2.SYSTEM_PROMPT


def test_phase2_evidence_rule_is_not_weakened_by_c7():
    """C7 adds a separate path; it must not soften the Phase 2 quote requirement."""
    import inspect
    from app import assessment_phase2_exec_20261230 as phase2
    assert "verbatim source excerpt is rejected" in c6_contract.RULE
    source = inspect.getsource(phase2)
    assert "QUOTE_NOT_IN_SOURCE" in source
    for client in ("httpx", "aiohttp", "urllib.request"):
        assert client not in source


def test_venue_role_is_classified_before_the_incident_branch():
    role, reason = geo.classify(
        "Jakarta", "Sidang pemeriksaan pendahuluan digelar di Ruang Sidang Pleno, Jakarta.")
    assert role == geo.HEARING_VENUE
    assert "venue" in reason
    incident, _ = geo.classify("Surabaya", "Warga menemukan dugaan pelanggaran di Surabaya.")
    assert incident == geo.INCIDENT_LOCATION


# --- 12. an enrichment proposes something it may not say ----------------------------------------

def test_enrichment_cannot_write_a_source_only_field():
    assert c7.forbidden("province_regency") is True
    assert c7.forbidden("geography.locations") is True
    assert c7.forbidden("location.event_venue") is False
    block = c7.empty_block(c7.ENRICHED, authorization=retrieval.authorization_block(AUTH))
    block["findings"] = [c7.finding("province_regency", basis=c7.EXTERNALLY_VERIFIED,
                                    value="DKI Jakarta", reference={
                                        "url": "https://www.mkri.id/a", "publisher": "MK",
                                        "published_at": "2026-10-05",
                                        "retrieved_at": "2026-10-06T00:00:00Z",
                                        "excerpt": "x", "subject": "sidang",
                                        "digest": c7.digest("x"),
                                        "verification": c7.VERIFIED})]
    with pytest.raises(ValueError):
        c7.validate(block)


def test_inferred_items_can_never_be_presented_as_verified():
    block = c7.empty_block(c7.PARTIAL, authorization=retrieval.authorization_block(AUTH))
    block["hypotheses"] = [{"field": "location.event_venue", "basis": c7.INFERRED,
                            "presented_as_verified": True}]
    with pytest.raises(ValueError):
        c7.validate(block)


# --- 13. skipping enrichment leaves Phase 1 and Phase 2 exactly as they were ---------------------

def test_skipping_enrichment_preserves_the_c6_record():
    c6_only = c6_runner.assess(mk_case()["post"], T.answer(mk_case()), candidate_rows=T.ROWS)
    with_c7 = run(enrichment_authorization=None)
    runner.validate(with_c7)
    assert c7.digest(c6_only["final"]) == c7.digest(with_c7["final"])
    assert c6_only["phase1_record_digest"] == with_c7["phase1_record_digest"]
    assert with_c7["enrichment"]["final_unchanged"] is True
    assert with_c7["enrichment"]["status"] == c7.NOT_AUTHORIZED


def test_enrichment_never_changes_the_consolidated_record():
    c6_only = c6_runner.assess(mk_case()["post"], T.answer(mk_case()), candidate_rows=T.ROWS)
    with_c7 = enriched()
    assert c7.digest(c6_only["final"]) == c7.digest(with_c7["final"])
    assert with_c7["enrichment"]["source_only"]["final_digest"] == c7.digest(with_c7["final"])
    assert with_c7["final"]["automatic_referral"] is False
    assert with_c7["final"]["human_review_module_touched"] is False


# --- 14. provenance, diagnostics and idempotency ------------------------------------------------

def test_provenance_and_private_diagnostics_are_preserved():
    diagnostics = []
    out = enriched(diagnostics=diagnostics)
    block = block_of(out)
    provenance = block["provenance"]
    assert provenance["authorization"]["matter_id"] == AUTH["matter_id"]
    assert provenance["references"][0]["url"].startswith("https://www.mkri.id/")
    assert provenance["references"][0]["retrieved_at"]
    assert provenance["references"][0]["digest"]
    codes = {row["code"] for row in diagnostics}
    assert any(code.startswith("C7_RETRIEVAL_") for code in codes)
    assert any(code.startswith("C7_ENRICHMENT_") for code in codes)
    dumped = json.dumps(diagnostics, ensure_ascii=False)
    assert "Mahkamah Konstitusi menggelar" not in dumped
    assert MK_POST not in dumped


def test_a_cached_request_is_not_fetched_twice():
    cache = {}
    first = run(enrichment_authorization=AUTH,
                discovery=Discovery(["https://www.mkri.id/berita/sidang"]),
                fetch=fetch_for(MK_PAGE), enrichment_cache=cache)
    second = run(enrichment_authorization=AUTH,
                 discovery=Discovery(["https://www.mkri.id/berita/sidang"]),
                 fetch=fetch_for(MK_PAGE), enrichment_cache=cache)
    runner.validate(first)
    runner.validate(second)
    assert any(row["status"] == c7.CACHED for row in second["enrichment"]["requests"])
    assert findings_for(second, "location.event_venue")


def test_budget_bounds_the_requests():
    auth = dict(AUTH, max_requests=1)
    out = run(enrichment_authorization=auth,
              discovery=Discovery(["https://www.mkri.id/berita/sidang"]), fetch=fetch_for(MK_PAGE))
    runner.validate(out)
    assert out["enrichment"]["requests"]
    assert any(row["reason"] == "BUDGET_EXHAUSTED" for row in out["enrichment"]["unresolved"])


def test_assess_or_fail_records_a_technical_status():
    out = runner.assess_or_fail("", {"contract": "NOT_A_CONTRACT"},
                                enrichment_authorization=AUTH)
    assert out["enrichment"]["status"] == c7.TECHNICAL_ERROR
    assert out["enrichment"]["automatic_referral"] is False


def test_allowlist_refuses_an_unapproved_domain():
    authorization = retrieval.authorization_block(dict(AUTH, allowlist=["example.com"]))
    assert "example.com" in authorization["rejected_domains"]
    assert authorization["allowlist"] == list(retrieval.web.OFFICIAL)
    assert retrieval.allowed("https://evil.example.org/a", authorization["allowlist"]) is False
