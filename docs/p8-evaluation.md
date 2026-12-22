# P8 independent audit

Audited against `34e4437` on 2026-12-22. P9/P10 work is excluded. No Gemini requests, purchases, deployment or additional cost. Raw official inputs, descriptions and full evaluation reports stay in ignored local storage.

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

## Prepared live budget — not executed

The persistent ledger still has **19 historical P6 attempts**, all successful, with 7,051 input and 232 output tokens reported; thinking is unreported. Preserve every record and timestamp. Historical untagged rows count as P6; its original 40-attempt allowance remains separate.

A future explicitly authorized P8 run uses `p8-evaluation-v1`: **24 lifetime attempts**, at most **8 requests per invocation**, explicit official-suite selection and a positive scenario limit no greater than 8. Each request reserves 8,192 input tokens and caps generated output at 512: the planned P8 ceiling is 196,608 reserved input and 12,288 output tokens. This is a local ceiling, not proof of remaining provider quota or eligibility. Budget/run tags survive settlement and crashes; run IDs prevent concurrent P6 traffic from inflating P8 request counts. No records are reset or deleted.

Both phases retain the same serialized global ceilings: 12 attempts and 200,000 reserved input tokens per rolling minute, 400 attempts per Pacific day, and shared Retry-After blocking. No automatic retries, fallback model or continuation. A run stops on provider error or its request ceiling. Partial scenario coverage remains incomplete. Preparing the budget authorizes no traffic: retain `AI_ENABLED=false`; later execution requires owner authorization, verified eligible billing-off access, a permanent local ledger and both existing explicit live opt-in flags. No live command is run in this audit or in CI.

## Reproduction and limits

Run README checks with existing locked dependencies. For offline evaluation, set `PYTHONPATH=backend`, keep `AI_ENABLED=false`, and run:

```powershell
backend/.venv/Scripts/python.exe -m evaluation.runner --mode deterministic_local --catalog official --suite all --output .cache/p8-official.json
backend/.venv/Scripts/python.exe -m evaluation.runner --mode deterministic_scripted --catalog synthetic --suite adversarial --output .cache/p8-scripted.json
```

Official mode requires privately acquired, verified files. Public clones can run synthetic probes. The parser and independent rubric cover bounded language, not arbitrary culinary synonyms. Alternatives need not be exact substitutes. Listed allergens cannot verify cross-contact; hours remain descriptive. No production host, organizer harness, live Gemini behavior or paid quota was exercised. P9/P10 remain separate and unpublished.
