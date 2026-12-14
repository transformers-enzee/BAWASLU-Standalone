# Dev1-207.2 — opt-in fixed public-document model evaluation runner

207.1 combined QA/GHCR verified (47769079887); manual screenshots show the expected reference counts and prepared demo scores. New offline CLI is separate from existing live assessment QA and production pipeline.

The CLI constructs one strict JSON-schema request for six bundled fictional public-document extraction cases. It sends only ID, requested field and source text; reference answers remain in local scorer. Preview is default and needs no provider key. Model allowlist: gpt-4o-mini and dated 2024-07-18 snapshot, official HTTPS OpenAI endpoint only, no automatic retries or redirects. Limits: 16,000 canonical request bytes, 1,200 output tokens, one attempt per command. Byte cap is not an input-token guarantee. Provider usage recorded when reported; missing usage stays null. Cost not computed. Strict output keys and duplicate JSON members rejected; missing, truncated or refused results fail. Incorrect evidence and abstention are scored by existing fixture evaluator.

Paid execution requires explicit --confirm-paid-fixtures and persistent private .sqlite3 ledger. BEGIN IMMEDIATE reserves allowance before network, max two attempts per UTC day and four total per ledger. Failed or interrupted reservations count; no automatic retry/refund. Local ledger is NOT a shared or organization-wide quota, is not suitable for a multi-instance endpoint, and may not survive ephemeral filesystem replacement. No UI endpoint, no automatic deployment, no shared Supabase write. Use a single protected persistent developer-owned ledger only. No keys or full source/prediction content in receipts; stdout contains synthetic results. Existing paid QA limits unchanged.

From backend, free preview:
    python -m app.assessment_public_document_model_eval_20261207 --split validation

For an explicitly authorized paid run in a controlled local environment with OPENAI_API_KEY set securely:
    python -m app.assessment_public_document_model_eval_20261207 --split validation --ledger /private/existing/dir/public_document_qa.sqlite3 --confirm-paid-fixtures

Do not run in automated QA. Tests inject mocked sender with dummy key and temporary local ledger. No actual provider calls performed in this release. Fixture set is visible and synthetic, not independently reviewed/blinded; no real-world accuracy claim. No new legal/policy provisions, registry approval, candidate data, or live classification. D1.7 provider compatibility and local accounting foundations advanced. Still need independently reviewed benchmark, actual approved fixture run, global budget integration before UI, reference approval and complete operational workflow. No manual QA or Render change for isolated CLI; existing combined workflow handles tests and publication. No staging PR.
