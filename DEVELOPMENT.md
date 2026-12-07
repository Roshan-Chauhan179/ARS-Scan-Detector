# Development guide

## Layout and flow
`backend/app/core` holds pure logic (no web/DB): `scanner.py` (walk, size prefilter, SHA-256, extension stats, multi-root normalization, junction/symlink skipping), `deletion.py` (scope, keep-copy, re-hash, Recycle Bin), `similarity.py` (extract, normalize, TF-IDF, cosine, grouping, compare). `services/` run background jobs and persist results (`scan_manager`, `similarity_manager`). `api/` are thin FastAPI routers. Keep new logic in `core` so it can be tested without FastAPI.

## Database
SQLAlchemy models in `models.py`; schema changes need an Alembic revision in `migrations/versions` (0001 base, 0002 multi-folder and extension stats, 0003 similarity). The migration test at the end of `tests/test_api.py` compares migrated tables and indexes with the models, so keep both in step. SQLite foreign keys are enabled; child rows are removed by `ON DELETE CASCADE`.

## Testing
`pytest -v` in `backend`. Tests that need only the standard library, scikit-learn, pypdf and python-docx can run without FastAPI: `pytest --noconftest tests/test_engine.py tests/test_similarity.py tests/test_multiroot.py tests/test_local_agent.py tests/test_body_limit.py`. API tests need `requirements.txt` installed. Frontend: `npm run typecheck`, `npm test` (vitest), `npm run build`.

## Frontend
`components/ui/*` is copied shadcn/ui (do not restyle in place; wrap in `components/common.tsx`). Design tokens live in `styles/tokens.css` and are mapped to shadcn's names (`bg-card`, `text-muted-foreground`, `bg-destructive` ...). All data comes from `services/api.ts`; do not hardcode numbers in pages. `useTheme` drives light/dark via `data-theme`.

## Rules for changes near deletion
Never accept client paths, never delete outside the scanned folders, never remove the last copy, always re-hash, Recycle Bin only. Add tests with any change.

## Local agent and packaging
`backend/smartscan_agent.py` sets environment variables, migrates the DB, serves the built UI from the same origin (`app/utils/static.py`) and opens the browser. `packaging/` holds the PyInstaller spec, build script and Inno Setup script (unverified).
