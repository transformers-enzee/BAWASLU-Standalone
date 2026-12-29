# C4 dateline versus `PUBLISHER` — implementation and offline verification (2026-12-28)

**Status: implemented on `feat/dev1-intelligence-engine`.** Prompt `LAYER1_PROMPT_20261225_10`,
geographic checks `C4_GEO_CHECKS_20261228_3`. No paid provider request was sent, no role is
corrected automatically, and no frozen reference, stored canary record or replay result was
modified. The analysis this implements is `C4-DATELINE-PUBLISHER-PROPOSAL-20261228.md`.

## 1. What changed

| Piece | Before | Now |
| --- | --- | --- |
| Prompt | `PUBLISHER` defined by subject only; a dateline unmentioned | four bullets stating what evidence a `PUBLISHER` role needs, that a dateline establishes nothing on its own, that a reporting location is not publisher geography, and that `media`/`redaksi`/`kantor` alone never make a tie |
| Publisher guard | word list (`akun`, `berbasis`, `penerbit`, `media`, `unggahan`, platform names, `@`) | `publisher_tie()`: an office or base **relation**, read inside the mention's own clause |
| Dateline | not detected | `dateline_form()`: separator form at a paragraph or sentence start, anywhere in the post |
| Finding | `ROLE_UNSUPPORTED` for every unsupported publisher row | `DATELINE_AS_PUBLISHER` for a dateline, `ROLE_UNSUPPORTED` for any other untied publisher row |
| Effect | WARN | WARN — no role, province or bucket is changed |

The six-role vocabulary, the wire schema, the resolver, the comparison and the C1/C2/C3 prompts
are untouched. `GEO_NOTE` still occurs exactly once, in its existing position in the user message
(`prompt_placement()` measured: `in_system 0`, `in_user 1`, `geo_occurrences 1`, no placement
problems).

The prompt block grew from 1,495 to 2,377 characters (≈ 326 → ≈ 519 tokens at 4.58 chars/token,
+882 characters), slightly more than the proposal's +699 because the approved rule list needed
eight statements rather than three.

## 2. The check

```python
if role == "PUBLISHER":
    if not publisher_tie(source, mention):
        form, scope = dateline_form(source, mention)
        add(row, "DATELINE_AS_PUBLISHER" if form else "ROLE_UNSUPPORTED", …)
```

* **Tie forms.** `kantor redaksi` / `kantor pusat` / `kantor perwakilan` / `kantor kami` /
  `redaksi kami` / `sekretariat redaksi`, optionally followed by a locative verb and `di`, then
  the place; `redaksi` / `newsroom` / `editorial office` / `head office` / `headquarters`
  **only** with a locative verb; `berbasis` / `berkedudukan` / `bermarkas` / `beralamat` /
  `berkantor` / `berpusat` `di` then the place. Up to six words may sit between the tie and the
  place, so an address ("berada di Jalan Wahid Hasyim, Jakarta Pusat") is read, and a clause
  break is never crossed.
* **Every clause is read.** A post may name a city as an institution's office early and state
  the account's base later; the later statement is still a tie, and each clause must carry its
  own.
* **A bare `kantor`, `media` or `redaksi` is never a tie**, so "Kantor Bawaslu Kota Bandung" —
  an institution's own office — stays unsupported.
* **Dateline forms.** `EN_DASH`, `EM_DASH`, `HYPHEN`, `DOT`, and `COMMA` (comma only when the
  mention is fully uppercase and opens a paragraph, since "Jakarta, Bandung, dan Surabaya" is a
  list). Position is checked anywhere in the post: the `V5-096` dateline opens a later news
  section, not the first line.
* **Scope.** A citation phrase before the dateline (`dikutip dari`, `melansir`, `republikasi`,
  `sumber`, `via`, …) marks it `SYNDICATED`, so the finding says the dateline belongs to the
  cited outlet. Both facts travel into the diagnostic as `dateline_form` and `dateline_scope`.

## 3. The three behaviours the word list got wrong

| Behaviour | Measured before | Measured now |
| --- | --- | --- |
| Newsroom address (`Kantor redaksi kami berada di … Jakarta Pusat`) flagged as unsupported | `C4_GEO_ROLE_UNSUPPORTED` | no finding; `publisher_tie` true |
| Reporting city stated as the base (`Kantor redaksi kami di Surabaya`) flagged | `C4_GEO_ROLE_UNSUPPORTED` | no finding |
| Dateline passed because its sentence said `media massa` | no finding | `C4_GEO_DATELINE_AS_PUBLISHER` |

Each is a named test (`test_the_newsroom_address_false_positive_is_gone`,
`test_the_reporting_city_false_positive_is_gone`,
`test_the_generic_word_false_negative_is_fixed`), and each asserts the old rule's own reason
first — that the sentence carries none of the old cue words, or that it carries `media` — so the
comparison cannot be read as a coincidence.

## 4. Fixtures

`backend/tests/fixtures/c4_dateline_role_fixtures_20261228.json`,
`C4_DATELINE_FIXTURES_20261228_1`, sixteen entries: the fourteen numbered cases from the
proposal (DL-09 carries its two variants) plus DL-15, the institutional-office control the
publisher-tie rule needs. Every case asserts the validated roles, the exact finding codes, the
dateline form and scope, the province codes and all four buckets — and that `role_raw` still
equals `role` on every row.

| Case | Scenario | Finding |
| --- | --- | --- |
| DL-01 | bare uppercase dateline | `DATELINE_AS_PUBLISHER` (EN_DASH) |
| DL-02 | dateline plus biographical places | one finding, on the dateline only |
| DL-03 | newsroom address | none (positive control) |
| DL-04 | stated account base | none (positive control) |
| DL-05 | reporting city and base | one finding, on the dateline only |
| DL-06 | incident venue | none; the incident role survives |
| DL-07 | hearing venue | none; the activity role survives |
| DL-08 | institutional jurisdiction | none |
| DL-09 / DL-09B | dateline and incident in one city | none / one finding, identical geography |
| DL-10 | three cities, three roles | one finding, on the dateline only |
| DL-11 | syndicated dateline | one finding, `SYNDICATED` |
| DL-12 | insufficient evidence (`JAKARTA.`) | one finding (DOT) |
| DL-13 | account base, no dateline | none (negative control) |
| DL-14 | dateline with `media massa` | one finding (the old false negative) |
| DL-15 | institution's own office | `ROLE_UNSUPPORTED` — not a tie |

One deviation from the proposal: DL-06 places the stormed office in `Kota Makassar` rather than
`Kota Bulukumba`. Bulukumba is not in the registry, so the row fell back to the post's single
province and the fixture would have encoded an unrelated resolver fallback; the scenario is
unchanged, and the proposal carries the correction.

## 5. `V5-096` against the stored paid answer

Replayed offline from the preserved raw model output — no provider call, and the paid record,
the frozen reference and the historical replay are only read:

* `raw_prediction` still reports `JAKARTA → PUBLISHER`; the validated roles still report
  `JAKARTA → PUBLISHER`; `role_raw` equals `role`.
* one new diagnostic `C4_GEO_DATELINE_AS_PUBLISHER` with `mention=JAKARTA`,
  `role_raw=PUBLISHER`, `role=PUBLISHER`, `dateline_form=EN_DASH`, `dateline_scope=POST`.
* the frozen reference still expects `MENTION_ONLY`; `geographic_roles` is still `MISMATCH`.
* replay score 6 of 7 for the post; Batch 1 aggregate 20 of 21 validated, 20 of 21 raw, 17 of 21
  original. `provinces` remain `31, 61` and no bucket moves.

The frozen artifacts under `/data/uploads/v5-review/c4-calibration-20261228-frozen/` were opened
read-only: their timestamps are still 2026-12-28 08:45, the replay's own guard confirms the frozen
post text still hashes to the `post_sha256` the paid answer was recorded under, and the reference
block it compares against still reports `geographic_roles.JAKARTA = MENTION_ONLY`. The freeze
record's label fingerprints use an ad-hoc scheme that is not in the repository, so they could not
be recomputed here; the byte-level evidence above is what this milestone can support.

## 6. Verification

| Check | Result |
| --- | --- |
| Focused C4 suite (dateline, geography roles, contract, integration, canary, offline calibration, deterministic corrections, calibration preparation, conduct class, comparison, date representation, reference limits, C3 geography, V5-079 preparation and durable ground truth) | **607 passed** |
| New dateline module alone | **54 passed** (the two `V5-096` controls ran, not skipped) |
| Wider backend suite | **5442 passed, 8 failed, 15 errors, 9 skipped** |
| Previous milestone's recorded baseline | 5388 passed, 8 failed, 15 errors, 9 skipped |

The 8 failures and 15 errors are the documented baseline set (Dania document extraction, three
Gate 1 UI/workbench checks, two inbox checks, and the PostgreSQL activation proof). None of those
nine test modules references the C4 modules, the geography resolver or this change, and the counts
are identical to the previous milestone's record: the only movement is +54 passing tests, which is
exactly this milestone's new module. Those failures were not re-run against the unpatched tree in
this milestone.

## 7. Versions and cache identity

| Identifier | Value |
| --- | --- |
| prompt | `LAYER1_PROMPT_20261225_10` |
| geographic checks | `C4_GEO_CHECKS_20261228_3` |
| cache identity | `AI_TEST_SET_C4_CACHE_20261228_4` |
| fixtures | `C4_DATELINE_FIXTURES_20261228_1` |
| wire contract, compact contract, resolver, aliases, anchor vocabulary, anchor checks, date checks, comparison, screening derivation | unchanged |

The cache identity mixes the prompt version and the geographic-check version, so an answer
generated under `_9` can never be served as an answer to a `_10` request; the identity version was
bumped as well so the change is visible on its own. Historical raw outputs stay usable for
**offline validator replay only**, which is what §5 does.

## 8. Files changed

* `backend/app/assessment_context_c4_20261225.py` — prompt bullets, `PROMPT_VERSION`,
  `GEO_CHECKS_VERSION`, publisher tie and dateline detection, the new finding, extras on
  findings and diagnostics.
* `backend/app/assessment_layer1_c4_20261225.py` — `EXPECTED_PROMPT`, `EXPECTED_GEO_CHECKS`,
  identifier docstring (which also carried a stale date-check version).
* `backend/app/ai_test_set_c4_20261225.py` — `CACHE_IDENTITY_VERSION`, identifier docstring.
* `backend/app/c4_calibration_20261228.py` — `EXPECTED` prompt and geographic checks.
* `backend/scripts/c4_canary.py` — `EXPECTED` prompt and geographic checks, identifier docstring.
* `backend/tests/fixtures/c4_dateline_role_fixtures_20261228.json` — new.
* `backend/tests/test_c4_dateline_roles_20261228.py` — new.
* Version pins updated in `test_c4_calibration_preparation_20261228.py`,
  `test_c4_canary_20261225.py`, `test_c4_conduct_class_20261228.py`,
  `test_c4_contract_20261225.py`, `test_c4_deterministic_corrections_20261228.py`,
  `test_c4_geography_roles_20261228.py`, `test_c4_integration_20261225.py`,
  `test_c4_offline_calibration_20261228.py`, `test_v5_079_ground_truth_preparation_20261225.py`.
* `docs/architecture/C4-DATELINE-PUBLISHER-PROPOSAL-20261228.md` — status and the two corrected
  measurements.
* this document.

## 9. Limitations

1. **The check is a guard, not an understanding.** It recognises dateline form and office/base
   phrasing. A dateline with no separator, one inside an image caption, or an unusual base
   phrasing will not fire — and a missed warning changes nothing.
2. **The comma form is deliberately narrow.** `JAKARTA, KOMPAS.com -` is read; a lowercase
   `Jakarta, ...` at the head of a list is not.
3. **The tie-phrase list is finite.** A genuine publisher statement phrased outside it draws a
   warning; warning-only, so the cost is review noise, but it is a real cost. Extend it only from
   observed cases.
4. **A quoted outlet's office counts as a tie.** If a post quotes another outlet's newsroom
   address, that place is tied to *a* publisher; the finding is not raised. The syndication scope
   marks a cited dateline, not a cited office.
5. **The prompt half is unmeasured.** No provider request was sent, so this milestone says
   nothing about whether the model now labels datelines correctly — only that the instruction is
   explicit and that the disagreement is detected when it happens.
6. **Scores do not move.** `V5-096` stays 6 of 7 and the batch stays 20 of 21. The check adds a
   reason, not a point.
7. **`geographic_roles` still compares verbatim mention keys**, so a casing difference can score
   as a role error. Unchanged by this milestone.

## 10. Would a paid evaluation help now?

Only for the prompt half, and only after this branch is accepted. The deterministic half is fully
measured offline (§3–§6). A useful round would need five to eight posts with dateline coverage to
separate a prompt effect from variance; the three-post batch is too small. Lifetime usage stands
at 48 of the 60-call ceiling from the Batch 1 records, so one small round is affordable but should
be authorised separately. No paid request was made or scheduled by this milestone.
