# D1.2 — Consolidated personal Render acceptance
Authoritative scope: [locked Social Listening and Watchlist architecture](../architecture/DEV1-LOCKED-SOCIAL-LISTENING-WATCHLIST.md), 2 December 2026. Use one release after all same-commit CI gates and image publication pass. Check running version before testing. Do not use shared staging or activate historical collection.
| ID | Check | Method | Expected |
|---|---|---|---|
| D12-01 | Independent navigation | Manual, free | Projects and Watchlist are separate; no project prerequisite |
| D12-02 | Existing authorized candidate | Manual, free | Profile opens; registered public channels and status are visible |
| D12-03 | Saved own and related feeds | Manual, free | Separate lists, original links, account association versus name match clearly distinguished; empty state truthful |
| D12-04 | Saved-only related evidence | Manual and automated, free | Read authorized historical posts, saved AI leads and date filters; old paid preview/execute routes reject; no provider calls |
| D12-05 | Collection and monitoring status | Manual, free | Refresh status without provider call; account monitoring / manual-only state shown; blocked continuation unavailable |
| D12-06 | Candidate registry and scope | Automated isolated fixtures | Alias collisions, profile validation, jurisdiction scope, ambiguous/no candidate handling |
| D12-07 | Account collection and continuation | Automated mocked provider, minimal live smoke only if authorized | Stored cursor, original checkpoint, explicit confirmation, no duplicate replay; platform response compatibility remains unverified live |
| D12-08 | Independent assessment handoff | Automated isolated fixtures | No campaign required, canonical candidate ID, two simulated responses, immutable claim and no publication |
| D12-09 | Official reference data | Pending curation | Reviewed exact contest references supplied; no fabricated or unverified ballot attribution |
| D12-10 | Persisted officer account schedule and recurring account dispatch | Pending coordination | Approved storage, atomic account claim and authorized spending. No paid related dispatcher; related policy replaced with saved-evidence filtering. |
| D12-11 | AI accuracy | Deferred D1.7 | Independently labelled combined benchmark, not inferred from fixtures |
| D12-12 | Candidate Monitoring Project association | Implemented; 195.0 CI passed; coordinated activation pending | Optional explicit draft/create/link, one equivalent active association per canonical candidate and authorized scope; no provider call, no ordinary Project converted silently |
| D12-13 | Registry-owned Project keywords | Implemented; 195.0 CI passed; coordinated activation pending | Approved names and aliases generate OR retrieval terms; additions/removals sync future plans, stale revisions block paid dispatch, historical evidence preserved |
| D12-14 | Unified collection and cost boundary | Implemented; 195.0 CI passed; coordinated activation pending | Candidate Project uses existing Social Listening engine, authorized estimates and recovery; duplicate equivalent collection prevented where compatible; related feed still reads all authorized evidence at zero additional collection cost |
| D12-15 | Candidate Project lifecycle and coverage | Implemented; 195.0 CI passed; coordinated activation pending | Pause/inactive stops future dedicated collection, distinct from account policy; status and coverage truthful; no automatic paid crawl on registration, linking or alias updates |
No free smoke test requires creation of live records. If existing authorized test evidence is missing, report not testable, do not create or crawl without approval. Record passed/blocked/not applicable per item. Do not PR until functional scope reviewed and blockers resolved or explicitly deferred. 

## dev1-195.1 — release and activation gates
- 195.0 release run [46799963433](https://github.com/transformers-enzee/BAWASLU-Standalone/actions/runs/46799963433): assessment, browser, runtime image and GHCR publication all passed. This is not live acceptance.
- D12-14: exact equivalent queued/running Prism plans now have an additional same-scope cross-Project dispatch fence under the existing collection budget transaction lock. Different query, context, watermark, platform, date or development allowance is not assumed equivalent. Historical production reuse and partial-overlap savings are not claimed.
- No schema, provider collection, scheduling or assessment activation in this release. See coordinated activation checklist. New CI pending; verify exact commit before deployment.

- 195.2 UX refinement: check persistent prominent Projects/Watchlist selectors, no third workspace; general list excludes linked candidate plans; candidate profile Posts about them contains Candidate Listening controls and free saved feed. Explicit preview reuses existing collection dialog in-place; no automatic paid calls. Gated state displays truthful activation notice. CI and live QA pending.

## 195.3 — operational readiness checkpoint
- 195.2 browser QA passed; static integration assertion expected the old literal Projects navigation and failed. Correct assertion for candidate-linked detail routing and confirm separation, not remove checks.
- Read-only shared database inspection on 2 Dec confirmed integer campaign/watchlist keys and no public dev1_* tables. No DDL applied. Shared writer upgrade/coordination still required.
- Add explicit recent equivalent uncapped production collection reuse: only settled full export, exact provider plan and snapshot, authorized source and all evidence scope, no uncertainty/limit or capped run. No historical reassessment or human decision copy. Limited local reuse offer to existing bounded delivery size, not a provider collection cap. No partial-overlap or exhaustiveness claim.

## 195.4 — D1.3 parallel evidence integrity work
195.3 browser passed; isolated assessment QA failed while importing the dashboard cache module in the fixture. Use an explicit injected cache module for this isolated test; do not disable runtime invalidation. Source identity index now retains all exact matches, refuses ambiguous reuse, and records conflict occurrences. Legacy collection no longer treats content fingerprints as identity. Account collection applies the same provider/platform/kind and exact URL rules, then independently verifies scope and handle; existing source rows are not overwritten. Ambiguous items can remain separate raw records; historical duplicate reconciliation is not yet performed. New regression and deployment pending. No shared DDL or paid collection.

## 195.5 — historical reconciliation readiness
195.4 backend and browser passed at check time. Add offline same-scope source reconciliation proposals and conflict diagnostics; block saved-plan reuse on recorded identity conflicts. No historical changes, provider calls or shared storage activation. Manual QA after consolidated deploy only for new conflict messaging if existing diagnostics available. CI pending.

## 195.9 — assessment integration checkpoint
D12-08 now has explicit read-only exact-input readiness for the latest authorized Watchlist assessment with a versioned source/candidate scope snapshot. Stale inputs and HELD/CLAIMED revisions are not reused or retried. This is not production assessment dispatch or acceptance. New CI pending. 195.8 full release passed; perform cumulative personal Render free QA before any paid smoke test. Shared storage/worker activation remains blocked on coordination.

## 196.0 — operational storage proof
195.9 all four release jobs passed. 195.8 live user screenshots show separate Projects/Watchlist, Candidate Listening correctly placed, 135/299 last-seven-day mentions, four own posts, and existing Project dashboard. Five of seven manual checks supported, one partial, one unverified; paid candidate collection remains gated. New parallel PostgreSQL activation job is a mandatory publish gate, testing proposed persistent tables, candidate workflow, concurrent assessment claim and direct role grants/RLS. Result pending. No shared activation or live acceptance implied.

## 196.1 — evidence-backed 18-item operational ledger (2 December 2026)
The 18-item reporting breakdown is a finer-grained crosswalk of D12-01–15, not an additional scope expansion. Use acceptance evidence by item, not a frozen aggregate. Verified deployed 195.8 SHA 420cd9b, release 46805253720 (137 isolated tests passed, browser and image published), and user screenshots. 196.0 assessment-core passed 137 tests; PostgreSQL job failed before test execution on a semicolon inside a SQL comment. Execute complete repository SQL scripts instead; new run pending. No shared DDL or provider call.

| # | Requirement | Acceptance | Evidence / remaining gate |
|---|---|---|---|
| 1 | Independent Watchlist workspace | DONE | 195.8 screenshots show distinct workspace navigation and candidate list |
| 2 | Canonical candidate registry | DONE | 195.8 six active profiles, candidate-specific profile, passing registry/scope and normalization tests; D12-06 explicitly allows isolated automated tests |
| 3 | Multiple nickname management | DONE | 195.8 profile shows multiple approved aliases and related evidence match; literal alias persistence and collision tests passed |
| 4 | Candidate attribution safeguards | PARTIAL | Discovery labels live and resolver tests passed; actual contextual assessment remains pending |
| 5 | Saved-only related-post intelligence | DONE | Previously accepted, 195.8 reconfirmed saved 299 and seven-day 135; automated old paid routes blocked; refresh receipt not independently verified |
| 6 | Direct account collection | PARTIAL | Four saved account posts live; fresh collection and coverage not verified |
| 7 | Persistent monitoring frequency | BLOCKED | Storage and approved policy activation |
| 8 | Recurring direct account monitoring | BLOCKED | Approved worker and spending policy |
| 9 | Dedicated Candidate Listening | BLOCKED | Activate and run authorized provider smoke |
| 10 | Candidate-to-Project association | BLOCKED | Shared writer coordination and storage |
| 11 | Registry-driven keyword synchronization | BLOCKED | Activated plan and lifecycle proof |
| 12 | Candidate Project lifecycle management | BLOCKED | Activated plan and lifecycle proof |
| 13 | Cross-project collection cost optimization | PARTIAL | Exact reuse tests passed; operational and partial overlap coverage outstanding |
| 14 | Official account authenticity verification | PENDING | Reviewed account evidence |
| 15 | Official election reference integration | BLOCKED | Reviewed official contest records |
| 16 | AI-suggested nickname review | BLOCKED | Approved storage and real assessment |
| 17 | Central AI assessment integration | PARTIAL | Fixture and readiness passed; no production dispatch |
| 18 | Consolidated D1.2 acceptance | PENDING | Remaining items and live checks |

Total 4/18 DONE (previous 2/18 stale, +2 reconciled based on deployed registry/aliases and applicable automated acceptance evidence); 4 partial, 8 blocked, 2 pending. No paid or activation item is counted DONE. AI benchmark remains D1.7. Scope/criteria not waived.

## dev1-196.2 — workflow correction (2 December 2026)
PR #14 was closed unmerged at the user's direction. The compatibility branch is abandoned; no further commits or merge from it. Branch deletion is not exposed by the current connector. Continue exclusively on feat/dev1-intelligence-engine; no separate integration branch or early staging PR. Shared Supabase remains the agreed infrastructure. 196.1 release run 46806797915 passed all five jobs including isolated PostgreSQL activation and GHCR publication. This is not live activation. Coordinate actual shared writer inventory and a safe rollout through existing developer branches and the normal milestone process; if earlier writers cannot be upgraded or temporarily isolated, do not activate linked plans. No shared DDL or paid calls. D1.2 strict acceptance 4/18; next priority actual writer coordination, approved storage activation, then free candidate lifecycle QA and authorized collection. No manual QA or Docker change required solely for this documentation correction; 195.8 remains last confirmed live.

## dev1-196.3 — Direct account collection closure preparation
Read-only live evidence: six completed historic watchlist-auto collection runs, 37 reported posts and 12 recorded credits; six active candidate records, 12 registered accounts, 37 distinct linked source records, zero missing sources. None of the six runs carries the newer continuation/coverage metadata, so requirement 6 remains partial pending current-build operational smoke. Shared Supabase still has zero Dev1 tables; multiple older active Render images are visible, actual DB targets not verified. No shared DDL. Fix manual collection consent: initial paid request must have explicit server-side confirmed=true, queue a server-generated actor/account/scope snapshot, reauthorize at claim and before run creation, record actor on new manual run, reject changed account/permission/scope, remove immediate registration/edit-triggered collection from API. Keep configured scheduler and bootstrap separate; no claim of cross-writer authorization guarantees. Add tests for missing consent, changed identity and revoked access. UI confirms possible two-credit first check. 196.3 CI pending, manual QA required only after verified deploy: cancel consent (free), check status, then one user-approved registered-account collection if current budget and provider authorization allow; inspect actual persisted coverage and links, continue only with explicit consent. No paid provider call made. No new branches or PRs. 4/18 strict acceptance until live closure evidence.

## dev1-197.6 — milestone closure focus
197.5 all five release gates passed (46820241633), verified personal Render live 2 Dec 14:01 MYT. User supplied screenshots showing Candidate Listening aliases and saved 299 related posts, four account posts, two profiles, actual previous Instagram PARTIAL receipt (0 new, 2 credits) and Facebook COMPLETED (3 new, 2 credits), and assessment storage unavailable as expected. User confirmed date filtration correct. Do not infer conflicting-variant display was manually exercised from these screenshots. Strict 4/18 unchanged: no newly activated requirement accepted. User approved differentiated account-activity/third-party comprehensive routing; implement in one bulk. Critical path: one authorized Instagram continuation smoke, actual shared writer target confirmation, approved empty protected storage provisioning, free linked project lifecycle and policy checks, explicitly approved provider collection/assessment, official account/contest review, nickname workflow, consolidate acceptance. 150-minute target conditional on coordination/provider results; no guaranteed full closure. No shared DDL or paid calls in this commit.

## dev1-197.7 — direct account live QA result
User screenshot continuation: 6 returned, 6 different author handles, zero newly linked, 1 credit, PARTIAL/unknown coverage and retained checkpoint. Existing safety gate works; D12-07 direct account collection still partial. No proof whether provider returned different authors, alternate handle fields or collaboration metadata. Add safe diagnostic counters and optional ID conflict detection; no assumption about extension-only identity or reclassification of rejected rows. No further paid calls without approval. 197.6 all release gates passed; 197.7 pending. Continue coordinated activation separately.

## dev1-197.8 — live operational acceptance update
Migration 20261202062829 five server-only tables provisioned with RLS and no direct client access; live 197.7 policy draft/readiness enabled. User screenshot and DB row verify D1.2 #7 persistent 60 minute monitoring draft rev1 with automatic collection disabled. 5/18 DONE, 4 partial, 7 blocked, 2 pending. Own and related assessment read-only passed, actual paid execution pending. Introduce exact approval pilot workflow without relaxing receipt/replay rules or starting worker. Shared writer compatibility still blocks linked plans. No paid requests or new DDL in 197.8.

## dev1-197.9 — first live AI quality failure and contract remediation
197.8 all five gates passed, deployed personal Render. Two authorized assessment runs rev1 persisted as COMPLETE and both stages received (4 actual requests, 5,068 input tokens and 1,025 output tokens in total). All four normalized assessors marked malformed, screening undetermined and no extracted fields; raw output not retained, exact invalid field(s) not reconstructible. Source routing and storage successful; no quality acceptance. Empty categories can be correct for ordinary non-electoral activity; not by itself failure. Strengthen prompt with explicit schema/example and distinct linked-account objective, use strict JSON schema on official supported model endpoint, keep gateway JSON mode, surface per-field format diagnostics, prevent compatible reuse of newly malformed results, preserve rev1 and require explicit rev2 approval after prompt change. No additional provider requests or shared DDL. D1.2 remains 5/18 pending output quality and linked-project compatibility.

## dev1-198.0 — locked taxonomy and geographic resolution
User approved maximum structured Province → Kabupaten/Kota. 19 monitoring issue codes and four legal categories verified against uploaded workbook sheets Isu - Issues and Kategori - Legal. Separate source-supported advisory issue proposals from provisional legal classification and independent verifier agreement; no automatic finding. Preserve existing geographic lookup and display resolved administrative levels/ambiguous options. No Kecamatan/Desa/Kelurahan fields. 197.9 CI passed; 198.0 pending. Retest the two source captures under new immutable prompt revision before quality acceptance. Strict 5/18 unchanged.
