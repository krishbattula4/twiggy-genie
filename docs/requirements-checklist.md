# Requirements and evidence

P2-R scope as of 2026-12-21. The supplied v1 README and owner brief are the available competition references. Dashboard-only details remain open.

## Official requirements identified in the supplied material

| Requirement | Evidence and status |
| --- | --- |
| Preserve v1 IDs and seed from the official files | P1 audit passed locally. All six SHA-256 hashes and four report hashes matched. 120 restaurants, 3,000 dishes and 40 intents. No CSV discrepancies. Database seed pending |
| Block closed merchants and use preparation plus travel for estimates | [Availability design](database-design.md#availability-and-delivery) only. Runtime checks pending |
| Treat catalog text as untrusted | P1 offline scan complete. Runtime prompt isolation and policy tests pending |
| POST /api/eval/token and eight required tools | [Contract design](api-contracts.md) only. Issuance, transport, tool discovery and execution pending |
| Enforce profile, cart, budget and explicit consent including a second approval above ₹2,000 | [Security design](security-design.md) only. Transaction and concurrency tests pending |
| Evaluate at least 25 supplied intents end to end for M6 | Pending. The 40 offline P1 screens are analysis only |
| Original challenge-window history and public source | Existing repository had no commits or remotes. Verified [public initial commit](https://github.com/krishbattula4/twiggy-genie/commit/3bc54e67d33ae85869d2b5e1aa0f41a0641f4dc5) on main with matching remote HEAD. No history rewritten |

## Local foundation evidence

| Check | Result |
| --- | --- |
| Python 3.11.8, pip 24.0 | New backend venv. Hash-checked installation of 29 packages on Windows x64. pip check passed |
| Backend | 3 pytest tests passed. Ruff passed on backend and scripts/verify_dataset.py |
| Node 22.14.0, npm 10.9.2 | Install and clean npm ci passed with unchanged lock. 192 packages installed. npm ls passed |
| TypeScript, ESLint and Vite | Passed. 1,710 modules transformed. ESLint emitted a version support warning at install |
| Chromium Playwright | 3 tests passed. Live proxy to FastAPI returned HTTP 200 and expected JSON. Theme, keyboard and mobile retry tests use mocked health responses |
| Compose | Configuration valid. No running project database or listener on 5432. Live PostgreSQL query skipped |
| CI | Read-only workflow with locked installs and loopback checks. Public CI omits restricted data. Fixed [YAML parsing](https://github.com/krishbattula4/twiggy-genie/actions/runs/50845437492) and selected Ubuntu 24.04 after [Python setup failed](https://github.com/krishbattula4/twiggy-genie/actions/runs/50845876745) on 26.04. See [hosted results](https://github.com/krishbattula4/twiggy-genie/actions/workflows/ci.yml) for the current commit |
| Gemini | Disabled. Live connectivity deferred |

## Proposed enhancements and policies

The simulated city reference, 20 km/h travel assumption, optional non-evaluation schedule mode, independent browser review, five-minute confirmation lifetime, opt-in memory and future streamed progress are proposals. They have no P2 runtime behavior. The [UI plan](ui-design-system.md) distinguishes the existing shell from the planned ordering experience.

## Pending dashboard or organizer verification

- Exact evaluation request and response schema, diet vocabulary, token lifetime, required tool arguments, filter units and independent approval handoff for external evaluators.
- Simulation acceptance, time policy, fee rules, spice zero, allergen coverage and data redistribution rights.
- Challenge timing and submission evidence, hosting rules, scoring rubric, required demo materials and any additional milestones.
- Confirm model identifiers, free access and how quotas are shared before any separately authorized live integration check.
