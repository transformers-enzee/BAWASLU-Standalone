# Developer 1 — V1.3 assessment core (dev1-189.2)

Adds an isolated, callable assessment service and offline tests; no schema changes, data mutations,
new route registration, scheduled jobs, provider requests, or automatic publication.
Existing assessment_v11 consumers and Developer 2/3 modules remain unchanged.

Contract: Evidence(source_id, text, provenance, candidate_id) and assess(evidence, model, provider,
sample_percent). The provider must make independent stateless requests using the supplied messages,
enforce quota/reservation per call, and return decoded JSON. Never pass the primary result to the verifier.
The service preserves a potential-violation flag from either assessor, holds malformed or unresolved
screening, samples routine records, screens reputation content and records source-quoted context.
A quote is only a provenance check, not proof of identity, location or legal applicability.
Candidate IDs are supplied as context only, not validated attribution. Legal references and external
evidence require approved reference retrieval and human verification. Candidate activity fields
are preliminary source-reported context, not validated activities.

The returned result is advisory: no publication or legal authorization. The caller must enforce
authorization, tenant/test scope, versioned persistence, per-attempt accounting, transactional review,
and fail-closed publication before enabling production processing.

Offline QA (from backend): python -m unittest discover -s tests -p test_intelligence_assessment_v13.py -v
No paid requests or database needed. Real accuracy and operational readiness remain unverified.

Next milestone: integrate with existing auto_relevance reservation and job lifecycle, persist independent
results without overwriting existing human corrections, support candidate-account evidence via Developer 2's
contract, connect review attention and publication gate, and validate permissions and regression.
Do not auto-backfill shared data. Do not deploy this foundation as a completed V1.3 feature.


## 3 December 2026 — locked reversible AI relevance filtration
See [locked reversible AI assessment and relevance filtration](DEV1-LOCKED-REVERSIBLE-AI-FILTRATION.md). User-approved concept supersedes conflicting relevance/admission assumptions: preserve all captured evidence, separate Project/candidate/electoral relevance, independently verify exclusions during initial benchmark validation, keep either-layer potential violation review, and provide optional relevance inspection and persistent human override in existing Collected Posts. No new mandatory officer layer. M4–M8 implementation/acceptance and Dev2 contract coordination pending. Documentation-only decision; no runtime changes, no paid requests, no Docker update solely for this decision.
