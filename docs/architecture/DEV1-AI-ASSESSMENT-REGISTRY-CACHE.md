# Dev1-206.2 — draft registry cache and compact retrieval (20261207)

Continues 206.1 (combined QA and GHCR publication verified). Existing Inbox authorization-scoped cache inspected but unchanged. No new Redis or infrastructure purchase.

## Implementation
- Per-process, one-snapshot RAM cache restricted to exact bundled draft.3 version and SHA-256 digest. Five-minute default TTL, 2 MiB payload ceiling, explicit local invalidation, single cold loader under lock, independent deserialized copies. No cached failures, no stale fallback after expiry, no active registry/identity/assessment evidence cache.
- Local bundled reference read requires no Supabase request. Explicitly provisioned draft database reads can use the pinned cache; no shared database provision or seed execution performed. Caller must enforce access and bounded database timeout before entering this internal component. No API endpoint or live assessment wiring.
- Compact bilingual review projection: 12 criteria and 25 screening entries, excluding detailed criteria. Targeted review projection: only explicitly selected violation IDs. Draft only, never approved AI prompts.
- Offline combined QA discovery covers cache hits, expiry, invalidation, mutation isolation, concurrent cold reads, SQLite snapshot reuse, version/digest mismatch, failed-load recovery and compact/targeted projections.
- Statistics count loader attempts and estimated canonical JSON payload bytes avoided on hits. Not network overhead, billed egress, or measured production savings.

## Egress policy
Cache non-sensitive immutable reference data by exact approved version in future runtime. Pin one reference manifest per assessment; share knowledge, not AI results. Add authoritative active-version selection, approval/revocation checks and per-process invalidation before enabling runtime cache. Never share officer-specific evidence, permissions, private identity data or review decisions through this cache. Process restarts/scale-out cause cold misses. Prefer existing local geographic dataset and compact field projections; avoid repeated full result downloads, repeated pagination/polling and unnecessary media fetches. Review usage breakdown before optimizing unrelated endpoints. No global caching or cross-developer changes.
Reference: https://supabase.com/docs/guides/platform/manage-your-usage/egress

D1.4.25 partial: draft storage/retrieval/cache contracts only; live schema, publication and authenticated UI pending. D1.4.26 and .32: compact projection available for review, not execution. D1.7: offline cache behavior and payload checks; no model accuracy claim. D1.5/D1.6 unchanged. No live provider calls, database changes, registry approval or deployment. No manual QA for isolated development code; use existing combined workflow and continue after gates pass.
