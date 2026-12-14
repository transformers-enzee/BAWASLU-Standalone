# Staging integration QA hold

Baseline: fce0f91e291d6dc5c237208b9ce0c9e3cbd60f4c. CI run 49199804551: 3762 passed, 16 failed, 7 skipped. Seven workflows passed and six failed.

Operational write enablement and external semantic provider dispatch are intentionally disabled. The updated activation tests assert denial even when the old environment flag is set. Independent secondary review checks retain fail-closed maker/checker behavior, stale snapshot rejection, and no publication.

Remaining unresolved contracts include attention queue behavior, retired or missing UI controls, preflight and empty-state diagnostics, secondary review UI presentation, and audit-only browser acceptance. These are not marked passing or skipped. The isolated QA database and synthetic-source restrictions remain in place. Do not promote this build or enable operational features based on partial QA success.

No schema migrations or Render changes. Staging image publication remains gated separately.
