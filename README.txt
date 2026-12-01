# TraceRCA Part 3 frontend starter

This bundle contains the first real dashboard integration:

- `frontend/src/app/remediation/page.tsx`
- `frontend/src/components/layout/sidebar.tsx`

The new page uses the inspected existing FastAPI contracts:
- `GET /dashboard/overview` for backend/database connection status.
- `POST /rca/analyze` to run RCA and display the actual `remediation_plan` and `policy_validation` response fields.

It does not create mock recommendations or execution records. Protected approval, execution, health-verification and rollback actions are intentionally not exposed.

## Install

1. Extract this ZIP into the **TraceRCA-AI repository root** (the folder containing `backend`, `frontend`, `README.md` and `PROGRESS.md`).
2. Allow the two `frontend/...` files in the archive to merge into their matching paths.
3. From the repository root, run:

```powershell
Test-Path .\frontend\src\app\remediation\page.tsx
Test-Path .\frontend\src\components\layout\sidebar.tsx

cd .\frontend
npm run lint
npm run build
```

The page uses `NEXT_PUBLIC_API_BASE_URL`, falling back to `http://127.0.0.1:8000`.

The inspected source files are the basis for this starter. If you have made additional local changes to `sidebar.tsx` since that inspection, merge those changes before replacing the file.
