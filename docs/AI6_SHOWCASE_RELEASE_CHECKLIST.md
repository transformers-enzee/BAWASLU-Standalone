# AI-6 Showcase Release — December 23, 2026

**Scope:** BAWASLU-Standalone, branch `feat/dev3-ai-knowledge`. Only the designated
Render destination `https://bawaslu-standalone-1.onrender.com` and the designated
Supabase project `bsekqkhgyjedcmptjnag` may be used. No other destination.

## Release gate (in order)

1. Wait for the GitHub Dev3 workflow to finish **successfully** on the release commit.
   Check the Docker job **Build and publish Dev3 image** succeeded and use the
   digest reported by **Record immutable Render image reference**. Do not guess it.
   Verify the release image is `linux/amd64`.
2. In the exact designated Supabase project, review the workflow artifact
   `ai6-private-schema-review-only` from this release commit. The SQL is restricted
   to `public.ai6_saved_chats`, with RLS enabled and direct Data API grants revoked.
   Apply it only after checking the target project ID and current schema. Do not
   run the separate DANIA development setup against an existing project.
3. On the **existing** Render service for `bawaslu-standalone-1.onrender.com`, verify
   that `DATABASE_URL` points to the designated Supabase project. Never print
   credentials or paste them into chat. Keep `BAWASLU_STARTUP_READ_ONLY=1` if
   previously enabled. Ensure `OPENAI_API_KEY` is configured server-side and
   the chosen model is supported. Set `BAWASLU_AI6_ENABLED=true`. No need to
   expose any OpenAI key in the browser.
4. Manually replace the existing Docker image with the **verified immutable
   image digest** from step 1. Start the deployment through the Render dashboard;
   changing a prebuilt image alone does not guarantee that Render has deployed it.
   Roll back to the previous image if health checks or isolation tests fail.
5. Verify `/api/health` responds, `/api/public-settings` shows
   `ai6_enabled: true`, and that an authorized user can open `/ai-6` or
   `/management/ai-6`. The AI-6 readiness banner must report "Ready for public research."
   If it does not, stop before demonstrating live answers.

## Five-minute human showcase QA

- Sign in with an authorized test account and open AI-6; verify AI-5 and DANIA
  still appear and function separately.
- Ask "How can a public claim be independently verified? Explain the practical
  steps with citations." A good answer distinguishes available evidence from
  general guidance, with no invented source links.
- Follow up: "Summarize the three most important limitations." Confirm the
  previous AI-6 answer is used for context.
- Reopen the saved chat after refresh; verify titles and sources persist.
- Try searching, renaming, copying, and deleting an AI-6 conversation.
- Try a time-sensitive question. If no sources are read, AI-6 must be transparent
  rather than invent current findings. Check the source trail.
- Confirm that Knowledge Depository and private SmartRadar modes remain
  explicitly unavailable: do not present them as completed for this showcase.

**No autonomous enforcement actions.** All election-related decisions and
drafts require officer verification and human approval.

## Recovery

If readiness reports missing database schema, do not remove the RLS guard.
If model credentials are unavailable, do not put a secret key in frontend code.
If the image fails in Render, restore the previously known-good image and keep
`BAWASLU_AI6_ENABLED=false` until configuration is corrected.
