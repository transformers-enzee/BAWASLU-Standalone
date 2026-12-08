# Officer V18: persistent display images

Project covers and Watchlist portraits are stored as SMALL authorized display assets
in the dedicated `officer_workspace_images` table. The existing public
`/uploads` route is deliberately not used.

- Upload: JPG/PNG/WebP up to 4MB; image verified by Pillow; no animation/SVG;
  RGB WebP conversion, maximum dimensions 1100x840, maximum persisted 192KiB.
  Original filename and EXIF are not retained.
- Only an authorized campaign creator / National Administrator or a permitted
  Watchlist manager may update its asset. Scope and active access checked on
  every request. Never exposed through a public static mount.
- Client uses one small metadata manifest, and separately fetches image bytes
  only for existing authorized assets, with object URLs revoked after rendering.
- Original Social Listening evidence, legal assessment, and candidate identity
  checks are not affected. Portrait does not establish identity or account ownership.
- New table is created by the app's existing `Base.metadata.create_all()`
  lifecycle when WRITE startup is enabled. With read-only startup and an absent
  table, the manifest reports unavailable; no asset writes are attempted.
- IMPORTANT: Coordinate schema creation with Dev2/Dev3 before deploying on a
  shared Supabase database. Testing uses isolated SQLite. No live DB changed
  by this commit.
- Deleting a display image removes only the dedicated asset, never the
  candidate, project or captured posts.
