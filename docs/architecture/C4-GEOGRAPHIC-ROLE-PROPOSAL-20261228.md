# C4 geographic roles — incident versus affected: proposal (2026-12-28)

**Status: approved and implemented** on `feat/dev1-intelligence-engine` as
`C4_GEO_CHECKS_20261228_1` / `LAYER1_PROMPT_20261225_9`, with a revised scope: the checks are
**warning only**. §5.1's demoting form was not built — no check changes a role, and the answer's
own role is preserved as `role_raw` beside the validated `role`. See
`C4-GEOGRAPHIC-ROLE-20261228.md` for what was built and measured.

Scope: `feat/dev1-intelligence-engine` only. The conduct-class
(`C4_ANCHOR_CHECKS_20261228_2`) and date-representation (`C4_DATE_CHECKS_20261228_1`)
milestones are treated as complete and are not reopened.

## 1. The pipeline, stage by stage

| # | Stage | Component | What it decides | Can it introduce a role error? |
| --- | --- | --- | --- | --- |
| 1 | Source text | `ai_test_set_v5_dataset.json` → frozen `v5_frozen_V5-079.json` | nothing | no |
| 2 | Model extraction | `assessment_layer1_c4_20261225.build_messages` → provider, `wire_schema()` `context.locations.items = {mention, quote, role, province}` | which places are reported | **yes — omission**: a place the post counts but never names can be dropped entirely |
| 3 | Geographic-role assignment | the model, guided only by `ROLE_NOTE` (imported verbatim from `assessment_context_c3_20261225`) | the `role` of every row | **yes — this is where V5-079's error is** |
| 4 | Registry resolution | `geography_resolution_20261225.resolve_place` / `attribute_geography` | province, regency, `basis` (EXPLICIT / REGISTRY_DERIVED / UNKNOWN) | no: identity only, never a role |
| 5 | Role validation | `_location_row` (structure) + `demote_incident_locations` (one anchor-class rule) | whether a role survives | **no role/evidence check exists** |
| 6 | Incident-versus-affected consolidation | `attribute_geography` → `ROLE_BUCKETS` → `event_provinces` / `affected_provinces` / `activity_provinces` / `jurisdiction_provinces` | which bucket a province lands in | no: it copies the row's role faithfully |
| 7 | Final validated output | `validate_context_c4` → `context.geography` | what downstream code reads | no |
| 8 | Frozen comparison | `scripts/c4_canary._actual` / `_compare` | the score | **measurement gap**: `incident_vs_affected_geography` is never compared |

Measured today on the frozen V5-079 post, offline, with the model's own roles
(`INCIDENT_LOCATION` for `Jawa Timur VI`, `ACTIVITY_LOCATION` for `Jakarta`):

```
ROLES: {'Jawa Timur VI': 'INCIDENT_LOCATION', 'Jakarta': 'ACTIVITY_LOCATION'}
EVENT: ['35']  AFFECTED: []  ACTIVITY: ['31']
PROVINCES: [('31', 'EXPLICIT'), ('35', 'EXPLICIT')]
DIAGNOSTICS: []
```

This reproduces the recorded canary exactly (`event_provinces ["35"]`,
`affected_provinces []`, `geographic_roles` MISMATCH, no geographic diagnostic).

**Separation of blame.**

* **Model error (stage 3).** The role `INCIDENT_LOCATION` on `Jawa Timur VI`. Nothing in the
  backend proposed it, and no backend stage could have produced it.
* **Backend limitations (stages 5 and 8).** Stage 5 has no evidence-consistency rule for
  incident-versus-affected, so the wrong role is accepted silently. Stage 8 does not score the
  incident/affected structure at all, so the consequence is only visible in a hand-built table.
* **Backend consolidation (stage 6) is correct.** It is not a second mistake: given the role,
  bucketing province 35 as event geography is the specified behaviour. The observable damage
  is entirely inherited from stage 3.

## 2. What the source establishes (V5-079)

The post's geographic content, verbatim:

1. `... dugaan penggelembungan suara Partai Golkar di empat kabupaten/kota daerah pemilihan
   (dapil) Jawa Timur VI.`
2. `... ujar Bagja di ruang sidang, Kantor Bawaslu RI, Jakarta, Selasa.`
3. The adjudicated finding itself is about procedure, not a place: `melakukan perbuatan yang
   melanggar tata cara prosedur dan mekanisme pada pelaksanaan rekapitulasi hasil penghitungan
   perolehan suara tingkat nasional`.

What that supports:

| Candidate | Is it a physical incident place? |
| --- | --- |
| `Jawa Timur VI` | **No.** A `daerah pemilihan` is an electoral constituency — a multi-member district, not a point. The preposition `di` attaches to the counted set (`empat kabupaten/kota`), and the dapil is the container that set sits in |
| the four `kabupaten/kota` | **They would be, but they are never named.** Their identity, and therefore any province-level incident claim, stays unknown |
| `Jakarta` / `Kantor Bawaslu RI` | **No.** The hearing room where the decision was read |
| `Jawa Timur` (province) | **Identity only.** It is named inside the constituency name; the reference marks province 35 `EXPLICIT` for identity, not for role |

**No physical incident location is established by this post.** The frozen reference says the
same thing, in the reviewer's own words:

> `Jawa Timur VI` is the dapil whose recapitulation result is affected, not a place the conduct
> is said to have happened … Incident: the post states no place for the recapitulation conduct
> itself, so `incident` stays empty.

Frozen labels: `geographic_roles` = {`Jawa Timur VI`: `AFFECTED_LOCATION`, `Jakarta`:
`ACTIVITY_LOCATION`}; `incident_vs_affected_geography` = incident `[]`, affected
[`Jawa Timur VI`], named_only `[]`, institutional `[]`; `unknown_outcome.fields` includes
`incident_location` and `kabupaten_kota`.

### Why the model chose `INCIDENT_LOCATION` — ranked causes

1. **The role vocabulary does not define the role the reference used (confirmed, source-level).**
   `ROLE_NOTE` defines `AFFECTED_LOCATION` as *"a place affected by a proposed, planned,
   recommended or potential electoral action, including one that has not happened."* A
   constituency whose votes were affected by conduct the post reports as past is **outside that
   definition**. The reviewer's definition — the packet's `incident_vs_affected_geography`
   field, "which places the incident happened at, and which are only affected, named or
   institutional" — is broader than the prompt's. Under the prompt text the model actually
   received, `INCIDENT_LOCATION` ("where a specific reported incident is said to have happened")
   was the only role whose definition could be stretched over `dugaan penggelembungan suara …
   di … (dapil) Jawa Timur VI`. **The prompt steers the model to the wrong role.**
2. **Container/contained collapse (inferred).** The phrase names a container (the dapil) and an
   unnamed counted set (four kabupaten/kota). The model reported the only nameable referent and
   dropped the set: `locations` contains no row for `empat kabupaten/kota`. Substituting the
   container for the contained places is the mechanism by which an unnamed set becomes a named
   incident location.
3. **No feedback in the pipeline (confirmed).** No stage in §1 stage 5 or 6 could have flagged
   it, so a single wrong role propagates unchallenged into the validated output.

**Evidence limit.** The complete raw JSON answer was not persisted (`diagnostics_file: null`,
recorded in `C4-CANARY-V5-079-RESULT-20261228.md`). The canary keeps `mention` and `role` per
row, not the row's `quote`. Cause 1 is established from the prompt text and the frozen label;
cause 2 is an inference from the surviving row set, not an observation of the model's reasoning.

## 3. Why the validator allowed it

| # | Limitation | Symbol |
| --- | --- | --- |
| 1 | A location row is checked for structure only: `mention ∈ quote`, `role ∈ ROLE_ORDER`, `province ∈ quote`. The role itself is never tested against evidence | `assessment_context_c4_20261225._location_row` |
| 2 | The only role rule in C4 is gated on the anchor class: `INCIDENT_LOCATION` → `AFFECTED_LOCATION` fires **only** when `anchor_class == PROPOSED_ELECTORAL_ACTION` | `demote_incident_locations` |
| 3 | V5-079's anchor was rejected (`CLASS_SUPPORTED_BY_EVIDENCE` FAIL → `UNRESOLVED`, anchor `None`), so rule 2 could not fire. Even a correct `REPORTED_ALLEGED_CONDUCT` anchor would not have triggered it — the rule has no `ALLEGED_CONDUCT` branch | `resolve_anchor`, `demote_incident_locations` |
| 4 | Consolidation copies the role into a bucket with no cross-check, and `ROLE_BUCKETS` maps `INCIDENT_LOCATION` → `event` unconditionally | `geography_resolution_20261225.attribute_geography` |
| 5 | The canary compares 8 fields and none of them is the incident/affected structure; `_actual` computes `event_provinces` / `affected_provinces` but `_compare` never scores them | `scripts/c4_canary._compare`, `_views` |
| 6 | No diagnostic code exists for a role/evidence inconsistency, so `diagnostics: []` is the expected result even for a wrong role | whole C4 module |

Existing coverage that already works and must not regress: bucket separation
(`test_province_attribution_safety_20261225`), province identity safety, UNKNOWN handling, the
V4-01 proposed-action demotion, and `mention ∈ quote` (which already makes an *invented* regency
structurally impossible).

## 4. The six roles

No role is added, removed or renamed by this milestone.

| Role | Minimum supporting evidence | Correct usage | Must stay unresolved | Overlaps with | False-attribution risk |
| --- | --- | --- | --- | --- | --- |
| `INCIDENT_LOCATION` | The post says the conduct happened at a physical place — a named regency/city, kecamatan, kelurahan or TPS, in a clause that attaches the conduct to it | G-01 `TPS 07 Kelurahan Keputran`, G-03 `Kecamatan Waru`, G-04 `Kota Bandung`, GR-01, GR-04, GR-06 | conduct "in a constituency", "in four unnamed kabupaten/kota", "in various regions" | `AFFECTED_LOCATION` (both can sit next to the same conduct) | **highest**: the role claims a place for unproven conduct, and it is the role that fills `event_provinces` |
| `AFFECTED_LOCATION` | The place whose votes, result or constituency the post reports as affected, with the conduct not located there | G-02 / G-08 `Jawa Timur VI`, V4-01 `tiga TPS` under a proposed PSU, GR-02, GR-07, GR-10 | a place that is affected *and* where conduct happened — report the incident role instead, never both for one mention | `INCIDENT_LOCATION` | low: it cannot claim an event happened |
| `ACTIVITY_LOCATION` | The place where an electoral or institutional activity happened — a press conference, a meeting, a hearing | G-03 / G-05 `Kantor Bawaslu …`, G-04 `Pengadilan Negeri Surabaya`, G-07 `Solo`, GR-08 | a venue that is also the place of the conduct | `INCIDENT_LOCATION`, `INSTITUTIONAL_JURISDICTION` | medium: a venue silently becomes the event's place if given the incident role |
| `INSTITUTIONAL_JURISDICTION` | An institution named in the post, whose jurisdiction the place expresses | G-02 `Kantor Bawaslu RI`, G-05 / G-06 `Bawaslu Kabupaten …`, GR-03 | a province that is only the institution's coverage area with no named institution | `ACTIVITY_LOCATION` (office vs jurisdiction), `MENTION_ONLY` | medium: jurisdiction is not a physical location |
| `MENTION_ONLY` | A place named in passing with no role in the event | `test_c4_contract` `Nagari Pauh Kambar` background mention | a place whose role is genuinely unclear — prefer `MENTION_ONLY` over a guessed role | every role (it is the fallback) | low: it fills no bucket |
| `PUBLISHER` | The publisher's or account's own base | GR-09 `@wartajakarta … berbasis di Jakarta` | a publisher base that is also where the event happened (then two rows, or the event role wins) | `ACTIVITY_LOCATION` | low: `ROLE_BUCKETS` has no entry, so it fills no geography |

Two structural facts the role review established:

* **Buckets are role-scoped, not province-scoped.** GR-03 (verified) puts province 33 in
  `affected`, `activity` *and* `jurisdiction` at once. A role error therefore does not lose a
  province — it misplaces it.
* **`AFFECTED_LOCATION`'s documented meaning is narrower than the reference's use of it.** This
  is the one definitional defect this milestone should fix, and it is a prompt defect, not a
  validator one.

## 5. Proposed evidence-consistency validation

Principles, in order: **report rather than guess**; judge only the row's own evidence; never
infer a place; version the checks; keep every demotion visible as `role_demoted_from` + a
diagnostic, exactly as the date and proposed-action rules already do.

### 5.1 Checks

| Code | Trigger (row role `INCIDENT_LOCATION`) | Evidence scanned | Action | Deterministic? | Reach on the 150-post corpus |
| --- | --- | --- | --- | --- | --- |
| `CONSTITUENCY_IS_NOT_A_PHYSICAL_PLACE` | the mention, or the mention's own clause, names a `daerah pemilihan` / `dapil` | mention, then the comma/semicolon clause of the post sentence that carries the mention | **FAIL** → demote to `AFFECTED_LOCATION` | yes | 1 post (V5-079) |
| `VENUE_IS_NOT_THE_CONDUCT_PLACE` | the mention itself names a judicial venue (`pengadilan`, `ruang sidang`, `mahkamah`) | the mention only | **FAIL** → demote to `ACTIVITY_LOCATION` | yes | 0 in fixtures; 20 of 150 posts carry a judicial venue word |
| `INSTITUTION_IS_NOT_AN_INCIDENT_PLACE` | the mention names an electoral institution (`bawaslu`, `kpu`, `mahkamah`) | the mention only | **WARN**, role kept | yes, but the inference "an incident at an election office" is possible, so it must not demote | 0 in fixtures |

Why the constituency check scans the *clause* and not the row's `quote`: the model may return a
minimal quote (`Jawa Timur VI`) that omits the words `daerah pemilihan`. The clause of the post
that carries the mention cannot be minimised by the model. Clause scoping (split on `,` `;`)
also prevents the false positive where one sentence names a genuine incident place and a
courtroom — `Pelanggaran terjadi di Kota Medan, dan perkara disidangkan di Pengadilan Negeri
Jakarta Pusat` — because the venue cue sits in a different clause.

### 5.2 Pseudocode (C4 module only)

```python
CONSTITUENCY_CUES = ("daerah pemilihan", "dapil", "electoral district", "constituency")
JUDICIAL_VENUE_CUES = ("ruang sidang", "pengadilan", "mahkamah")
INSTITUTION_CUES = ("bawaslu", "kpu", "mahkamah")
GEO_CHECKS_VERSION = "C4_GEO_CHECKS_20261228_1"

def _mention_clause(source, mention):
    """The comma/semicolon clause of the post sentence carrying the mention."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", source):
        if mention in sentence:
            for clause in re.split(r"[,;]", sentence):
                if mention in clause:
                    return clause
            return sentence
    return ""

def geo_role_checks(locations, source):
    """[(mention, code, result, detail)] - evidence-consistency of every reported role."""
    checks = []
    for row in locations:
        if row["role"] != "INCIDENT_LOCATION":
            continue
        clause = _mention_clause(source, row["mention"])
        cue = _has(row["mention"], CONSTITUENCY_CUES) or _has(clause, CONSTITUENCY_CUES)
        if cue:
            checks.append((row["mention"], "CONSTITUENCY_IS_NOT_A_PHYSICAL_PLACE", FAIL, cue))
        if _has(row["mention"], JUDICIAL_VENUE_CUES):
            checks.append((row["mention"], "VENUE_IS_NOT_THE_CONDUCT_PLACE", FAIL, cue))
        elif _has(row["mention"], INSTITUTION_CUES):
            checks.append((row["mention"], "INSTITUTION_IS_NOT_AN_INCIDENT_PLACE", WARN, cue))
    return checks

def demote_inconsistent_locations(locations, checks, diagnostics=None):
    """A place that cannot be where the conduct happened stops claiming it; nothing is deleted."""
    target = {"CONSTITUENCY_IS_NOT_A_PHYSICAL_PLACE": "AFFECTED_LOCATION",
              "VENUE_IS_NOT_THE_CONDUCT_PLACE": "ACTIVITY_LOCATION"}
    ...
    # row keeps mention, quote, province; gains role_demoted_from="INCIDENT_LOCATION"
    # diagnostics: C4_GEO_CONSTITUENCY_AS_INCIDENT / C4_GEO_VENUE_AS_INCIDENT
    #              C4_GEO_INSTITUTION_AS_INCIDENT (WARN, role kept)
```

Placement inside `validate_context_c4`: after `demote_incident_locations(locations, anchor, …)`
(anchor rule first, evidence rule second), before `attribute_geography`. The validated context
gains `geo_checks` and `geo_checks_version`.

### 5.3 Prototype result (measured, not committed)

Run against the frozen post with the model's own roles and against every location row in every
existing fixture:

```
V5-079  Jawa Timur VI  -> CONSTITUENCY_IS_NOT_A_PHYSICAL_PLACE  FAIL
V5-079  Jakarta        -> no finding
fixture location rows with a finding: 0 of 49
```

### 5.4 What a deterministic rule cannot decide

1. **Whether a named place is where conduct happened or where its effects were counted.** In
   `penggelembungan suara di Kabupaten X`, the inflation happens at the count in X, and X's votes
   are also what is affected. The reference convention (a physical place of the conduct) makes
   this `INCIDENT_LOCATION`, but nothing in the string decides it. → must stay the model's
   judgement; a check must not fire.
2. **Whether a province-level incident claim is a real location or vagueness.**
   `Pelanggaran terjadi di Jawa Timur` is a physical place at province granularity; the check
   must not demote it, and no cue list can tell it from a province named as a container.
3. **Whether an unnamed set should be reported at all.** `empat kabupaten/kota` is a place the
   post counts and never names. `mention ∈ quote` accepts it; deciding whether to report it as
   `AFFECTED_LOCATION` with `province` from the post, or to omit it, is a modelling choice.
4. **Which of two overlapping roles a place holds.** A court office that is both an institution
   and a venue, or a venue that is also the conduct's place.
5. **Whether a genuine incident at an institution's office occurred.** Hence the `WARN`-only
   institution check.

These five are why the recommendation is a prompt clarification plus narrow checks, not a rule
engine.

## 6. Regression fixtures (drafted, verified offline)

12 synthetic Indonesian posts. Every quote was checked verbatim against its own post, and every
expected bucket was produced by running the frozen validator and resolver — so the table's
province and bucket columns are measured, not asserted. The new checks themselves are **not**
implemented, so "expected validation outcome" is the design target.

| Key | Scenario | Mentions and expected roles | Expected buckets (measured) | Registry | Expected check outcome | Kind |
| --- | --- | --- | --- | --- | --- | --- |
| GR-01 | Incident explicitly stated | `TPS 07 Kelurahan Keputran` INCIDENT | event 35 | 35, Kota Surabaya | no finding | deterministic |
| GR-02 | Affected constituency, incident unknown | `Jawa Timur VI` AFFECTED, `Jakarta` ACTIVITY | affected 35, activity 31 | 35 / 31 | no finding; **with the V5-079 role (`INCIDENT` on the dapil) → FAIL + demote** | deterministic |
| GR-03 | District and province references | `Jawa Tengah I` AFFECTED, `Bawaslu Provinsi Jawa Tengah` INSTITUTIONAL, `Semarang` ACTIVITY | affected 33, activity 33, jurisdiction 33 | 33 | no finding; shows buckets are role-scoped | semantic |
| GR-04 | Hearing in Jakarta, conduct elsewhere | `Kota Medan` INCIDENT, `Pengadilan Negeri Jakarta Pusat` ACTIVITY | event 12, activity 31 | 12 / 31 | no finding; **venue given INCIDENT → FAIL + demote to ACTIVITY** | deterministic |
| GR-05 | Institutional jurisdiction vs physical location | `Bawaslu Kabupaten Bogor` INSTITUTIONAL, `Kantor Bawaslu Kabupaten Bogor` ACTIVITY | activity 32, jurisdiction 32 | 32 | office given INCIDENT → `WARN` only | deterministic |
| GR-06 | Two provinces, different roles | `Kecamatan Rappocini` INCIDENT, `Jakarta` ACTIVITY | event 73, activity 31 | 73 / 31 | no finding | semantic |
| GR-07 | Unnamed kabupaten | `tiga kabupaten` AFFECTED | affected 61 | 61 (post level) | no finding; an invented regency is already rejected by `mention ∈ quote` | semantic |
| GR-08 | Location mentioned only as background | `Kota Denpasar` ACTIVITY | activity 51 | 51 | no finding; no incident place exists | semantic |
| GR-09 | Publisher location unrelated | `Jakarta` PUBLISHER, `Kota Surakarta` INCIDENT | event 33 | 33 / 31 | no finding; `PUBLISHER` fills no bucket | deterministic |
| GR-10 | Incident and affected in one post | `Kecamatan Coblong` INCIDENT, `Jawa Barat I` AFFECTED | event 32, affected 32 | 32 / 32 | no finding | semantic |
| GR-11 | Two events, different locations | `Kecamatan Gajahmungkur` INCIDENT, `Kecamatan Waru` INCIDENT | event 33, 35 | 33 / 35 | no finding | semantic |
| GR-12 | Ambiguous evidence must stay unresolved | `TPS 12 Kelurahan Sukamaju` INCIDENT | none; `unknown_locations` = [`TPS 12 Kelurahan Sukamaju`] | UNKNOWN | no finding; must not acquire a province | deterministic |

Fixture-writing note for the implementation turn: a kecamatan that the registry does not hold
and that appears with no regency in its own quote stays `UNKNOWN` when the post establishes more
than one province (observed while drafting GR-11 before its quote was widened) — the fixture must
carry the regency in the quote or assert `unknown_locations`.

## 7. Three approaches compared

| Axis | A. Deterministic checks only | B. Prompt clarification only | C. Hybrid (recommended) |
| --- | --- | --- | --- |
| Expected accuracy benefit | Fixes the dapil shape and the judicial-venue shape. Leaves cause 1 untouched, so the next post with an affected place and no conduct location errs again | Addresses cause 1 directly — the definition the model was missing — and is the only option that can change role choice for unseen shapes | Cause 1 addressed; the dapil shape additionally guaranteed offline, independent of model behaviour |
| False-positive risk | Low but non-zero: a real incident inside a constituency is demoted (`role_demoted_from` + diagnostic keep it visible) | Unknown until measured: a new block can shift roles on other posts, and cannot be measured without a paid run | Prompt risk as B; deterministic risk as A, and the two are separately observable |
| Risk of suppressing legitimate locations | Low: no row is deleted, and a demoted province stays in `provinces` and moves to `affected_provinces` | Low: no location is removed, only its role changes | Low |
| Implementation complexity | Medium: 3 checks, version plumbing, fixtures | Low: one prompt block, `PROMPT_VERSION` bump | Medium |
| Token / latency | none | +174 words ≈ 244 tokens ≈ +3.7% of the V5-079 run's 6,618 input tokens; latency change not measurable offline | as B |
| Compatibility with C4 contracts | Wire schema unchanged; `role` enum unchanged; new `geo_checks` field and diagnostic codes are additive | Wire schema unchanged; prompt changes, so `PROMPT_VERSION` and every cache identity change | both |
| Version changes required | `C4_GEO_CHECKS_20261228_1` + context/preflight/cache/canary plumbing | `LAYER1_PROMPT_20261225_9` + 6 test files that assert the prompt version | both |
| Verifiable offline | yes | no | partially — the deterministic half is fully verifiable offline |

**Recommendation: C, and the smallest form of it.**

1. **One C4-local prompt block** (`GEO_NOTE`) that (a) widens `AFFECTED_LOCATION` to a place
   whose votes, result or constituency are affected by reported conduct, (b) states that a dapil
   is a constituency and not a physical place, (c) states that a court or hearing venue is an
   activity location, and (d) states that an empty incident geography is a correct answer. C3's
   `ROLE_NOTE` is **not** edited; C4 gains its own block, so C1/C2/C3 prompts stay byte-identical.
2. **Two demoting checks and one warning** from §5.1, versioned as `C4_GEO_CHECKS_20261228_1`.
3. **One optional measurement fix**: score `incident_vs_affected_geography` in the canary
   comparison, since the milestone is about that distinction and it is currently unscored.

B alone is smaller but unverifiable offline and leaves no guard; A alone treats the symptom of a
definition the prompt still lacks.

## 8. Exact proposed code changes

| File | Change |
| --- | --- |
| `backend/app/assessment_context_c4_20261225.py` | `GEO_NOTE`; `system_prompt()` includes it after `ROLE_NOTE`; `PROMPT_VERSION` → `LAYER1_PROMPT_20261225_9`; `CONSTITUENCY_CUES`, `JUDICIAL_VENUE_CUES`, `INSTITUTION_CUES`; `GEO_CHECKS_VERSION = "C4_GEO_CHECKS_20261228_1"`; `_mention_clause`, `geo_role_checks`, `demote_inconsistent_locations`; `validate_context_c4` calls them and records `geo_checks`, `geo_checks_version`; `identifiers()` gains `geo_checks` |
| `backend/app/assessment_layer1_c4_20261225.py` | `EXPECTED_PROMPT` → `_9`; `EXPECTED_GEO_CHECKS`; preflight reads `geo_checks` from the live module, adds `prompt_has_geo_note`, and fails on drift |
| `backend/app/ai_test_set_c4_20261225.py` | cache identity names `geo_checks` and the new `prompt_version`; the preflight compares both; the run report records `geo_checks_version` |
| `backend/scripts/c4_canary.py` | `EXPECTED["prompt_version"]`, `EXPECTED["geo_checks"]`; the plan, run record and history carry `geo_checks_version`; `_actual` gains `incident_vs_affected` and `_compare` scores it (separate, approvable item) |
| `backend/tests/fixtures/c4_geography_role_fixtures_20261228.json` (new) | the 12 fixtures of §6 |
| `backend/tests/test_c4_geography_roles_20261228.py` (new) | §9 |
| `backend/tests/test_c4_offline_calibration_20261228.py` | the identifier assertion follows the two new versions |
| `docs/architecture/C4-GEOGRAPHIC-ROLE-20261228.md` (new) | the implementation record, as for the date milestone |

Nothing in `assessment_context_c3_20261225.py`, `geography_resolution_20261225.py`, the wire
schema, the role enum, the frozen reference or any recorded canary result changes.

## 9. Draft regression tests

`test_c4_geography_roles_20261228.py`:

1. `test_the_fixture_set_is_marked_synthetic_and_complete` — 12 keys, `evidence_status`
   `SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE`.
2. `test_every_quote_is_verbatim_in_its_own_post` — mention ∈ quote ∈ post.
3. `test_the_frozen_v5_079_roles_are_reproduced` — the model's roles still produce the recorded
   buckets, so a later rule change is visible as a deliberate change.
4. `test_a_constituency_given_as_an_incident_location_is_demoted` — V5-079 shape → role
   `AFFECTED_LOCATION`, `role_demoted_from` `INCIDENT_LOCATION`, `event_provinces []`,
   `affected_provinces ["35"]`, `C4_GEO_CONSTITUENCY_AS_INCIDENT`.
5. `test_a_minimal_quote_does_not_hide_the_constituency` — quote `Jawa Timur VI` only, clause
   still carries `daerah pemilihan`, check still fires.
6. `test_a_judicial_venue_given_as_an_incident_location_is_an_activity` — GR-04 shape → demoted
   to `ACTIVITY_LOCATION`, `C4_GEO_VENUE_AS_INCIDENT`.
7. `test_an_institution_office_given_as_an_incident_location_is_only_reported` — GR-05 shape →
   role unchanged, `WARN`, `C4_GEO_INSTITUTION_AS_INCIDENT`.
8. `test_a_venue_in_another_clause_never_demotes_a_real_incident_location` — the Medan/Jakarta
   sentence → no finding.
9. `test_a_province_level_incident_claim_is_not_demoted` — `Pelanggaran terjadi di Jawa Timur`.
10. `test_the_correct_roles_produce_no_finding` — GR-01 … GR-12 as written.
11. `test_an_unnamed_kabupaten_is_never_given_a_regency` — GR-07, `regency_city ""`.
12. `test_a_publisher_location_fills_no_geography_bucket` — GR-09.
13. `test_geo_checks_are_their_own_version` — `identifiers()`, `context["geo_checks_version"]`,
    preflight equality, and a cache-identity collision check against the date and anchor checks.
14. `test_the_geo_note_is_in_the_prompt_and_c3_is_unchanged` — `GEO_NOTE` present in the C4
    system prompt; `c3.ROLE_NOTE` byte-identical to its own constant.

## 10. Versioning implications

* New `C4_GEO_CHECKS_20261228_1` in `identifiers()`, the validated context, the preflight drift
  check, the cache identity and the canary record — the same five places
  `C4_DATE_CHECKS_20261228_1` occupies.
* `PROMPT_VERSION` → `LAYER1_PROMPT_20261225_9` because the system prompt changes. Six test
  files assert the current value (`test_c4_contract`, `test_c4_conduct_class`,
  `test_c4_integration`, `test_c4_offline_calibration`, `test_c4_canary`,
  `test_v5_079_ground_truth_preparation`) and must move with it.
* Cache identity changes twice (prompt + geo checks), so no cached validated answer is reused
  across the correction — intended, and the reason the field is in the identity at all.
* Historical results keep their own recorded versions; nothing is recomputed in place.
* The wire contract (`PHASE1_CONTEXT_20261225_C4`) does not change: no new required key, no enum
  change. `geo_checks` is a validated-context field, not a wire field.

## 11. Risks and limitations

1. **A prompt change can move roles elsewhere.** Only a paid run measures it; offline fixtures
   cannot. Mitigation: keep the block additive and definitional, and re-run the offline fixture
   set for regression before any paid request.
2. **The dapil demotion loses an incident province** for a post that genuinely reported conduct
   inside a constituency. The province stays in `provinces` and moves to `affected_provinces`;
   `role_demoted_from` and the diagnostic keep the change auditable. Reach is 1 of 150 posts.
3. **The venue check is mention-only**, so a venue quoted loosely (`"di pengadilan"` as the
   mention) is caught while a venue named without the word is not. Deliberate: a wider cue list
   would demote real incident places.
4. **The institution check never demotes**, because an incident at an election office is
   possible; it only reports.
5. **Cause 2 (container/contained collapse) is not fixed by either measure.** Reporting the
   unnamed set as `AFFECTED_LOCATION` with a post-level province remains a modelling choice.
6. **The reference gives one labelled geography case**, so no accuracy estimate is possible.
   False-positive claims here rest on the 49-row fixture scan and on cue reach in the corpus, not
   on labelled data.
7. **`AFFECTED_LOCATION` will still mean two things** — affected by a proposed action and
   affected by reported conduct — after the clarification. Splitting the role is a vocabulary
   change and is explicitly out of scope.
8. **No provider request was made**, so nothing here says the model will comply.

## 12. Expected effect on V5-079 (measured where possible)

| Field | Today | After C, deterministic half only | After C, if the model also complies |
| --- | --- | --- | --- |
| `geographic_roles` | MISMATCH (`Jawa Timur VI` INCIDENT) | **MATCH** — demoted to `AFFECTED_LOCATION` with `role_demoted_from` | MATCH |
| incident/affected structure | event `["35"]`, affected `[]` | **event `[]`, affected `["35"]`** (measured by re-running the pipeline with the corrected role) | same |
| `provinces` / `basis` | MATCH | unchanged | unchanged |
| `event_anchor_class`, `dates` | MISMATCH | unchanged | not addressed by this milestone |

Re-validating the **same recorded raw answer** under the new checks would move the canary's
8-field comparison from 4 MATCH / 4 MISMATCH to 5 MATCH / 3 MISMATCH on that answer. That is a
**re-evaluation, not a rescore**: the recorded canary result, its token counts and its 4/4 score
stay exactly as they are, and the frozen reference is not touched. Only a new paid run can say
whether the *model* improves.

## 13. Would another paid evaluation be useful?

**After implementation, one paid V5-079 request would be informative; before it, none would be.**

* The deterministic half needs no provider: fixtures and the re-evaluated raw answer settle it.
* The prompt half cannot be observed offline at all. One authorised request would separate "the
  model now chooses `AFFECTED_LOCATION`" from "the check masked the model", which is the
  difference between a fix and a guard.
* One post still cannot separate a systematic improvement from post-specific difficulty. If the
  goal is evidence of improvement rather than of behaviour, a small authorised batch over
  labelled posts would be needed — and only V5-079 has confirmed geography labels today.
* Recommendation: implement, verify offline, then ask for explicit authorisation for **one**
  request on V5-079, with diagnostics enabled this time (`BAWASLU_ASSESSMENT_DIAGNOSTICS=1`), so
  the raw row quotes are preserved and cause 2 can be tested rather than inferred.

## 14. Approval requested

1. Add `GEO_NOTE` to the C4 prompt (`LAYER1_PROMPT_20261225_9`), leaving C3's `ROLE_NOTE` and all
   C1/C2/C3 prompts untouched.
2. Add `C4_GEO_CHECKS_20261228_1` with the two demoting checks and one warning of §5.1 — or the
   report-only variant (same checks, no role change) if demotion is not wanted.
3. Add the 12 fixtures and the 14 tests of §6 and §9.
4. Optionally add `incident_vs_affected_geography` to the canary comparison as a separately
   versioned measurement change.
5. Defer the unnamed-set modelling choice (risk 5) and the role split (risk 7) to later
   milestones.
