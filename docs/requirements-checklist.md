# Requirements and evidence

P4 scope as of 2026-12-22. The supplied v1 README and owner brief are the available competition references. Dashboard-only details remain open.

## Official requirements identified in the supplied material

| Requirement | Evidence and status |
| --- | --- |
| Preserve v1 IDs and seed from the official files | All six source and four report hashes matched. PostgreSQL seed verified twice with 120 restaurants, 3,000 dishes, 7 labels, 3,133 links and no intent records |
| Block closed merchants and use preparation plus travel for estimates | [Runtime policy](database-design.md#availability-and-delivery) tested at discovery, cart, preview and placement, including closure after preview and unknown ETA |
| Treat catalog text as untrusted | All eight flagged descriptions preserved exactly. Deferred ORM field requires explicit loading. No agent path exists |
| POST /api/eval/token and eight required tools | [Issuance](api-contracts.md) verified with exact token envelope and fresh isolated identities. All eight tool names documented. Transport and execution pending |
| Enforce profile, cart, budget and explicit consent including a second approval above ₹2,000 | [Internal enforcement](security-design.md) verified with signed test evidence and concurrent transactions. Human-facing issuer and public placement remain pending |
| Evaluate at least 25 supplied intents end to end for M6 | Pending. The 40 offline P1 screens are analysis only |
| Original challenge-window history and public source | Existing repository had no commits or remotes. Verified [public initial commit](https://github.com/krishbattula4/twiggy-genie/commit/3bc54e67d33ae85869d2b5e1aa0f41a0641f4dc5) on main with matching remote HEAD. No history rewritten |

## P4 verification

| Area | Local evidence |
| --- | --- |
| P3 baseline | Matched main at faa0c342f96666c5f6b5024b15187e2a474350b4. 39 backend and four browser tests passed before implementation |
| PostgreSQL 17.12 | Healthy Compose service. Liveness and readiness both 200. Revision 0002 at head, metadata clean. Populated 0001 upgrade, rollback and re-upgrade tested in disposable databases |
| Catalog | Six files and four report digests matched. Seed comparison passed. All 120 descriptions identical including eight flagged. Nine closed, 430 spice zeros and 875 empty arrays |
| Discovery and policy | Same-dish filters, wildcard escaping, diet intersection, exclusion aliases, unknown terms, strict spending caps, ETA boundaries, inert text and closure tested |
| Cart and orders | Cross-owner checks, stale versions, challenge replay, quote expiry, second approval, rollback, immutable snapshots, placement race, catch-up and cancellation races tested |
| Local release checks | 74 pytest tests passed in 24.32 s including both private tests. Ruff, hash-checked dependencies, pip check, Compose validation, npm ci, npm ls, TypeScript, ESLint and build passed. Five Playwright tests passed in 12.8 s, including simulated preview against FastAPI |
| Public CI scope | [Hosted results by commit](https://github.com/krishbattula4/twiggy-genie/actions/workflows/ci.yml). Two tests require private files and skip in clean public clones. Both jobs use disposable PostgreSQL databases and synthetic catalog coverage |

One local benchmark run used a warm-up and 12 sequential measurements per operation across six cities on the full v1 catalog in a disposable PostgreSQL database. Each service call includes a session, owner lookup, validation, SQL and commit. HTTP, account provisioning and approval signing are outside the timer. These are development measurements without concurrent load.

| Operation | Median ms | Maximum ms |
| --- | ---: | ---: |
| Vegetarian restaurant search | 30.20 | 36.21 |
| Filtered menu | 18.39 | 23.53 |
| Add one item | 28.42 | 36.60 |
| Preview | 18.56 | 23.82 |
| Authorized simulated placement | 26.59 | 32.28 |
| Track | 9.98 | 13.61 |

The offline deadline feasibility review found candidates under the simulated estimate. The speed assumption remained unchanged. This check and the cross-city service exercise do not establish agent evaluation results.

## P3 verification

| Area | Local evidence |
| --- | --- |
| PostgreSQL 17.12 | Compose healthy. Authenticated sessions, wrong-password rejection, commit, rollback and three simultaneous connections verified. Zero checked out after cleanup |
| Alembic | 0001 at head. Empty upgrade, downgrade and re-upgrade in disposable PostgreSQL. Metadata check clean |
| Import | Every persisted catalog column compared. 430 spice-zero values, nine closed restaurants and 875 empty arrays. Synthetic conflict and rollback tests |
| Identity | Argon2id registration and duplicate race, generic login failure, typed bearer validation, revocation, disabled accounts, limits and error redaction covered |
| Profiles and addresses | Owner-only access, revisions, supported diets and cities, integer budget validation, aliases, unresolved terms and default uniqueness covered |
| Evaluation | Atomic provisioning and rollback, eight concurrent requests, distinct carts, foreign destination FK and scoped API access tested |
| Local verification | 39 pytest tests including private catalog, Ruff, hash-checked dependency install, pip check, npm ci, typecheck, ESLint, Vite and four Chromium tests including real account flow |
| Hosted verification | PostgreSQL service in both jobs. Synthetic catalog fixture only. One official catalog test skips without private data. See [Actions](https://github.com/krishbattula4/twiggy-genie/actions/workflows/ci.yml) for actual results |

## P2-R baseline evidence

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

P4 implements the simulated city reference, 20 km/h travel assumption, zero extra fees, five-minute quotes and cancellation while PLACED as provisional policies. Operating-hour mode, human approval UI, opt-in memory, streamed progress and the [full UI](ui-design-system.md) remain proposals.

## Pending dashboard or organizer verification

- Confirm the supplied evaluation contract against the dashboard, token lifetime, required tool arguments and filter units. P5 must check if preview_order followed by place_order with confirmation_id is sufficient. A separate external human channel could break compatibility. P4 exposes no placement transport. Maintain Genie's human consent requirements independently.
- Simulation acceptance, time policy, fee rules, spice zero, allergen coverage and data redistribution rights.
- Challenge timing and submission evidence, hosting rules, scoring rubric, required demo materials and any additional milestones.
- Confirm model identifiers, free access and how quotas are shared before any separately authorized live integration check.
