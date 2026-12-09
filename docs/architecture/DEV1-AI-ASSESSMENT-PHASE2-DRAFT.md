# Dev1-206.5 — Phase 2 offline detailed review contract

Previous 206.4 combined automated QA and GHCR publication verified (run 47745854868). This release adds a draft-only document review component, not a live assessment feature.

- Revalidates original contextual Phase 1 input; uses exact planned type IDs and cached pinned registry version and digest.
- Schema requires all draft criteria for each targeted record; four criterion states MET, NOT_MET, UNKNOWN, NOT_APPLICABLE. Missing or additional types, malformed or missing answers, invented excerpts, unknown or unused evidence identifiers and unsupported claims of corroboration rejected.
- Evidence references deduplicated by ID, shared across criteria to avoid repeated excerpts. Bilingual criterion and finding reasoning retained. MET requires an exact excerpt; provenance is not evidence of truth. No model calls; no verified claim or legal decision from text alone.
- Explicit unresolved and exclusion criteria retained. Draft legal rules, authority mappings and legal classifications not executable. No person scores, identity matching, political affiliation inference or publication. Synthetic document review fixtures only.
- Historical schedule helper uses explicit election ID and ISO date, returns all matching original national schedule references, including overlapping stages and inclusive boundaries. No inferred election regime, applicability, local exceptions or conclusion of misconduct. Separate helper, not yet integrated with a resolved incident date and approved election reference.
- Regression tests cover schema, exact target scope, evidence integrity, unresolved criteria and date boundaries. No measured provider token savings or accuracy improvement.

D1.4.40–43 partial offline contract; D1.7 regression advanced. P2.1/P2.2 resolution, P2.4 independent factual/legal verification, approvals, legal source population, active registry and runtime integration remain outstanding. No Supabase changes, no live provider requests, no UI or Render changes. Existing combined QA/GHCR workflow discovers tests. No manual QA for this isolated release.
