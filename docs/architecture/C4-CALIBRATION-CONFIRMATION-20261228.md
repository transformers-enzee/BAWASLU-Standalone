# C4 calibration — contract hardening and final reference verification (2026-12-28)

Result of the hardening round on `feat/dev1-intelligence-engine`. Four deterministic corrections
were made where the evidence justified one; two references keep a documented limitation instead
of being forced. **All six references remain PROPOSED.** Nothing was frozen, no provider request
was made, and no paid call was scheduled.

## 1. What was corrected

| # | Correction | Version | Evidence before |
| --- | --- | --- | --- |
| 1 | `unknown_outcome` comparison compares only what both sides state | `C4_COMPARISON_20261228_2` | structured reference vs boolean flag → guaranteed `MISMATCH` (the preserved V5-079 row) |
| 2 | Bracketed weekday/date form (`Rabu (23/9/2026)`) is representable | `C4_DATE_CHECKS_20261228_2` | `parse_c4_date("Rabu (23/9/2026)")` → `None`, row rejected |
| 3 | `suap` and `korupsi` are conduct cues, scope- and topic-gated | `C4_ANCHOR_CHECKS_20261228_3` | `_conduct_cue("kasus suap sengketa Pilkada")` → `''` |
| 4 | Cache identity names `anchor_checks` | `AI_TEST_SET_C4_CACHE_20261228_2` | a cue change could reuse an answer validated under the old cues |

Prompt `LAYER1_PROMPT_20261225_9`, contract `LAYER1_20261225_COMPACT_5`, wire contract
`PHASE1_CONTEXT_20261225_C4`, anchor vocabulary `C4_EVENT_ANCHOR_20261225_1`, resolver
`BAWASLU_GEO_RESOLVER_20261225_1`, geo checks `C4_GEO_CHECKS_20261228_1` and the strict JSON
Schema are **unchanged**. The preflight reports no drift.

## 2. Offline reference verification

`scripts/prepare_c4_calibration_20261228.py --package` accepted the six proposals, and each was
then run through `validate_context_c4` + `reject_out_of_scope_context` with its own quotes. No
provider was called.

| Key | Relevance | Anchor class (proposed) | Anchor after validation | Provinces derived / proposed | Dates kept | Findings |
| --- | --- | --- | --- | --- | --- | --- |
| V5-103 | RELEVANT | REPORTED_ALLEGED_CONDUCT | ANCHORED, class check WARN (cue `dugaan` only in the quote) | 73 / 73 | — | `INSTITUTION_AS_INCIDENT`, `ROLE_UNSUPPORTED` on the Bawaslu office (warning only) |
| V5-030 | IRRELEVANT | NO_QUALIFYING_SUBSTANTIVE_EVENT | NO_QUALIFYING (out of scope, everything moved to `rejected_unsupported`) | — / — | — | none |
| V5-096 | RELEVANT | REPORTED_ALLEGED_CONDUCT | ANCHORED, class check **PASS** (`suap`) | 31+61 / 31+61 | `18 Oktober 1960` OTHER_DATE, `2013` INCIDENT_DATE (YEAR) | none |
| V5-140 | RELEVANT | NO_QUALIFYING_SUBSTANTIVE_EVENT | NO_QUALIFYING | 34 / 34 | — | hashtag-only mention (see §4) |
| V5-043 | RELEVANT | NO_QUALIFYING_SUBSTANTIVE_EVENT | NO_QUALIFYING | 33 / 33 | — | none |
| V5-028 | RELEVANT | FORMAL_ELECTORAL_ADMIN_EVENT | **UNRESOLVED** — class check FAIL | 31 / 31 | `Rabu (23/9/2026)` HEARING_DATE, DAY, WEDNESDAY, consistent | anchor rejected; taxonomy limitation (see §4) |

**All 12 fields are representable for five of the six posts.** V5-028's `event_anchor_class` is
the one field no existing class can carry faithfully. A validator PASS is not a claim that a
reference is factually right — it only says the frozen contract can express it.

## 3. Decision table — all six calibration posts

| Key | Final recommended reference | Change since the previous proposal | Remaining ambiguity | Validator compatibility | Developer confirmation | First batch |
| --- | --- | --- | --- | --- | --- | --- |
| **V5-103** | RELEVANT · NEEDS_CONTEXT · REPORTED_ALLEGED_CONDUCT anchored on the storming of the Bulukumba office · office = INCIDENT_LOCATION, province 73 REGISTRY_DERIVED · no dates | none | `violation_screening` (NEEDS_CONTEXT): the alleged Pilkada violation has no type, place or date | full — anchor accepted, two warning-only geo findings | **required** | **yes** |
| **V5-030** | IRRELEVANT · NONE · NO_QUALIFYING · all geography and `unknown_outcome` empty | none | whether an out-of-scope post should be scored on geography at all (recorded as NOT_APPLICABLE) | full — nothing to reject | **required** | no |
| **V5-096** | RELEVANT · POSSIBLE · REPORTED_ALLEGED_CONDUCT `kasus suap sengketa Pilkada` · four places MENTION_ONLY · provinces 31+61 · `2013` INCIDENT_DATE (YEAR) | anchor now **accepted** (cue `suap`); the expected-rejection warning was removed | `dates`: the conduct's exact date and the conviction date are absent; snapshot truncated mid-sentence | full | **required** | no |
| **V5-140** | RELEVANT · NONE · NO_QUALIFYING · `Gunungkidul` MENTION_ONLY, province 34 · no dates | field notes now record the hashtag extraction limitation where the report reads it | whether the place should be counted at all when it exists only inside a tag | full when the mention is the split name; a `#…` mention resolves to nothing | **required** | no |
| **V5-043** | RELEVANT · NONE · NO_QUALIFYING · `Kabupaten Semarang` INSTITUTIONAL_JURISDICTION, province 33 · no dates | none | `politik uang` still fires as a conduct cue on a training headline (known cue-list limitation) | full | **required** | **yes** |
| **V5-028** | RELEVANT · NEEDS_CONTEXT · the reported access limitation · venue + city ACTIVITY_LOCATION, province 31 · `Rabu (23/9/2026)` HEARING_DATE | date now carries the source's own bracketed weekday expression (2026-09-23, DAY, WEDNESDAY, consistent) instead of the bare `23/9/2026` | **the class**: no existing class represents a reported administrative obstruction; `FORMAL_ELECTORAL_ADMIN_EVENT` is refused (correctly) | **partial** — 11 of 12 fields; the anchor class is not representable | **required, with a class decision** | **not until the class question is settled** |

## 4. Two references that stop at a documented proposal

* **V5-028 — taxonomy.** The five classes cannot express "a reported administrative process that
  was prevented". Adding `memverifikasi` as a formal cue was rejected because it would accept a
  denied verification as a completed one. Proposal: a sixth class, e.g.
  `REPORTED_ADMINISTRATIVE_OBSTRUCTION`, as a separate approved contract change. Full analysis:
  `C4-REFERENCE-LIMITS-20261228.md` §1.
* **V5-140 — hashtag geography.** The resolver reads `Gunungkidul` (34.03 / 34) and reads
  `#BawasluGunungkidul` as no place. The reference keeps the split name; a miss on that field is
  reported as a hashtag-splitting difference, stays in the scored denominator, and no schema or
  resolver change is made. Full convention: `C4-REFERENCE-LIMITS-20261228.md` §2.

## 5. Selected first paid batch (frozen 2026-12-28; not yet sent)

**`V5-103`, `V5-043`, `V5-096`** — one request each, 3 calls, decided on 2026-12-28. Three calls
take the lifetime counter from 44 to **47 of 60** and the day from 1 to 4 of 30.

**`V5-028` is deferred**, not replaced: its substantive event is not representable by the
existing five-class event-anchor taxonomy, and the proposed sixth class is not introduced in this
milestone. It keeps its proposal and is not scored.

The three references were confirmed by a developer and **frozen on 2026-12-28** under
`AI_TEST_SET_V5_GROUND_TRUTH_20261225_1`, with the frozen records held outside the repository.
What remains is a separate authorisation to send. `BAWASLU_ASSESSMENT_DIAGNOSTICS=1` is set by
the canary itself.

Final reference quality gate for the three, replayed offline against the current engine with no
provider call: all twelve fields present, every evidence excerpt verbatim, `proposal_problems`
empty, every province code reproduced by the resolver, both dates reproduced with the proposed
precision, and the anchors accepted. Three notes in the review2 package were stale and were
corrected in review3:

* `V5-096` claimed the class check rejects the anchor for want of a `suap`/`korupsi` cue. The
  anchor is now **accepted** under `C4_ANCHOR_CHECKS_20261228_3`, and its
  `CLASS_SUPPORTED_BY_EVIDENCE (FAIL)` expected warning no longer fires.
* `V5-043` claimed a model anchoring the training as formal administration would not be
  corrected. The headline says "Pendalaman Materi" and carries neither `bimtek` nor
  `sosialisasi`, so that anchor **is** rejected. The measurable risk on this post is the
  opposite one: `REPORTED_ALLEGED_CONDUCT` is accepted, because `politik uang` is not
  topic-gated.
* `V5-096`'s `EXPLICIT` province basis holds only when the answer's own row-level `province`
  field carries the province name; the code (61, 61, 61, 31) reproduces either way.

## 6. Verification run

| Check | Result |
| --- | --- |
| Focused C4 / V5 / geography / scoring / diagnostics / canary suite (19 files) | **631 passed** |
| Full backend suite | **5353 passed, 8 failed, 15 errors, 9 skipped** — identical failure and error set to the recorded baseline (8 frontend/PDF-extraction tests and the `test_dev1_postgres_activation` module, none of which import the C4 modules); passed count rose by the 53 new tests |
| C4 preflight | no problems, no identifier drift, prompt unchanged |
| Frozen V5-079 reference | untouched — content `1adcf378…`, labels `c52fca58…`; the preserved canary row keeps its own result |
| Repository contents | no post text, proposal package or benchmark artifact added; the private package stays in `/data/uploads/v5-review/` |

## 7. Still open

1. ~~Developer confirmation of the three batch references~~ — **done 2026-12-28.** `V5-103`,
   `V5-043` and `V5-096` are frozen; `V5-030`, `V5-140` and `V5-028` remain unfrozen.
2. ~~The V5-028 anchor-class decision~~ — **decided 2026-12-28: deferred.** No sixth class is
   introduced in this milestone; `V5-028` is not scored.
3. Explicit authorisation to send the first paid batch — the only remaining gate.
4. The `unknown_outcome` field stays unscored for structured references until the answer carries
   a per-field unknown list (a schema and prompt change).
5. The public repository still carries the V5-079 durable ground truth, review material and the
   150-post dataset — the confidentiality question is unchanged by this round.
