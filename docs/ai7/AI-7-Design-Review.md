# AI-7 design review and handoff guide

**Start with [AI-7-Master-Prompt.md](AI-7-Master-Prompt.md).** Give that file as a single assignment to the development agent with access to the Dev3 repository. Include [AI-7-Acceptance.json](AI-7-Acceptance.json) as the test specification. This review explains the choices. Only the short block in section 2 of the brief is intended as the basis of AI-7's runtime instructions.

## The decision that protects answer quality

Give one component responsibility for explaining the evidence. Tools collect material and calculate values. A reviewer checks support. The interface renders the result. Each component has a different failure mode and needs its own test.

Consider the fictional register in the acceptance pack. A useful answer might read as follows.

> North received half as many reports in March as in January, falling from 120 to 60. February's 90 reports put it midway through the decline [R1]. The register measures incoming reports. It cannot tell us whether fewer incidents occurred or fewer people reported them.
>
> South confirmed 15 cases in the quarter, including older filings [R2]. Those decisions cover a different office, time of filing and stage of review. Dividing them by North's reports would give a misleading confirmation rate. To compare the offices, follow reports filed in the same period in each office through to a decision.

The chart adds a three-point line for North. If the chart library fails, the reader still gets that explanation, the figures and both references. If North later corrects March to 150, the conclusion changes to a 25% increase from January, following a February dip. Testing that reversal catches a stale result that a repeated-prompt test alone could miss.

## What the available material establishes

I reviewed the uploaded **AI-5 Instruction Development.txt** and the [Dev3 source at 33e0d8c](https://github.com/transformers-enzee/BAWASLU-Standalone/tree/33e0d8c275d8c57c1b0c8af6241266ceb9e46ad4) on `feat/dev3-ai-knowledge`. Paths below are relative to that revision. The attachment contains six historical instruction blocks. The fourth ends mid-sentence. The fifth covers the same themes in full. I used the document as design history. The original PDFs referenced there, the complete earlier chats and live request traces were unavailable for this review. The repository contains a written comparison of the PDFs and synthetic tests.

### AI-5 | The behavior worth carrying forward

| Historical instruction | What it protects | How AI-7 checks it |
| --- | --- | --- |
| 1 | Open-ended research, user-controlled BAWASLU application, independent source selection, attachments, drafts and real files | MODE-01, SOURCE-01 through 06, DRAFT-01 and UX cases |
| 2 | Full scope across multiple subjects, follow-up discovery and useful qualitative comparison | RESEARCH-01 and 02 |
| 3 | Historical context, uncertainty about current performance and parity between answer and export | RESEARCH-03 and document review |
| 4 and 5 | Actual events and institutional responses, findings in the body, readable citations, sensible PDF pagination | RESEARCH-02, LEGAL-01 and DRAFT-01 |
| 6 | Keep observations even when one subject has many more numbers than its peers | RESEARCH-01 and 02, VIS-01 and 05 |

The original regional comparison is especially useful. The repository describes a later answer with more Indonesian numbers that lost observations involving the Philippines and Thailand. A numeric completeness check could have rewarded that regression. Score coverage by subject and kind of evidence, including what happened, what authorities did and why it matters. Never bake those countries into routing logic.

Sources include `backend/app/ai5/engine.py`, `docs/AI5_SCOPE_COVERAGE_V1795.md`, `docs/AI5_QUALITATIVE_REGRESSION_V1803.md` and `backend/tests/test_ai5_qualitative_regression_v1803.py`.

### AI-6 | What to retain and where failures can accumulate

- **Interaction.** Retain Copy, Enter to send, Shift+Enter, composition handling, searchable collapsible history, rename, delete and truthful save warnings. AI-5 also documented automatic history. Reuse the answer title and retry the save independently. See `frontend/src/pages/AI6Assistant.jsx` and `docs/AI5_AUTO_HISTORY_V1834.md`.
- **Evidence safeguards.** Preserve source permission checks, meaningful claim review, legal follow-up precision and explicit partial or unavailable states. AI-6's baseline says the public replica did not yet connect PDF-first Knowledge Depository plus web. Treat a real document test as necessary before claiming parity. See `backend/app/ai6/QUALITY_BASELINE.md` and `backend/tests/test_ai6_qa04b_followup.py`.
- **Performance.** The performance review records a reported wait above eight minutes. Its authors lacked the live logs for that request. They describe a 90-second synthesis timeout per call, 48-second reviewer timeout per call and optional recovery. The 240-second budget is soft. The source also includes a second research path after some failed reviews. These are plausible ways for delays to accumulate. Neither this review nor the figures establish the exact cause or frequency of any live delay. See `backend/app/ai6/PHASE48_PERFORMANCE_REVIEW.md`, `backend/app/ai6/performance.py`, `backend/app/ai6/chat.py` and `backend/app/ai6/ai5_replica.py`.
- **Inconsistency.** The recovery code documents a case where one kind of partial answer missed a retry and a user resubmitted the question. Test the first answer, a repeat with identical evidence, then a repeat with changed evidence. Compare the earliest differing research, writing or review stage. A repeated answer may be consistent and still wrong.

**Reproduced locally.** I called the pure helpers in `backend/app/ai6/language.py` without making a model or web request. These results describe the helper only. The final assistant might still answer correctly.

| Input | Observed helper decision | Expected AI-7 behavior |
| --- | --- | --- |
| What does 'laporan dugaan pelanggaran pemilu' mean? | Indonesian | Answer in English and explain the term |
| Translate the words 'dalam bahasa Indonesia' into English. | Indonesian | Translate into English |
| Why? | Unresolved, delegated to the writer | Use the clear English cue and relevant prior context |
| What happens after registration? | English | Preserve this success |
| Short Indonesian sentence with English required | Mismatch check returned false | Check short replies too |

The short test text was “Laporan tersebut harus diperiksa terlebih dahulu oleh petugas yang berwenang.” The detector returns early for fewer than 35 words. Excluding quoted material from language selection and checking short output closes two distinct gaps. A new list of BAWASLU terms would leave the same issue in unrelated domains.

### DANIA | Strong features that can be separated from answer generation

| Keep | Boundary to protect |
| --- | --- |
| Document-first reading, page citations, scoped version access and conflict comparison | An explicit selection authorizes a lookup only within current permissions. Keep internal material out of public search. Recheck before delivery. |
| Summarize, simplify, translate, restore, editable suggestions and source navigation | Keep views tied to the original turn. A failed variant or suggested question must leave the answer intact. |
| Validated measures, chart citations, accessible tables and public versus saved evidence | Use the same finalized answer for plain text and chart views. Test the whole chat endpoint and browser, as well as the chart helper. |
| Sentiment, public discourse and monitoring data where supported | Label sample, channel, period and method. Never generalize a monitored sample into population opinion. Feed tools into the same writer. |

DANIA's general generation restoration test deliberately leaves charts outside the model schema. In `backend/tests/test_dania_chart_recovery_2008.py`, a helper can recover a bar chart while a mocked chat test using an explicit chart request expects **no chart** and retains the figures. The main API also has distinct sentiment and discourse paths. This demonstrates a gap between helper capability and what one endpoint test guarantees. It does not prove the cause of every missing live chart. Keep the protected DANIA tests unchanged and create a separate AI-7 endpoint test with the desired outcome.

See `backend/tests/test_dania_original_brain_restoration.py`, `backend/app/dania/api.py`, `backend/app/dania/knowledge/chat.py`, `docs/DANIA_RESPONSE_ACTIONS_V1899.md`, `docs/DANIA_V21_STRICT_SOURCE_SELECTION_V1936.md` and `docs/DANIA_V21_SOURCE_COMPARISON_V1938.md`.

## How to accept a build without reading every trace

Require a release report with three views.

1. **Answer comparison.** Show the first AI-5 and AI-7 answers to the same tasks with the same evidence, blinded and order randomized. Score each on directness, coverage, support, interpretation and clarity from 0 (missing or wrong) through 1 (partial) to 2 (strong). State what each lower score lost. Do not average away a privacy breach, wrong language, unsupported outcome or missing subject. Treat higher word count as neutral.
2. **Reliability.** For each case show successful first submissions over all attempts, material divergences, the slowest stage, p50 and p95, and evidence links. Distinguish a model change from a change in retrieved sources. Keep simulated failures separate from normal latency measurements. Require actual elapsed times for failed requests too.
3. **Release evidence.** Record the tested SHA, complete backend results, required integrations, browser and export checks, registry digest and rollback reference. Label every result passed, failed, blocked or unrun. Unavailable live testing remains visible.

The latency thresholds, load sample sizes, repeat count, Web-only default, versioning strategy and single-correction limit are proposed engineering choices. They are not historical performance measurements. Evaluate them explicitly. If a target proves unrealistic, report the measured constraint and proposed adjustment before accepting a weaker standard.

## Important Dev3 release detail

At this revision `.github/workflows/bawaslu-dev3-ai-knowledge-ghcr.yml` uses `backend/app/ai6/release_guard.py` and the `dania-runtime` target in `Dockerfile`. That target enables DANIA Knowledge and screening-related defaults. Its publication guard is specific to AI-6. The future AI-7 build needs a verified runtime and matching release controls. The name of the branch alone cannot establish the contents of an image.

This pack is a development specification. There is no AI-7 source build, test pass, registry digest or Render deployment associated with it.
