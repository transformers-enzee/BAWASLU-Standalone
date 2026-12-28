# C4 geographic roles — implementation (2026-12-28)

Implements the approved geographic-role milestone from
`C4-GEOGRAPHIC-ROLE-PROPOSAL-20261228.md`, with the **revised scope the approval set**: a C4-local
prompt clarification plus **warning-only** evidence-consistency checks, versioned as
`C4_GEO_CHECKS_20261228_1` / `LAYER1_PROMPT_20261225_9`, on `feat/dev1-intelligence-engine` only.

No provider request was made, no wire schema, resolver, frozen reference or recorded canary
result changed, and **no check changes a geographic role**. The recorded V5-079 prediction is
still the prediction it was; what is new is that it is now reported as evidence-inconsistent.

## 1. What changed, and only this

| File | Change |
| --- | --- |
| `backend/app/assessment_context_c4_20261225.py` | `GEO_NOTE`; `PROMPT_VERSION` → `LAYER1_PROMPT_20261225_9`; `GEO_CHECKS_VERSION`; `CONSTITUENCY_CUES`, `JUDICIAL_VENUE_CUES`, `INSTITUTION_CUES`, `ROLE_EVIDENCE_CUES`; `_mention_sentence`, `_named_subunit`, `_nested_mentions`, `geo_role_checks`, `record_geo_checks`; `system_prompt()` includes the note; `validate_context_c4` keeps `role_raw`, records `geo_checks` and `geo_checks_version`; `identifiers()` gains `geo_checks` |
| `backend/app/assessment_layer1_c4_20261225.py` | `EXPECTED_PROMPT` → `_9`; `EXPECTED_GEO_CHECKS`; the preflight reads `geo_checks` from the live module, reports `prompt_has_geo_note`, and fails on drift of either |
| `backend/app/ai_test_set_c4_20261225.py` | the cache identity names `geo_checks` (a cached answer must not be reused under different geographic checks), the preflight compares it, the run report records it |
| `backend/scripts/c4_canary.py` | `EXPECTED["prompt_version"]`, `EXPECTED["geo_checks"]`; the plan, the run record and the history carry `geo_checks_version` |
| `backend/tests/fixtures/c4_geography_role_fixtures_20261228.json` (new) | the 12 approved fixtures |
| `backend/tests/test_c4_geography_roles_20261228.py` (new) | 66 tests: the 12 fixtures, six positive controls, four negative controls, the frozen V5-079 control, and the version/prompt assertions |
| `backend/tests/test_c4_offline_calibration_20261228.py` | the identifier assertion follows the two new versions |
| six existing C4 test modules | the asserted prompt version moves to `_9` |

`assessment_context_c3_20261225.py` is **not** modified: `ROLE_NOTE`, C3's prompt version
(`LAYER1_PROMPT_20261225_7`) and C1/C2 are untouched. `geography_resolution_20261225.py` is not
modified either; the checks only *read* its existing `_matches` helper to tell a named regency
inside a constituency from an unnamed one.

## 2. The prompt block

`GEO_NOTE` is C4-local, inserted after C3's `ROLE_NOTE` in the C4 system prompt, so the
clarification applies where the roles are used without editing the frozen C3 prompt. It states:

* `INCIDENT_LOCATION` is where the post establishes the underlying conduct or the incident itself
  happened.
* `AFFECTED_LOCATION` covers a place **or an electoral constituency** affected by conduct or an
  action — past, ongoing, alleged, proposed or anticipated.
* `ACTIVITY_LOCATION` is where a reported activity happened (hearing, meeting, press conference,
  announcement).
* `INSTITUTIONAL_JURISDICTION` never establishes an incident location on its own.
* `MENTION_ONLY` is the role for a place the post gives no evidence about.
* `PUBLISHER` is publisher geography, not event geography.
* Do not assign `INCIDENT_LOCATION` only because a constituency is named in an allegation — a
  constituency whose result is affected is `AFFECTED_LOCATION`.
* **A constituency is still `INCIDENT_LOCATION` when the post does establish the conduct there;
  no place takes a role from its name alone.**
* A court or hearing venue is where the proceeding happened, never where the conduct happened.
* When the post gives no place for the conduct, report no `INCIDENT_LOCATION` — an empty incident
  geography is a correct answer.

Cost: 1,495 characters, 233 words, ≈ 326 tokens — about +4.9% of the 6,618 input tokens the
V5-079 canary reported. The whole C4 system prompt is 5,695 characters.

## 3. The five checks

All five are **WARN**. A finding is recorded in `context.geo_checks` and as its own diagnostic;
nothing is demoted, promoted, invented or suppressed.

| Code (diagnostic `C4_GEO_…`) | Trigger | Evidence scanned | Reach on the 150-post corpus |
| --- | --- | --- | --- |
| `CONSTITUENCY_AS_INCIDENT` | an `INCIDENT_LOCATION` row whose mention or own sentence names a `daerah pemilihan`/`dapil`, **and** whose sentence names no registry regency or city inside it | mention, then the post sentence carrying the mention | 1 post (V5-079) |
| `VENUE_AS_INCIDENT` | an `INCIDENT_LOCATION` row whose mention itself names a judicial venue (`pengadilan`, `ruang sidang`, `mahkamah`) | the mention only | 20 posts carry a judicial venue word |
| `INSTITUTION_AS_INCIDENT` | an `INCIDENT_LOCATION` row whose mention names an institution (`bawaslu`, `kpu`, `mahkamah`) | the mention only | institutions are named in most supervision posts |
| `ROLE_UNSUPPORTED` | a row whose mention and own sentence carry none of the declared role's evidence cues | mention, then the sentence | not measurable offline (needs model roles) |
| `ROLES_CONFLATED` | two rows whose mentions are nested (one contains the other) and carry different roles, one of them `INCIDENT_LOCATION` | the mention pair | not measurable offline |

Why the sentence, not the quote: a model may return a minimal quote (`Jawa Timur VI`) that drops
the words `daerah pemilihan`. The sentence that carries the mention cannot be minimised by the
answer. Why the mention for venues and institutions: a venue or an institution named as the
mention *is* the venue or the institution, and scanning a whole sentence would let a courtroom
mentioned in another clause demote a genuine incident place — the negative control
`test_a_venue_in_another_clause_never_touches_a_real_incident_place` holds that line.

`ROLE_EVIDENCE_CUES` is deliberately broad and content-bearing (activity words, institution
names, publisher words) rather than preposition-based, so the check reports a role that has no
evidence of its own rather than a role that merely reads awkwardly.

## 4. Raw versus validated role

Every validated location row now carries both:

```python
{"mention": …, "quote": …, "role": "INCIDENT_LOCATION", "province": …,
 "role_raw": "INCIDENT_LOCATION", …}
```

`role_raw` is set from the answer before any rule runs, so the existing proposed-action demotion
(which does change a role, and is untouched by this milestone) can never hide what the model
said. Each `geo_checks` finding also carries `role_raw` and `role`, so a reviewer sees the
answer's role and the validated role side by side. With warning-only checks the two are equal
for every row in this milestone — asserted for all 12 fixtures.

## 5. Unnamed administrative areas (V5-079)

**How the model handled it:** not at all. The recorded canary's `locations` contain two rows —
`Jawa Timur VI` (`INCIDENT_LOCATION`) and `Jakarta` (`ACTIVITY_LOCATION`). The counted set
`empat kabupaten/kota` was never reported, so the phrase's containment was lost at extraction.

**What the current contract can preserve**, measured by running the frozen post with a third row
for the counted set:

```
affected_provinces: ['35'] event: []
  empat kabupaten/kota   role=AFFECTED_LOCATION prov=    basis=UNKNOWN         regency= derived_from=
  Jawa Timur VI          role=AFFECTED_LOCATION prov=35  basis=REGISTRY_DERIVED regency= derived_from=ROW_LEVEL
  Jakarta                role=ACTIVITY_LOCATION prov=31  basis=REGISTRY_DERIVED regency= derived_from=ROW_LEVEL
unknown_locations: ['empat kabupaten/kota']
post provinces: [('31', 'EXPLICIT'), ('35', 'EXPLICIT')]
```

| Requirement | Supported? |
| --- | --- |
| The fact that four areas are referenced | **Only as free text** in `mention` (`"empat kabupaten/kota"`). There is no count field, and no validator can read a cardinality out of a mention without parsing prose |
| The absence of their individual names | **Yes**, implicitly and safely: `regency_city ""`, `basis UNKNOWN`, listed in `unknown_locations`. `mention ∈ quote` makes an invented regency structurally impossible |
| Their relationship to the affected constituency | **No.** The row carries no province here, because the post establishes two provinces so the post-level fallback does not apply. The relationship survives only through the *dapil's* row, and only when both rows share a resolvable province |

**Limitation, documented, not changed.** The wire schema (`{mention, quote, role, province}`) has
no place for a counted set's cardinality, for an explicit "identity unknown" marker, or for a
containment link to the constituency. Two separate solutions are proposed for a later milestone
and are **not** implemented here:

1. *Wire*: add optional `count` (integer) and `parent_mention` (a mention of another row in the
   same answer) to the location row — a schema change, so it needs its own approval and a wire
   contract bump.
2. *Resolver*: let a row inherit the province of a row whose quote contains it
   (`derived_from: "CONTAINED_IN"`), which fixes the relationship without a schema change but
   changes resolver output, which this milestone forbids.

Until one of those lands, the correct behaviour is what the fixtures assert: report the counted
set if the answer reports it, keep its identity unknown, and never invent a regency.

## 6. Versioning

| Version | Where it is recorded |
| --- | --- |
| `C4_GEO_CHECKS_20261228_1` | `identifiers()["geo_checks"]`, `context.geo_checks_version`, the layer1 preflight (`EXPECTED_GEO_CHECKS`), the test-set cache identity, the canary `EXPECTED`, plan, run record and history |
| `LAYER1_PROMPT_20261225_9` | `PROMPT_VERSION`, `EXPECTED_PROMPT`, the test-set identity, the canary, six test modules |

Cache identity changes twice (prompt and geographic checks), so no validated answer is reused
across the correction. Historical records keep their own identifiers: the recorded V5-079 canary
still names `LAYER1_PROMPT_20261225_8` and no geographic checks, and it is not rescored.

## 7. Verification

| Check | Result |
| --- | --- |
| New module | 66 passed |
| Focused set — geographic roles, offline calibration, contract, conduct class, date representation, canary, integration, C3 geography, province-attribution safety, V5-079 preparation | 446 passed, 0 failed |
| Full backend suite | **5,274 passed, 8 failed, 9 skipped, 15 errors** |
| Baseline comparison | the documented pre-existing baseline is 5,208 passed with the same 8 failures and 15 errors; the delta is exactly the 66 new tests. None of the failing modules (`dania_*`, `gate1_*`, `inbox_*`, `dev1_postgres_activation`) references the C4 context module, the geographic checks or a geography role |
| False positives across existing fixtures | **0 findings over 70 location rows** in every fixture file that carries a post |
| False positives across the 12 new fixtures with correct roles | **0 findings** |
| V5-079 control | the recorded roles raise exactly one finding, `CONSTITUENCY_AS_INCIDENT`, and the roles and buckets are unchanged (`event ["35"]`, `affected []`); the frozen reference's own roles raise none |
| Unnamed set | measured as in §5 |

Which checks detect genuine inconsistencies: `CONSTITUENCY_AS_INCIDENT` detects the V5-079
failure; `VENUE_AS_INCIDENT`, `INSTITUTION_AS_INCIDENT`, `ROLE_UNSUPPORTED` and
`ROLES_CONFLATED` each detect their own control case and fire on nothing in the existing
fixtures. None of them fires on a correct fixture, including the constituency case where the
post does place the conduct at a named regency inside the district.

## 8. What this does not claim

* **The model's behaviour is unverified.** Nothing here shows that a model reading V5-079 will now
  choose `AFFECTED_LOCATION`. That needs a paid run, which was not authorised and was not made.
* **The recorded prediction is not corrected.** V5-079's `geographic_roles` remains a MISMATCH in
  its own record; the new diagnostic only makes the inconsistency visible.
* **No accuracy claim.** The 12 fixtures are synthetic; a pass says the checks report what they
  should, not that the roles are right in the wild.

## 9. Is automatic demotion justified?

**Not yet — it stays deferred.** The evidence supports reporting, not rewriting:

* A demotion would have changed V5-079's role to the reference's, which is exactly why it is
  tempting, but that is one labelled post. The corpus has one geography-labelled post and the
  fixtures are synthetic, so the false-positive rate of a demotion is unknown.
* `CONSTITUENCY_AS_INCIDENT` cannot distinguish "the district whose result was affected" from
  "the district in which the conduct happened, stated at district granularity" when the sentence
  names no regency. In the second case demoting would suppress a supported incident location —
  which the approval explicitly forbids.
* `ROLE_UNSUPPORTED` and `ROLES_CONFLATED` are cue-based guards, not readings of the sentence.

What would justify a later demotion milestone: a paid run whose diagnostics preserve the raw row
quotes, so the cue sets can be measured against real answers, plus geography labels for more than
one post. Until then the checks stay a review aid.
