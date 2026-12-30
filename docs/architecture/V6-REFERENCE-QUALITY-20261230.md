# V6 reference quality correction and calibration case selection — 30 December 2026

The first V6 review package was readable but not trustworthy: its overall relevance label
contradicted its own criteria in four of five cases, its criteria were lexical matches rather
than sufficiency tests, and three of the five cases did not demonstrate the class they were
selected for. This milestone corrects the rules, rebuilds every proposed reference, replaces the
unsuitable cases and keeps the excluded ones as an explicit negative-control set.

Nothing is confirmed, frozen or sent to a provider. Every proposal is
`PROPOSED_AI_ASSISTED`, and the package stays `PENDING_DEVELOPER_CONFIRMATION`.

## 1. Defects found

| # | Defect | Evidence in the version-1 package |
| --- | --- | --- |
| 1 | The overall relevance label was stated separately from the twelve criteria, so it could contradict them | 4 of 5 labels disagreed with the criteria under the corrected rule (section 3) |
| 2 | A lexical cue was treated as relevance | `ER04 = YES` on a post about a secret bunker and a wiretapping allegation, because it contained *dugaan* |
| 3 | Any mention of an election was treated as an electoral process | a post about an MPR succession scored `ER01 = UNDETERMINED` on the word *pemilihan* |
| 4 | A missing keyword was treated as `UNDETERMINED` | 50 of 60 criterion slots were `NOT_STATED`, and unmatched criteria never resolved to `NO` |
| 5 | A village election was treated as a BAWASLU matter | a Pilkades commentary was `RELEVANT` with `ER04`/`ER05` YES and a screening of `NEEDS_CONTEXT` |
| 6 | A beneficiary of a decision was recorded as the subject of the allegation | the PKPU case recorded Gibran as `SUBJECT_OF_ALLEGATION` |
| 7 | A witness was recorded as the subject of an allegation | the alias case recorded a person examined *sebagai saksi* as `SUBJECT_OF_ALLEGATION` |
| 8 | A historical office and a bank were recorded as geographic roles | `Jawa Barat` as `AFFECTED_LOCATION`; `Bank BJB` as `INSTITUTIONAL_JURISDICTION` |
| 9 | An election location was recorded as the place of an unrelated investigation | `Jakarta` as `ACTIVITY_LOCATION` for a KPK examination the post does not locate |
| 10 | HR03 was assigned to a generic allegation | the Pilkades case carried `HR03_CRITICAL_INCOMPLETE_INFORMATION` with no authorised review matter |
| 11 | P203 was reported as `ELIGIBLE_BUT_NOT_EXECUTED` without a scope authorisation | the PKPU case, which has no Phase 2 approval |

## 2. Fixes

* **`assessment_relevance_20261230`** — the overall outcome is now derived from the twelve
  criteria and nowhere else: any ER `YES` is `ELECTORAL`, any BR `YES` is `BAWASLU`, both is
  `BOTH`, all twelve `NO` is `IRRELEVANT`, and no `YES` with an `UNDETERMINED` is
  `UNDETERMINED`. A missing criterion state cannot support a conclusion. `check()` reports a
  stated label that disagrees, and the review export refuses to record one.
* **`electoral_jurisdiction_20261230`** — six jurisdictions (`PEMILU`, `PILKADA`, `PILKADES`,
  `CONSTITUTIONAL_SUCCESSION`, `GENERAL_POLITICS`, `NON_ELECTORAL_CRIME`, plus `UNKNOWN`), each
  with the mandate that follows. `PILKADES` is `COORDINATION_ONLY`: no operational jurisdiction
  and no R03 category for the event, while BAWASLU's own institutional discussion of a village
  election still scores on the BR criteria.
* **`v6_criteria_20261230`** — a criterion is `YES` only when one anchored sentence carries both
  its subject and its relation. `NO` is used when the post's jurisdiction and subject are
  identified and the criterion is absent, including out-of-mandate subjects. `UNDETERMINED` is
  reserved for a relation that appears outside an electoral sentence, or a post that cannot be
  classified at all.
* **`v6_reference_rules_20261230`** — a witness is `WITNESS_IN_INVESTIGATION` and suppresses the
  allegation role; a beneficiary is `BENEFICIARY_OF_DECISION` and is not recorded as the actor;
  a victim is `AFFECTED_INDIVIDUAL`; an unregistered name is `UNREGISTERED_UNRESOLVED` with its
  observed identity preserved and its R01 status `UNRESOLVED`; a historical office is
  `HISTORICAL_OFFICE`, an institution is `INSTITUTION_NAME` and never a jurisdiction, and an
  election location never becomes the place of an unrelated investigation. HR03 needs an
  authorised matter *and* a material gap; P203 needs a scope authorisation, a shortlisted
  category and material evidence, and is planned only.
* **`v6_reference_builder_20261230`** — assembles the whole reference from those rules and
  reports every internal contradiction it can detect.

The frozen C4/C5 references, the C4 prompt, the wire contract and the R03 registry are
untouched.

## 3. Relevance consistency before and after

The version-1 label compared with the outcome the corrected criteria require for the same post:

| Case | Jurisdiction | Stated | Required | Consistent |
| --- | --- | --- | --- | --- |
| V6-CAL-01 | `NON_ELECTORAL_CRIME` | `UNDETERMINED` | `IRRELEVANT` | no |
| V6-CAL-02 | `CONSTITUTIONAL_SUCCESSION` | `UNDETERMINED` | `IRRELEVANT` | no |
| V6-CAL-03 | `PEMILU` | `RELEVANT` | `BOTH` | yes (legacy label) |
| V6-CAL-04 | `PILKADES` | `RELEVANT` | `IRRELEVANT` | no |
| V6-CAL-05 | `NON_ELECTORAL_CRIME` | `RELEVANT` | `IRRELEVANT` | no |

**4 of 5 contradictory before, 0 of 5 after.** The new package is validated by
`benchmark_v6_calibration_20261230.validate_package`, which refuses a case whose stated outcome
contradicts its criteria, and the review export refuses a decision set whose confirmed or
corrected criteria contradict its relevance decision.

## 4. Reassessment of the five original cases

| Case | Class | Verdict | Reason |
| --- | --- | --- | --- |
| V6-CAL-01 | `CANDIDATE_SUPPORTED` | **moved to negative controls** | a bunker/wiretapping allegation about public figures; no electoral candidate involvement, jurisdiction `NON_ELECTORAL_CRIME` |
| V6-CAL-02 | `CANDIDATE_NOT_INVOLVED` | **moved to negative controls** | an MPR succession; no wrongdoing and no election BAWASLU supervises, jurisdiction `CONSTITUTIONAL_SUCCESSION` |
| V6-CAL-03 | `R03_CATEGORY` | **retained, corrected** | a genuine in-scope organiser-misconduct allegation (PKPU 19/2023); Gibran re-recorded as beneficiary, P203 re-planned |
| V6-CAL-04 | `AMBIGUOUS_ALLEGATION` | **moved to negative controls** | a Pilkades commentary; outside the supervisory mandate, so no R03 category applies to the event |
| V6-CAL-05 | `MULTI_GEOGRAPHY_OR_ALIAS` | **retained, corrected** | a genuine unresolved alias with multi-role geography; every role corrected and the relevance outcome is now `IRRELEVANT` |

The negative-control set keeps each removed case whole - text, public id, screening and its
superseded proposal - under `review/v6_negative_controls_20261230.json`, with the reason code
recorded. They are controls, not references.

## 5. Replacements

All three come from the previously screened eligible pool, with the exposure rules re-checked:
no V1–V5 membership, no near-duplicate, no prior C4/C5 assessment, and a similarity of 0.000
against every other selected case.

| New case | Class | Why it qualifies |
| --- | --- | --- |
| V6-CAL-06 | `CANDIDATE_SUPPORTED` | a Constitutional Court proceeding about a registered candidate's own presidential candidacy; the candidate is the subject of the post, jurisdiction `PEMILU` |
| V6-CAL-07 | `CANDIDATE_NOT_INVOLVED` | a registered candidate named as attending a party event, with no conduct attributed; distinguishes mention from participation, jurisdiction `PILKADA` |
| V6-CAL-08 | `AMBIGUOUS_ALLEGATION` | four ethics cases reported with no organiser, act or outcome named, inside `PEMILU`; a generic allegation that needs context before any category |

## 6. Package, review version and digests

| Artifact | Value |
| --- | --- |
| Calibration package | `BAWASLU_V6_CALIBRATION_20261230_2`, supersedes `…20261229_1` |
| Package file | `review/v6_calibration_proposed_package_20261230.json` |
| Package sha256 | `078528eeebbcb0872fe157a81176d7a8c938a0f5e226fbfc8dbda56b16c98e8e` |
| Negative controls | `review/v6_negative_controls_20261230.json`, 3 cases |
| Authored overlays | `review/v6_reference_overlays_20261230.json` |
| Review bundle | `BAWASLU_V6_REVIEW_20261230_6`, revision recorded in `history.jsonl` |
| Criteria engine | `BAWASLU_V6_CRITERIA_PROPOSAL_20261230_2` |

Every generation appends to `review/v6-review/history.jsonl`; the newest entry is authoritative
and decisions exported against an older bundle are refused. The version-1 record reconstructed
last milestone stays in that ledger.

## 7. Criterion proposals

| Measure | Count |
| --- | --- |
| Criterion slots | 60 |
| Supported (YES or NO) | 59 |
| — affirmative, with a quoted span | 8 |
| — negative | 51 |
| Explicitly unresolved | 1 |

By basis: 8 text evidence, 6 out-of-mandate, 27 other-subject, 18 institutional absence, 1
relation outside an electoral sentence. No slot is `NOT_STATED`.

The single unresolved slot is `ER04` on V6-CAL-06, where an allegation word appears in a
sentence that is not about the election.

## 8. Tests

* `test_assessment_relevance_20261230` — the five derivation rules, a missing state, agreement
  and disagreement, the legacy collapse.
* `test_electoral_jurisdiction_20261230` — all six jurisdictions, the Pilkades boundary, the
  constitutional boundary, the non-electoral boundary, an unclassifiable post.
* `test_v6_criteria_20261230` — a criminal allegation is not electoral, a passing election
  reference is not a process, another subject is `NO` not `UNDETERMINED`, a village election is
  out of scope, BAWASLU discussion of Pilkades stays institutionally relevant, every `YES`
  carries its sentence.
* `test_v6_reference_rules_20261230` — witness, victim, beneficiary and actor roles; historical
  office, institution and election location; unregistered identity; HR03 materiality; P203
  constraints.
* `test_v6_reference_builder_20261230` — a built reference is consistent, and each injected
  contradiction is caught.
* `test_v6_review_20261230` — the page, the flags, the export gate, the refusal of a
  contradictory relevance export, the ledger and the audit log.

Focused C5/V6 run: **350 passed**. Full backend regression: **5,943 passed, 8 failed, 15 errors, 9 skipped** in 205 s. The 8 failures and 15 errors are the known baseline: three DANIA PDF tests need `poppler-utils`, five gate1/inbox tests assert strings in untouched frontend sources, and the fifteen `test_dev1_postgres_activation` errors need `BAWASLU_TEST_DATABASE_URL`. None is in a C5, V6 or relevance file.

## 9. What still needs a developer

1. Every one of the 120 fields is still `PROPOSED_AI_ASSISTED`; the eight affirmative criteria
   and the eight candidate roles are the ones a reviewer should read first.
2. V6-CAL-06 and V6-CAL-07 each rest on a single affirmative criterion, which is why both are
   flagged `INSUFFICIENT_SOURCE_EVIDENCE`. The candidate-supported case demonstrates identity
   resolution and a contested candidacy, not conduct involvement - the eligible pool contains no
   stronger in-scope post naming a registered candidate.
3. V6-CAL-05 is deliberately `IRRELEVANT`: it is a control for geography and alias extraction,
   not for relevance.
4. V6-CAL-08 stays `NEEDS_CONTEXT` with no category; the reviewer decides whether four
   uncharacterised ethics cases justify more than a recorded unknown.
5. Phase 2 remains unexecuted everywhere, and no scope authorisation exists.

## 10. Constraints honoured

No paid provider call, no frozen-reference change, no holdout inspection, no public benchmark
data, no main or staging change, no deployment, no merge, no Human Review integration, no
GPT-versus-Meta comparison and no legal conclusion. Post text and the authored readings live only
in the restricted private store; a shingle scan of 2,564 tracked files finds no post text
in the checkout.
