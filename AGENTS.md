<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

## Repository layout

- `libs/` is the Python package; source is under `libs/src/geofence_ai` and tests under `libs/tests`.
- `apps/web` contains the Next.js application and its configuration and lockfile.
- Next.js guides are under `apps/web/node_modules/next/dist/docs/` after installing web dependencies.
- Regression fixtures are under `tests/fixtures`; catalog data is under `catalogs/`.
- Root npm scripts forward to `apps/web`. Install dependencies inside the relevant package.
