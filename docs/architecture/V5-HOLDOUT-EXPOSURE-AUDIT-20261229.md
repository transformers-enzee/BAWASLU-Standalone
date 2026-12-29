# V5 holdout and ground-truth exposure audit (29 December 2026)

> **Superseded, and remediated.** This is the pre-remediation audit: it describes the tree as it
> was before the owner-approved cleanup. The sanitization, the private-store verification, the
> remaining Git-history exposure and the prevention controls are recorded in
> `BENCHMARK-DATA-PROTECTION-20261229.md`. Read that document for the current state; the findings
> below are kept as the audit trail.

Read-only audit of what the public repository ships that should not be public for a blind
evaluation. Nothing was deleted, moved or rewritten by this audit: removal is a data decision
that needs the repository owner, and the plan below says what each option costs.

## 1. Why it matters

The V5 dataset is a stratified 150-post set split 30 calibration / 120 holdout
(`ai_test_set_v5_20261225.split(dataset, 30, 0)`). The holdout is only worth something while
nobody can read it, and a canary post is only worth something while its confirmed labels are not
public. Both are currently readable in the tracked tree of a public repository.

## 2. What is exposed (current tree)

Holdout text was found by normalising each holdout post's text and searching every tracked text
file for its first 45 characters.

| File | Holdout posts found | What it is |
| --- | --- | --- |
| `backend/app/ai_test_set_v5_dataset.json` | all 120 (113 matched by exact substring scan) | the whole V5 set: every post's text, every post's agent `proposed_expected` block, and the (empty) reviewer slots. `expected` is empty for all 150, so no confirmed label leaks here. |
| `frontend/src/demo/currentSnapshot.js` | 47 | demo radar snapshot shipped with the frontend |
| `frontend/public/demo/smart-radar.html` | 11 | static demo page, publicly served |
| `frontend/public/demo/watchlist.html` | 11 | static demo page, publicly served |
| `frontend/public/demo/snapshot-bridge.js` | 6 | demo bridge script |
| `backend/app/ai_test_set_v4_dataset.json` | 1 | V4 set, one post shared with V5 |
| `docs/AI_TEST_SET_V4_PROPOSALS.md` | 1 | V4 proposal write-up quoting the same post |

V5-079 (a **calibration** post, the canary subject) additionally has its confirmed material
tracked in full:

| File | Content |
| --- | --- |
| `docs/review/ground_truth/V5-079_durable_ground_truth.json` | frozen record + confirmation record verbatim, with the post text and every confirmed label |
| `docs/review/V5-079_developer_review.json` / `.md` | the developer review sheet with the post and the confirmed answers |
| `backend/tests/fixtures/v5_079_c4_offline_answer_20261225.json` | a hand-written C4 answer for that post (synthetic, not a provider response) |

## 3. Already remediated

* The V5-125 example record was removed from the tree (it was a holdout post) and quarantined
  outside the repository at
  `/data/uploads/history/c5-holdout-quarantine/c4-example-a-real-v5-125-20261229.json`.
* The real-text C4/C5 fixtures were rewritten to use calibration posts only (V5-028, V5-019,
  V5-014) and now carry a calibration-split assertion, so a holdout post cannot be added to
  them silently.

## 4. What removal does and does not fix

Removing a file from the current tree does **not** remove it from git history. The repository
is public, so anything already pushed may also exist in clones, forks and search-engine caches.
Two separate decisions follow:

1. **Current tree** — removable today, cheap, no history rewrite.
2. **History and public visibility** — needs the owner: a history rewrite (rewriting pushed
   commits, force-push) or making the repository private / rotating to a fresh repository. This
   session cannot and should not do either unasked, and the branch workflow forbids rewriting
   pushed commits.

## 5. Remediation plan

| Step | Action | Cost / risk |
| --- | --- | --- |
| 1 | Stop the bleeding: replace the holdout text in `backend/app/ai_test_set_v5_dataset.json` with keys, source references, stratum and content fingerprints, and load the text at evaluation time from the restricted store (`/data/uploads/history`) | touches `build_v5_dataset.py`, `split()`, the dataset tests and every fixture that reads post text; the dataset's own content fingerprint changes |
| 2 | Regenerate the demo bundles (`frontend/src/demo/currentSnapshot.js`, `frontend/public/demo/*`) from calibration posts only | demo visuals keep working; no product behaviour change |
| 3 | Move V5-079 confirmed material out of `docs/` into the restricted store and keep only a hash + pointer in the tree | the canary keeps working via `restore_v5_ground_truth.py`; the review workflow tests need the fixture path updated |
| 4 | Treat the current holdout as **compromised for a strict blind evaluation** and draw a replacement holdout from fresh, unseen posts before any accuracy claim | needs a new human-confirmed sample; no provider cost to prepare |
| 5 | Owner decision: history rewrite, repository visibility, or accept the residual exposure and document it | irreversible for forks/caches; must be the owner's call |

Until step 1–3 land, the honest statement about this repository is: **the holdout is public and
cannot be used to support a blind-accuracy claim**, and the V5-079 canary labels are public.

## 6. Verified state after this audit

* No provider request was made; the paid-call counters still read 48 of 60 lifetime and 0 of 30
  today.
* No tracked dataset, demo bundle, ground-truth artifact or frozen reference was modified by
  this audit.
* The C5 fixtures and examples in this branch use calibration posts only, asserted by test.
