# Dev3 203.0 — Knowledge Depository and Reviewer Management V2

Scope: DANIA-only implementation of the accepted standalone V2 HTML mockups. Existing records, authorization, source retrieval and audit policy remain intact except the explicitly approved change: no AI retrieval from pending documents, including original uploader accounts.

- Automatic classification uses the agreed 14 bilingual categories. Legacy codes and custom categories are preserved; no approved document is silently recategorized. The legacy label can be retained by the reviewer or corrected using a current category.
- All successfully prepared documents enter the same Pending Review queue. AI confidence is not shown or used to impose additional reviewer remarks; internal screening still validates source evidence, extraction and document integrity. Authenticity warnings and document excerpts remain available.
- Reviewer sidebar provides server-side search (including labels in both languages), file cards with categories and a selected-document review pane with early decision controls. Approval is human-controlled; optional remarks and rejection reasons are recorded when entered. Approval does not grant sharing.
- KD includes status tabs, bilingual category filter, owner filter, table-style rows and original-file/view/audit actions. Downloading originals remains subject to existing authorization. Ask DANIA requires an approved, currently eligible document even for its uploader.
- No AI-5 source edits. No production database operations or Render deployments.

## Release order (after Dev3 QA and explicit release approval)
1. Confirm isolated DANIA Supabase target; back up metadata. Apply `database/dania_migrations/202612210001_dania_bilingual_categories.sql` on that target only. The additive constraint/width update preserves all existing records.
2. Publish an immutable Dev3 image only after all scoped backend, browser and AI-5 regression checks pass.
3. Deploy the immutable image to the Dev3 DANIA environment only after approval. Validate upload, category, review, approval, rejection, per-account access and retrieval against the approved UI.

QA-only commits use the existing workflow's [qa-only] guard (no GHCR push). Never apply the migration to AI-5 or the original shared production database.
