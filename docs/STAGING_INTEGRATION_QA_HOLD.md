# Staging integration QA hold

Baseline: fce0f91e291d6dc5c237208b9ce0c9e3cbd60f4c. CI run 49199804551: 3762 passed, 16 failed, 7 skipped. Seven workflows passed and six failed.

Operational write enablement and external semantic provider dispatch are intentionally disabled. The updated activation tests assert denial even when the old environment flag is set. Independent secondary review checks retain fail-closed maker/checker behavior, stale snapshot rejection, and no publication.

Remaining unresolved contracts include attention queue behavior, retired or missing UI controls, preflight and empty-state diagnostics, secondary review UI presentation, and audit-only browser acceptance. These are not marked passing or skipped. The isolated QA database and synthetic-source restrictions remain in place. Do not promote this build or enable operational features based on partial QA success.

No schema migrations or Render changes. Staging image publication remains gated separately.

## Subsequent isolated QA reconciliation

Run 49200457830: 3771 passed, 13 failed, 7 skipped. Updated the synthetic query mock to account for SQLAlchemy options; retained the exact existing expected values and no-write assertion. The generic empty-state test now distinguishes an empty filtered page from an empty dataset, while retaining the independent backend preflight test. The feedback UI assertion verifies the current row marker, conditional triage permission and existing validation. Missing preflight, legacy controls and other unresolved acceptance checks remain release blockers. No operational integration or release activation.

## V2.11 integration follow-up

Staging UI baseline 8739de6: isolated bulk QA and visual parity passed. Prior full regression 49205728189: 3774 passed, 10 failed, 7 skipped. Prior browser run 49205728062: 119 passed, 1 failed, 3 skipped; bilingual navigation fix committed subsequently. The separate full-field and audit-only suites still expect historical campaign-9 write permission, incompatible with the current synthetic-only containment policy. They are retained as explicit unresolved contracts rather than bypassed. Readiness responses now use source and disposable-database restrictions; manual intake also requires a disposable database. No release approval or operational writes enabled. Dev3 has not been merged; separate source integration and review are required.

## Bulk QA triage

Commit 8127182: eight of thirteen workflows passed, including all Playwright shards and UI parity. Full regression 49206567432 stopped during test collection at line 84 of test_gate1_integration_containment.py because of a double line-continuation escape. Corrected using parenthesized context managers; added missing-promotion-metadata denial. This is not a pass of full regression. Historical campaign-9 write tests and ten previously identified missing UI acceptance contracts remain unresolved. Dev3 comparison at 8127182: 219 commits ahead, six behind, 147 changed files. Do not overwrite its changes or weaken release checks. Share this report with the developers as an integration checkpoint, not a release approval.

## Consolidated source-only development baseline

Dev3 conflict resolution cf683ca contains staging 56e427c. The latter full regression reported 3781 passed, 10 failed, 7 skipped; Dev3 reported 3969 passed, 10 failed, 9 skipped. The same ten failing contracts remain. Source consolidation is not a release. Retain all three developers' source history and V2.11 shared shell, but leave DANIA runtime routers unmounted and public feature flags false until scope/database/access verification is complete. QA-only baseline publication is disabled for Dev1, Dev2 and Dev3; staging's exact-commit release approval remains unchanged. Existing Render services, credentials, databases and environment variables are untouched. No feature activation or live rollout is approved. Developers may resume independent isolated development using the common source baseline. Full V2.11 revamp and acceptance review remain open.

## Test harness separation

The source-only hold intentionally leaves DANIA unmounted in app.main. The historical module tests previously used the shared runtime application, conflicting with that hold. Use a fresh test-only FastAPI fixture for those same module-level authentication and storage assertions; its default database dependency fails closed until explicitly overridden by a disposable fixture. The production app has additional route-denial assertions with both feature flags set. This change does not verify actual DANIA runtime activation or approve release. Ten inherited Human Review acceptance failures remain; full V2.11 interface parity is not complete.

Follow-up test harness corrections: use the generated OpenAPI path inventory to check mounted routes (included routers can be nested), retain direct HTTP 404 checks on the shared app, and supply an empty in-memory SQLite session for the isolated anonymous authentication test. No live data, route, or release changes. Regression results must still be verified; historical Human Review acceptance remains unresolved.
