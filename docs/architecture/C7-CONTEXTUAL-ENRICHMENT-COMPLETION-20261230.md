# C7 contextual intelligence and evidence enrichment (30 December 2026)

C7 is complete as an **offline capability**: the C6 engine can now conditionally execute an
independently validated enrichment path that reads authorized external references through a real
adapter with mocked network responses, keeps the provenance of every reference, and consolidates
the result without touching the source-only assessment.

**No live external request was made, no paid provider call was made, no V6 reference, decision or
review revision was changed, and nothing was deployed, merged or wired into Human Review.** C7
accuracy against the live web is unmeasured: an offline enrichment is a working path, not an
accurate one.

## 1. Actual code changes

| File | Change |
| --- | --- |
| `backend/app/assessment_c7_contract_20261230.py` | new — evidence bases, targets, reference record, block validation |
| `backend/app/assessment_c7_eligibility_20261230.py` | new — deterministic enrichment plan |
| `backend/app/assessment_c7_retrieval_20261230.py` | new — authorized, allowlisted, bounded retrieval adapter |
| `backend/app/assessment_c7_geography_20261230.py` | new — venue-first role classification, R02-canonical names |
| `backend/app/assessment_c7_enrichment_20261230.py` | new — finding validation, conflicts, provenance |
| `backend/app/assessment_c7_runner_20261230.py` | new — C6 then conditional C7, one callable path |
| `backend/tests/test_c7_contextual_enrichment_20261230.py` | new — 25 offline tests |
| `backend/app/assessment_c6_contract_20261230.py` | `GEOGRAPHY_ROLES` gains `HEARING_VENUE`, `INSTITUTION_NAME`, `PUBLISHER_LOCATION` (additive; no accepted value changes) |
| `backend/app/assessment_phase2_exec_20261230.py` | the Phase 2 prompt's role list matches the contract and states that a venue is never an incident location |

Nothing else was modified. No frontend file, no V6 module, no private store, no benchmark dataset.

## 2. Modules implemented or reused

Reused unchanged:

* `backend/app/unified_ai/web.py` — `OFFICIAL` domain list, `safe_url()`, `addresses()`,
  `parse_html()`, `parse_pdf()`. The parsers are pure and are called as they are.
* `backend/app/assessment_c6_runner_20261230.py` — C7 wraps `assess()`, never replaces it.
* `backend/app/assessment_consolidation_20261230.py` — the consolidated record is read, never written.
* `backend/app/geography_resolution_20261225.py` — the R02 resolver, so province and regency names
  come from the registry rather than from a rule's own vocabulary.
* `backend/app/assessment_c6_contract_20261230.py` — the delta contract and its verbatim-quote rule
  are untouched; C7 has its own contract instead of widening it.

New: the six `assessment_c7_*` modules in section 1.

Why `web.py` was not reused as the whole adapter: `read_page()` resolves DNS itself, so it cannot be
exercised offline, and it treats any reachable page as a usable source. `fetch_reference()` keeps its
safety model (HTTPS only, allowlist, per-hop public-address pinning, bounded bytes, redirect cap,
HTML/PDF only) and takes the resolver and the HTTP client as arguments, which is what makes a fixture
a stand-in for the network instead of a separate code path.

## 3. Retrieval authorization design

`retrieval.authorization_block()` normalizes an authorization; anything missing leaves it
unestablished and no request is attempted.

| Field | Meaning | Default |
| --- | --- | --- |
| `matter_id` | the matter this retrieval belongs to | required |
| `approved_by` | who authorized it | required |
| `retrieval_authorized` | explicit grant for retrieval | `false` |
| `allowlist` | domains requested; intersected with `web.OFFICIAL`, never widened | `web.OFFICIAL` |
| `max_requests` | total network operations, discovery included | 3, ceiling 6 |
| `timeout_s` | per-request bound | 8.0 |
| `live_retrieval_authorized` | permits the real transport | `false` |

Guarantees, each enforced in code:

* **Allowlist.** A requested domain outside `web.OFFICIAL` is recorded in `rejected_domains` and
  dropped; a URL outside the resulting list is refused before any DNS lookup.
* **Bounded.** Every network operation is counted against `max_requests`; exhaustion records
  `BUDGET_EXHAUSTED`. Redirects are capped at 3 and re-validated per hop.
* **No retry.** `attempts` is 1 per request id. A failure is a status with a reason.
* **Idempotency.** A request id is `sha256(matter, field, query)[:16]`; a cached id returns
  `CACHED` without a second fetch.
* **Fail-closed.** No discovery channel, no allowlisted candidate, an unreadable page, a timeout, a
  stale or undated reference, and a non-public DNS answer all end in `UNAVAILABLE` with the reason
  kept. None of them produces a finding.
* **Private diagnostics.** Diagnostics carry codes, field names, request ids and digests — never post
  text and never an excerpt. A test asserts the post text is absent from the serialized diagnostics.
* **Live transport.** Refused unless `live_retrieval_authorized` is set; this milestone never sets it.

## 4. Contract versions

| Contract | Version |
| --- | --- |
| C7 enrichment | `C7_ENRICHMENT_20261230_1` |
| C6 → C7 interface | `C6_TO_C7_20261230_1` |
| Reference record | `C7_REFERENCE_20261230_1` |
| Enrichment execution | `C7_ENRICHMENT_EXEC_20261230_1` |
| Plan | `C7_ELIGIBILITY_20261230_1` |
| Retrieval | `C7_RETRIEVAL_20261230_1` |
| Geography | `C7_GEOGRAPHY_20261230_1` |
| Finding validation | `C7_ENRICHMENT_VALIDATION_20261230_1` |
| Runner | `C7_ASSESSMENT_20261230_1` |

Evidence bases: `SOURCE_EXPLICIT`, `EXTERNALLY_VERIFIED`, `INFERRED`, `UNRESOLVED`. Only the first
two may be stated as established; an `INFERRED` item is a hypothesis and the validator rejects any
block that presents one as verified.

## 5. Geographic-role mapping

| Role | Means | May carry the electoral attribution? |
| --- | --- | --- |
| `HEARING_VENUE` | where a hearing, trial or proceeding was held | **no** — new in C7 |
| `ACTIVITY_LOCATION` | where an activity happened (meeting, campaign event) | no |
| `INCIDENT_LOCATION` | where the post puts the reported incident | yes |
| `ELECTION_LOCATION` | where an election was held or contested | yes |
| `AFFECTED_LOCATION` | where the reported effect fell | no |
| `INSTITUTIONAL_JURISDICTION` | an office's own area of authority | no |
| `HISTORICAL_OFFICE` | an office a person held | no |
| `PUBLISHER_LOCATION` / `PUBLISHER` | a publisher or account reference | no |
| `INSTITUTION_NAME` | an institution's own name, never a place of conduct | no |
| `MENTION_ONLY` | named without a role the rules can support | no |

The Phase 1 and Phase 2 vocabularies are now one set: `contract.GEOGRAPHY_ROLES` contains every role
the V6 rules emit (`PUBLISHER_LOCATION`, `INSTITUTION_NAME`) plus `HEARING_VENUE`, and a test asserts
the containment both ways. Before this, a V6-shaped P202 correction naming `INSTITUTION_NAME` was
rejected as `INVALID_ROLE`.

Classification order is venue first. `sidang` remains an incident verb in the V6 rules, which is why
the same sentence used to yield `INCIDENT_LOCATION`; the C7 classifier asks the venue question
before the incident question and additionally requires a locative, so "Mahkamah Konstitusi" in a
sentence with no `di …` is not a venue.

Attribution reads only `INCIDENT_LOCATION` and `ELECTION_LOCATION`. A venue therefore cannot become
the electoral attribution, and `province_regency` is never written by C7 at all — `c7.forbidden()`
refuses the field, and a test asserts the validator raises on a finding that names it.

Administrative values are R02 names: `Jakarta` resolves to `DKI Jakarta`, `Jakarta Pusat` to
`Kota Administrasi Jakarta Pusat`, and `Bogor` stays `UNRESOLVED` because R02 cannot choose between
Kabupaten and Kota Bogor.

## 6. Demonstrated mocked end-to-end execution

`assessment_c7_runner_20261230.assess()` runs the real C6 engine, the real plan, the real adapter and
the real validation; only the discovery channel and the HTTP client are injected.

Worked example (synthetic post, not V6 material): a post reports that the Constitutional Court held a
preliminary hearing, gives the date, and never says where. Phase 1 leaves geography empty. The plan
marks `LOCATION_EVENT` `ELIGIBLE / EVENT_VENUE_UNSTATED`, skips the incident jurisdiction (`NO_INCIDENT_PLACE`),
the date (`ALREADY_STATED`), the claim nature (`NO_MATERIAL_UNCERTAINTY`) and identity
(`ALREADY_RESOLVED`), and marks `OFFICIAL_DOCUMENT` eligible. Authorized retrieval reads two
allowlisted fixture pages and the enrichment block records:

* `location.event_venue` — `EXTERNALLY_VERIFIED`, role `HEARING_VENUE`, place
  `Kota Administrasi Jakarta Pusat` / `DKI Jakarta`, with url, publisher
  (`Mahkamah Konstitusi Republik Indonesia`), publication date, retrieval date, excerpt, subject,
  sha256 digest and `VERIFIED`;
* `reference.document` — `EXTERNALLY_VERIFIED` with the document title and type;
* `source_only` — the source-only attribution stays `province: null`,
  `UNRESOLVED_MULTIPLE_OR_ABSENT`, and `final_unchanged: true`.

The same path refuses, with the reason kept and no finding:

| Fixture | Outcome |
| --- | --- |
| reference that only states the institution's address | `INSTITUTION_HEADQUARTERS_ONLY`, hypothesis recorded, never verified |
| reference about a different body's meeting | `EVENT_NOT_MATCHED` |
| venue-shaped reference offered as the incident jurisdiction | `VENUE_AS_JURISDICTION` |
| venue in ambiguous `Bogor` | finding kept as `PARTIALLY_VERIFIED`, province `Jawa Barat`, regency `null` |
| two references naming different cities | `CONFLICTING`, both findings withheld |
| no allowlisted candidate | `UNAVAILABLE`, `NO_ALLOWLISTED_SOURCE` |
| no `retrieval_authorized` | `NOT_AUTHORIZED`, discovery never called |
| no `live_retrieval_authorized` | `UNAVAILABLE`, `LIVE_RETRIEVAL_NOT_AUTHORIZED` |

## 7. Regression-test results

Command: `python -m pytest tests/ -q -p no:randomly` inside the `api` container.

```
25 passed   tests/test_c7_contextual_enrichment_20261230.py
288 passed  tests/ -k "v6 or benchmark or review_page"
1364 passed, 5 errors  tests/ -k "c5 or c6 or v6 or geography or assessment"
6108 passed, 8 failed, 9 skipped, 15 errors, 142 subtests passed   (full suite)
```

The 8 failures and 15 errors are pre-existing and environmental, not C7:

* `test_dania_*` (3) — `pdftotext` is not installed in this image (`Install poppler-utils…`);
* `test_gate1_*` and `test_inbox_*` (5) — frontend source assertions; no frontend file was touched;
* `test_dev1_postgres_activation.py` (15 errors) — the suite requires
  `Explicit disposable loopback CI database required`.

Two representative causes were opened and read directly; the counts match the previously recorded
baseline (8 failed, 15 errors, 9 skipped, 142 subtests).

## 8. Remaining limitations

* Retrieval accuracy against the live web is unmeasured. Every reference in the tests is a fixture.
* Discovery is a caller-supplied channel. C7 does not own a search provider, and a run without one
  fails closed rather than guessing URLs.
* The timeout is enforced after the read completes (`elapsed_s > timeout_s` marks `RETRIEVAL_TIMEOUT`),
  because the injected client owns its own socket timeout. A live transport should pass the bound to
  the client, as `_live_fetch` does.
* Place extraction reads comma-, semicolon- and full-stop-separated segments of the venue sentence.
  A venue written without punctuation and without a registry-form place name resolves nothing, which
  is the safe direction but does lose some real cases.
* `IDENTITY_ALIAS` is deliberately never satisfied from a public page: a person's identity comes from
  the R01 registry. The target is planned and refused, not silently dropped.
* The V6 proposal rules still classify `sidang` as an incident verb. C7 does not change them, because
  three of the five V6 posts contain that word and a rule change could move a frozen proposed value.
  The correction lives in the C7 classifier and in the Phase 2 prompt instead.
* No officer-facing route, worker or UI exposes the enrichment block. It is a library path only.

## 9. What still requires authorization before live retrieval

1. A written retrieval authorization naming `matter_id`, `approved_by` and `retrieval_authorized`.
2. An approved domain list — the current one is `web.OFFICIAL` and nothing else.
3. `live_retrieval_authorized` for the transport, which this milestone never sets.
4. A decision on the discovery channel and on who may operate it.
5. A retention and snapshot policy for retrieved excerpts: the block stores a sha256 of the excerpt,
   not the document, and that choice needs confirming before any real reference is relied on.
6. For a paid provider, the existing C6 authorization rules still apply and are untouched; C7 itself
   never authorizes a provider request.

## 10. Engineering-completion status

**Complete as an offline capability, pending live authorization.** The completion criterion holds in
the tested code: C6 conditionally executes an independently validated enrichment path, retrieval runs
through a real adapter against mocked responses, external provenance is preserved field by field, and
consolidation leaves the source-only and Phase 2 records byte-identical (asserted by digest in every
enrichment test).

Not done, by instruction: no live external request, no paid provider call, no staging deployment, no
merge, no reference freeze, no R03 policy change, no Human Review integration.

## 11. V6 calibration and generated CI files

* The V6 package is untouched: no reference value, no decision, no review revision, no 120-field
  contract change. `288` V6/benchmark/review tests pass unchanged.
* `release-manifests/*.json` and `ci-diagnostics/*.json` were read: they contain a version, a source
  commit, an image reference and digest, a run URL, a run id, a status and
  `no_provider_calls: true`. No post text, no excerpt, no secret, no private diagnostic. A scan for
  credential-shaped and post-shaped keys returned nothing. No file was rewritten and no history was
  changed.
