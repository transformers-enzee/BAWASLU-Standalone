# Unified Workspace V2.11 — Stage 1

Reference: supplied BAWASLU Unified Workspace V2.11 prototype. Shared shell, maroon palette, grouped navigation, fixed profile/footer, internal scrollbar, compact spacing. Keep the existing demo navigation separate.

Human Review is the existing Intelligence Inbox; the new /human-review alias preserves query and hash. Administration users alias retains the same administration route guard and component-level manage_users check. No permissions have been expanded. Existing route URLs and assistant links remain valid.

This is a shell-only milestone. Dev3 source is not merged (219 commits ahead at baseline); no DANIA activation or integration, no new operational data routes, no database or provider changes. Existing QA and release holds remain in effect. Legacy Command Centre, Monitoring subnavigation, separate case management, DANIA/Knowledge and quota require further review; no placeholders are presented as working features.

## Shared shell accessibility follow-up

Mobile navigation uses a native modal dialog with Escape dismissal, focus return, and desktop resize cleanup. Added administration breadcrumbs and exact build-commit mismatch detection. No new operational routes or data access. Previous release hold remains active; staging Docker image is not approved for publication. Dev3 source is still separate (219 ahead and 2 behind before this commit).

## V2.11 shared chrome refinement (December 14)

Compared the latest supplied V2.11 HTML with actual shared Shell and AccessNavigation. Aligned brand/header height, persistent header behavior, mobile header sizing, navigation rhythm and account footer styling. Existing routes, permission predicates, data access, and demo behavior are retained. This is presentation-only; not the full reference interface, not a runtime activation or a release approval. Existing DANIA and Human Review acceptance blockers remain.

## Shared shell keyboard accessibility

Added a keyboard-accessible skip-to-main control in the non-demo shared shell, preserving existing route, access and locale behavior. Added a browser test on the existing administration page. No new data access, operational functionality, or deployment. Full release acceptance and page-level reference parity remain incomplete.

## Bulk presentation batch: administration and shared chrome

Applied the V2.11 section banner, neutral canvas, summary strip, table scroll and account status styling to the existing user administration page. Applied the same reference header and section tab styling to the existing read-only registry. Retain existing authorization predicates, records, actions, export functions, and draft/legal warnings. The supplied prototype uses illustrative accounts and quota values; do not import those or expose mock quota controls as working features. Added isolated account layout browser assertions. This is not full page parity: Command Centre, Monitoring, Human Review, Case Management, and live assistant integration are not implemented by this batch. No release approval or deployment changes.

## Scope simplification: reuse existing modules

Per user direction, retain existing Social Listening, Watchlist, Human Review and AI-5 page implementations rather than redesigning them. Add an expandable Monitoring sidebar group with the existing Social Listening and Watchlist routes, keeping the existing view_intelligence gate and all destination authorization. Human Review remains the existing /inbox link. DANIA and Knowledge use their existing conditional routes only when the shared public settings authorize them; otherwise their sidebar entries are visibly disabled and noninteractive. No runtime feature flags, permissions, data access, monitoring logic, or backend behavior changed. Existing casework remains in Inbox; no new case management route or workflow. Quota and full Command Centre parity remain unresolved. No release approval or deployment changes.

## Navigation completion for layout inspection

The three Command Centre domain labels and Case Management now have protected, presentation-only status pages; the existing Command Centre and legacy casework routes are unchanged. DANIA and Knowledge sidebar entries can open protected pages even while their runtime is on hold. When held, the new status component does not import or mount an assistant or document client, submit requests, or expose operational records. Existing conditional runtime branches are unchanged, and shared backend flags remain false. The new routes are expressly not complete operational pages or a release approval. Browser tests cover route opening, expand/collapse and absence of assistant/document API requests on the held pages. No deployment changes.

## Six-page static sample presentation batch

Added Monitoring overview, three small intelligence sample pages, Case Management and administration-only Quota using explicitly fictional static examples. Monitoring parent is now navigable with a separate expand control; existing Social Listening and Watchlist pages are retained. Quota uses the HTML's example values (120/1000, 60/500, 85/1000) without editable live limits. The other sample counts are illustrative, not actual observations. Case register is read-only. No real identities, data clients, operational assessment, collection actions, case assignments, storage, provider calls or runtime enablement introduced. The three intelligence domain layouts are compact static approximations, not exact embedded-dashboard parity. Existing release restrictions remain.
