# D1.2 — coordinated activation checklist (dev1-195.1)

Status: proposed, not executed. The shared Supabase and existing staging writer services remain unchanged. 195.0 CI verified; 195.1 CI pending.

| Gate | Evidence required before activation | Owner |
|---|---|---|
| Storage review | Confirm migration owner, actual FK types, backup and rollback plan, approved table names, retention, SQL privileges and RLS in exposed schemas; backend service role only, no direct public client access | Technical Lead + affected developers |
| All writer compatibility | Inventory deployed services, worker flags and versions; ensure older writers cannot bypass candidate association and collection safeguards before enabling anything | Technical Lead |
| Isolated schema proof | Apply proposed assessment store first, then review policy/alias decision tables and candidate Project association to disposable PostgreSQL; verify constraints, transactions and access restrictions with intended roles | Dev1 |
| Account scheduler | Explicit reviewed policy revision, authorized actor and account binding, atomic shared budget reservations, unresolved-run reconciliation; leave worker disabled until approved | Technical Lead |
| Official references | Reviewed official election record and verified public-account evidence, bound to exact canonical records; no fabricated identity or automatic attribution | Authorized reviewer |
| Assessment activation | Approved scope, versioned assessment storage, independent verifier and bounded provider authorization; preserve human decisions, reuse exact compatible inputs | Technical Lead + Dev2 |
| Personal Render QA | Verified same-SHA published image, correct personal target, free smoke checks first; report unavailable functions as blocked | Dev1 |
| Milestone closure | Complete D1.2 acceptance, document approved deferrals, then human-reviewed milestone PR; no direct staging commit | Technical Lead |

Do not execute the proposal SQL on shared Supabase based solely on this file. Do not enable flags, run paid collection or perform historical paid reassessment during readiness checks. D1.7 real accuracy evaluation remains a separate milestone.

## 195.6 — actual environment inventory (2 December 2026)
Read-only GitHub/Render inspection: the Dev2 and Dev3 feature branches and architecture-v2-foundation-20261015 do not contain backend/app/candidate_projects_v13.py. The accessible shared Render workspace has active staging-189.2 and gate1 sandbox staging-186.6 plus other BAWASLU services. Their actual DB connections and write capabilities were not verified; do not assume isolation. Personal Dev1 image was 195.1. A branch file check is not a live compatibility certificate. Before association activation, coordinate a common guard integration release or a separately isolated development database. No shared table, flag, provider call or other developer branch modified. Candidate configuration controls can be implemented and tested safely under the existing feature gate.

## 195.7 — compatibility rollout decision packet
The shared activation remains a coordinated release, not an ordinary Dev1 feature deploy. The minimum common compatibility scope is candidate_projects_v13.py and its required registry/identity/coverage helpers, campaign projection/edit/delete guards, Prism preview/start/continuation and worker guards, and legacy/scheduled collection guards. Verify actual dependency graph and cherry-pick only reviewed compatible changes; do not blindly copy full Dev1 versions of shared files. Dev2 and Dev3 must confirm the common writer release and their live service DB targets. Existing writer images must be upgraded, disabled, or independently isolated before persistent links are created. Approve migration owner, reviewed schema grants/RLS, backups and isolated PostgreSQL proof first. Deploy guarded services with feature flag off; then provision storage and enable only the approved personal service. Test free setup, linkage, coverage, pause/resume and stale alias behavior before explicitly authorized paid preview/start. Keep account worker and assessment flags off until separate authorization. No cross-branch changes or schema activation performed here.
