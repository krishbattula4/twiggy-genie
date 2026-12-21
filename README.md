# Twiggy + Genie

India AI Open 2026 · Sitanshu · P2 recovery

The React shell checks FastAPI liveness through Vite. It includes a theme selector, keyboard navigation and a retry state. PostgreSQL configuration is lazy. Login, evaluation tokens, ordering, MCP and live AI remain design work.

## Local checks

Use Windows x64, Python 3.11.8 through the launcher, Node 22.14.0, npm 10.9.2 and Docker Compose. Start in the repository root. These PowerShell commands need no activation or API keys.

```powershell
if (!(Test-Path backend/.venv)) { py -3.11 -m venv backend/.venv }
$python = 'backend/.venv/Scripts/python.exe'
& $python -m pip install --require-hashes --only-binary=:all: -r backend/requirements.lock
& $python -m pip check
& $python -m ruff check backend scripts/verify_dataset.py
& $python -m pytest backend -q
```

The backend lock pins the complete dependency set and wheel hashes for CPython 3.11 on Windows x64 and Linux x86-64 with glibc. Keep direct pins aligned with requirements.in. For updates, resolve in clean environments on both targets, review the union of exact versions and platform markers, hash downloaded wheels and repeat installation with hash checking.

Close project dev servers before Playwright. It starts and stops FastAPI and Vite on loopback ports 8000 and 5173. On Linux use the same Python environment on PATH.

```powershell
Push-Location frontend
npm.cmd ci --ignore-scripts --no-audit --no-fund
npm.cmd ls
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
npx.cmd --no-install playwright install chromium --only-shell
npm.cmd test
Pop-Location
```

Validate Compose in a fresh PowerShell session with a disposable value. This does not start PostgreSQL.

```powershell
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
docker compose config --quiet
docker compose ps --status running db
```

For optional persistence use a private root .env based on .env.example and supply a dedicated password. Only use a database you control. For an already running project database verify with an authenticated `SELECT 1` using its actual settings. Health does not check persistence.

## Run the shell

Run each command from the root in its own terminal, then open [localhost](http://127.0.0.1:5173). Keep the default same-origin API path.

```powershell
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

## Reproduce P1 locally

Authorized participants can obtain the v1 archive from the competition dashboard. Keep the archive outside data. Extract the six original files under `data/twiggy_genie_v1/` exactly as listed in [data.sha256](data.sha256). Preserve encoding and line endings. Run the verifier before any regeneration.

```powershell
py -3.11 -B scripts/verify_dataset.py
```

The verifier checks source inventory and hashes, reruns the offline audit in temporary storage, checks four expected report hashes and compares any existing reports byte for byte. On a fresh clone only, after a successful verification, run `py -3.11 -B scripts/analyze_dataset.py` to materialize the four ignored reports under docs. Never overwrite an approved baseline. The offline analysis interprets supplied examples for P1 only. It is never imported into the application or used for runtime decisions. Public CI has no competition data.

## Project records

Start with the [requirements and evidence](docs/requirements-checklist.md), [architecture](ARCHITECTURE.md), [API](docs/api-contracts.md), [database](docs/database-design.md), [security](docs/security-design.md) and [UI](docs/ui-design-system.md). See [publication gates](docs/deployment-plan.md), [AI usage](docs/ai-usage-log.md) and [decisions](docs/decision-log.md). P3 requires separate owner approval.
