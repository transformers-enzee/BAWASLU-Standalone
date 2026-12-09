# BAWASLU V1.3 — Locked reversible AI assessment and relevance filtration

**Decision date:** 3 December 2026 (MYT, UTC+8)  
**Status:** User-approved architecture; implementation and acceptance pending.  
**Scope:** M4–M8, shared Dev1/Dev2 handoff. This decision supplements the existing locked Social Listening, Watchlist, Intelligence Inbox and Command Centre architecture. It does not reopen accepted M1–M3 or authorize production activation.

## 1. Governing principles
- Collection and operational intelligence eligibility are distinct. Preserve every captured source record in its authorized collection context, including irrelevant, uncertain, duplicate-grouped and unassessed evidence. AI filtration must never delete captured evidence or make it inaccessible to authorized officers.
- No extra mandatory officer-facing filtration, approval queue or review layer. Retain the established Intelligence Inbox human review for potential violations and consequential unresolved cases. Routine relevance decisions should be automated, inspectable and reversible.
- Use one centralized assessment engine, with source-appropriate context for Social Listening Projects, Watchlist posts about the tracked individual and posts from registered official accounts.
- Project relevance, candidate relevance and electoral/BAWASLU relevance must be distinct concepts. An item can match the Project or candidate without qualifying for electoral operational intelligence. Do not conflate a keyword match or name mention with relevance, involvement or proof.
- The AI assesses and advises; an authorized officer may correct relevance. Neither assessor nor a relevance override establishes a legally confirmed violation or bypasses review, scope or publication requirements.

## 2. Layer 1 — Primary AI Assessment (M4)
Assess contextual monitoring relevance against the Project objective, terms and source context; candidate identity/context where applicable; electoral and BAWASLU relevance independently. Use Relevant / Irrelevant / Undetermined, with concise evidence-grounded reasons rather than uncalibrated numerical confidence. Independently screen for potential violations even when Project relevance is negative. Preserve the locked categories: Electoral Operations (non-violation / potential violation, with uncertainty retained) and BAWASLU Reputation. Both may apply; unrelated evidence need not be forced into either.

Extract sentiment and target, issue and public-concern signals, source-reported claims and activities, candidate identity/relationships and aliases, Province and Kabupaten/Kota, actual incident/activity versus publisher geography, incident versus publication date, election context, evidence quotes, uncertainties and risk. Never equate a quote with factual or legal proof. Use null/undetermined when unsupported. Individual signals are not aggregated concerns or emerging narratives. Keep complex assessment details internal or accessible on demand rather than adding officer-facing classification burdens.

For registered-account posts, preserve authorized account-linked evidence regardless of keyword relevance and distinguish account linkage from personal authorship or participation. Ordinary candidate activities belong in the candidate timeline, not necessarily electoral operational intelligence.

## 3. Layer 2 — Independent AI Verification (M5)
Use an independent prompt and original evidence/context, not Layer 1's conclusion. Verify relevance and recover missed intelligence, especially potential violations; independently assess classification, material identity/involvement, jurisdiction, dates, evidence and legal context. Distinguish allegation, opinion, satire and fact. Same model with separate prompts is permitted. Backend reconciliation is deterministic and adds no third AI request or mandatory officer step.

During initial benchmark validation, both layers independently assess all selected benchmark records, including all proposed irrelevant decisions. Production verification optimization is deferred until measured quality supports it; do not silently weaken exclusion safeguards. Routine low-risk items may eventually be sampled; potential violations, consequential uncertainty and material disagreement retain safeguards.

## 4. Relevance reconciliation and routing
| Layer 1 | Layer 2 | Proposed effective AI relevance/routing |
|---|---|---|
| Relevant | Relevant | Relevant; eligible subject to appropriate BAWASLU/candidate scope and downstream gates |
| Irrelevant | Irrelevant | Irrelevant to assessed context; retain source in Collected Posts, exclude from relevant operational intelligence unless a separate material signal requires retention |
| Relevant | Irrelevant (or reversed) | Undetermined; retain for inspection; do not silently exclude |
| Irrelevant | Undetermined/missing/failed | Undetermined; retain for inspection; no conclusive exclusion |
| Any | Either layer detects potential violation | Mandatory human review safeguard; preserve source and signal regardless of topic relevance |
| Any | Material BAWASLU reputation or electoral signal | Preserve and route according to classification, risk and review requirements; relevance must not suppress that signal |

Do not send every uncertain relevance decision to an officer as a mandatory task. Only potential violations and consequential unresolved cases use mandatory review. Preserve disputed candidate/location fields as uncertain, not validated attribution. A provider failure or missing verifier is not a negative decision. Retain original assessments and the effective decision separately.

## 5. Officer control in existing Collected Posts
No additional module. Provide:
1. Relevance filter and counts for All, Relevant, Irrelevant, Undetermined, plus unassessed evidence; support existing search and authorized scope. Effective relevance and override status must be visible; original AI decision must remain inspectable.
2. On-demand AI reasoning with supporting evidence and both assessment outcomes where available.
3. Manual Mark as relevant / Mark as irrelevant and Restore AI decision actions, with authorized bulk correction where appropriate.
4. Optional explicit AI reassessment of selected posts (no automatic paid retries or additional collection).

A human relevance override takes precedence over later AI relevance decisions until explicitly changed or restored. Record original AI results, officer identity, scope, reason, timestamp, prior and new effective decisions; retain immutable assessment and correction history. Reassessment cannot silently overwrite a human decision. Override applies to the appropriate monitoring context and must not implicitly change another Project/candidate context, expand permissions, alter raw source evidence, waive potential-violation review or authorize publication. Bulk actions must enforce the same rules per record.

## 6. Downstream eligibility and ownership
- Relevant eligible routine intelligence may flow automatically under existing admission rules; officers need not manually approve routine posts. Human correction restores or removes relevant-intelligence eligibility as appropriate, not an automatic confirmed violation or universal Command Centre inclusion.
- Excluded evidence remains searchable and restorable in Social Listening/Watchlist. Candidate activity timelines may retain relevant-to-candidate non-electoral material separately from operational metrics.
- Potential violations from either layer remain subject to mandatory human review, even if relevance is overridden to irrelevant. Preserve advisory, pending and validated counts distinctly. Human correction must update downstream eligibility/aggregates consistently with existing authorization and publication contracts; prevent duplicate counting. Do not invalidate unrelated source contexts.
- Dev1 owns assessment outputs, collection-context relevance, evidence retention, assessment provenance, read-only results and correction integration contract. Dev2 owns authorized human decision persistence/inbox and Command Centre publication and aggregation. Coordinate the shared interface and ownership before implementation; no changes to Dev2/3 branches or shared database by this decision.

## 7. Feedback and acceptance
M4: separate relevance dimensions, reasons, evidence, source-specific criteria and independent violation screening.  
M5: independent verification, false-negative prevention and conservative deterministic reconciliation.  
M6: persistent correction/feedback contract and correlation; use validated corrections in controlled prompt refinement, never automatically learn from one officer action.  
M7: human-validated corpus including rejected and uncertain items; measure relevance precision, recall, false-negative rate, potential-violation recall, override rate and Layer 2 recovery rate. Compare layers and document errors; no numerical accuracy target or claimed measured result is approved by this lock.  
M8: validate authorized cross-module synchronization, correction persistence, restoration, counts, review gates and audit history before integration. No automatic publication, shared activation, migrations, paid assessment or production scheduling authorized here.

Acceptance must demonstrate excluded evidence remains accessible, both negative judgments are required for conclusive AI exclusion during initial validation, either-layer potential-violation signals survive filtering, corrections persist through reassessment, restoration is reversible, and downstream statistics respect effective relevance without bypassing mandatory human review. Avoid additional mandatory officer workflow. No new Docker deployment required solely for this documentation decision.


## Implementation checkpoint — dev1-205.4
Introduce separate evidence-grounded candidate, electoral and institutional relevance judgments alongside existing monitoring relevance, bound registered candidate Project context, independent verification for explicit negatives and all manually dispatched development samples, deterministic non-destructive exclusion suggestions, and on-demand advisory reasoning in the existing manual assessment dialog. Prompt version changes intentionally invalidate compatible reuse of older complete receipts; old receipts remain preserved and only explicit confirmed assessment may generate a new version. No actual filtering/publication, persistent officer override, full Collected Posts relevance filters/counts, or Dev2 downstream synchronization is enabled here. Those remain subsequent coordinated implementation. Existing authorization, coordination hold, no-paid-retry and two-request ceiling remain. No provider requests, migrations, or shared environment changes. Automated QA pending.


## Implementation checkpoint — dev1-205.5
Fix 205.4 Watchlist fixture undefined variable and ensure real manual Watchlist dispatch requests independent verification. Update the existing missing-relevance regression to require non-destructive undetermined inspection rather than automatic routine officer review, retaining either-layer violation tests. Add optional read-only Project Collected Posts current same-actor AI relevance filtering and counts across all matching authorized search results before pagination, exact-current validation for sources with receipts, stale/held/unsupported negatives treated as undetermined, on-demand saved reasoning. Legacy relevance filter remains separate and unchanged. No officer override write API or effective downstream admission implemented. Pure correction projection contract is provided for Dev2 discussion; persistent authorized versioned scope-bound decisions and restore remain pending. Watchlist Collected Posts parity and performance verification for large assessed corpora remain pending. No runtime activation or migration, paid calls, or shared branch modifications. QA pending; 205.4 assessment-core failed (one assertion and one NameError), PostgreSQL activation passed. 205.2 remains the previously verified functional build.


## Implementation checkpoint — dev1-205.6
Add read-only candidate relevance filters/counts to both Watchlist saved-post feeds, respecting date and relation before pagination and existing source grouping. Counts describe representative captures, not raw captures or reviewed intelligence; the account timeline and all evidence remain intact. Use only current same-actor candidate receipts and require two matching negative judgments for a negative label; unavailable/changed/held results stay uncertain. On-demand exact candidate/relationship-checked saved reasoning, no paid provider calls. Corrected selection reset/empty-state and refresh after manual dialog close. Expand pure Dev1/Dev2 correction event contract with contextual stream key, immutable revision, current AI receipt provenance, explicit restore and conflict rejection. Dev2 must verify permission, current receipt and transactional persistence before any correction write. No correction endpoint, migration, downstream activation or shared deployment changes. 205.5 assessment-core and postgres activation passed at inspection; browser and Docker pending. 205.6 automated QA pending.


## Implementation checkpoint — dev1-205.7
Add paired Layer 1/Layer 2/combined relevance metrics and false-exclusion critical error diagnostics using frozen human labels. Add proposed Dev2 correction persistence schema for review; no migration or runtime correction write. No shared activation or paid execution. 205.5 release verified all gates; 205.6 assessment-core and PostgreSQL activation passed at inspection, browser/image not yet verified. Personal Render observed on 205.0. Consolidate functional QA next; do not claim real accuracy until labelled live outputs exist. Coordinate Project writers separately; no fabricated attestation.


## Implementation checkpoint — dev1-205.8 (4 December 2026)
User approved removing the user-facing 20-post selection cap in manual development. Compact workbench supports arbitrary multi-page exact selection and Assess all unassessed across all saved dates of the selected Project/Watchlist relation. Free catalog scan and exact per-group preview skip current and held/unresolved captures in assess-all mode; changed inputs remain eligible. One explicit aggregate maximum request confirmation, existing 20-source server requests processed sequentially; browser must remain open to submit subsequent groups. Already submitted requests may finish if dialog closes, and immutable receipts prevent replay. Stop on held/quality errors, unknown outcome, authorization changes or browser closure; no automatic retry, no collection, no publication. This is not a persistent background job queue and not automatic reprocessing of identical completed inputs; explicit same-input reassessment requires separately designed revision semantics and is deferred. Legacy diagnostic limits and Project coordinated hold unchanged. QA pending.
