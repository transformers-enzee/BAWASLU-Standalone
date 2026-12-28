# C4 offline calibration and failure analysis (2026-12-28)

Zero-cost investigation of the weaknesses the single V5-079 paid canary exposed. No provider
request was made, no C4 prompt, schema, resolver, validator or frozen reference was changed,
and no evaluation record was added to the repository. Everything below is reproducible from
the repository plus the private uploads tree.

New offline assets (synthetic, committed):

* `backend/tests/fixtures/c4_geography_fixtures_20261228.json` — 8 posts, G-01…G-08.
* `backend/tests/fixtures/c4_anchor_class_fixtures_20261228.json` — 8 posts, A-01…A-08.
* `backend/tests/fixtures/c4_date_fixtures_20261228.json` — 9 posts, D-01…D-09.
* `backend/tests/test_c4_offline_calibration_20261228.py` — 80 tests, all passing.

Every fixture is marked `SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE`. They test the frozen
validator, resolver and anchor checks; they say nothing about model accuracy, and no model
output was manufactured for them.

## 1. The first canary is intact

| Item | State |
| --- | --- |
| Frozen V5-079 labels | Present in the durable artifact; recomputed fingerprint `c52fca58…` equals the confirmation record |
| Confirmation provenance | Reviewer Bryan, `HUMAN_DEVELOPER`, `SINGLE_DEVELOPER_CONFIRMATION` |
| Paid requests | 1 (`requests_used: 1`, `C4_CANARY_CONFIRMED`) — no second execution exists |
| Tokens | 6,618 input / 2,438 output, `usage_reported: true` |
| Latency | 20,697 ms (recorded in the preserved canary record, not in the durable usage row) |
| Lifetime / daily | 44 / 60 and 1 / 30, from the preserved canary record; consistent with 43 → 44 |
| Preserved output | `/data/uploads/v5-review/c4_canary_V5-079_20261228.json`, 11,173 bytes, mode 0600 |
| C4 identifiers | `COMPACT_5` / `PHASE1_CONTEXT_20261225_C4` / `PROMPT_20261225_8` / `RESOLVER_20261225_1` / `C4_EVENT_ANCHOR_20261225_1` — unchanged |

**Not persisted, and not reconstructed:** the complete raw JSON answer. `diagnostics_file` is
null because the restricted diagnostics writer is off by default (section 7). What survives
is the canary record's condensed `raw_interpretation` (anchor class/value/status, location
mentions and roles, date values and kinds), the diagnostics list, the six anchor checks and
the validated `actual` block. Anything finer — the model's own summaries, per-row quotes,
its raw screening states other than ER03 — is lost and is not presented anywhere as authentic.

## 2. Geographic fixtures and what the validator actually checks

Eight synthetic posts cover: an explicit incident location (G-01), an affected constituency
with no incident place (G-02), two provinces with different roles (G-03), a hearing location
(G-04), an institutional headquarters with no incident (G-05), a named Kabupaten resolving
through the registry (G-06), a province reached through the `Solo` alias (G-07), and several
unnamed Kabupaten/Kota (G-08).

The resolver behaved correctly in all eight: provinces are `EXPLICIT` only when the post names
one, `REGISTRY_DERIVED` otherwise, a regency is filled only when the registry row supports it,
and G-08 keeps the supported province while leaving the regency empty.

**The validator does not check role consistency.** `demote_incident_locations` fires only when
the anchor class is `PROPOSED_ELECTORAL_ACTION`; nothing compares a row's role with what its
own quote says. The test `test_the_validator_does_not_catch_a_mislabelled_role_without_a_proposed_anchor`
shows the G-04 hearing place surviving as `INCIDENT_LOCATION` and adding Jawa Timur to the
incident bucket. That is exactly how V5-079's INCIDENT/AFFECTED confusion reached the scored
answer untouched. No heuristic was added to "fix" it.

## 3. Event-anchor investigation

One fixture per frozen class, plus two that reproduce the V5-079 shape:

| Fixture | Shape | Result |
| --- | --- | --- |
| A-01 | Repeat-vote recommendation, not happened | Accepted, `PROPOSED_ELECTORAL_ACTION`; place demoted to AFFECTED, date to OTHER |
| A-02 | Determination and recapitulation, no wrongdoing | Accepted, `FORMAL_ELECTORAL_ADMIN_EVENT` |
| A-03 | Named debate in a named election | Accepted, `NAMED_ELECTORAL_EVENT_REFERENCE` |
| A-04 | Reported money-politics allegation | Accepted, `REPORTED_ALLEGED_CONDUCT` |
| A-05 | General criticism | No anchor, `NO_QUALIFYING_SUBSTANTIVE_EVENT` |
| A-06 | Adjudication, value carries "pelanggaran" | Accepted as `REPORTED_ALLEGED_CONDUCT` |
| A-07 | Adjudication, purely adjudicative wording | **Rejected** — `CLASS_SUPPORTED_BY_EVIDENCE` FAIL |
| A-08 | Same anchor, quote also says "dugaan" | Accepted with a WARN |

Why V5-079 produced a formal anchor: the model anchored the right sentence ("KPU terbukti
melakukan pelanggaran") — not the press conference, not the hearing — and filed it under
`FORMAL_ELECTORAL_ADMIN_EVENT`. That class's cue list contains only administration words
(`penetapan`, `pleno`, `rekapitulasi`, …), so a purely adjudicative sentence can never support
it. Why the validator said UNRESOLVED: `CLASS_SUPPORTED_BY_EVIDENCE` failed, and the frozen
design rejects rather than reclassifies — a deliberate refusal to guess, not a malfunction.

Two things make this a **vocabulary** problem rather than a comprehension problem:

1. The model's own value contains `pelanggaran`, a `REPORTED_ALLEGED_CONDUCT` cue. A-06 shows
   the identical sentence is accepted when the class label is the conduct class. The error is
   one label, not a misreading.
2. The repository's own review taxonomy (`event_anchor_taxonomy_20261225.py`) classifies
   "KPU terbukti melakukan pelanggaran" as `ALLEGED_INCIDENT_OR_CONDUCT` and the frozen
   reference value as `SUBSTANTIVE_ELECTORAL_MATTER`. So the two vocabularies disagree about
   the same sentence, and the review aid says the model anchored the right *kind* of thing.

**Consistency of the frozen expectation.** The expected class `REPORTED_ALLEGED_CONDUCT` is
defensible — the contract note already says the class includes "conduct a court has ruled on".
The problem is representational: quoted from the adjudication sentence, the expected value
carries no conduct cue, so the frozen validator **rejects the reference answer it is scored
against** (`test_the_reference_anchor_is_rejected_when_quoted_from_the_adjudication_sentence`).
It survives only if the model happens to quote a sentence that also says `dugaan`.

Semantic issue (reported separately, not implemented): the frozen vocabulary has no
representation for "a formal decision that finds an underlying violation". The class list
separates formal *administration* from *alleged* conduct, but a Bawaslu adjudication is both
formal and about conduct. Proposed solution for later approval, in order of preference:

1. Add adjudication cues (`memutuskan`, `terbukti`, `majelis sidang`, `putusan`) to the
   `REPORTED_ALLEGED_CONDUCT` cue list, so the existing class accepts an adjudication of
   conduct — smallest change, no new class, keeps the reference label valid.
2. Only if that proves insufficient, introduce a distinct adjudication class — a contract
   change, deferred.

No new class was introduced and the frozen reference was not touched.

## 4. Date handling

The six frozen kinds behave as specified: INCIDENT, EVENT, HEARING, STATEMENT and PUBLICATION
are kept as given (D-01…D-05); a date quoted from a court proceeding that was typed as the
incident date is demoted to `HEARING_DATE` and kept (D-07); a post with no date produces no
date row and no invented incident date (D-08).

Two forms cannot be represented at all, because `parse_source_date` accepts only a day, a
month with a year, or a year:

* a weekday alone — `Selasa` (D-06) is rejected as a date row;
* a weekday-prefixed date — `Rabu, 20 Maret 2024` (D-09) is rejected.

Both appear in the frozen V5-079 expectation, so **no schema-valid answer can ever match the
reference date field**, regardless of how well a model reads the post. The semantic
expectation (an event date plus a hearing weekday) is reasonable; its representation is
unreachable. Reported, not repaired: changing it would alter the frozen reference or the date
vocabulary, both out of scope.

## 5. The 30-post calibration subset, offline

Deterministic sweep only — no provider, no model output, no accuracy score. Seed 0, 30
calibration / 120 holdout, preserved and disjoint; the holdout was not processed.

| Measure | Result |
| --- | --- |
| Posts with a resolvable province | 26 / 30 (14 explicit, 12 registry-derived only) |
| Posts with no province | 4 / 30 — all in stratum `NO_GEOGRAPHY_OR_OUT_OF_SCOPE` |
| Ambiguous registry matches | 0 |
| Unresolved registry mentions | 0 |
| Posts containing a weekday token | 10 |
| Posts with a numeric date (dd/mm/yyyy) | 5 |
| Posts with a day-month-year date | 5 |
| Posts with a month-year date | 5 |
| Posts with no date signal at all | 19 |
| Strata | 7 explicit, 8 regency, 5 multi, 6 role, 4 out-of-scope |
| Posts with confirmed reference labels | **1 / 30 — V5-079 only** |

Registry coverage is complete on this subset: every administrative mention resolves, none is
ambiguous. That is a statement about the registry and the resolver, not about the model.

What still requires real model output: relevance, violation screening, anchor class and value,
each location's role, and each date's kind. Deterministic code can validate, resolve, demote
and reject those answers; it cannot produce them. The other 29 calibration posts therefore
have no benchmark score and none is claimed.

## 6. Improvement evaluation

| # | Weakness | Root cause | Layer | Deterministic fix safe? | Prompt change? | Regression risk | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- |
| W1 | AFFECTED vs INCIDENT role for a constituency | Model judgement; validator never compares a role with its own quote | Model + prompt; validator has no check | A consistency check is possible but needs a cue list of its own — not obviously safe | Yes: state that a constituency whose votes were affected, with no incident place named, is AFFECTED | Over-demoting genuine incident places | Draft a prompt rule + a validator consistency check, accepted by G-02 and G-04 |
| W2 | Adjudication anchored as a formal admin event | No adjudication cue in any class; the label choice had no support | Prompt/vocabulary | Adding conduct cues is low-risk and versioned | Yes: say that a decision finding a violation is reported conduct | Determinations could drift toward the conduct class | Propose cue addition (option 1 in §3) |
| W3 | Reference dates unrepresentable | Vocabulary accepts only day / month-year / year | Schema/vocabulary + reference representation | Extending the parser is safe but changes a frozen vocabulary | No | Reference and validator must move together | Decide representation; do not edit the frozen reference unilaterally |
| W4 | Hearing weekday never extracted | Model omission | Model | A post-scan WARN for uncovered weekday tokens is safe | Maybe | Noisy on posts with unrelated weekdays | Add as a WARN diagnostic after W3 is decided |
| W5 | Role consistency unenforced | No cross-check between role and quote | Validator | Possible, needs care | Covered by W1 | False positives on quoted speech | Same work item as W1 |
| W6 | Complete raw answer not preserved | Diagnostics writer off by default | Configuration | Yes — config only, no code change | No | Storage growth; must stay private | Enable per section 7 |

## 7. Diagnostic preservation

Why the raw answer is missing: `assessment_diagnostics.record()` returns `None` unless
`BAWASLU_ASSESSMENT_DIAGNOSTICS` is `1`/`true`/`yes`/`on`. It is unset in this environment, so
the canary's `diagnostics_file` is null and the raw JSON was never written. The layer code is
correct; the switch was simply off.

The mechanism already exists and was exercised in a throwaway directory: with the flag on, one
line is appended per assessment containing `raw` and `validated` as separate keys, the
rejected/normalised fields, the evidence references, the contract and prompt versions, and a
SHA-256 plus length of the post instead of the post itself. The file is written mode 0600,
outside the repository, under the durable history directory that the public `/uploads` guard
already refuses (`/uploads/history` returns 404 through the preview proxy).

Proposal for the next evaluation round — configuration only, no code change:

1. Set `BAWASLU_ASSESSMENT_DIAGNOSTICS=1` for the API service in the sandbox compose, so a
   paid run writes its raw answer next to its validated answer.
2. Keep the existing bounds (`MAX_ENTRIES` 500, `MAX_AGE_DAYS` 30) and the 0600 mode; keep the
   directory inside the private tree that the uploads guard already blocks.
3. Never copy a diagnostic line into the repository: it carries model excerpts, and the
   repository is public.

Not enabled here: the task forbids deploying diagnostic changes, and enabling the switch is a
configuration edit to the running stack.

## 8. Confirmed, hypothesised, unknown

**Confirmed by execution (offline):** the validator performs no role-consistency check; a
proposed anchor demotes both its place and its date; the conduct class accepts an adjudication
when its wording carries a conduct cue and rejects it when it does not; the frozen reference
anchor fails its own class-cue check; weekday-only and weekday-prefixed dates are
unrepresentable; registry coverage on the calibration subset is complete; the diagnostics
writer preserves raw and validated separately at mode 0600; only one calibration post has
confirmed labels.

**Hypotheses (not verified):** that the model chose the formal class because the sentence
opens with a judicial framing ("Majelis Sidang … memutuskan"); that a prompt rule would fix
W1 rather than a validator check; that the 29 unlabelled calibration posts would show the same
two weaknesses.

**Unknown / out of reach:** the complete raw answer; how often the rejected-anchor path fires
across the calibration set (needs model output or a labelled run); whether an adjudication
class is genuinely needed or the cue addition suffices; the true billed cost (provider does not
report it).

**Not done, deliberately:** no paid request, no C5 work, no C4 prompt/schema/resolver change,
no frozen-label edit, no branch merge, no deployment, no operational integration, no commit of
evaluation records.
