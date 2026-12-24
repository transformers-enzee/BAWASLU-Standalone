# V5-079 review sheets, per-post ground truth and canary readiness

> **Workflow updated.** The mandatory two-reviewer gate is now a single authorised developer
> confirmation; a second independent review is required only for a post explicitly flagged as
> materially ambiguous. The blind sheets, the per-post grounding check and the canary readiness
> described here remain in use. Current state:
> `V5-DEVELOPER-CONFIRMATION-AND-C4-READINESS-20261225.md`.

Milestone: the two reviewers now have a blind sheet each, a single post can be frozen on its
own only when both attested reviews agree on every required field and every value is supported
by the post, and the canary reads that one frozen record. **No paid request was sent, no
reviewer slot was filled, no label was invented, nothing was deployed and Phase 2 stays
disabled.** The 120-post holdout was neither read nor evaluated.

## 1. Reviewer sheets (blind)

```
backend/scripts/prepare_v5_review.py --key V5-079 --reviewer A
/data/uploads/v5-review/V5-079_reviewer_A.json
/data/uploads/v5-review/V5-079_reviewer_A.md      (same for B)
```

Each sheet carries the post, its source and the nine questions, plus an empty label block for
that reviewer's own slot. It carries **no** agent proposal, **no** expectation and **no** other
reviewer's slot: `agent_proposal_included` and `other_reviewer_included` are both `false`, and
the two sheets are identical apart from the slot name (asserted by test). The questions cover:

| # | Area | Fields |
| --- | --- | --- |
| 1 | Electoral relevance | `relevance` |
| 2 | Violation screening | `violation_screening` |
| 3 | Substantive anchor class and value | `event_anchor_class`, `event_anchor_value` |
| 4 | Province and Kabupaten/Kota | `registry_derived_province`, `kabupaten_kota` |
| 5 | Roles and their source evidence | `explicit_geographic_mentions`, `geographic_roles` |
| 6 | Explicit vs registry-derived | `registry_derived_province` (basis) |
| 7 | Incident vs affected geography | `incident_vs_affected_geography` |
| 8 | Dates and their roles | `dates` |
| 9 | What must stay unknown or empty | `unknown_outcome`, `unresolved_ambiguity` |

The coordinator packet (`--key V5-079` without `--reviewer`) still exists and does contain the
agent proposal; it is for the coordinator, and must not be handed to a reviewer. No slot is
pre-filled: the sheets ship with every label empty and an attestation reminder that
`HUMAN_INDEPENDENT` may only be recorded by someone who read the post themselves.

## 2. Ground-truth verification

`backend/app/ai_test_set_v5_review_20261225.py` adds the per-post gate:

* `post_confirmation_problems(test)` — two **different** people, each attested
  `HUMAN_INDEPENDENT`, every one of the twelve required fields confirmed (agreed, or resolved
  by an adjudication), and no open disagreement left.
* `grounding_problems(test)` — every scored expectation is checked against the post itself: a
  place, a regency, a date or an anchor value must appear in the post, a role must be one of the
  six, and a claimed province must be established by the post or by a place the post names.
* `freeze_post(dataset, key)` — refuses on any of the above, then writes that post's
  `expected`, `scored_expectations` and a `ground_truth` record (version, timestamp, reviewers,
  fields, adjudication count, grounding) **for that post only**. The dataset-level block stays
  unfrozen, every other post stays `PENDING`, the input dataset is not mutated, and the holdout
  is never touched.
* `scored_view(test)` — the canary's comparison fields, derived from the confirmed labels rather
  than guessed; an unconfirmed field simply does not appear, so it is reported as missing ground
  truth instead of being scored.

Both reviewers' original label sets are preserved verbatim: a disagreement keeps
`reviewer_a_value` and `reviewer_b_value`, and an adjudication is a separate attributed record
that never rewrites them.

**Status: awaiting both reviewers.** The committed dataset still has no frozen record, so the
canary reports `BLOCKED_GROUND_TRUTH_NOT_CONFIRMED`. This is reported, not bypassed: the
pipeline cannot fill a slot, and an agent proposal is never a confirmation.

## 3. Final C4 preflight (captured, nothing sent)

```
python scripts/c4_canary.py --key V5-079
status                 BLOCKED_GROUND_TRUTH_NOT_CONFIRMED
contract               LAYER1_20261225_COMPACT_5
prompt_version         LAYER1_PROMPT_20261225_8
context_contract       PHASE1_CONTEXT_20261225_C4
resolver               BAWASLU_GEO_RESOLVER_20261225_1
anchor_vocabulary      C4_EVENT_ANCHOR_20261225_1
schema_mode            STRICT_JSON_SCHEMA
identifier_drift       {}
preflight_problems     []
strict_schema_problems []
max_provider_requests  1
retries                false
fallback               false
phase2_enabled         false
calibration 30 / holdout 120 (holdout neither packetised nor evaluated)
```

The guard reads the objects a request would actually use, and a mismatch aborts before the
provider call (`route.require_loaded_configuration()` raises; the canary exits with
`PREFLIGHT_ABORTED` and sends nothing). With the frozen post in place the same command prints
`READY_NOT_SENT`; it still needs `--authorize-paid-request` **and** your separate authorisation.

## 4. Reporting quality

The canary record now separates nine views, all built from the raw answer and the validated
answer side by side:

| View | Where |
| --- | --- |
| Raw AI interpretation | `report.raw_interpretation` (anchor class, status, value, locations, dates) |
| Validated accepted interpretation | `report.validated_interpretation` |
| Correctly rejected unsupported claims | `report.correctly_rejected` |
| Incorrectly rejected supported information | `report.incorrectly_rejected` |
| Ambiguous claims retained with warnings | `report.ambiguous_retained` |
| Province and geographic-role accuracy | `comparison` fields `provinces`, `provinces_basis`, `geographic_roles` |
| Event-anchor class accuracy | `comparison` field `event_anchor_class` |
| Evidence quality and completeness | `report.evidence` (unsupported quotes, diagnostic codes) |
| Cost, tokens and duration | `report.cost` (requests, input/output tokens, cost, duration_ms) |

A rejection is only called correct or incorrect when a frozen label exists; without one it is
reported as unclassified. The durable history row carries the same block under
`report.quality`.

## 5. Preservation

Changed this milestone: `backend/scripts/c4_canary.py`,
`backend/scripts/prepare_v5_review.py`, new `backend/app/ai_test_set_v5_review_20261225.py`,
new `backend/tests/test_v5_079_ground_truth_preparation_20261225.py`, and this note. C1, C2, C3,
the C4 contract/execution modules, the CI-bot release manifests and failed-run diagnostics, the
V4 audit records and the paid-usage history are untouched.

## 6. Tests

```
tests/test_v5_079_ground_truth_preparation_20261225.py   19 passed (new)
with test_c4_canary, test_c4_integration, test_v5_review_workflow,
test_v5_ground_truth_freeze, test_ai_test_set_v5, test_c4_contract,
test_event_anchor_regression, test_c3_integration                294 passed
```

These are offline checks: sheets, gates and wiring. They say nothing about model accuracy.

## 7. What is still needed

1. Two different people each fill one blind sheet and record it with basis `HUMAN_INDEPENDENT`.
2. Any disagreement is adjudicated by a named adjudicator (separate record).
3. `freeze_post(dataset, "V5-079")` runs and passes its grounding check.
4. Only then is the single C4 canary ready for explicit authorisation.

Remaining risks: the reviewers' labels can still be wrong in a way the post's own words support
(a cue list cannot judge meaning); `violation_screening` is compared as a single enum, so a
reviewer's free-text note is not scored; and the frozen record covers one post only, so the
canary measures one post and is not a benchmark.
