# Dev1-209.7 — local worksheet review report and checkpoint

209.6 combined QA passed. This release completes the local comparison path for the fixed twelve fictional museum/library notices. No arbitrary evidence input, political content, live routing, provider execution, approval, or shared database changes. No reviewer names or comments are included in the comparison output. The report contains the existing dataset version/fingerprint, worksheet-text fingerprint, per-field counts, and IDs of different or unresolved declarations, ordered by case ID. Agreement does not establish correctness or independent review.

## Reviewer handoff
1. Export the first-pass worksheet from advanced fictional diagnostics and give it only to a reviewer who has not seen the draft answers.
2. Preserve text, column names, IDs and fingerprints. Set FACT_PRESENT, NOT_ESTABLISHED or NEEDS_REVIEW for each row. FACT_PRESENT needs a verbatim supporting quotation; other decisions leave value/quote blank.
3. From the repository's backend directory, with the normal project Python environment, run:
   ```sh
   python -m app.assessment_neutral_notice_worksheet_cli_20261207 returned.csv > comparison.json
   ```
4. Exit code 0 means format/provenance checks passed, not that labels are approved. Exit code 2 means rejection; no report is printed. Do not use a rejected worksheet. Compare disagreements manually and record human adjudication separately. No label update or import path is provided.
5. Preserve the original returned CSV alongside the report, subject to authorized internal handling. The worksheet fingerprint identifies exact UTF-8 text; it is not a signature.

## Consolidated manual checkpoint (deferred)
After all 209.7 automated jobs pass, use the versioned image in the personal Render service if the developer chooses to deploy. Inspect saved advanced Phase 1 and recovery Phase 2 receipts without re-running, evidence review, 12-case draft set, readiness checks, draft/first-pass downloads, bibliographic metadata audit and scoped CSV. Confirm no paid provider request or shared DB change during free QA. Existing benchmark identities and source files unchanged.

Further meaningful accuracy claims need actual independent review and evaluation of new unseen, neutral document examples, not more UI scaffolding. No independent review or new model result was obtained in this release.