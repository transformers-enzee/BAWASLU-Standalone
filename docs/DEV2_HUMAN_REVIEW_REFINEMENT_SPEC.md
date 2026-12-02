# DEV2 D2.1 — Human Review Refinement Specification

**Status:** Design baseline approved; implementation specification  
**Workstream:** DEV2 · D2.1 Human Review queue, evidence & field-level corrections  
**Repository:** `transformers-enzee/BAWASLU-Standalone`  
**Branch reviewed:** `feat/dev2-operational-intelligence`  
**Scope:** UI refinement and save-workflow specification only. This document does not authorize production rollout or change the existing QA-only write boundary.

---

## 1. Objective

Refine the existing Human Review experience so BAWASLU officers can inspect a case, compare original evidence with the AI assessment, and correct the relevant intelligence fields without losing context or overwriting original data.

The approved interaction model is:

- Keep the approved Human Review main interface unchanged.
- Open every field editor in a right-side overlay drawer.
- Dim the main interface while the drawer is open; do not resize or reflow the underlying page.
- Show the current effective value and a small **Original value** note directly beneath it in every drawer.
- Use a consistent drawer shell while retaining field-specific controls.
- Stage changes in the page draft; persist them only through the main page's **Save Draft** or **Save & Next** action.

## 2. Approved main-interface baseline

The following elements are fixed and must not be redesigned as part of this refinement:

- Original BAWASLU maroon sidebar, branding, header, **Add Intelligence**, and **Log out** styling.
- Campaign selector, pilot safeguards, Needs Attention / All Information controls, and Review Summary order:
  1. Needs Attention
  2. Records
  3. Human verification required
- Review Queue on the left.
- Case Overview on the right.
- Original Evidence and AI Assessment side by side.
- Intelligence Values list.
- Existing page-level **Save Draft** and **Save & Next** placement from the approved mockup.

Do not reintroduce the removed Missing Information or Officer Activities panels into this template.

## 3. Shared right-side drawer behaviour

### 3.1 Layout and interaction

- Drawer overlays the right side of the existing page; it does not shrink the main content.
- Apply a neutral grey/dim scrim over the main interface while the drawer is open.
- Drawer body scrolls independently; header and footer remain available.
- Preserve the selected case and the main-page scroll position when opening or closing a drawer.
- On narrow screens, the drawer may use the full viewport width.
- Use an accessible dialog pattern: `role="dialog"`, `aria-modal="true"`, labelled title, keyboard focus management, Escape-to-close, and focus restoration to the invoking Edit / View & Edit control.
- Do not silently discard a panel's unsaved input when the officer clicks outside, presses Escape, or switches cases. Confirm before discarding.

### 3.2 Shared drawer content order

1. Drawer title and close control.
2. Case content (where relevant): case title and a short source-content excerpt.
3. **Current value**: the currently effective value, read-only.
4. Small note directly underneath: **Original value: [original provider / AI value]**.
5. Field-specific editable controls.
6. Supporting reference, where specified.
7. A concise note explaining that the panel change is staged and must be persisted from the main page.
8. Footer actions: **Save change** and **Cancel**.

If no original value exists, display **Original value: Not provided**. Do not invent or infer an original value.

### 3.3 Meaning of Current Value and Original Value

- **Current value** means the effective value currently used by the Human Review projection. It may already contain an earlier officer correction.
- **Original value** means the preserved provider or original AI value before officer correction.
- The Original value note is informational and read-only in every drawer.
- Saving a correction must never overwrite the original source payload or saved AI assessment.

## 4. Seven field panels

The field names below are the existing backend projection keys. UI labels may be more officer-friendly, but the underlying field mapping must remain explicit.

### 4.1 Election Relevance

**Underlying field:** `relevance`  
**Current value source:** `detail.effective_relevance`  
**Original value source:** `detail.original_ai_relevance`

Drawer controls:

- Effective value — required dropdown:
  - `RELEVANT`
  - `HIGHLY_RELEVANT`
  - `UNCERTAIN`
  - `IRRELEVANT`
- Correction basis — required dropdown using the existing options:
  - `SOURCE_MISMATCH` — Source differs from saved value
  - `WRONG_ATTRIBUTION` — Incorrect identity or jurisdiction
  - `MISSING_CONTEXT` — Missing or incomplete information
  - `CONTEXT_ERROR` — Incorrect contextual interpretation
  - `OUTSIDE_SCOPE` — Possibly outside electoral supervision scope
  - `FICTION_SATIRE` — Fictional or satirical context
  - `INSUFFICIENT_EVIDENCE` — Insufficient supporting evidence
  - `OTHER` — Other
- Justification — required short reason, minimum 10 non-padding characters.
- Supporting reference — optional public HTTP(S) URL.

Keep the original and effective relevance values distinct. The panel must not edit AI sentiment.

**Current implementation gap:** Relevance currently uses the separate `/corrections` endpoint and `FieldCorrectionIn` accepts only field, value, revision/assessment/source guards, and a reason. It does not accept a structured correction basis or supporting reference. The refined save contract must preserve those two new values in the audit event.

### 4.2 Information Type

**Underlying field:** `information_type`  
**Current value source:** `full_review.fields.information_type.effective`  
**Original value source:** `full_review.fields.information_type.original`

Drawer controls:

- Effective value — required dropdown using the existing `INFO_TYPES` values:
  - `POTENTIAL_ELECTORAL_VIOLATION`
  - `CANDIDATE_ACTIVITY`
  - `ELECTION_ADMINISTRATION`
  - `PUBLIC_CONCERN`
  - `ELECTORAL_DISPUTE`
  - `GENERAL_ELECTION_INTELLIGENCE`
  - `OTHER`
- Correction basis — required dropdown using the existing eight correction-basis options listed in §4.1.
- Audit note — required, minimum 10 non-padding characters.
- Supporting reference — optional public HTTP(S) URL.

If the original value is absent, show **Original value: Not provided**. A contextual suggestion may be shown separately, but must not be represented as an original value or silently preselected.

### 4.3 Potential Election Issue

**Underlying field:** `potential_issue_categories`  
**Current and original values:** `full_review.fields.potential_issue_categories`

Drawer controls:

- Effective value — evidence-supported issue description. Retain the current free-text approach unless an approved, authoritative issue-category list is confirmed. Do not invent new legal or issue categories.
- Correction basis — required dropdown using the existing eight correction-basis options.
- Supporting reference — optional public HTTP(S) URL.
- If **Other** is selected as the correction basis, require a short explanation of at least 10 non-padding characters.

Show the existing safeguard text: **A reported issue is not a proven electoral violation.** An officer-entered description must not be presented as a standardized category or legal finding.

The original structured AI signal must remain available in the original-value / audit inspection path even when the effective officer description is plain text.

### 4.4 Involved Parties

**Underlying fields:**
- `candidate_names` — People mentioned
- `political_parties` — Political parties
- `organizations` — Other organizations

Keep the approved grouped editor:

- People mentioned
- Political parties
- Other organizations

Each repeatable entry contains:

- Name / party name / organization name — required.
- Role / type — required.
- Notes — optional.
- Add and remove controls.

Show the group’s Current value and Original value. Supporting reference is optional.

Preserve the distinction between a person being mentioned and that person being a candidate, accused party, or confirmed participant. Do not infer candidacy or involvement from a name appearing in source content.

These fields are high-impact in the existing backend policy. Retain the existing correction-basis requirement in a compact **Correction details** section; if **Other** is selected, require an explanatory note. Do not use the per-person Notes field as the audit reason.

The three underlying fields must be saved as separate field patches. Their effective structured values must retain the name, role/type, and notes for each entry. Do not rewrite the original provider/AI JSON.

### 4.5 Incident Jurisdiction

**Underlying fields:**
- `incident_jurisdiction`
- `geographic_context`

Keep the approved location form:

- Country — required when a location is being asserted.
- Province / state.
- Regency / city.
- District / area.
- Specific location / notes.
- Supporting reference — optional public HTTP(S) URL.

Show Current value and Original value.

The jurisdiction must refer to the alleged event or incident, not the post author's account/profile location. Keep source metadata fields such as provider `country`, `province`, and `city` separate and read-only; do not overwrite source metadata through the incident-jurisdiction editor.

These fields are high-impact in the existing backend policy. Retain the correction-basis control in a compact **Correction details** section; if **Other** is selected, require an explanatory note.

**Data-shape decision required before implementation:** the current backend stores `incident_jurisdiction` and `geographic_context` as generic string values in the audit projection. Confirm a stable serialized representation for the hierarchy (for example, a versioned JSON object) and update the display formatter accordingly. Do not store the incident location in the source-provider geography fields.

### 4.6 Main Issue & Narrative

**Underlying fields:**
- `topic_labels` — Main issue
- `narrative` — Narrative summary
- `public_concerns` — Public concerns

Keep the approved editor structure:

- Main issue — required selector, using only the existing approved topic/issue vocabulary. If no approved vocabulary is available to the UI, do not invent options; retain an explicit, evidence-supported value until the taxonomy owner confirms the list.
- Narrative summary — required text area.
- Public concerns — required selection/input.
- Supporting reference — optional public HTTP(S) URL.

**Public concerns completion rule:** require the officer to make an explicit choice. The officer must be able to select one or more supported concerns, or explicitly record **No specific public concern identified**. An empty field must not be silently treated as “none.” Confirm the canonical stored representation with DEV1 / the taxonomy owner before implementation; the existing source field is derived from `public_concern_signals_json`.

Keep narrative content separate from audit rationale. The narrative describes the intelligence; it is not an audit note.

### 4.7 Evidence Status

**Underlying fields:**
- `evidence_quality`
- `verification_gaps`

The drawer should show:

- Current value and Original value.
- Evidence quality — required dropdown using the existing backend values:
  - `COMPLETE`
  - `PARTIAL`
  - `MISSING`
  - `CONFLICTING`
  - `UNVERIFIABLE`
  - `DUPLICATE`
- Verification status — dropdown using the existing patch metadata values:
  - `UNVERIFIED`
  - `OFFICER_SUPPLIED`
  - `SOURCE_CONFIRMED`
- Notes — maps to `verification_gaps`.
- Supporting reference — optional public HTTP(S) URL.

**Important mapping:** Source completeness is currently derived from source metadata / quality checks; it is not an independent editable field in the existing `FIELDS` contract. Display Source completeness as a read-only derived indicator. Do not add a new editable Source completeness value unless a separate backend field and governance rule are approved.

If Verification status is set to `SOURCE_CONFIRMED`, the existing backend rule requires a valid supporting HTTP(S) reference. An unavailable value must not be marked source-confirmed.

## 5. Shared validation and audit rules

- Trim whitespace before validation.
- Required dropdowns must have an explicit value.
- Required text must meet the applicable minimum length; the existing full-field API requires `field_reason` of at least 10 non-padding characters.
- The existing relevance correction API also requires a reason of at least 10 characters.
- Correction basis must use the existing eight-option vocabulary; do not create a second, conflicting list.
- If correction basis is `OTHER`, require an explanatory note.
- Supporting references accept public HTTP(S) URLs only under the current backend validator. File uploads and private-document attachments are not supported by the current field-correction API.
- When verification is `SOURCE_CONFIRMED`, a supporting reference is mandatory.
- Preserve field-specific warnings, including that a reported issue is not a proven legal violation and that a mentioned person is not automatically a candidate or involved party.
- Preserve optimistic concurrency checks: expected review revision, expected assessment ID, and source-integrity digest.
- On a stale revision, assessment change, or source-digest mismatch (HTTP 409), keep the officer’s staged draft, block persistence, and ask the officer to refresh/reconcile. Never silently overwrite newer data.
- Significant changes continue to require independent review under the existing `SENSITIVE` policy. The drawer must show the resulting pending-review state; it must not approve its own change.

## 6. Save workflow — required change

The approved workflow has two levels of action.

### 6.1 Drawer-level “Save change”

**Save change does not call the backend.** It validates the open panel and adds/replaces the relevant field patch in a parent-level pending-draft collection. It then closes the drawer and updates the main Intelligence Values row with a visible Draft / Unsaved change indicator.

- Cancel discards only the changes currently being edited in that drawer.
- Previously staged fields remain staged.
- Reopening a field loads its staged value first, while continuing to show the immutable Original value.
- Opening or closing a drawer must not persist data.

### 6.2 Main-page “Save Draft”

- Persist all valid staged field changes for the selected case.
- Keep the officer on the same case after success.
- Clear the local pending draft only after the server confirms success.
- Refresh the effective values and audit history.
- Do not automatically mark the entire information record as Officer Verified.
- Do not publish an insight or trigger AI training.

### 6.3 Main-page “Save & Next”

- Persist all valid staged changes for the selected case.
- Navigate to the next record only after the server confirms the complete save.
- If validation or persistence fails, remain on the current case and retain all staged changes.
- Do not skip over unsaved changes.

### 6.4 Batch persistence requirement

The current code has two different write paths:

- `relevance` uses `POST .../corrections`.
- The other full-field values use `POST .../full-review`.

Calling these sequentially from the browser can create a partial-save outcome if one succeeds and the other fails. The refined page-level Save Draft / Save & Next should use one atomic batch operation (or an equivalent server-side transaction) that can persist all staged field patches together, including relevance.

The existing `FullReviewBatch` already supports up to 15 field patches, with revision, assessment-ID, and source-digest checks. The seven panels map to approximately 13 underlying field patches, so the current batch size is sufficient. The batch contract must be extended to include `relevance` and its revision guard.

The current `FieldPatch` contract contains `field`, `value`, `mode`, `verification`, `evidence_url`, and `field_reason`. To preserve the UI distinction between correction basis and free-text justification/audit note, add structured `correction_basis` metadata to the audit payload while retaining a backward-compatible `field_reason` string. The relevance correction payload must also retain its correction basis and supporting reference. No source or AI baseline field may be overwritten.

## 7. Current implementation findings and constraints

Reviewed files on `feat/dev2-operational-intelligence`:

- `frontend/src/components/intel/InboxHumanReview.jsx`
- `frontend/src/components/intel/Gate1OfficerValuesV1880.jsx`
- `frontend/src/components/intel/Gate1FullWorkbench.jsx`
- `frontend/src/api/base44Client.js`
- `backend/app/inbox_human_corrections.py`
- `backend/app/inbox_human_full_review_v1868.py`
- `backend/app/inbox_gate1_review_plan_v1875.py`
- `backend/app/inbox_gate1_quality_hints_v1871.py`

Findings:

1. Both existing field workbenches are currently guarded to the Campaign 9 / `qa_audit_only` path. The backend full-review endpoint also enforces the Politk Uang QA pilot, authorization, and isolated-source checks. This refinement must preserve those guards; it must not enable operational writes or broaden campaign access.
2. The current `Gate1OfficerValuesV1880` uses inline editors. Its individual Save value action writes immediately; it does not implement the approved drawer-level staging model.
3. `Gate1FullWorkbench` has a local pending list for multi-field corrections, but its Save correction / Save & Next actions submit directly to the backend. It does not provide the approved page-level Save Draft / Save & Next workflow for the whole selected case.
4. The current parent `InboxHumanReview.jsx` does not own one unified pending-draft collection for all seven panels.
5. The full-review backend preserves original source and AI data in an append-only audit ledger, checks assessment/source/revision identity, and applies the existing sensitive-field independent-review rules. Retain these protections.
6. `relevance` is not currently in the full-review `FIELDS` set and is handled by a separate correction endpoint. The batch-save work must address this explicitly.
7. The backend currently stores `field_reason` as a required string; it does not expose a separate structured correction-basis property. Add the structured audit metadata without breaking historical audit readers.
8. The current supporting-reference field is a URL, not an uploaded file/document attachment.
9. The existing review planner explicitly avoids treating every absent candidate, date, or jurisdiction as an error. The new interface must not turn optional contextual fields into mandatory facts merely because they are empty.

## 8. Implementation sequence

1. **Drawer shell:** add one reusable right-side drawer, overlay scrim, independent scroll, focus handling, and shared Current / Original value presentation.
2. **Parent draft state:** move staged corrections to `InboxHumanReview.jsx`; keep drafts scoped to campaign + result ID.
3. **Field panels:** implement the seven panels using the mappings in §4.
4. **Batch API:** extend the full-review batch contract to include relevance and structured correction-basis metadata; persist the batch atomically with the existing revision/assessment/source guards.
5. **Page-level actions:** implement Save Draft and Save & Next exactly as §6 specifies.
6. **Audit display:** show staged, saved, and pending-independent-review states clearly, without conflating them.
7. **Regression and manual QA:** run the checks in §9 before requesting review.

## 9. Acceptance criteria / QA

### Shared drawer
- Each of the seven Edit / View & Edit actions opens the same right-side drawer pattern.
- The underlying main interface is dimmed but does not resize.
- Drawer scrolling is independent; main-page position and selected case are preserved.
- Current value and Original value note are visible in every panel.
- Original value is never editable.
- Cancel does not erase previously staged fields.

### Field validation
- All required values and notes are validated before a panel can be staged.
- Relevance rejects a missing or shorter-than-10-character justification.
- Information Type rejects a missing correction basis or audit note.
- Potential Election Issue rejects a missing effective value or correction basis; “Other” requires an explanation.
- Involved Parties supports adding/removing people, parties, and organizations without converting a mention into a confirmed candidate/accused party.
- Incident Jurisdiction does not write into source-provider country/province/city fields.
- Main Issue & Narrative requires Main Issue, Narrative, and an explicit Public Concerns choice, including the explicit “No specific public concern identified” outcome.
- Evidence Status uses the backend evidence-quality enum; Source completeness remains read-only; SOURCE_CONFIRMED requires a valid reference.

### Persistence
- Drawer Save change stages locally and makes no backend write.
- Save Draft persists every staged patch for the selected case and stays on that case.
- Save & Next persists every staged patch before navigating.
- A failed batch leaves the case selected and retains staged changes.
- After successful save and refresh, effective values and audit history remain correct.
- Original provider data and original AI assessment remain unchanged.
- Independent-review requirements remain visible and are not auto-approved.
- No automatic Command Centre publication or AI training occurs.

### Access and safety
- Non-QA campaigns remain read-only until a separate, approved authorization/rollout decision.
- Existing campaign, role, permission, isolated-source, assessment-ID, source-digest, and revision checks remain enforced server-side.
- Stale or conflicting submissions return a clear error without losing the local draft.

## 10. Decisions to confirm before implementation

1. Confirm the canonical Public Concerns taxonomy and the stored representation for **No specific public concern identified** with DEV1 / the taxonomy owner.
2. Confirm the structured JSON shape for involved-party role/type/notes and the incident-jurisdiction hierarchy.
3. Confirm whether supporting references remain URL-only for this milestone; file/document uploads require a separate backend capability.
4. Confirm the compact placement of correction-basis / audit-reason controls in the Involved Parties and Incident Jurisdiction drawers, where the existing backend treats these as high-impact fields.
5. Confirm that the page-level Save Draft label means “persist audited Gate 1 corrections without marking the record Officer Verified or publishing an insight.”

---

**Implementation status:** Not implemented by this specification. No application component, backend route, database record, Docker image, or Render deployment was changed as part of preparing this document.
