# Developer 1 image deployment

Feature branch: feat/dev1-intelligence-engine only.

For a requested milestone image, change .github/dev1-build-request.txt to the numeric
version in the dev1-prefixed commit subject. Ordinary pushes do not publish images.
The workflow runs offline assessment tests and the existing Docker runtime build,
then publishes dev1-version and dev1-sha tags. It does not publish staging tags,
invoke Render or change Supabase. Do not deploy before successful publication.
Use the exact commit tag/digest if possible.

The personal Render service must be image-backed to consume GHCR; a Git-backed
Docker service builds from source. Verify service configuration and disable
automatic processing/migration/backfill against shared Supabase before testing.
Use isolated fixtures, verify build identity, health and existing read-only behavior.
The independent assessment core is not yet wired into the live pipeline.

Build 189.3 is the deployment infrastructure follow-up to dev1-189.2; the
assessment application code is unchanged.
