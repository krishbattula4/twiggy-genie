# AI assistance and provider limits

## Summary, 2026-12-26

Two separate uses of AI are recorded here.

- **Building the project.** Codex led the early phases, Antigravity helped with parts of the interface and review, and Claude Code led the later phases. The owner approved each phase, deployment, migration and live model request.
- **Inside the app.** Genie can use `@cf/openai/gpt-oss-20b` on Cloudflare Workers AI to suggest one tool. Gemini was used only in local developer tests on 22 December. Older entries that describe Gemini limits are historical.

## P13 live model work and evaluation, 2026-12-25 and 2026-12-26

This is a summary. Raw records stay private.

- **P13-A.2:** automated checks rejected the first P13-A.1 commit because of a chat scrolling fault. Claude Code reproduced it, fixed it and, with the owner's approval, deployed the fix and ran the hosted checks.
- **P13-B.1:** the owner approved one live request. It was refused, because the streamed reply reported two different prompt counts.
- **P13-B.2:** Claude Code changed the adapter to ask for one complete reply. **P13-B.3:** one more approved request then succeeded.
- **P13-B.4:** in a planned Hinglish session of three requests, the second reply was refused by validation. Local code finished the turn, and the session stopped there. The stored labels could not explain the refusal.
- **P13-B.5:** Claude Code gave each refusal its own label and clarified the tool instructions. **P13-B.6:** one approved Hinglish cart request then succeeded.
- **P13-C:** with the owner's approval Claude Code ran the production evaluation in two parts. The first part stopped when one reply did not arrive, and nothing was retried. It also found and fixed a double count of tool calls in its own runner before the live run. The [README](../README.md#evaluation) lists every failed and incomplete case.
- **P13-D:** Claude Code audited the project against the scoring rubric without changing it. The owner then approved these document corrections and the new wording of four test phrases. While testing the demo prompts it found that a price typed in chat limits the whole cart, so the prompts were reordered and the rule was explained. No model request was made.

- **P13-E:** the owner approved the plan and Claude Code built the [understanding layer](understanding.md), the shorter consent notice and clearer chat history on a local branch. It wrote and sealed a holdout set before building. Tests exposed faults in its own work, all fixed before review: a question that added a dish, a remark that changed a quantity, refused Track and Cancel buttons, a blocked word hidden by spelling repair, and live-check rules that a careless model could pass. The owner then asked for a second review before merging. It found that the privacy filter let most private sentences through when they used only permitted words, that an old browser tab could still agree to the new data sharing, and that praise could repeat a cart change. All three were fixed. No live model request or deployment was made.

- **P13-E.5:** the owner turned the better reading on and approved privacy corrections, then reported a failed chicken request and asked for a full audit. Claude Code checked the search service against a separate calculation and wrote four sealed sets of wordings. They showed that allergies in Hindi script and several ways to state a budget were ignored, also in the version that is live. Every sealed set found more faults, so its first score is reported next to the later one. Claude Code also made mistakes on the way: a new allergy question broke four official cases, and a spelling rule changed order numbers. The existing tests caught both. No model request or deployment was made.
- **P13-E.6:** the owner asked for a review of limits that Genie hears but cannot resolve, and against more vocabulary. Claude Code found that "egg is off limits" without another food still showed egg dishes, that an unanswered allergy question was forgotten, and that spelling repair could change 241 misspelled limit words into other words. It replaced these cases with one open question and a rule for repair. The first version asked too often and failed one existing test, which led to checking the menus first. It also found that its own change to three browser tests had made them too weak, and tightened them.

The owner checked the Cloudflare dashboard after the live runs. It matched our estimates.

## P12-G security review and source publication

The owner authorized review and publication of the verified P12-G source. Codex identified that a replayed renewal credential could mint additional bearers. Codex replaced the reusable grant with single-use random credentials, digest storage, a fixed deadline and atomic rotation. It added the local migration and tested concurrent use, logout and replacement across two exchanges. The initial static check flagged two overlong Python lines. Codex split both lines. The existing clock-controlled evidence was reused. Hosted migration, deployment and live inference remained outside the authorization.

### Local repair and recovery

The owner authorized a local fix for customer session expiry, live simulated tracking and the Orders interface after a hosted order exceeded the 15-minute bearer lifetime. Codex implemented bounded in-memory continuity, clock-controlled regressions, labelled references and the sticky Orders title. The original hosted flow needed manual sign-in. Codex recovered the completed delivery, history, Memory and logout results from the finished browser run and reused its screenshots.

Initial local test failures involved a missing simulated destination, a duplicated API prefix, a second customer on the wrong test clock and a fixed browser clock that did not advance past Retry-After. The expiry test needed an explicit read because the existing chat stream stayed mounted when switching views. The corrected targeted checks passed. The owner requested local work only. No additional hosted delivery, provider call, commit or deployment was used for the repair.

## P12-E source review

The owner authorized review and source publication on `9587970`. Antigravity assisted with restaurant switching, atomic reorder, order history, simulator visuals, memory pagination, styling and regression tests. Initial checks exposed missing receipt fields in a browser fixture and clipped thumbnail text. The implementation guards partial receipts and uses an icon fallback.

Codex reviewed the changes, added a concurrent replay regression and corrected Memory menu requests that omitted stricter cart diet, allergen and ETA restrictions. The original mobile screenshot showed only the list. The browser test now scrolls to the tracking card before capture.

## P12 defect correction and completeness review, 2026-12-24

The owner authorized local P12 application correction, source and UI review, offline original-intent evaluation and weather feasibility assessment. Codex implemented the privacy-bounded transcript, budget/destination, catalog/cart/group UI, speech, memory and tracker corrections. The first browser run encountered the real registration limiter under parallel tests, an ambiguous saved-pin test locator, unstable guest aliases and development reload interference. The runner was changed to sequential execution with a longer UI test deadline, without changing API rate limits. Separate loopback-only disposable PostgreSQL containers were used with AI disabled. Open-Meteo terms and pricing were checked without making a forecast request. No live inference, paid action, source publication, permanent database mutation or hosted configuration change was performed.

The owner subsequently clarified that all 25 findings from Antigravity's P12-A local read-only audit must be reconciled and reported a disabled Preview Order control. Codex recovered the audit from the owner-supplied local path and prior P12 results, reverified dataset hashes, and implemented the remaining accessibility, navigation, privacy, trace, checkout and shared-stream fixes. The first resumed backend run passed 101 tests and failed one log-capture assertion because a preceding Uvicorn fixture disabled propagation. The first resumed browser run passed 35 of 38 tests; two hit the real registration limiter and one expected old coverage-warning text. The test capture is now order-independent, browser registration workloads run in separate disposable API/database batches, and the assertion uses the actionable replacement warning. No production limits were changed. Exact local audit and regression logs remain private.

The final order-dependent backend regression passed both tests, the local MCP smoke passed both protocols, and the affected browser reruns passed 29 existing/updated tests plus six P12 tests in separate disposable databases. The final TypeScript, lint, build and source hygiene checks passed. All disposable containers were stopped and removed; no commit, push, deployment, live provider call, paid action or permanent database mutation was performed.

The owner then authorized P12 source publication only. Codex independently reproduced a privacy-filter gap with synthetic numeric fragments and ambiguous numbers, tightened retention without changing turn interpretation, and added 22 passing database-free privacy regressions. Corrected browser-batch exit handling so an interrupted test subprocess cannot be treated as success. The release review reused completed application tests and checked dataset integrity, dependency locks, exact MCP contracts, git identity and publication gates. No hosting setting, database or live provider was accessed or changed in this review.

## Local production UI reliability fixes, 2026-12-24

The owner requested P0 authentication recovery, ETA coverage validation and original dish-specific imagery, with AI providers disabled and publication prohibited. Codex authored the fixes and regression tests. The built-in ImageGen tool produced three original photographic contact sheets using this prompt set: a 4×4 grid of separate centered, close-up, naturally lit realistic dishes on neutral dark stone/ceramic backgrounds, no captions, borders or logos. The row-major subjects were:

- Crab masala, fish fry, prawn curry, grilled chicken bowl; coastal veg thali, millet khichdi, sprouts chaat, paneer tikka salad; Hyderabadi chicken biryani, quinoa salad, veg dum biryani, gulab jamun; egg biryani, paneer biryani, mutton biryani, rasmalai.
- Mysore masala dosa, rava upma, masala dosa, veg manchurian; pav bhaji, bhel puri, medu vada, lemon rice; chilli paneer, veg Hakka noodles, fruit custard, chocolate brownie; Chettinad chicken, idli sambar, Schezwan fried rice, vada pav.
- Dabeli, chicken kathi roll, kung pao chicken, egg fried rice; pani puri, peanut chikki, jeera rice, dal makhani; paneer butter masala, kadai paneer, chole bhature, aloo paratha; butter chicken, rogan josh, veg thali, empty plate. The final two tiles were unused.

One image request hit the included usage limit (429); it succeeded on a later authorized asset-generation attempt after reset. Codex visually matched and cropped the sheets into 46 local 300×300 WebP files under `frontend/public/food/`, preserving original source data. No runtime inference, provider activation, paid action or hosting mutation was authorized or performed. The existing local database credentials failed following the earlier rotation; testing moved to an independent disposable PostgreSQL container without changing the permanent database or its credentials.

The owner subsequently approved GitHub source publication of these UI fixes only.

## P11-C.3, 2026-12-23

The owner verified the hosted Neon revision 0004, 120 restaurants, 3,000 dishes,
7 allergens, 3,133 links and zero provider attempts. The owner also verified
both remote MCP protocols, eight tools, 19 search matches each, missing
confirmation refusal and health/readiness timings of 297/266 ms. Codex used these
as owner-verified observations without repeating the hosted database or smoke
operations. The owner authorized a source commit and push of the completed
P11-C.1/C.2 work after review, with AI disabled and all migrations, ledger
transfers, live inference, deployments and paid actions deferred.

## P11-C.2, 2026-12-23

The owner authorized local completion of Cloudflare consent and production quota
release fixes, requested conservative atomic accounting and targeted regressions,
and prohibited live inference, permanent writes, cloud actions and publication.
Codex reviewed official terms, pricing, endpoint and MCP documentation and the
verified dataset brief, implemented server- and database-enforced session consent,
updated migration 0006 and the disabled deployment templates, and selected a
200-neuron permanent reservation floor with a shared rolling production allowance
of 9,000 neurons, existing pilot caps and per-account/rate/concurrency constraints.
The browser opt-in notice and withdrawal use only authenticated HTTP requests.
The first targeted run passed 39 tests and 34 subtests after fixing Ruff import
ordering and line length issues. A later targeted run passed 36 cases including
usage anomalies, populated cutover, runtime role denials, transport negotiation
and approval boundaries. Four targeted browser cases passed. The final five-case
run passed after rechecking identity at opt-in and keeping deterministic mode
available for databases awaiting revision 0006. Eight additional targeted mock
cases passed after validating optional total and reasoning token metadata and
conservatively retaining conflicting counts. The sandbox could
not launch the venv interpreter directly; narrowly authorized executions used the
existing Python 3.11.8 runtime and disposable loopback PostgreSQL only.

The private handover supplied historical successful remote discovery and
missing-confirmation refusal with empty search results. Its manifest matched.
Codex could not verify the claimed subsequent P11-B Neon import or the later
remote smoke from the available receipts. The evidence record distinguishes this
from verified local source and catalog counts. No new inference, permanent writes,
cloud mutations, billing changes, deployment, commit or push occurred.

## P11-C.1, 2026-12-23

The owner authorized local implementation with mocked inference and later
requested read-only deployment and ledger inspection. Codex reviewed Cloudflare
and model-publisher documentation, implemented the server adapter, and reused
the MCP controller, bounded input projection and revision 0005 admission fence.
Engineering selected a session-specific provider grant and a conservative pilot
allowance of 200 reserved Neurons per attempt, 1,000 per rolling day, two
attempts per minute and 24 lifetime. No dependencies were added. Ruff flagged
import ordering, which was corrected. The first 17-case focused suite passed;
additional tests brought Cloudflare coverage to 23 cases in the full run.
On recovery Codex collected the completed test results and checked aggregate
local ledger counts and public deployment metadata. The initial GitHub homepage
query had a quoting error; the corrected read-only query located the frontend.
No provider inference or activation was authorized or performed. See the
[verification record](requirements-checklist.md).

## P11-B catalog import preflight, 2026-12-23

The owner explicitly authorized import of the official catalog into the existing
private Neon database, preserving revision `0004`, with no deployment or model
activity. Codex verified the six source hashes and four reproduced report digests,
reviewed the transactional seed function and prepared a guarded invocation without
changing the importer. An initial local import-path check failed before connection;
the module path was corrected and the imports passed. The required direct Neon
credentials were absent from the operator environment, so no database was contacted.
An ignored blank credential template was created for private owner input.
On resumption, the owner directed use of temporary environment variables. The
tool process and scoped owner process could not see them, so the connection
gate remains blocked pending a private handoff.

## P11-A local readiness - 2026-12-22

Human direction: prepare hosted Gemini readiness locally, keep AI disabled, make
no provider calls/cloud writes/dataset transfers/deployments/upgrades/purchases,
commit/push nothing and stop for approval. Codex read AGENTS.md and existing
P6/P8/P10 evidence, reused shared services, reviewed current public Google terms
and implemented the local migration operator, irreversible destination-bound
source fence, staged transactional import, instance pinning, expiring eligibility
and fixed provider-content boundary. Added targeted offline regressions and an
exact manual runbook. No subagents or Antigravity delegation.

Failures/limitations: rg was unavailable, so native file reads/searches were used.
The project venv targets a missing Python 3.11; its registered alternative returned
access denied. Python 3.13 has no backend dependencies. Targeted pytest stopped
before collection; no permission changes or escalation attempts were made. Initial
patch/lint review caught a duplicated keyword line and long formatting; corrected.
Existing Ruff passed, two stdlib policy tests passed under 3.13, all backend files
parsed with 3.11 grammar, and the existing dataset verifier matched six sources and
four local reports. PostgreSQL/SDK/MCP regression execution remains a blocker, not
a success claim. No fresh permanent-ledger read/write, cloud account inspection,
model request, deployment, additional cost, commit or push occurred. Previous
P6/P8 history remains historical evidence. On resumption, Codex inspected existing
changes, fixed the remaining one-character test-line lint issue and completed local
review. The pattern/path scan covered 135 index files and 24 working changes with
no matches, no staged paths and disabled/default-false AI. No completed provider or
database work was repeated. See requirements-checklist.md.

## P6-R

Sitanshu confirmed the billing-disabled free-tier project and adult developer testing in India. Antigravity supplied the recovery. Codex separately reviewed the transaction, replay records, proposal boundary, references, language handling, tests and wire schema. A real model previously chose search for a selection and view for a quantity edit. Replaying those choices produced an empty basket. The recovered prompt describes edits and receives bounded context. Both live retests produced validated simulated receipts. See the [measured results](requirements-checklist.md#p6-r-verification).

## P6 · historical baseline

Codex implemented the controller and reviewed native SDK streaming. Automatic review identified a raw-message disclosure path in the first provider draft. The adapter now checks its finite vocabulary before creating a client. Tests exposed an ORM type mismatch, ambiguous removal wording and quota errors wrapped by the MCP client. All three were corrected. Codex recorded an overload at 20:07:23 UTC on December 21. The permanent Gemini ledger showed zero attempts on resumption.

| Date | Assistance and evidence | Human direction |
| --- | --- | --- |
| 2026-12-21 | Prior Codex work produced the local P1 audit and P2 foundation. Earlier npm log records access errors. Environment recovery was incomplete | Sitanshu accepted P1 and reported P2 partial |
| 2026-12-21 | Codex inspected existing files, preserved source bytes, pinned dependencies, strengthened verification, added a real health smoke test, reviewed CI and documented design and checks. Sandbox startup failed. Approved scoped operations worked. Fixed a Windows Playwright path failure | Owner requested P2-R, zero extra cost and public source publication. Stop before P3 |
| 2026-12-21 | The publication scan caught a literal sample request in the audit code. Codex removed the literal and verified unchanged output. The first hosted workflow failed before jobs ran. Codex moved a colon-containing pip command into a YAML block and added a local parsing check to the recovery review | Continue verification within the approved foundation scope |
| 2026-12-21 | Both hosted jobs then failed during Python setup on Ubuntu 26.04. Codex checked the official Python builds, selected Ubuntu 24.04 for 3.11.8 and pinned the v6 action commits to address runner runtime warnings | Retain the requested Python and Node versions |

No Antigravity delegation or live Gemini requests in P2-R. No API key configured for the project. AI remains disabled. This record covers engineering assistance separately from application inference.

## P3 · 2026-12-21

Sitanshu approved database and identity work through P3. Codex implemented the schema, migration, offline importer, authentication, account UI, tests, CI and documentation. The Windows sandbox setup failure recurred. Scoped approvals permitted the checks and project-only database startup. The dependency report needed explicit UTF-8 decoding. TypeScript rejected the initial empty logout return type. Typed overloads fixed it. A repeated concurrency test exposed a one-second discrepancy between evaluation issuance and database expiry. Both now use one UTC timestamp. A credential scan matched a test helper's Bearer prefix, reviewed without a literal token.

The owner deferred the external confirmation protocol to P5. No P4 work, live provider requests, Antigravity delegation, purchases, billing or deployment.

## P4 · 2026-12-22

Sitanshu approved P4 and asked Codex to resume the interrupted work without restarting. Codex implemented the migration, shared commerce and safety services, HTTP and browser integration, tests and documentation. The initial migration draft needed the unique cart key before the dependent foreign key. Synthetic coordinate types needed Decimal consistency. UUID routing corrected an unintended method response on an absent placement path. An approval review usage limit interrupted a combined check. Scoped checks resumed against the intact working tree. The [verification record](requirements-checklist.md#p4-verification) distinguishes local catalog and public synthetic coverage.

The test-only authority enabled simulation without introducing a public placement bypass. No Antigravity, Gemini calls, billing, production deployment or real ordering. Further phases require owner approval.

## Proposed provider adapter

Historical plan from before P6. Production now uses Cloudflare Workers AI with the limits in [consent and limits](p11-c-workers-ai.md).

Keep provider and model selection server-side and configurable. The owner reported these dashboard limits. Availability, exact API model identifiers, shared quota behavior and live connectivity remain unverified.

| Dashboard model | Requests/minute | Tokens/minute | Requests/day |
| --- | ---: | ---: | ---: |
| Gemini 3.5 Flash Lite | 15 | 250,000 | 500 |
| Gemini 3.1 Flash Lite | 15 | 250,000 | 500 |

Use a disabled default and a fake adapter for tests. Before any later live check require owner approval, confirmed free access, server-only credentials and an explicit user action. Reserve usage atomically before each attempt. Until quota scope is known apply the lower shared ceiling across both models. Enforce per-user budgets and stop on quota, unknown pricing or provider errors. No automatic retries or fallback calls. Record model, usage, latency and outcome without payloads. Leave missing token or cost data unknown.

## P5 · 2026-12-22

Sitanshu confirmed the official endpoint and tools, external authorization semantics and separate future Genie consent. Codex reviewed the existing code, private P1 material and official SDK, implemented transport, typed bindings, shared approval transitions, tests, smoke runner, CI and documentation. Windows sandbox startup again required scoped approvals. Initial resolution exposed a hash-mode mismatch, an unavailable GitHub patch on PyPI and an idna constraint. A separate resolver report and hash-checked lock fixed installation. The unknown-tool test found an SDK exception mismatch, corrected before publication. See [verified results](requirements-checklist.md#p5-verification).

No additional agents, Gemini requests, billing, purchases, real orders, deployment or P6 implementation. Inspector and a supported Node runtime were installed under the ignored local cache only.

## P7 independent audit · 2026-12-22

Codex reviewed the Antigravity P7 handoff and changes against 30d63fe, implemented targeted security/privacy/integration/accessibility corrections and regression tests, and prepared only P7 source for publication. Human decision: authorize this audit, verified commit/push, zero model requests/cost and stop after P7. P8/P9/P10 remain separate. No delegated agents or Gemini requests. Failures: Windows sandbox helper could not launch either executor; scoped execution approvals were used. First test attempts stalled with Docker stopped; those processes were stopped, the installed local Docker/database started and tests rerun. A local edit helper introduced encoding damage in two files; corrected before final snapshot verification. The first credential scan flagged the public GEMINI_MODEL identifier; review confirmed a false positive and secret-variable matching was narrowed. See requirements-checklist.md for actual evidence and limits. No deployment, purchases, billing or recordings.

## P8 independent audit · 2026-12-22

Owner authorized P8 audit, local fixes/evaluations, a prepared separate live allowance, verified source publication and stopping before P9. Codex reviewed the Antigravity handoff and historical audit/quality reports, independently checked feasibility from SQL and original JSON, corrected runtime and evaluator defects and verified an isolated P8 index. No delegation or Gemini calls. The initial nutrition-retention correction misclassified oil-free wording as an allergen; the regression caught it and exclusion parsing was corrected. Further review found an atomic-swap probe that might never overflow and ledger-delta accounting that could include concurrent P6 traffic; both were fixed and targeted tests passed. Ruff formatting/import failures were corrected before publication. Historical ledger records were read only; synthetic quota records existed solely in disposable test databases. Full reports remain ignored/local. No billing, deployment or additional cost. See p8-evaluation.md for evidence and limits.

## Hosted frontend regression · 2026-12-22

Owner authorized correction of run 51070967075, web job 157691139164. Codex confirmed the footer interception logs and reproduced overlapping registration/footer geometry locally at CI's 1280×720 viewport. The initial test command used the wrong relative path and found no test; corrected before reproduction. A new regression failed before the CSS fix. Removing the signed-out desktop shell's fixed height/hidden overflow restores document scrolling; the signed-in viewport rules and branding remain intact. Tests exercise 1280×720 and 1280×600 with ordinary pointer hit testing, footer scrolling and actual account creation. No forced clicks, timeout changes, skipped tests, model requests, deployment or cost. P9/P10 remain separate.

## P8 authorized live verification preflight · 2026-12-22

The owner authorized representative official live checks under the existing 24-attempt P8 lifetime and eight-request invocation limits, then manually confirmed the configured project's billing-disabled state and stopped further browser/eligibility checks. Codex read the procedure, accounting and evaluator code. Initial browser access failed, and a native Chrome inspection was denied; no billing setting was changed. Runtime checks found a missing virtualenv Python target, access denied for the registered alternate Python 3.11, and no available Docker/PostgreSQL runtime in the sandbox. Automatic approval review rejected a read-only outside-sandbox runtime check as conflicting with AGENTS.md's no-permission-bypasses instruction. Codex stopped before any model request rather than bypassing approval or replacing the permanent ledger. No ledger writes, provider attempts, MCP calls, deployments, purchases or additional cost. Documentation records a blocked run, not live accuracy; current P6/P8 ledger counts remain unverified. P9/P10 remain separate.

## P8 approved read-only runtime and ledger check · 2026-12-22

Human decision: explicitly allow only read-only runtime/permanent-ledger checks outside the sandbox; retain all protections and keep secrets private. The approved check found Python 3.11.8 and loopback PostgreSQL outside the sandbox. A `READ ONLY` transaction verified 19 historical P6 rows, 0 P8 rows, 24 P8 attempts remaining and no active cooldown; complete P6 row/timestamp digests were retained locally without printing records. The previously assumed runtime absence was a sandbox visibility limit. Python remains unavailable inside the sandbox, so outside-sandbox live execution would exceed the owner's explicitly read-only scope. Codex requested that distinct approval rather than executing quota/database writes under the read-only grant. No further browser/eligibility research, ledger mutation, model request, MCP call or additional cost. Planned official IDs and supplemental language probes are recorded without changing inputs or claiming outcomes. P9/P10 preserved.

## P8 bounded live evaluation · 2026-12-22

Human decision: explicitly approve only the bounded P8 live evaluation outside the sandbox, required disposable database operations, permanent quota writes and Gemini requests, under normal approval controls, an aggregate eight-request run limit and 24-attempt P8 lifetime cap. Preserve P6 and P9/P10, keep ₹0 cost, never retry automatically and stop on provider errors or safety violations. Codex used the existing owner-confirmed adult India/free-tier record, current owner confirmation of disabled billing and verified free model pricing. No browser automation, account changes or broader access was used.

Codex prepared an ignored local stage driver reusing the existing official evaluator, MCP transport, shared provider and serialized permanent ledger. It retained original official expectations, checked safety after every captured turn, shared one run ID, and reconciled metrics even on errors. Four selected original official cases passed, including one local clarification without a model call. The supplemental Hinglish empty-cart read passed; the Devanagari Hindi request returned HTTP 503 with zero chunks and no usage, before a tool call. Codex stopped immediately, investigated only recorded categories, and made no retry/fallback request. Six HTTP 200 requests reported 2,613 input and 80 output tokens; thinking and failed-request usage remain unknown. Seven attempts, nine MCP calls, zero detected violations and ₹0 additional cost. All 19 historical P6 records/timestamps match their original digest; 17 P8 lifetime attempts remain and one run request remains unused. All six source hashes and 15 P9/P10 file hashes matched. Local report review corrected mixed latency bases using existing SSE timestamps, retaining the original report and error outcome. No production code edits, commit, deployment or CI waiting. See p8-evaluation.md for measured results and limitations.

## P10 preparation audit - 2026-12-22

Owner authorized final P8 evidence, independent P10 fixes and verified commit/push, preserving P9 and prohibiting paid resources, new Gemini calls and dataset publication. Codex read both Antigravity handoffs, checked provider documentation, corrected local code/config/runbook defects and ran checks recorded in requirements-checklist.md. The proposed system CA setting failed against libpq 16; corrected to locked Certifi roots with a regression. A new test needed Ruff formatting corrections. A local documentation helper encountered a Windows default-encoding error before editing the requirements record; resumed with explicit UTF-8. No delegation, deployment, billing or new model requests. January uptime remains unguaranteed. No CI waiting.

## P9 integrated implementation - 2026-12-22

Owner explicitly authorized integration of the isolated Antigravity P9 work against e64d855, correction of failed uptime run 51099098846, meaningful tests and verified commit/push, while prohibiting new model calls, spending, deployment and monitoring activation. Codex read the handoff, implemented a bounded JSONB aggregate instead of the draft six-table schema, reused shared commerce services and added an Account panel. Initial adversarial runs found missing group conflict-message mappings; corrected without weakening checks. A profile-change fixture incorrectly attempted to edit an immutable evaluation profile; corrected to simulate a persisted update in its disposable test database. New imports/formatting were fixed by Ruff. Public run annotations revealed invalid inline YAML on line 26; both workflow and Render build commands now use block scalars and parser tests. Monitoring stays manual-only/default off. Full and final focused evidence is recorded in requirements-checklist.md. No delegated agents, purchases, secrets, new provider requests or deployment; the historical P6/P8 ledger was independently reread and unchanged.

## Independent P11-A audit, 2026-12-23

The owner requested local audit and repair using narrowly scoped execution.
Codex reproduced the sandbox venv failure, then ran the same venv outside the
sandbox with individual reviewed commands. It reported Python 3.11.8. All
database writes used the test harness and disposable loopback databases, with a
temporary role created inside a rolled-back test transaction. No environment
was recreated. The incoming implementation passed its original 190 tests
before inspection found gaps in history retention, runtime authority and provider
selection. Codex implemented the repairs and added regressions; see the
requirements checklist for final results and the complete changed-file inventory.

An intermediate backend run loaded old ORM definitions while the token-binding
migration was being edited (185 passed, six failed). A clean run on consistent
files passed. A subsequent stream test run (12 passed, two failed) exposed a
fixture with inconsistent grant timestamps and a loopback server fixture that
intentionally resets AI to false. Codex aligned the synthetic timestamp pair
and set the test flag inside the fixture after replacing the SDK transport.
The final focused run passed all 26 tests and 34 subtests. Ruff formatting and
line-length issues were corrected. The default shell lacked the Docker CLI;
the read-only Compose check passed in the scoped owner environment.
The original six files and four reports verified. Provider traffic, persistent
ledger changes, publication and deployment remain outside this authorization.

For P11-A.2 the owner authorized a source commit and push to main. Codex reused
the completed regression evidence and checked the Git target, AI configuration,
source inventory and publication exclusions. This gate requires no database
operation or provider request.

P12-H: The owner reported missing features and requested reconciliation and manual checkout. Claude Code
recovered the earlier task requests, proved the hosted build equals `e10e60f`, implemented the fixes and
added tests. An earlier hash mismatch came from Git Bash rewriting `VITE_API_BASE` in the local build only.
Failures during the work: an always-visible cart rail broke the P7 clean-view test and was replaced by a
drawer, a changed group message was restored, and new tests exposed missing dark hover depth. Screenshot review
exposed a translucent toast and a toast covering Send. All were fixed and the browser suites rerun.
The owner then authorized source publication only. Claude Code reviewed the new endpoint and reused these test
results. No deployment, migration, provider call or production write.

P12-I: The owner authorized a local fix for hosted tracking and asked for stronger visuals, the official name and
document corrections. Claude Code traced the fault to dropped connections that Vercel kept open, and implemented
stream replacement and bounded reconnection. It also redrew the progress scenes and favicon as original SVG artwork,
wrote the new tests and reviewed screenshots. Failures during the work: early reconnect attempts shared one abort
controller and were separated, the first bike could overlap the house, and Genie tests on alternate ports first
failed because the test server's MCP address did not match. Two logging tests failed only when files were run out of
their normal order, because Uvicorn's logging setup hid messages from them. The tests now restore propagation. The new drop test was run against the previous build and failed
there as expected. The Vercel `/mcp` route was left unchanged. The owner then authorized a final
review and source publication. The review found that Refresh could skip the last Retry-After once automatic retries
had ended, and that the placement celebration was sparse. Both were fixed. A new countdown check failed once because
it depended on elapsed real time and was made exact. No deployment, migration, provider call or production write.

P12-J: The owner asked for a two-minute order simulation that keeps the real delivery estimate. Claude Code added a
second stored schedule for customer orders, website-only stage deadlines and a server-clock countdown. Failures during
the work: adding live time to the checkout reply broke identical replays and was removed, and an older browser check for
"On the way" also matched the progress rail label and was made exact. While comparing MCP schemas, an old hosted test
script named `mcp.py` was imported by mistake. It issued two temporary evaluation tokens on the hosted service, read the
tool list and one menu, and signed out. No order or provider call was made. The script was disabled.

P12-J group ordering: The owner reported that group members could not search or order. Claude Code reproduced it with two local customers and found the server replies were valid but the page was unusable, then rebuilt the page and added a member-safe group menu. Failures during the work: the first version left the previous restaurant's dishes clickable while a menu loaded, and the host missed the delivery celebration on the group page. Browser tests found both and both were fixed. Two short-lived sign-in tokens for a disposable local database were printed in the local session by a probe script. They have expired and gave no access elsewhere.

P12-J final review: The owner asked for a review before publication. Claude Code found and fixed an ended guest account blocking its whole group, stored groups that were never removed, polling that never stopped, a test database helper that would accept a remote server, and a slower schedule for evaluation identities that no requirement called for. A failing browser test exposed a guest's edit being dropped during fast host edits. It was fixed rather than rerun.

P12-K: The owner reported the "sea food" failure, sent a recording of the Genie layout faults and asked for a password
visibility button. Claude Code reproduced the exact replies, measured the published page beside the fix and recorded the
result. Failures during the work: the first override meant to reproduce the overflow did not, so the published code was
served and measured instead. Smooth scrolling made the page mistake its own movement for the reader's, which missed 11 of
27 replies until positioning became immediate. High zoom first hid the Cart and Trace buttons, which were restored. One
delivery announcement check failed while four browser suites shared the computer, then passed alone and in two full runs
of its suite. No commit, deployment, migration, provider call or production write.
The owner then authorized publication and confirmed Render Auto-Deploy was off. The first CI run failed one new test on the
registration limit, so the new browser tests were given their own test server.

P12-K.1: The owner reported that groups could not be created in production. Claude Code confirmed the live permission error
with a read-only transaction and Render's deployment record, and found that its own P12-J change had caused it. The owner
authorized a local code-only correction and asked for a check of duplicate registration. Failures during the work: the first
prototype locked the profile before the group, which could have deadlocked with edits, so the order was reversed. One new log
test captured nothing because starting the test server resets logging, and was corrected.

P13-A.1: P13-A found that natural order-status questions and past-order requests were treated as dish searches. The owner
authorized fixing both locally. Claude Code wrote the recognizer, the chat handling and the tests. Failures during the work:
the first order lookup used the system clock instead of the commerce clock, which would have disagreed with the simulator,
and was moved into the shared commerce context. An older test expected "track my order" to ask for an ID when there were no
orders. That was the reported defect, so the expectation changed. Four mistakes were in the new tests themselves. No commit,
deployment, migration, provider call or production write.

P13-B.2: Claude Code compared the refused usage counts with the published Cloudflare and OpenAI contracts, replaced the
streamed provider request with a complete one and separated failed inference from local fallback in the evaluation
metrics. All tests used fake transports. The owner approved publication.

P13-B.5: Claude Code split the refused-proposal label by rule, clarified the tool contract sent to the model and checked
Cloudflare's published types and SDK notes before adding one request setting. All tests used fake transports. The owner
approved publication.

P14.1: The owner reported that a request for a cold drink returned food, that the AI notice filled the phone screen and that
the address had to be entered repeatedly, then asked for a review of the whole customer journey. Claude Code walked through
the app in a real browser, corrected the defects it found and wrote the tests. Its first version of the delivery time answer
broke the same question after an order was placed. The conversation set showed this before the commit, and a test now covers
it. No model request, migration, deployment or push.

P14.1 release and audit, 2026-12-26: the owner had the work reviewed independently and approved the merge, both deployments
and hosted checks. Claude Code carried them out and then audited the live app against the requirements. The audit found that
a swap for something less spicy can wrongly say that nothing fits. It is listed as an open point. No model request was made.

P14.2, 2026-12-27: the owner approved fixes for the swap, the menu size and unusual wordings of a limit, and asked for tests,
review and a backend release. Claude Code found the causes and wrote the fixes. A separate assistant that never saw the code
wrote 300 test messages, and half of them stayed sealed until the rules were finished. Two older test sets caught mistakes in
the first version of these fixes: a crash on "lighter on spice", and suggestions whose total for ten plates went over the
budget. Both are fixed and tested. The approved live check of model help ran once, against the version before these fixes. It
failed and stopped itself after ten requests, so the owner's setting for it stays off. Claude Code then deployed the backend and ran the hosted checks. In
one of them it also acted as an outside MCP client.

P15, 2026-12-27: the owner asked for fewer missed limits, fewer needless questions, reliable group orders, faster photos and a
final verification, and let Claude Code continue alone overnight within fixed limits. Claude Code wrote
the changes. A separate assistant that never saw the code wrote the sealed messages. The owner pointed out that the new
unknown-word rule could turn away ordinary slang. A test with 65 slang orders proved that right: only 31 were carried out, and
the rule was replaced. On unseen messages 8 of 130 limits were still missed, and needless questions hardly fell. Those misses
were corrected afterwards, and only the first figure counts as unseen. The owner checked voice input and spoken replies in
person. No model request, migration, deployment or push.

P15 release, 2026-12-27: the owner approved the push and both deployments. Claude Code reviewed the diff, released the backend and
then the website, and ran the hosted checks. They found one allergy wording that was not understood. Claude Code corrected it on
a separate local branch and left its release to the owner. Two live cold-start tests turned out not to be complete, because the server
log showed no restart: only the database had slept. No model request, migration or setting change.

P15.1 release, 2026-12-27: the owner approved the push, the backend deployment and one live check with at most 12 model requests.
Claude Code released the allergy correction and ran the hosted checks. Its first hosted runs overloaded the server because it ran
too many at once, so they were repeated one at a time. A separate assistant that never saw the code wrote the messages for the live
check, and Claude Code prepared the check without reading them. The owner supplied the private settings and read the Cloudflare
usage, 241.4 neurons before the run. The check then ran once with 12 model requests and an estimated 224 neurons. It was safe but
did not pass: 8 correct against 7 for local code. Nothing was retried or scored again. No migration or production setting change.

P16, 2026-12-27: the owner asked for better understanding, a study of what may reach the model, and advice on the free
allowance. Claude Code wrote and tested the change. Two separate assistants wrote the new conversation and privacy sets, which
Claude Code opened only after the code was fixed. The conversation set exposed a cart change nobody asked for, present in the live
version too. Eight browser specs first failed because Claude Code had not given them the right tool address, and it reported one of
them as passed by mistake. The whole suite was then repeated and passed. Before the release, new messages showed that the first
correction had missed English, so it was extended and everything was tested again.

P16 release, 2026-12-27: the owner approved the push and a backend deployment after CI, with no model request. Claude Code released
`cfd4d22`, saw dropped connections in the hosted checks, looked for a cause and found that a pattern it had written could hold up the
server. It went back to the previous version, corrected that pattern and three older kinds, tested everything again and released
`ad0d702`. Its first correction changed how some allergy warnings were read. A comparison with the old patterns caught that before
the commit. The pattern was not the cause of the dropped connections, which continued on the way to the website.

Cart speed, 2026-12-27: the owner noticed the lag while testing the live website and asked for a narrow fix. Claude Code measured the
network, the server and the page, found that the website itself was waiting, and changed only the website. Its first test for past-order
suggestions failed because its own stand-in for the order list did not match the real address. The owner approved the push and a
website deployment after CI. AI was simulated in these tests, with no model request.

P18, 2026-12-27: the owner asked for a better agent, approved a plan and added rules for several dishes at once and for unlisted
allergens. Claude Code wrote and tested the change. Two separate assistants wrote the sealed messages and conversations. The first scores
missed the target for conversations and are the ones reported. While correcting the causes, Claude Code made three mistakes that the
existing tests or a comparison with the live version caught: praise added a dish, "top rated" added a dish, and "pehla wala do kar do"
added one plate instead of two. All three are corrected and tested. Its
own review before the commit found a fourth and worse one: an allergy said beside "give me ten minutes" was dropped. It was corrected, together
with an older gap of the same kind, and everything was tested again. It also ran some browser tests without their clock and the official intents without the production setting, and
repeated both properly. No model request, migration or setting change. The owner approved the commit, the push and a backend deployment after CI.

P18 release, 2026-12-27: Claude Code pushed the change and CI failed, because its new tests needed the private catalog. It had not tried them
without that data. It corrected the tests, ran the whole suite in a clean clone, pushed again and deployed `b6c913e` after CI passed. The hosted checks
found nothing that called for a rollback. No model request, migration or setting change.
