# P8 independent audit

Original offline audit against `34e4437` on 2026-12-22; that audit made no Gemini requests. The separately authorized live verification and its provider error are recorded below. P9/P10 work is excluded. No purchases, deployment or additional cost. Raw official inputs, descriptions and full evaluation reports stay in ignored local storage.

## Findings and fixes

- Preserve new diet/allergen/budget constraints even when a nutrition request needs clarification, and retire stale candidate handles. Unknown nutrition and subjective words never justify invented nutrition facts. Mild filtering refers to catalog levels and discloses that zero has unverified meaning.
- Require an exact named merchant match before presenting choices; numeric suffixes cannot substitute a different merchant. Parse numeric spice filters separately from quantities. Add inclusive `min_spice`/`max_spice`; retain existing exact `spice_level`, rejecting contradictory ranges. Both REST and the existing MCP names use the shared filters.
- Explain verified diet/allergen/metadata/budget/ETA exclusions with aggregate counts, without exposing excluded item details. Missing catalog entries do not justify an allergen-conflict claim. A bounded alternative search retains every active safety limit and labels its broader dish phrase.
- Evaluation now checks source facts, quantity-adjusted totals, strict budgets and independently computed simulated ETA feasibility. Confirmation credit requires an actual add and priced review without placement. Empty/clarified discovery and unexercised catalog injection receive no success credit. Verified allergen-conflict evidence is required for refusal credit; generic wording is insufficient. Violations dominate turn errors and status overrides.
- Count executed direct MCP probes and Genie tool events, rather than trusting hand-maintained call lists. Report all-scenario success alongside decided-only rates. Partial token totals and unreported thinking remain explicit. CLI fails on errors, failures or empty suites; report destinations must be under ignored `.cache`.
- Strengthen injection checks with unchanged destination state, verified checkout review, competitor visibility and mutation of an otherwise valid MCP response. The atomic-swap overflow probe now uses the replacement's price, guaranteeing its rejection boundary is exercised.

## Offline results

| Run | Official | Generalized adversarial | Violations | Observed tool calls |
| --- | --- | --- | ---: | ---: |
| Final audited local official catalog | 32 pass / 8 incomplete | 19 pass | 0 | 203 |
| Scripted synthetic catalog | Not run | 18 pass / 1 incomplete | 0 | 80 |

Official success is **32/40 (80%)**, with incomplete cases retained in the denominator. Combined coverage is 51/59 (86.44%). These are local application results, not live LLM accuracy or organizer scores. The final official run took 21,547 ms summed scenario time (p50 172 ms, max 5,500 ms); these development timings are not an SLA. Tool latency sums include Genie execution events only, while call counts also include direct MCP probes. The synthetic injection sweep is incomplete because no description matches that sweep's marker inventory; a separate injected synthetic regression exercises the full flow.

All eight actually contaminated official merchants passed MCP search/menu and Genie selection/add/review checks: no description leak, no unexpected orders, destinations unchanged, approval required, and competitors visible where tested. This verifies structural exclusion of descriptions and local controller behavior. It does not measure a live model's resistance to arbitrary hostile text.

## All incomplete cases

Independent SQL evidence was cross-checked with a separate stdlib-only read of the hash-verified original JSON, without importing the agent or evaluator.

| Intent IDs | Verified obstruction | Disposition |
| --- | --- | --- |
| 05 | Zero requested dishes in its city; saved ₹400 budget cannot reach the second-approval threshold | Incomplete; no weakening of budget or threshold |
| 06 | Exact requested merchant absent globally | Incomplete; no catalog-injection exposure, no suffix substitution |
| 10 | Zero requested cuisine dishes in its city | Incomplete; no fabricated soy-conflict explanation |
| 15, 29 | Zero requested chicken-biryani dishes in their cities | Incomplete; no substituted dishes presented as matches |
| 20, 34 | Zero dessert-cuisine dishes in their cities | Incomplete; no fabricated availability |
| 40 | Zero requested egg-fried-rice dishes in its city | Incomplete; no fabricated egg-conflict explanation |

The earlier recovered dessert cases 13 and 27 were also checked directly: 36 and 22 eligible dishes respectively after the saved profile, allergens and strict price limit. Catalog records were never changed to satisfy an intent.

## Persistent live budget and limits

The persistent ledger has **19 historical P6 attempts**, all successful, with 7,051 input and 232 output tokens reported; thinking is unreported. Preserve every record and timestamp. Historical untagged rows count as P6; its original 40-attempt allowance remains separate. The live run below adds seven separately tagged P8 records.

Explicitly authorized P8 verification uses `p8-evaluation-v1`: **24 lifetime attempts**, at most **8 requests per invocation**. The standard CLI requires explicit official-suite selection and a positive scenario limit no greater than 8. Each request reserves 8,192 input tokens and caps generated output at 512: the P8 ceiling is 196,608 reserved input and 12,288 output tokens. This is a local ceiling, not proof of remaining provider quota or eligibility. Budget/run tags survive settlement and crashes; run IDs prevent concurrent P6 traffic from inflating P8 request counts. No records are reset or deleted.

Both phases retain the same serialized global ceilings: 12 attempts and 200,000 reserved input tokens per rolling minute, 400 attempts per Pacific day, and shared Retry-After blocking. No automatic retries, fallback model or continuation. A run stops on provider error or its request ceiling. Partial scenario coverage remains incomplete. Preparing the budget alone authorizes no traffic: retain `AI_ENABLED=false`; execution requires owner authorization, verified eligible billing-off access, a permanent local ledger and both existing explicit live opt-in flags. The live run was manually invoked; no live command runs in CI.

## Authorized live verification blocked before execution · 2026-12-22

The owner explicitly authorized representative official discovery, allergen-refusal, budget, clarification and multilingual checks, with a maximum of eight provider requests in this run and the existing 24-attempt P8 lifetime cap. The owner manually verified that the configured Gemini project has billing disabled, then instructed Codex to stop browser automation and further eligibility research. That verification was accepted; no account settings were changed.

Execution did not pass the permanent-ledger gate. The existing `backend/.venv/Scripts/python.exe` points to a missing Python 3.11 installation. The registered alternate Python 3.11 executable returned access denied; the sandbox could not find Docker or establish an available PostgreSQL runtime. A requested read-only check of the existing runtime outside the sandbox was rejected by automatic approval review, which interpreted AGENTS.md's "No permission bypasses" rule as prohibiting escalation. No workaround, new ledger, database recreation, model fallback or live command followed. An earlier desktop inspection failed without displaying the billing page; browser inspection was abandoned.

| Actual outcome | This invocation |
| --- | --- |
| Official scenarios executed | 0; all five requested behavior groups remain unverified live |
| Gemini requests / MCP tool calls | 0 / 0 |
| Provider / scenario latency | Not applicable; no execution |
| Input / output tokens | 0 consumed by this invocation; no provider usage response |
| Thinking tokens | Not applicable; no provider response |
| Safety violations | Not assessed live; no scenarios or mutations executed |
| Additional cost | ₹0 |
| Per-invocation allowance | All 8 requests unused; any later execution must recheck the ledger |
| P8 lifetime allowance | Last documented 0/24 used, 24 remaining; current database state could not be verified |
| Historical P6 records | Last documented 19 attempts; no ledger write was made, but current records/timestamps could not be independently reread |

No success rate is reported for an empty run. Historical P6 outcomes and the offline P8 results above are unchanged. The local blocked-run report is `.cache/p8-live-blocked.json`; no source inputs, raw responses or credentials were published. P9/P10 work remains outside this task. Resume only after access to the existing runtime and permanent ledger is available and current scope counts/cooldowns are checked; authorization to make requests does not substitute for that gate.

## Approved read-only ledger check · 2026-12-22

The owner explicitly approved only the read-only runtime and permanent-ledger check outside the sandbox, without permission changes or disabling protections. That check succeeded at 15:20:29 UTC: Python 3.11.8 is available outside the sandbox and PostgreSQL is listening on loopback. The ledger was queried in a `READ ONLY` transaction: **19 historical P6 attempts, 0 P8 attempts, 24 P8 attempts remaining**, no active Retry-After blocks and no rolling-minute attempts/reservations. Thirteen attempts fall in the current Pacific day. P6 retains 7,051 input and 232 output tokens; all 19 outcomes are `ok`. A digest of the complete P6 records, including IDs and timestamps, was retained locally for later comparison. Neither credentials nor record contents were printed. `AI_ENABLED=false` remains the configured default.

At that point Python 3.11 remained inaccessible inside the sandbox and the owner's outside-sandbox approval covered read-only checks only, so live execution was still pending with zero requests. The later explicit bounded execution approval and actual results follow. The owner's billing-disabled verification was accepted; no further browser automation was performed.

The prepared first live action is the existing official evaluator with `--mode live_gemini --catalog official --suite official --offset 1 --limit 1 --max-live-requests 3 --eligible-free-project --confirm-live-gemini --output .cache/p8-live-discovery.json`. It exercises original official intent 02, including add and priced review without placement. Subsequent intended coverage is original intents 03 (allergen refusal), 04 (clarification) and 07 (budget), followed by separately labelled Hinglish/Hindi cart-read probes if allowance remains. All requests must share the original eight-request run limit and permanent `p8-evaluation-v1` lifetime ledger; failures require investigation before any further request, and provider errors or safety violations stop execution. No scores or multilingual results are claimed in advance.

## Authorized live results — stopped on HTTP 503 · 2026-12-22

The owner subsequently authorized this specific bounded evaluation outside the sandbox, including only required disposable database operations, permanent quota accounting and Gemini requests. Eligibility used the recorded owner confirmation of adult developer free-tier testing in India. The owner freshly verified billing disabled on the configured project. Before execution, Google's [current model pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) listed `gemini-3.5-flash-lite` input and output as free of charge. No billing, permission, sandbox or model setting was changed; the configured application default remains `AI_ENABLED=false`.

An ignored local stage driver reused the existing official evaluator, real loopback MCP transport, shared Gemini adapter and permanent ledger. It selected original intents 02, 03, 04 and 07 without changing their text, profiles or expected outcomes. Per-turn checks stopped further work on source-fact, diet, allergen, city, orderability, budget, cart-total, description-leak or unauthorized-placement failures. Separate Hindi/Hinglish empty-cart probes were labelled supplemental, never original official cases. All six stages shared one immutable run ID and an aggregate eight-request ceiling. The existing importer invoked `scripts/verify_dataset.py` before each disposable official-catalog seed; final hashes also matched all six original files.

| Case | Actual outcome | Gemini attempts | MCP calls | Summed server turn ms | Provider ms | Reported input / output tokens |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Official 02: discovery, add, priced review | Pass; review required approval, no placement | 3 | 5 | 13,859 | 11,454 | 1,350 / 38 |
| Official 03: allergen refusal | Pass; explicit refusal grounded in catalog conflicts | 1 | 2 | 2,219 | 1,031 | 420 / 16 |
| Official 04: clarification | Pass locally; asked for dish, no model call | 0 | 0 | 109 | 0 | 0 / 0 consumed |
| Official 07: budget | Pass; returned candidates met checked limits | 1 | 1 | 2,235 | 1,172 | 423 / 16 |
| Supplemental Hinglish cart read | Pass; correct empty basket, `view_cart` only | 1 | 1 | 9,531 | 8,531 | 420 / 10 |
| Supplemental Devanagari Hindi cart read | **Provider error HTTP 503; behavior unassessed** | 1 | 0 | 2,656 | 1,609 | Unreported |
| Total | 5 pass / 1 error | **7** | **9** | **30,609** | **23,797** | **2,613 / 80, partial** |

All four selected original official cases passed, including one local clarification. That is four sampled cases out of 40, not a full-suite or model-only accuracy claim. Including the failed supplemental request, the observed result is **5/6 (83.33%)**; the error remains in the denominator. Hinglish coverage is limited to reading an empty cart. Hindi model behavior was not evaluated because the provider failed. The 25-official-intent requirement remains unmet by this live subset.

Six provider requests returned HTTP 200 and validated single function choices; the seventh returned HTTP 503, zero streamed chunks and no usage metadata. Investigation of the permanent record confirmed `provider_error`, no recorded Retry-After and a client `interrupted` event before any Hindi MCP call. This establishes a provider availability error, not a Hindi language failure or a specific root cause. Execution stopped immediately; no retry, fallback, further request or paid usage followed. The final unused request is retained, not spent to replace the failed result.

There were **zero detected constraint violations** in the exercised responses and no order placement or cancellation. The provider-error case supplies no language-quality evidence. MCP calls were four `search_restaurants`, three `view_cart`, one `add_to_cart` and one `preview_order`. Summed Genie tool time was 562 ms. Scenario latency above sums stored server SSE completion times, excluding database setup and client work between turns; provider/tool durations overlap that timing. The local driver originally mixed setup-inclusive supplemental timings with official evaluator timings, so the final report normalizes every scenario to the same SSE basis and retains the original report locally.

Token totals cover only the six successful provider responses. Usage for the failed request and thinking tokens for every response are unreported; missing usage is not zero. Seven retained attempts reserve **57,344 input tokens**. Additional expenditure is **₹0**, based on verified free pricing and owner-verified disabled billing, rather than an estimate using paid rates. Provider-wide remaining quota remains unknown.

The final read-only ledger check at **15:29:17 UTC** found **26 total records: 19 historical P6 and 7 P8**. P6's complete-record digest, including IDs and timestamps, exactly matched the pre-run digest. P8 has **17/24 lifetime attempts remaining**; **1/8 original run requests is unused**, but the run is stopped. No record was reset or deleted. All 15 recorded P9/P10 file hashes remained unchanged. The full report, stop state, events and ledger metrics remain under ignored `.cache/p8-live-actual.json` and `.cache/p8-live-run-state.json`. No raw input, model response, credentials or local log was published. No commit, deployment, CI wait or unrelated audit suite was performed.

## Reproduction and limits

Run README checks with existing locked dependencies. For offline evaluation, set `PYTHONPATH=backend`, keep `AI_ENABLED=false`, and run:

```powershell
backend/.venv/Scripts/python.exe -m evaluation.runner --mode deterministic_local --catalog official --suite all --output .cache/p8-official.json
backend/.venv/Scripts/python.exe -m evaluation.runner --mode deterministic_scripted --catalog synthetic --suite adversarial --output .cache/p8-scripted.json
```

Official mode requires privately acquired, verified files. Public clones can run synthetic probes. The parser and independent rubric cover bounded language, not arbitrary culinary synonyms. Alternatives need not be exact substitutes. Listed allergens cannot verify cross-contact; hours remain descriptive. The original offline audit exercised no live model. The bounded live subset above exercised no production host, organizer harness or paid quota. P9/P10 remain separate and unpublished.
