# DEV2 Command Centre dual-source integration

Restores the previous Smart Radar saved-assessment population (latest relevant campaign/source assessment; authorized campaign and source scope) alongside latest unified Officer Decisions. The new dashboard remains separate from the previous iframe.

- Direct monitoring: saved relevant non-preliminary assessments with supported non-violation screening; existing review exceptions and legacy held/stale/flagged records cannot bypass Human Review. Use previous Radar perspective routing for non-violation discussions.
- Any unified decision takes precedence, including pending, stale and not relevant outcomes. Reviewed cases retain existing Publication Gate logic; only officer-recorded incident locations enter the operational province map.
- Count each campaign/source pair once within a perspective; the same pair may legitimately inform both perspectives. This preserves DEV2's agreed per-campaign counting unit, not the old Radar unique-source denominator.
- QA campaign 9, synthetic sources and watchlist-only links remain excluded. Existing AI assessment methodology is not changed. New DEV1 two-layer pipeline remains a separate coordinated integration.
- No writes, provider calls or full legacy dashboard payload retrieval. Bounded batched reads; scan cap returns unavailable rather than partial counts. Historical respects eligible saved source dates; undated records can appear in Historical.
- UI separates direct monitoring and officer-reviewed records; direct records are not called verified incidents or potential violations. Topic filters, evidence registry and full issue-level analytics remain separate work.

QA: run existing DEV2 backend and frontend regression suites. Verify live counts against ordinary authorized campaigns, not QA-only campaign 9; check date changes, stale/pending decisions, and duplicates. No live acceptance claimed.
