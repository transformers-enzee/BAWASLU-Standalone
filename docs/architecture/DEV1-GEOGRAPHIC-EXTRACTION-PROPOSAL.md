# Geographic extraction: offline diagnostic and design proposal

Status: **PROPOSED** — no engine, contract, prompt or dataset change is made by this
document. It answers the post-Group-A review: what the Phase 1 engine does with geography
today, what actually happened in V4-01, what the existing Geographic Registry can and
cannot resolve, and what should be versioned next.

Date: 2026-12-24 · Baseline: V4 Group A (run 1, five posts) · Phase 2: disabled ·
Deployment: none

---

## 1. Summary

1. **The Group A round did not run the C2 pair it recorded.** The stored answers carry the
   C1 compact contract, the C2 validator rejects them, the C1 validator reproduces their
   diagnostics exactly, and the harness set its flags after the layer had already frozen
   its mode at import. Group A measured `COMPACT_2 / PROMPT_5` while its run row says
   `COMPACT_3 / PROMPT_6`. The harness is fixed (section 2); the V4 results stay frozen
   and are **not** re-run.
2. **Geography is derived only from a role the model never defines.** The five location
   roles exist in the JSON schema enum but nowhere in the prompt, so the model has no
   instruction for choosing between them and none for filling `province`.
3. **The derivation is all-or-nothing.** `incident_geography` is populated only when every
   `INCIDENT` row resolves to exactly one province; one venue name with no registry match
   nulls the whole result (measured, section 4).
4. **There is no role for a place affected by a proposed action.** V4-01's three TPS are
   the affected area of a recommended — not held — repeat vote, and the contract has no
   role that keeps them as geography without implying the event happened.
5. **The registry already supports province resolution well.** 38 provinces, 514
   regencies; 462 of 488 regency short names resolve to exactly one regency and only one
   short name spans two provinces. Province-level attribution is the reliable target;
   regency-level attribution is inherently more ambiguous.
6. **Province identification is a coverage problem before it is an accuracy problem.** In
   V4-01 one of five reported places resolves, and the source never writes a province
   name — it names "Kabupaten Padang Pariaman" four times. The 80–90 % target must be
   measured over posts whose source names an administrative unit, otherwise it mixes
   coverage with accuracy.

---

## 2. Baseline correction: which contract Group A actually exercised

Evidence, all reproducible offline against the recorded run:

| Check | Result |
|---|---|
| Stored raw answer, V4-01, `contract` field | `PHASE1_CONTEXT_20261223_C1` |
| `validate_compact_phase1_c2(raw, source, …)` on that answer | `ValueError: Wrong compact contract` |
| `validate_compact_phase1(raw, source, …)` on that answer | accepted; diagnostics identical to the recorded ones (`QUOTE_NOT_IN_SOURCE`, `YES_DOWNGRADED_TO_UNDETERMINED`, `CONTEXT_ENTRIES_DROPPED 1`, `INCIDENT_REFERENCE_WITHOUT_CONDUCT`) |
| Container defaults at import (`COMPACT`, `C2`, `CONTRACT`, `PROMPT_VERSION`) | `True`, `False`, `LAYER1_20261223_COMPACT_2`, `LAYER1_PROMPT_20261223_5` |
| Strict schema contract enum the sender enforced | `PHASE1_CONTEXT_20261223_C1` |

Cause: `backend/app/ai_test_set_v1.py` imports `assessment_layer1_20261209` at module
level, and that module reads its mode **once, at import**, into `COMPACT`, `C2`,
`CONTRACT` and `PROMPT_VERSION`. The harness imported the test-set module before
`_prepare()` set `BAWASLU_LAYER1_CONTEXT_CONTRACT=C2`, so the constants stayed at the
COMPACT_2 pair while `_prepare()` — which calls the env-reading *functions*
(`identifiers`, `_compact_enabled`) — printed and drift-checked the C2 pair. The request,
the system prompt and the validator all used the frozen C1 constants.

Consequences:

* Group A's numbers are **C1-compact results**, not C2 results. The C2 date rule (an
  approximate date never establishes when an event happened) was never applied, and
  PROMPT_6's wording was never sent.
* The geographic conclusions in this document still hold: `_validate_context`, the role
  vocabulary, `location_candidates` and `incident_geography` are shared by both contracts.
  C2 changes only the date row and the fallback narrowing.
* The run row records identifiers it did not exercise. V4 Group A stays exactly as
  recorded; it is not re-run and its stored comparison is not edited.

Harness repair (benchmark script only — the engine, the dataset and every recorded result
are untouched):

* `_select_mode()` sets the three flags, and `main()` calls it **before** importing any app
  module.
* `_mode_constants(layer1)` reports the mode the layer itself froze, the dry plan now
  prints `layer_constants` and `layer_matches_frozen`, and the paid path refuses to send
  when they differ from the frozen pair.
* `backend/tests/test_v4_c2_benchmark_20261223.py` pins the ordering in a fresh process.
* Verified: the dry plan now reports `layer_constants = COMPACT_3 / PROMPT_6 / C2 /
  compact` and `layer_matches_frozen = true`; 25 tests pass.

---

## 3. How Phase 1 identifies geography today

All of it is derived from `context.locations[]`, one row per quoted place:

```
locations[] = {mention, quote, role, province}
```

`mention` must be a substring of `quote`, `quote` a substring of the post, and `province`
either `""` or a substring of that same `quote`. Nothing else in the answer carries
geography.

| Level | Mechanism today | Limit |
|---|---|---|
| **Province (Provinsi)** | `locations[].province`, a free string validated as a verbatim substring of the row's own quote; resolved against 38 registry provinces plus the Indonesian alias table (`Sumatera Barat`, `Jawa Tengah`, …) in `geography.py` | The prompt states only the quoting rule, never *when* to fill it. A province that is correct but not literally inside the row's quote invalidates that row's candidates — filling it can make resolution worse (measured, section 4) |
| **Regency / City (Kabupaten/Kota)** | `_exact_location_candidates` in `incident_context_v13.py`: exact name, short name (`kabupaten X` → `X`, `kab X`, `kota X` → `X`), constrained by the province when one is given; compound `A, B` only when the last segment is a known province | No containment match, so `Kantor Bawaslu Kabupaten Padang Pariaman` resolves to nothing; no curated alias table (`Solo` → nothing); same-name Kabupaten/Kota pairs return two candidates |
| **Specific incident or activity location** | `role = INCIDENT` or `ACTIVITY`; `incident_geography` is derived **only** from `INCIDENT` rows and only when *every* such row resolves to exactly one province | All-or-nothing. Venue, village, TPS and district names are deliberately never guessed into a regency, so one such row nulls the whole result |
| **Institutional jurisdiction** | `role = ORGANIZATION` or `PUBLISHER`; excluded from geography by `NON_GEOGRAPHIC_ROLES` | The exclusion is correct, but nothing positive records the jurisdiction: a Bawaslu office is dropped from geography entirely |
| **Contextual geographic mention** | `role = MENTION_ONLY`; row kept with its quote, excluded from geography | V4-01 put all five places here, so nothing established geography |

Downstream consumers: `incident_geography` → `normalise()` maps it to
`location = {province_code, regency_code}` for the reconciliation layer, and
`prepare_phase2()` raises `P202` when a `GEOGRAPHY` clue exists and either the province or
the regency is missing. `normalise()` returns `candidates: []` — R01 is not populated.

**Root cause of the V4-01 role failure:** the compact prompt tells the model how to quote a
`province` but never what `INCIDENT`, `ACTIVITY`, `PUBLISHER`, `ORGANIZATION` and
`MENTION_ONLY` mean, nor when a place is an incident location rather than a mention. The
model had five undefined labels and chose the most cautious one five times.

---

## 4. V4-01 offline diagnostic (Task 6)

Replayed from the recorded run with no provider call.

**What the model recognised.** Five places, all quoted verbatim, all `MENTION_ONLY`, all
with `province: ""`:

| Mention | Role | Registry candidates |
|---|---|---|
| Padang Pariaman | MENTION_ONLY | `13` West Sumatra / `13.05` Kabupaten Padang Pariaman |
| Kantor Bawaslu Kabupaten Padang Pariaman | MENTION_ONLY | none |
| TPS 02 Nagari Pauh Kambar Kecamatan Nan Sabaris | MENTION_ONLY | none |
| TPS 05 Nagari Manggopoh Palak Gadang Kecamatan Ulakan | MENTION_ONLY | none |
| TPS 05 Padang Toboh Ulakan Kecamatan Ulakan | MENTION_ONLY | none |

**Why the validator rejected or ignored them.** They were not rejected: all five rows are
in the accepted context with their quotes. They were *ignored for geography*:

1. `incident_geography` reads `INCIDENT` rows only, and there were none.
2. Even with the roles corrected, `_validate_context` requires **every** `INCIDENT` row to
   have candidates; the four venue rows have none, so the result is `null` anyway.
3. Filling `province: "Sumatera Barat"` does not help: the province must appear inside each
   row's own quote, and the venue quotes do not contain it — so the row loses its
   candidates and the result stays `null`.
4. The one context entry that *was* dropped is the date, not a place: value `20/2/2024`,
   quote `Selasa(20/2/2024)`. `source_date` accepts an ISO day or `d Month yyyy` only, so
   the slash form is rejected and counted under `CONTEXT_ENTRIES_DROPPED`. Under C2 the
   same value would be dropped with the reason named (`INCIDENT_DATE_DROPPED`); C2's
   approximate forms (month + year, year alone) do not cover `d/m/yyyy` either.

Measured role experiment (same answer, roles changed only):

| Roles applied | Derived `incident_geography` |
|---|---|
| all five `MENTION_ONLY` (as recorded) | `null` |
| all five `INCIDENT`, province blank | `null` — the four venue rows have no candidates |
| only `Padang Pariaman` = `INCIDENT` | `{province_code: 13, regency_city_code: 13.05}` |
| all five `INCIDENT`, province `Sumatera Barat` | `null` — the province is not inside those rows' quotes |

**What the source supports.** The post never writes `Sumatera Barat` or `Provinsi`; it
names `Kabupaten Padang Pariaman` four times and three kecamatan. So the province is
derivable, but only as **REGISTRY_DERIVED** from an administrative mention — and only if
the resolver looks at the post, not just at a single row's quote.

**Can the current C2 contract preserve the distinctions we need?** Partly.

| Requirement | C2 today |
|---|---|
| Province whenever the source supports it | Only via a per-row `province` string that must sit inside that row's quote; no post-level derivation |
| Explicit vs registry-derived attribution | Not represented; the only status is `SOURCE_REPORTED_REFERENCE_MATCH_UNVERIFIED` |
| Several genuinely relevant provinces | Not preserved — `incident_geography` is single-valued and becomes `null` when provinces disagree |
| A place affected by a proposed action | No role for it; the only geographic role (`INCIDENT`) implies the event is reported |
| Institutional jurisdiction kept apart from event geography | Excluded correctly, but not recorded positively |
| Candidate / actor involvement | No field at all |

---

## 5. Deterministic registry resolver (Task 2)

### 5.1 What exists and what it measures

`geography.py` + `incident_context_v13.location_candidates` already implement a
deterministic resolver over `regions.json` (MIT-licensed, 38 provinces, 514 regencies, BPS
codes; province names in English with an Indonesian alias table).

Measured on the current code:

| Input | Result |
|---|---|
| `Kabupaten Padang Pariaman` / `Padang Pariaman` / `Kab. Padang Pariaman` | `13` West Sumatra / `13.05` |
| `Kota Surakarta` / `Surakarta` | `33` Central Java / `33.72` |
| `Solo` | no match — alias not in the registry |
| `Denpasar` / `Kota Denpasar` | `51` Bali / `51.71` |
| `Sumatera Barat` / `West Sumatra` | `13` |
| `Jakarta Selatan` | no match — the registry holds `Kota Administrasi Jakarta Selatan`, and the alias rule strips only a leading `kota ` |
| `Tangerang` | two candidates, both in `36` Banten (Kabupaten and Kota) — province still unique |
| `Kantor Bawaslu Kabupaten Padang Pariaman` | no match — no containment rule |
| `TPS 05 Nagari Manggopoh Palak Gadang Kecamatan Ulakan` | no match — village/district names are not administrative units in the registry |

Ambiguity statistics over the 488 distinct regency short names: 462 resolve to exactly one
regency, 26 map to two or more regencies **within one province** (Kabupaten/Kota pairs),
and exactly one short name (`banjar`) spans two provinces (`32.79` Kota Banjar, Jawa Barat
vs `63.03` Kabupaten Banjar, Kalimantan Selatan). **Province-level resolution is therefore
close to unambiguous; regency-level resolution is not, by construction.**

### 5.2 Proposed resolver

Deterministic, source-quoted, no model involved. Three stages, each recording its basis:

1. **Explicit province.** An Indonesian or registry province name inside a quoted span →
   `EXPLICIT`. Never inferred from a hashtag, a profile or an account name.
2. **Registry-derived province.** Longest-match scan of the quoted spans against
   administrative names, then the registry's `province_code` → `REGISTRY_DERIVED`.
   * Longest match wins and shorter aliases inside a matched span are suppressed. This is
     required: a naive scan of V4-01's text matches `padang` (Kota Padang) and `pariaman`
     (Kota Pariaman) inside `Kabupaten Padang Pariaman`. All three are province `13`, which
     is exactly why province-first attribution is safe while regency attribution needs the
     longest-match rule.
   * Containment is allowed only for **full** administrative names (`Kabupaten X`, `Kota X`,
     `Kota Administrasi X`, province names), never for a bare short alias inside a longer
     span.
   * An alias table (curated, versioned, offline) covers colloquial names such as `Solo` →
     `Kota Surakarta`. It is data, not inference.
3. **UNKNOWN.** Nothing matched, or the match is genuinely ambiguous across provinces →
   `UNKNOWN` with the reason. Never a guess, never a default province.

Output shape (per post, additive):

```
geography: {
  provinces: [{province_code, province, province_name_id,
               basis: EXPLICIT | REGISTRY_DERIVED,
               evidence: [{mention, quote}]}],          # all of them, never one
  regencies: [{regency_city_code, regency_city, province_code,
               status: MATCHED | AMBIGUOUS | UNKNOWN,
               candidates: [...], evidence: [{mention, quote}]}],
  roles: [{mention, role, province_code, regency_city_code, basis}],
  event_provinces: [...], affected_provinces: [...], jurisdiction_provinces: [...]
}
```

Rules: preserve every genuinely relevant province; keep each province's evidence quotes;
report `EXPLICIT` and `REGISTRY_DERIVED` separately so a reader can tell a source statement
from a directory lookup; a venue or village name contributes **no** regency and no guessed
province — it inherits a province only when the same post establishes one from an
administrative mention, and then it is recorded as inherited, not as resolved.

### 5.3 Feasibility for the 80–90 % target

* Province identification is limited first by **coverage**: whether the source names any
  administrative unit at all. V4-01 is a good case — one of five reported places resolves,
  yet the post body names the regency four times, so a post-level scan succeeds where a
  per-row rule fails.
* With a post-level longest-match scan, a named Kabupaten/Kota or province yields a
  province in the overwhelming majority of cases (462/488 short names are unique; the one
  cross-province collision is a known pair).
* Therefore the honest metric is **province accuracy over posts whose source names an
  administrative unit**, reported beside a separate *province-identifiable rate*. Setting
  the denominator to all posts would measure coverage, not accuracy, and would make the
  80–90 % target unreachable for reasons that have nothing to do with the resolver.
* Regency-level accuracy will sit well below province accuracy and should not share its
  target.

---

## 6. Geographic roles (Task 3)

Current vocabulary (`LOCATION_ROLES`): `INCIDENT`, `ACTIVITY`, `PUBLISHER`, `ORGANIZATION`,
`MENTION_ONLY`. Proposed vocabulary, same wire shape, new contract version:

| Proposed role | Establishes province/regency | Establishes that the event happened | Maps from |
|---|---|---|---|
| `INCIDENT_LOCATION` | yes — event geography | no (where, not whether) | `INCIDENT` |
| `AFFECTED_LOCATION` | yes — affected geography | **no, explicitly not** | *(new)* |
| `ACTIVITY_LOCATION` | yes — activity geography | no | `ACTIVITY` |
| `INSTITUTIONAL_JURISDICTION` | jurisdiction only, never event geography | no | `ORGANIZATION` |
| `MENTION_ONLY` | no | no | `MENTION_ONLY` |
| `PUBLISHER` | no | no | `PUBLISHER` |

Rules to state in the prompt and enforce in the validator:

1. A place affected by a proposed, announced or recommended action is `AFFECTED_LOCATION`.
   It must never disappear because the action has not happened — that is V4-01's failure.
2. `AFFECTED_LOCATION` never establishes that misconduct occurred, and never populates the
   incident's own location.
3. A passing reference to a province, or to a provincial institution, never establishes
   where alleged misconduct occurred. `INSTITUTIONAL_JURISDICTION` records jurisdiction
   only.
4. Event geography, affected geography and jurisdiction are kept as three separate lists;
   none of them is derived from `MENTION_ONLY` or `PUBLISHER`.
5. A role is a claim with a quote, exactly as today; the validator keeps every row it can
   quote and reports the rest.

Backwards compatibility: the existing `NON_GEOGRAPHIC_ROLES` behaviour is preserved for
event geography; `AFFECTED_LOCATION` is additive and only feeds the affected list and the
geographic metrics, so no existing consumer silently starts reading a new place as the
incident location.

---

## 7. Candidate extraction (Task 4)

Today there is no candidate field. `normalise()` returns `candidates: []`, and the test
set's "actors" are simply the mentions of location and activity rows — which is why V4-01
scored 2/11 actor completeness on a post that names Bawaslu, its chair, PTPS and KPPS.

Proposed additive block, only when the source names someone:

```
actors: [{mention, quote, involvement}]
involvement ∈ {MENTIONED, EVENT_PARTICIPANT, ALLEGED_CONDUCT}
```

Rules:

* `actors: []` means **NONE / NOT_APPLICABLE** for that post; the contract states it
  explicitly so an empty list is a correct answer, not a missing one.
* `ALLEGED_CONDUCT` requires the post to describe who did what; a mention, a title or an
  association never raises the level.
* No candidate is ever inferred from an account name, a hashtag or a photograph.
* Evaluation consequence: a post with no identifiable actor is **excluded from the
  candidate metric's denominator** rather than counted as a miss. Candidate performance is
  tracked apart from province performance and apart from the seven-dimension score.

---

## 8. Evaluation-only metrics (Task 5)

Two new, independently versioned metrics, computed from the answer and the dataset's own
expectations, reported beside — never inside — the seven-dimension comparison:

**`AI_TEST_SET_GEOGRAPHY_20261224_1`**

| Measure | Definition |
|---|---|
| Province precision / recall | over posts whose expected geography names at least one province |
| Regency precision / recall | over posts whose expected geography names a Kabupaten/Kota; `AMBIGUOUS` counts as a miss for precision but is reported separately |
| Role accuracy | per location row, against the expected role |
| Correct UNKNOWN | share of posts with no supportable province that returned `UNKNOWN` rather than a guess |
| Attribution split | counts of `EXPLICIT` vs `REGISTRY_DERIVED`, so the two are never added into one "accuracy" figure |
| Multi-province preservation | expected provinces that survived, per post |

**`AI_TEST_SET_CANDIDATES_20261224_1`** — conditional candidate precision/recall and
involvement accuracy, with `NOT_APPLICABLE` posts excluded from the denominator.

Both are additive: they read the stored answer, never change it, and cannot alter a
seven-dimension match. V4's stored comparison keeps its existing shape.

**Projection for V4-01** (a projection from the offline replay, not a measurement of a
scored run):

| Measure | Today | With the proposed resolver + roles |
|---|---|---|
| Province recall (expected `13` Sumatera Barat) | 0/1 — nothing derived | 1/1, `REGISTRY_DERIVED` from `Padang Pariaman` / `Kabupaten Padang Pariaman` |
| Province `EXPLICIT` | 0 | 0 — the post never writes a province name |
| Regency recall (expected `13.05`) | 0/1 | 1/1 |
| Role accuracy (proposed: 3 `AFFECTED_LOCATION`, 1 `INSTITUTIONAL_JURISDICTION`, 1 `AFFECTED_LOCATION`) | 0/5 | depends on the prompt revision; a deterministic post-pass could set the two resolvable rows, not the TPS |
| Correct UNKNOWN | not measured | 0 posts in this group |

---

## 9. Specific remedies for the V4-01 geographic failure

Deterministic (validator/resolver only — no prompt, no contract change):

1. **Derive geography from any geographic role, not only `INCIDENT`.** Keep event,
   affected and jurisdiction lists apart instead of a single `incident_geography`.
2. **Stop the all-or-nothing rule.** One unresolvable row must not null a province that
   another row establishes; report the unresolved row as `UNKNOWN` at regency level with
   its quote intact.
3. **Longest-match containment over the post's quoted spans**, so
   `Kantor Bawaslu Kabupaten Padang Pariaman` resolves and `Padang`/`Pariaman` inside
   `Kabupaten Padang Pariaman` do not.
4. **Province-first output with an attribution basis** (`EXPLICIT` / `REGISTRY_DERIVED` /
   `UNKNOWN`) and every province preserved.
5. **A per-post administrative scan** so a province can be established from the post body
   when a single row's quote does not contain it — which is exactly V4-01's case.
6. **Accept the `d/m/yyyy` date form** (or state its rejection in the contract) so a
   rejected date is reported as a date problem rather than as a dropped context entry.

Requires a versioned revision (prompt and/or schema):

7. **Role glossary in the prompt** defining all six roles, with the affected-vs-occurred
   rule stated in one line — without it the model is guessing labels.
8. **`AFFECTED_LOCATION` in the schema** so a recommended-but-not-held action keeps its
   places.
9. **`actors[]` with an involvement level**, replacing the implicit "actors = mentions"
   behaviour.
10. **A province attribution field** so the model can say whether it read the province or
    derived it; today only the validator can tell, and only for the row it resolved.

---

## 10. Versioning and rollout (Task 7)

Nothing in V4 moves. Group A's run, its comparison and its expectations stay exactly as
stored; Groups B and C stay frozen for the original benchmark.

| Artefact | Current | Proposed | Evaluated |
|---|---|---|---|
| Wire contract | `PHASE1_CONTEXT_20261223_C1` (compact) / `…C2` | `PHASE1_CONTEXT_20261225_C3` (roles, actors, attribution) | new dataset only |
| Contract identifier | `LAYER1_20261223_COMPACT_3` | `LAYER1_20261225_COMPACT_4` | — |
| Prompt | `LAYER1_PROMPT_20261223_6` | `LAYER1_PROMPT_20261225_7` (role glossary, province rule) | — |
| Validator | C1/C2 context rules | versioned geographic validator beside them | — |
| Scorer | `AI_TEST_SET_SCORER_20261223_2` | unchanged | — |
| Extraction metric | `AI_TEST_SET_EXTRACTION_20261223_1` | unchanged | — |
| Geographic metric | — | `AI_TEST_SET_GEOGRAPHY_20261224_1` | evaluation-only |
| Candidate metric | — | `AI_TEST_SET_CANDIDATES_20261224_1` | evaluation-only |
| Dataset | V4 (15 posts, frozen) | V5, independent, ≥150 posts for the 80–90 % target | separate run |

Sequencing:

1. Land the deterministic resolver behind a new version and score it **offline** over the
   recorded V4 answers — no provider call, no change to V4's stored comparison.
2. Only then version the contract and prompt, and evaluate on a new dataset.
3. Phase 2 stays disabled; no staging or production deployment; no paid request without
   explicit authorisation.

---

## 11. What was measured, and what is projected

Measured offline in this investigation: registry coverage and ambiguity statistics;
resolver output for the examples above and for all five V4-01 mentions; the containment
scan and its false positives; the four role experiments on V4-01's own answer; the C1/C2
replay results; the container's frozen mode constants; the harness dry plan after the fix;
25 passing tests.

Projected, not measured: the accuracy range for the province target, and anything that
depends on a dataset with province expectations. The resolver and the C3 contract now exist
(section 12), but no post has been scored against a geographic ground truth, and the
independent dataset has not been built.

---

## 12. C3 offline baseline — what is implemented

A separate development baseline. C1 and C2 are untouched, and nothing below is wired into
`assessment_layer1_20261209`: a run has to select the pair explicitly.

| Artefact | Identifier | Module |
|---|---|---|
| Wire contract | `PHASE1_CONTEXT_20261225_C3` | `assessment_context_c3_20261225.py` |
| Contract | `LAYER1_20261225_COMPACT_4` | same |
| Prompt | `LAYER1_PROMPT_20261225_7` | same (`system_prompt()`) |
| Resolver | `BAWASLU_GEO_RESOLVER_20261225_1` | `geography_resolution_20261225.py` |
| Aliases | `BAWASLU_GEO_ALIASES_20261225_1` | `geography_aliases_20261225.json` |
| Geography metric | `AI_TEST_SET_GEOGRAPHY_20261225_1` | `ai_test_set_geography_20261225.py` |
| Candidate metric | `AI_TEST_SET_CANDIDATES_20261225_1` | same |

Schema changes: the location role enum becomes the six C3 roles; `context.incident_date` is
replaced by `context.dates[]` of `{value, quote, kind}` with kinds INCIDENT_DATE,
EVENT_DATE, PUBLICATION_DATE, HEARING_DATE and OTHER_DATE; the result carries a derived
`context.geography` block (per-place attribution and role buckets) that no C1 or C2 record
has. Numeric dates are read day-first, so `29/9/2026` is 29 September 2026.

Implemented rules: province-first resolution; longest-match place recognition with
short aliases accepted only when the reported mention *is* that alias; full administrative
names (`Kabupaten X`, `Kota X`, `Kota Administrasi X`) allowed inside a longer venue string;
curated aliases; ambiguous-name detection; every relevant province preserved; `UNKNOWN`
when evidence is insufficient; a post-level scan that may supply a province but never a
regency and never an incident location; C2 parity for out-of-scope posts; Phase 2 disabled
(no plan, no permission).

Deferred: the actor/candidate block (the `MENTIONED / EVENT_PARTICIPANT / ALLEGED_CONDUCT`
vocabulary is fixed but deliberately absent from the C3 schema until it is built); wiring C3
into the layer's prompt assembly and cache key; a dataset with geographic expectations.

Verified offline: 33 tests in `backend/tests/test_geography_c3_20261225.py`, including the
V4-01 fixture `backend/tests/fixtures/v4_01_c3_answer_20261225.json` (a development
regression, not independent validation).

---

## 13. Proposed V5 validation dataset (not built, not run)

A new, previously unseen set — no post from V1–V4 may be reused, and the set must be frozen
before the C3 answer is produced.

* **Size and strata.** ≥150 posts, stratified by whether the source names an administrative
  unit (province, Kabupaten/Kota, or neither), and by role mix (incident, affected,
  activity, jurisdiction-only, mention-only). The 80–90 % province target is measured on the
  identifiable stratum, with the identifiable rate reported separately.
* **Annotation fields.** Expected provinces and regencies; expected role per reported place;
  whether a province is stated explicitly or only derivable; whether the post is a correct
  UNKNOWN; whether several provinces are genuinely involved; plus the existing extraction
  and legal-reference expectations.
* **Provenance.** Each post keeps its source id, snapshot, collection date and the
  annotator's basis. Two annotators on the geography fields, disagreements recorded rather
  than averaged.
* **Reporting.** Province precision/recall, regency precision/recall, role accuracy,
  correct-UNKNOWN rate, explicit-versus-derived split, multi-province preservation — all
  under the versioned metric, apart from the seven dimensions.
* **Gate.** No paid run without explicit authorisation; the set is scored once per contract
  version; V4 results stay frozen and are never merged into the V5 numbers.
