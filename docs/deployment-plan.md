# Publication and deployment plan

**Status, 2026-12-27.** The app is deployed: website on Vercel, one backend worker on Render, database on Neon at revision `0007`, and Workers AI on for customers who enable it. Deployments are manual. The dated sections below record the preparation, and phrases such as "not deployed" describe that date.

**Released 2026-12-26.** The consent line, consent that survives renewal and the [understanding layer](understanding.md#turning-it-on-and-off). `GENIE_UNDERSTANDING` is on and `GENIE_RECOVERY` is off.

**Released 2026-12-27, 17:05 IST. This is the current website.** A [faster cart](requirements-checklist.md#cart-speed-2026-12-27) that shows changes at once and loses no quick tap, commit `76e54d3`. Website only: no backend, migration, setting or package change. CI passed first and the hosted checks passed. To undo it, promote the previous website, `34733c3`. The backend can stay.

**Released 2026-12-27, 19:42 IST. This is the current backend.** [Numbers, several dishes and follow-up questions](understanding.md#p18-2026-12-27-numbers-several-dishes-and-follow-up-questions), commit `b6c913e`. Backend only: no migration, setting, package or website change. CI passed first and the [hosted checks](requirements-checklist.md#p18-release-2026-12-27) passed. To undo it, redeploy the backend at `ad0d702`. The website can stay.

**Released 2026-12-27, 12:56 IST.** [Remarks about an order](understanding.md#p16-2026-12-27-remarks-about-an-order), news that no longer empties a cart, and quick reading of long repeated messages, commit `ad0d702`. Backend only: no migration, no setting change and no website change. The [hosted checks](requirements-checklist.md#p16-release-2026-12-27) passed. To undo it, redeploy the backend at `96150e8`. That version is safe with ordinary messages, but it still has both faults named here.

**Withdrawn 2026-12-27.** A first P16 release, commit `cfd4d22`, was live from 11:59 to 12:16 IST. During its hosted checks a [message that could hold up the server](understanding.md#p16-2026-12-27-remarks-about-an-order) was found, so the backend went back to `96150e8` until the correction had passed every test and CI. Do not redeploy `cfd4d22`.

**Released 2026-12-27, 09:17 IST.** Foods that do something to the body count as [warnings](requirements-checklist.md#p151-release-2026-12-27), commit `96150e8`. Backend only: no migration, no setting change and no website change. The hosted checks passed. To undo it, redeploy the backend at `34733c3`. The website can stay.

**Released 2026-12-27, morning.** [Everyday wordings and direct orders](understanding.md#everyday-wordings-and-direct-orders-p15), one group per attempt, waiting for a sleeping server, and stored photos, commit `34733c3`. Backend first, then the website, because the older backend refuses the new field for groups. No migration or setting change. The [hosted checks](requirements-checklist.md#p15-release-2026-12-27) passed except one allergy wording. To undo it, redeploy the website at `515a655` first, then the backend at `d9f6b13`.

**Released 2026-12-27, night.** Swaps by name, whole menus by default and [limits said in unusual ways](understanding.md#a-second-opinion-on-unusual-limits), commit `d9f6b13`. Backend only: no migration, no website change, no new dependency or setting. The [hosted checks](requirements-checklist.md#p142-release-2026-12-27) passed. To undo it, redeploy the backend at `515a655`.

**Released 2026-12-26, evening.** Easier sign-up and addresses, a smaller AI control, and answers about [kinds of food](understanding.md#kinds-of-food-and-help-with-the-order), commit `515a655`. Backend first, then the website. No migration or setting change. CI passed on `main` first, and the [hosted checks](requirements-checklist.md#p141-release-2026-12-26) passed on a phone and a desktop screen. To undo it, redeploy the previous website, then the backend at `7ccf5cf`. The new website cannot check a new address with the older backend, so the website goes first.

**Released 2026-12-26, later the same day.** Privacy, allergy, budget and search [corrections](understanding.md#food-search-and-limits), commit `7ccf5cf`. Backend only: no migration, no website change, no new dependency or setting. `AI_ENABLED` is true, `CF_QUOTA_MODE` is production, `GENIE_UNDERSTANDING` is true and `GENIE_RECOVERY` is false.

- CI passed on that commit on `main` before the deployment.
- Hosted checks in local mode passed: allergies in English, Hindi script and Hinglish, several allergens at once, budgets, open questions, cart changes, review, the eight MCP tools, the evaluation token and nine direct MCP searches. The same checks failed on the earlier release for "doodh", "300 tak" and "not under 300".
- Two check runs through the website lost their connection within about a second of each other. The server had not restarted and logged no error. Both runs passed when repeated.
- The usage ledger did not change and no model request was made.

If `7ccf5cf` also fails, fix forward or redeploy `a529595`. **That version is an emergency fallback, not a safe baseline:** it ignores allergies in Hindi script and several ways to state a budget. `GENIE_UNDERSTANDING=false` is no safer, because the older parser has the same gaps.

Keep `render.yaml` unchanged, because its template turns AI off and a sync could apply that to the live service. Change `GENIE_UNDERSTANDING` and `GENIE_RECOVERY` in the Render dashboard instead, one at a time.

P11-A local readiness preparation adds a mandatory [ledger cutover and unpaid
eligibility gate](p11-a-readiness.md). P11-C.2 advances the expected schema to
`0006` and prepares Cloudflare session self-service and production quotas.
The Render and deployment templates select Cloudflare production with AI disabled.
Follow the [Workers AI activation requirements](p11-c-workers-ai.md) and ledger
runbook before separately approved traffic. The current application requires
revision `0007`. P10 hosting,
data-rights, proxy, TLS and SSE gates still apply.

## P6

P6 permits source publication and bounded local developer testing. Before public deployment, verify supported regions, age restrictions including applications likely to be accessed by minors, paid-service requirements for EEA/UK/Swiss users, data rights and one shared usage ledger for every environment. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

## Public source gate

Sitanshu authorized a fresh public krishbattula4/twiggy-genie repository for P2-R. Keep work local until these checks pass.

1. Verify the active GitHub identity, target availability and existing branch, history and remotes. Preserve original work and real timestamps. Do not overwrite a conflicting repository or fabricate history.
2. Review redistribution rights. No affirmative grant was found in the supplied v1 README. Exclude all six originals, archives and all four P1 outputs, including the narrative report. Publish original code, schema references, hashes and acquisition steps only. Keep credentials, environment files other than blank examples, recordings, logs and generated artifacts local.
3. Run the README checks and review evidence and CI. Inspect the complete staged diff, including generated locks. Scan every indexed file for secrets and prohibited content. Resolve findings before commit. Keep scan output free of sensitive values.
4. Create the public repository only after local checks pass. Push main without force. Verify owner, visibility, default branch, HEAD and workflow results separately. Record the remote result in the handoff. If blocked, retain local work and report the exact failure.

## Later deployment gate

Source publication does not authorize a release. No infrastructure, paid service, billing or model traffic is approved. Future deployment needs separate owner approval, verified challenge rules, a zero-cost hosting plan, TLS, restricted database access, managed secrets, request limits, log redaction, recovery testing and migration rollback planning. Confirm evaluation access and data rights before transferring any catalog.

Proposed runtime is a single HTTPS origin with static assets, one ASGI worker and private PostgreSQL. Verify migrations, seed hashes, readiness, stream buffering, provider limits, backups and a rollback to the last compatible application version in an isolated environment first. Stop if cost or rights are uncertain.

## MCP ingress checks for a future Render review

P5 authorizes source publication only. Keep one worker, private PostgreSQL and zero additional spend. Before any later deployment verify current provider terms, capacity and catalog rights. Set MCP_ORIGIN to the single public HTTPS origin without a trailing slash. Preserve Host, Origin, Authorization, Accept, Content-Type and MCP headers to the exact /mcp path. Never forward bearer data elsewhere. Disable request and response logging, caching, redirects and proxy buffering on this route. Trust forwarding information only from a validated proxy. Recheck peer throttling behind the proxy, TLS, cold-start timeout budgets, schema readiness, both client negotiation paths and the complete simulated flow with synthetic data first.

## P10 audited preparation - 2026-12-22

Publication is authorized; resource creation, deployment, dataset transfer and billing remain manual gates. No hosted endpoint or account quotas were inspected. This is verified local preparation, not a claim of deployment or availability.

### Architecture and configuration

Vercel serves `frontend/dist` and rewrites `/api/*` to Render. Browser requests remain same-origin, so CORS middleware is unnecessary for this design. Do not enable wildcard CORS or direct browser SSE until separately implemented and tested. MCP clients connect directly to Render `/mcp`; Vercel must never proxy MCP. Replace the placeholder Render hostname before deployment. Vercel Git auto-deployment is disabled in `vercel.json`; Render uses `autoDeploy: false`. Root directory is repository root on Vercel and `backend` on Render. Both platforms must exclude private inputs: Render builds from Git only, and `.vercelignore` excludes local data, logs, backend, docs and environment files from CLI uploads. Do not upload the local repository as an archive.

Render: Python 3.11.8, hash-checked locked wheels, one Uvicorn worker, health path `/api/health`, no proxy headers or access logs, `AI_ENABLED=false`, no Gemini key. All sensitive settings use `sync: false`; use `.env.deploy.example` only as a blank reference. Never put credentials in VITE variables or connection URLs in chat/commands. Populate platform secret managers manually.

Neon: use PostgreSQL 17, minimum compute with scale-to-zero, no paid upgrade or payment method. Runtime may use the pooler hostname; migrations use the direct hostname. Set all POSTGRES variables and `PGSSLMODE=verify-full` (hostname and certificate verification with the locked Certifi CA bundle; an explicit PGSSLROOTCERT file can override it). Database credentials and JWT signing material stay in secret managers. `build_engine` now allows 15 seconds for connection establishment, retains three connections, no overflow and pre-ping. This accommodates a longer wake without guaranteeing success. DATABASE_URL support is unnecessary because the application already accepts separated connection fields. Neon pooling restrictions still require remote interoperability checks. [Pooling reference](https://neon.com/docs/connect/connection-pooling).

### Exact manual sequence after separate deployment approval

1. Confirm challenge hosting rules and written authorization to transfer the official catalog into the selected region/provider. Confirm Vercel Hobby eligibility. Select only Free services and verify dashboard spend restrictions; stop if any purchase/card/paid upgrade is required. Do not provision Render's expiring free Postgres.
2. Manually create Neon Free PostgreSQL 17, save a snapshot/branch within included allowances, and capture direct/pooler hostnames privately. Configure a restricted runtime role and a separate migration operator role. Disable unnecessary replicas/branches. Obtain secrets through the dashboard; never print them.
3. In a fresh operator shell, set POSTGRES_HOST to the direct hostname, POSTGRES_PORT=5432, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD privately, and PGSSLMODE=verify-full. These process variables must override local development defaults. Run:

```powershell
$env:PYTHONPATH = 'backend'
backend/.venv/Scripts/python.exe -m alembic -c backend/alembic.ini upgrade head
backend/.venv/Scripts/python.exe -m alembic -c backend/alembic.ini current
backend/.venv/Scripts/python.exe -m alembic -c backend/alembic.ini check
```

P12-G requires revision 0007 before the new backend can report ready. The additive migration creates only the customer session grant table and its owner index. Existing passwords, access tokens, consent, and the provider ledger need no backfill. For a separately authorized rollout the runtime role needs SELECT, INSERT, UPDATE and DELETE on customer_session_grants. A downgrade drops the table and ends renewal for those logins. Existing access tokens retain normal expiry and logout checks. No hosted migration or rollout is authorized by this source change. Follow P11-A and P11-C.2 before any permanent migration. Do not downgrade the existing development database or blindly downgrade live data. Stop on migration errors. Grant the runtime role only required schema/table/sequence privileges after migration; it must not create databases or migrate schemas. For the Cloudflare consent service, grant SELECT, INSERT and DELETE on the new session-consent table; Gemini eligibility and permanent ledger history retain their restricted permissions.

4. Catalog provisioning is a separate rights gate. Only after written transfer approval, with those same direct-host variables, run:

```powershell
backend/.venv/Scripts/python.exe -B scripts/verify_dataset.py
backend/.venv/Scripts/python.exe backend/seed.py
```

This verifies six local originals and imports catalog rows only, never intents. Expected catalog: 120 restaurants, 3,000 dishes, 7 allergen labels and 3,133 links. Verify these counts privately. Do not copy source files/reports into Git, Render or Vercel. If transfer rights are absent, stop with the schema empty: readiness alone does not certify catalog readiness. The existing synthetic fixture is restricted to disposable local test databases and cannot seed a hosted demo. A publishable synthetic production fixture would require separate implementation/verification, not a guard bypass.

5. Manually create Render Free from `render.yaml`, fill POSTGRES settings with runtime credentials/pooler host, PGSSLMODE=verify-full, a new JWT_SECRET generated privately with 48 random bytes encoded as hex, and MCP_ORIGIN equal to the exact Render HTTPS origin without slash/path. Leave AI disabled and GEMINI_API_KEY unset. Deploy only the approved commit manually. Verify `/api/health` and `/api/ready`, then catalog discovery. Do not enable AI on a second ledger: historical local P6/P8 accounting must remain permanent, and no future model traffic is authorized here.
6. Replace the placeholder destination in `vercel.json` with that Render origin. In Vercel select repository root, Vite, frontend/dist, the committed install/build commands, and public VITE_API_BASE=/api only. Confirm Git deployment is disabled before publishing source commits. Manually deploy only after release approval.
7. Warm Render with a GET to `/api/health` before sign-in. Cold startup is approximately a minute per Render documentation; ordinary 12-second REST writes must fail visibly and must not be automatically retried. The health indicator now allows 90 seconds. Test a first visit after genuine idle, not just a warm refresh. Backend `/api/ready` wakes Neon; do not poll it every few minutes.
8. Run the following against the approved HTTPS backend (creates two isolated evaluation identities and revokes tokens; it is not database-read-only):

```powershell
backend/.venv/Scripts/python.exe backend/remote_mcp_smoke.py --target-origin https://<actual-render-host> --confirm-remote-writes --cold-start-timeout 90
```

Inspect both negotiation modes, exactly eight tool schemas and missing-confirmation refusal. The `--full-order` option requires explicit simulated-order authorization and nonempty eligible catalog data; it now fails on empty matches and verifies PLACED/CANCELLED states and token revocation. Never use it as a scheduled monitor. Logs expose fixed error types only, not exception text or tokens.
9. Manually test authenticated order SSE through Vercel for incremental data/keepalives and reconnection (server stream has a 95-second transport bound), and Genie local-mode SSE with AI disabled. Confirm no caching, redirects, delayed chunk delivery or bearer logging. X-Accel-Buffering is advisory, not proof of Vercel behavior. Vercel documents a 120-second external-origin timeout and streaming semantics; remote acceptance is still required. [Limits](https://vercel.com/docs/limits), [streaming timeout](https://vercel.com/changelog/cdn-origin-timeout-increased-to-two-minutes).
10. Exercise separate-client throttling through Render and Vercel before opening evaluation access. Current `--no-proxy-headers` fails closed but can aggregate proxy peers into one bucket. Do not trust arbitrary X-Forwarded-For or set forwarded-allow-ips=* as a workaround. Provider-verified proxy ranges/header sanitization and a tested trust configuration are a release blocker; no header-trust weakening was introduced locally.
11. Save deployment IDs, migration revision, timing/error evidence and quota snapshots privately. Roll back applications to the prior compatible version if checks fail; restore a verified Neon snapshot into an isolated branch before considering schema rollback. Never use a database downgrade as a routine application rollback.

### Availability through January 31, 2027

There is no guaranteed free-tier uptime or SLA. Render Free sleeps after 15 minutes idle and may restart; it shares 750 instance-hours per workspace/month. January has 744 hours, leaving only six hours if one service is active all month, before other workspace consumption. Free Render Postgres expires after 30 days and cannot cover this window. [Render free limitations](https://render.com/docs/free).

Neon Free currently includes 100 CU-hours/project/month, 1 GB storage/project and 5 GB public transfer/project/month. Compute suspends at exhaustion; quotas and actual dashboard usage must be checked through January 31. At 0.25 CU, continuous January activity costs 186 CU-hours, above the allowance. Auto-scaling or extra compute can consume more. A five-minute probe may keep compute awake; a ten-minute probe does not necessarily do so. Four probes/day with five-minute idle tails cost roughly 2.6 CU-hours/month at minimum compute, excluding work, other clients, retries and wake overhead; this is a planning estimate, not a quota guarantee. [Neon Free plan](https://neon.com/docs/introduction/plans).

The GitHub workflow is now manual workflow_dispatch only, with a default-false approved input and PUBLIC_BACKEND_ORIGIN used only as the explicit destination. There is no schedule or push trigger. The prior invalid inline YAML was fixed with block scalars and tested. No monitoring has been enabled. Any later monitoring plan needs separate owner authorization; smokes create persistent evaluation identities and revoke sessions, so they are not database-read-only. No automatic full-smoke retry is included.

Check dashboards weekly and on January 31 for Render instance hours, Neon compute/storage/transfer and Vercel transfer/build quotas. Set provider alerts where included at no cost. If quotas approach exhaustion, reduce approved monitoring frequency, export a private backup within allowances, and notify the owner. Do not auto-upgrade or silently migrate to an unreviewed card-backed provider. No paid or card-backed contingency is approved. If January 31 continuous availability is mandatory, the free plan remains an unresolved acceptance risk.

Expired evaluation identities persist after logout. The handoff cleanup SQL was removed because it omitted profile_allergens, cart_items and other dependencies and could fail or delete inconsistent state. No cleanup query is authorized here. Before pruning: create a private backup, enumerate foreign keys at deployed revision, obtain retention approval, and implement/test one transactional cleanup that preserves all provider_attempts records. At four smokes/day, two identities/run means about 328 identities over 41 days before failures/retries; measure storage rather than assuming cleanup is unnecessary.

### Local audit evidence

Full local backend suite: 171 passed in 120.77 s before the final CA-path correction; focused final deployment/TLS tests: 7 passed in 0.56 s. Ruff, pip check, config validation, Alembic 0003/no drift, six source/four report hashes, frontend typecheck/lint/build and 10 browser tests (31.1 s) passed. Local synthetic remote-smoke driver negotiated both protocols, discovered eight tools and verified fail-closed placement plus PLACED/CANCELLED lifecycle (1,078 / 859 ms). Installed libpq 16 rejected the proposed system-CA configuration; corrected to the locked Certifi bundle with a focused regression. No new dependency installation was needed; existing locks unchanged. Prior unchanged Compose/dependency-install evidence was reused. No deployed Render/Vercel/Neon service, hosted SSE, cold-start duration, proxy isolation or January uptime has been measured. P9 remains excluded from publication. P8 is finalized separately with its HTTP 503 retained and 17 lifetime attempts remaining; no new Gemini requests were made in P10.

## P12-I tracking and MCP routing, 2026-12-24

Hosted finding: after a browser connection drops, Vercel can keep its connection to Render open for about 90 to 95 seconds. Render still counts that stream, so two quick drops used both of a customer's slots and the next request got 429. The old page then stopped tracking. The change is [described in the API contract](api-contracts.md#p7-order-status-stream). It is implemented and tested locally and is not deployed. Deploy backend and frontend from the same commit. If one is briefly older, tracking still works but a refused page may wait longer.

MCP clients use `https://twiggy-genie-api-3bm4.onrender.com/mcp`. Hosted acceptance confirmed that an unauthenticated request gets 401 and an authenticated one initializes and lists all eight tools. The Vercel address returns 405 for `/mcp` because no rewrite exists, and `scripts/validate_deploy_config.py` rejects one. This stays unchanged. A rewrite would pass bearer tokens through a second provider and make every client share Vercel's addresses in the per-peer limit. It has not been tested. Reconsider only if the organizer requires MCP on the website address.

After the next approved deployment, repeat on hosted: a delivery on a phone-sized page with at least two forced connection drops, one session renewal, two tabs, and the eight MCP tools.
