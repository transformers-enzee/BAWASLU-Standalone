# dev1-212.0 — Session access security

This independent privacy safeguard adds a 24-hour absolute session lifetime using existing UTC creation timestamps. Missing, future, expired, malformed or unknown credentials are rejected. Invalid stored password digest formats fail closed. No token deletion or schema migration is performed. Existing sessions older than 24 hours will require sign-in after deployment; the duration is a proposed security default, not an agreed organizational retention policy. No collection, political assessment, provider calls, or UI changes are included.

Six offline regression cases run in the existing combined Dev1 workflow. Publication remains gated on existing QA. No deployment is initiated.
