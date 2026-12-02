## Pokemon Champions Analyzer Web

This app is the Next.js frontend for the repository's existing Python analyzer. It renders the selected Champions regulation’s analysis as a dark dashboard with sprite previews, custom speed graphics, matchup bars, and curated legal example teams.

As of `0.2.2`, the hosted navbar also includes in-app documentation links for a Changelog popup and a complete-beginner Play Guide popup.

The app does not reimplement team analysis in TypeScript. `src/lib/python-analyzer.ts` talks to the analyzer over HTTP when `POKEMON_ANALYZER_API_BASE_URL` is configured, and otherwise uses the Python CLI when the repository and interpreter are available.

## Requirements

- the root package installed in editable mode if you want local CLI fallback
- a local analyzer API at `http://127.0.0.1:8000` if you want to mirror the Vercel deployment shape during development
- Node.js dependencies installed inside `web/`

## Local Development

From the repository root:

```bash
python3 -m pip install -e .
cd web
npm ci
npm run dev
```

Then open `http://localhost:3000`.

To use the HTTP analyzer locally, run `python3 -m uvicorn pokemon_team_analyzer.api:app --reload` from the repository root in a second terminal and set this in `web/.env.local`:

```bash
POKEMON_ANALYZER_API_BASE_URL=http://127.0.0.1:8000
POKEMON_ANALYZER_FORCE_REMOTE_API=1
```

If you launch the app through a wrapper script or from a different working directory, set `POKEMON_ANALYZER_REPO_ROOT` to the repository root. You can also set `POKEMON_ANALYZER_PYTHON` if the correct interpreter is not named `python3` for the local fallback path.

## Production Check

Use the build step to validate that the frontend and analyzer bridge resolve cleanly:

```bash
cd web
npm run build
```

## Notes

- The homepage server-renders an initial sample analysis so the UI loads populated.
- Featured examples are bundled in `src/lib/example-teams.ts`, so the frontend can deploy as a standalone Next.js project.
- The catalog selects Regulation M-C by default. M-A and M-B are available for archived teams.
- Available regulations are loaded from the analyzer API, so the frontend regulation selector follows the backend catalog instead of hardcoding the format list.
- The top navbar now exposes a Changelog modal and a Play Guide modal so hosted users can read release notes and a literal beginner VGC walkthrough without leaving the page.
- The build syncs the root changelog to `src/lib/generated-changelog.ts` when the repository is available. Commit the generated file for standalone builds.
- For Vercel, deploy this `web/` folder as a Next.js project and set `POKEMON_ANALYZER_API_BASE_URL` to the companion analyzer API project URL.
- Leave `Include files outside the root directory in the Build Step` disabled for the frontend Vercel project.

### Automated meta board refresh

The daily GitHub Actions workflow discovers active Champions formats from the past week of tournament listings, builds each board and commits it to `web/public/meta-snapshots.json`. Each update preserves the other regulations in the file. To refresh an archived board, select its format in the workflow's manual dispatch.

`GET /api/meta-snapshot?regulationId=champions_regulation_m_c` serves the board for that regulation. The route can serve the bundled feed without a database. To enable database publishing, configure `DATABASE_URL` and `META_SNAPSHOT_REFRESH_SECRET` on the frontend. Configure the same secret and the full `META_SNAPSHOT_PUBLISH_URL` ending in `/api/meta-snapshot/publish` in GitHub Actions. The workflow posts its validated feed to that endpoint.

## Docker

From the repository root:

```bash
docker build -t pokemon-champions-analyzer .
docker run --rm -p 3000:3000 pokemon-champions-analyzer
```

The container installs the Python package, builds the Next.js frontend, and runs both surfaces in one runtime.

