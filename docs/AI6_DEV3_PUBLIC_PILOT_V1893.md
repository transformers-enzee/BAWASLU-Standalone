# Dev3 AI6 public research pilot — 189.3

This batch prepares an independent API router and React page. Neither is registered
in the shared application. Technical Lead approval is required before editing the
three shared files below. Do not enable on production.

## Integration request
- backend/app/main.py: import router from .ai6.api as ai6_router and call app.include_router(ai6_router) beside AI5.
- frontend/src/App.jsx: import AI6Assistant from '@/pages/AI6Assistant'; add /ai-6 and /management/ai-6 beside AI5.
- frontend/src/components/intel/AccessNavigation.jsx: add AI6 pilot link with view_intelligence permission, retaining AI5.
- On verified isolated Dev3 Render only, set BAWASLU_AI6_PUBLIC_PILOT=true after review. Disabled by default.
- Before integration, validate frontend build with the page imported and test authenticated API endpoints.

The pilot accepts only server-owned public prompt IDs, not arbitrary questions,
history, uploaded files or user-claimed clearance. This is deliberately not the
final open-ended AI assistant. No new schema, internal sources or durable chat
storage. The pilot uses existing public web/synthesis providers, and live tests
may incur model charges.

## QA
Before registration: verify build metadata and AI5 access; AI6 remains unavailable.
After approved registration: check AI6 page and approved prompts, factual prompt
research and source links, creative prompt skips search, unauthorized access
denied, unknown/extra input rejected, disabled flag rejects requests, AI5 fallback.
Verify a model failure is clearly reported; no fabricated source or official action.
