# dev1-212.4 — Officer UI V18 implementation

Source of truth: user-supplied `bawaslu_officer_ui_v18 (1).html` (8 December 2026).

## Implemented in existing React application
- Projects directory: photo-compatible covers with no fabricated imagery, real project counts, project title, search-mode/terms, project search, status filtering, responsive grid/list, action controls, and clean muted institutional styling.
- Candidate directory: portrait-compatible layout with accurate placeholder, actual registered profiles and aliases, province/search filters, responsive grid/list, public channel count and separate quick entry points for own-account vs related-post feeds.
- Prominent Projects/Watchlist navigation, harmonized typography, spacing and red institutional palette.
- Project dashboard editorial banner, existing real statistics and charts, new classification section with honest missing-data state, and recent captured posts drawn only from loaded saved evidence, placed beneath the main analytics.
- Candidate dossier header with canonical name, aliases, place, priority and registered account count.
- Collection run dialogs, evidence source links, import/export, manual sentiment and AI controls, account collection, permissions, cost confirmations and recovery retained; no new backend behavior or billed requests.

## Deliberate limitations
- Prototype's demo assessments, violation flags, post counts and artwork are **never** treated as live evidence.
- Classification distribution cannot be shown until correctly stored and available relevance category aggregates are exposed by backend. No synthetic counts or claims.
- Project cover uploads and Watchlist portrait uploads in the static HTML prototype are in-memory only. The React display supports optional approved image URLs but persistent image upload requires separate backend storage and access controls.
- Search-creation form retains the existing React flow (all fields available), rather than replacing it with a simulated multi-step wizard.
- Watchlist directory only displays known account counts. Per-person own/related post totals come from the scoped profile feed, not fabricated directory counts.
- No automatic AI assessment, violation detection, scheduled jobs or downstream Intelligence Inbox routing changes.

## QA
Existing combined QA workflow is triggered by this feature branch commit and must pass prior to Render image update. Manual smoke test: Projects grid/list, filter, Open dashboard, Start Monitoring cost preview and recovery, Edit, Pause/Resume/Delete, dashboard charts and recent sources, Watchlist grid/list/alias search/province, Own/Related routes, Channels collection, candidate Monitoring Settings, responsive widths and role permissions.
