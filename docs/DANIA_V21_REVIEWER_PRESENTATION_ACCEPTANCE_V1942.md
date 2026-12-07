# DANIA 194.2 — QA correction and mandatory presenter reviewer acceptance

## Build 194.1 failure
Workflow #63 returned 200 instead of the expected 403 in the suggestion-time revocation test. The original test.pdf was superseded by a revision, which was subsequently withdrawn earlier in the same scenario. The failing test used that obsolete filename. The corrected test selects the later approved policy by exact version, establishes a positive control with actual findings and suggestions, asserts that the revocation callback ran and modified exactly one active grant, and requires a 403 without private answer content. Restores the synthetic account in finally. This is a test-fixture correction; no weakening of production authorization or changed expected security outcome. CI must confirm the hypothesis; if the corrected test fails, investigate the runtime before advancing.

## Mandatory personal reviewer acceptance (V21-REV-01 through 10)
The designated presenter must use their existing DANIA account and normal authentication session. No separate account, password, hardcoded email or client-side privilege override. Identify and verify the exact existing account in the intended DANIA environment; keep identity out of repository fixtures. Current implementation requires active View Intelligence, Human Validation and Nationwide authority. Verify whether the underlying grants are isolated from AI-5 before proposing any change. If shared, obtain approval for a DANIA-only role binding design instead of broadening shared privileges. Do not grant production privileges, run migrations or deploy without explicit approval. Do not grant manage_users or administration merely to enable document review.

## Presentation QA (all pending live)
REV-QA-01 Existing presenter account login with no separate credentials.
REV-QA-02 Reviewer access endpoint returns authorized; embedded Reviewer Management opens.
REV-QA-03 Pending review queue contains a synthetic upload from another test user.
REV-QA-04 Inspect original file, owner and indexed evidence.
REV-QA-05 Approve; owner can retrieve but other users cannot.
REV-QA-06 Reject another document; AI retrieval remains blocked.
REV-QA-07 Individual grant; selected recipient only (plus owner and any other valid grant).
REV-QA-08 Province/district grant; matching eligible accounts only.
REV-QA-09 Department grant; verified members only.
REV-QA-10 All authorized users; explicit confirmation, synthetic data only, isolated demo environment.
REV-QA-11 Preview counts, overlapping access and owner retention.
REV-QA-12 Recipient retrieves exact version in General Assistant with document citations.
REV-QA-13 Revoke grant; future retrieval denied unless another valid grant remains.
REV-QA-14 Ordinary account cannot call reviewer read/write APIs.
REV-QA-15 Verify AI-5 permissions, source, deployment and infrastructure remain unchanged.
REV-QA-16 Presenter completes rehearsal, with evidence recorded and approval for release.

Automated synthetic reviewer QA does not establish the real presenter's access. Actual account permission verification and multi-account rehearsal remain release blockers. Use controlled demo accounts and synthetic documents. No production authorization or deployment in this increment.
