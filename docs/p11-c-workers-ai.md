# Workers AI consent and production quota

**Status, 2026-12-26.** This is the production setup. The hosted backend has AI on in production quota mode, and each customer must allow it. The repository default stays `AI_ENABLED=false`, so a local copy makes no model request.

Live results from 2026-12-25 (UTC), after the non-streaming change: 23 evaluation requests, 22 accepted and one refused at the 512-token limit. They used an estimated 322.46 neurons, which matched the dashboard, at no added cost. See the [evaluation](../README.md#evaluation) for scores and limits.

The account review lasts at most 30 days. The current one ends on 2027-01-23. Without a new review Genie continues in local mode.

Sections that mention P11-C.2 record the original preparation.

**Recovery for unclear requests, not enabled.** With `GENIE_UNDERSTANDING=true` and `GENIE_RECOVERY=true` a request allows 1,024 output tokens instead of 512. At the published prices the reserved bounds cost at most `ceil((8,192 × 18,182 + 1,024 × 27,273) / 1,000,000)` = 177 neurons, so the 200-neuron reservation still covers it. The earlier path stays at 512 tokens and 163 neurons. The largest request measured is 3,243 of the 4,096 bytes allowed. The daily cap, account limits, reply size, usage checks and pauses are unchanged. Prices and the model page were read again on 2026-12-26: [pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) · [model](https://developers.cloudflare.com/workers-ai/models/gpt-oss-20b/)

Genie can select `@cf/openai/gpt-oss-20b` for one bounded tool proposal per eligible turn. The committed default is `AI_ENABLED=false`. The same MCP controller handles local parsing, constraints, tool execution, price calculation and purchase approvals in every mode. The browser indicates AI assistance only when the signed-in session is eligible.

## REST contract and data handling

The adapter posts to `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions` with the server's bearer token. A fixed model, system instruction, allowlisted request words, coarse conversational context and sorted function declarations form the entire payload. The request sets `stream` to false. The published schema for a complete Chat Completions reply has one usage object with prompt, completion and total tokens all required. The schema for the streamed form describes only an event stream, and live streams reported interim counters that disagreed. Genie's own replies to the browser still stream. [Reply schema, published for another model on the same endpoint](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/sync-output.json) · [Streamed schema for this model](https://developers.cloudflare.com/workers-ai/models/gpt-oss-20b/streaming-output.json) · [Model card](https://developers.cloudflare.com/workers-ai/models/gpt-oss-20b/) · [Endpoint compatibility](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/) · [Tool-call streaming changes](https://developers.cloudflare.com/workers-ai/changelog/#2026-02-17)

The server buffers up to 64 KiB within a 15-second deadline. It accepts one complete JSON reply with one choice, one function call, a tool-call finish reason, valid arguments and complete usage. It keeps only fixed status categories, validated token counts (input, output, total, cached, reasoning), reply size, duration and the validated function name in attempt metrics. Reasoning, free-form output, provider bodies, function identifiers and credentials stay out of history. Provider redirects, environment proxies, retries, built-in tools, tool-result uploads and automatic follow-up requests are disabled.

Cloudflare treats inputs and outputs as customer content. Standard stateless inference is covered by its limited-retention and no-training commitments, subject to stated exceptions. Operational telemetry and abuse screening can still apply. Logging, caching, batch operations and external services have separate retention implications. The application uses the direct endpoint and filters user text, identifiers, catalog values, location, amounts and approval handles before dispatch. [Data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/) · [Cloudflare service-specific terms](https://www.cloudflare.com/service-specific-terms-developer-platform/)

## Provider terms and opt-in

Reviewed 2026-12-23. Cloudflare's self-serve agreement and AI Platform terms allow applications with end users and place responsibility for use, notices, rights, and tool actions on the account operator. Its AI acceptable-use policy requires applicable transparency and lawful processing, and requires applications to incorporate compatible end-user restrictions. The selected model is Cloudflare-hosted; its publisher licenses the weights under Apache 2.0 and requires lawful use. The reviewed documents permit session self-service for this bounded ordering application without an individual operator grant. The operator must still establish applicable privacy, audience, and regional requirements before activating the public application. [Self-serve agreement](https://www.cloudflare.com/terms/) · [AI platform terms](https://www.cloudflare.com/service-specific-terms-developer-platform/#cloudflare-workers-ai-ai-gateway) · [Cloudflare AI AUP](https://www.cloudflare.com/service-specific-terms-other-terms/#cloudflare-ai-services-acceptable-use-policy) · [Model usage policy](https://huggingface.co/openai/gpt-oss-20b/blob/main/USAGE_POLICY)

The signed-in browser displays the provider, purpose, minimized data categories, processing notice and acceptable-use terms before an explicit opt-in. Both regular and evaluation bearers can use the same authenticated endpoint. `PUT /api/genie/cloudflare-consent` accepts exactly `{"notice":"workers-ai-v2","accepted":true}` and refuses an older notice with 422. `DELETE /api/genie/cloudflare-consent` withdraws the current session's consent. `GET /api/genie` adds `cloudflare_offer` and `cloudflare_consented` to its existing response. Consent is off for each new login; repeating the PUT is idempotent. The row is keyed by the login and the notice version. The database checks that key, so consent to an older text cannot admit a request. The stored label stays `workers-ai-v1`, the only one its trigger accepts. For a customer the login is an identifier that the server signs into each token, so it survives renewal for at most one hour from acceptance. The database enforces the same hour. An evaluation token, or a login without continuity, keeps consent for that token only. `GET /api/genie` also returns `cloudflare_notice`, `cloudflare_until` and `ai_status` (`unavailable`, `off`, `ready` or `limited`). The server derives account, session, token expiry and auth version from verified authentication and records the acceptance time and notice version. The browser holds no consent credential. Expiry, account disablement, logout (all tokens), or withdrawal fences subsequent reservations. An admitted request may finish. Expired records for the same owner are removed on a fresh opt-in; retention cleanup for abandoned evaluation identities remains a separately approved operation.

Gemini remains under P11-A's individual operator verification, India-only restricted audience and unpaid-processing gates. The March 2026 Gemini terms restrict age, likely under-18 audiences, developer purpose, regions, and processing under unpaid service. Cloudflare consent has no authority to create or modify a Gemini eligibility grant. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

## Permanent accounting and migration

P11-C.2 requires revision `0006`, which adds `cloudflare_session_consents`, attempt lookup indexes and a Cloudflare-specific insert fence. The fence validates the active transfer receipt, instance pin, scoped model reservation, signed session consent and current user status under database row locks. The original Gemini insert, settlement, immutable-history and retirement protections remain in force. The copy and activation operators reject destinations with pre-existing consent or operator grants. A database at `0004` or `0005` needs a separately authorized migration under the [P11-A procedure](p11-a-readiness.md). Drain old writers and use one reconciled ledger with the reviewed application version before permitting any provider traffic. Keep restored copies isolated.

A Cloudflare reservation records the fixed model, 8,192 reserved input tokens and the server-selected budget scope in the existing seven-column attempt record. The PostgreSQL transaction advisory lock serializes authorization, idempotency, quota checks, insertion and settlement. A rolling account bucket derived from the owner UUID and UTC date supports per-account limits without storing raw account or token identifiers in attempt metadata. Both pilot and production usage share a Cloudflare daily allowance and cooldown, including legacy pilot attempts and imported history. P6 and P8 retain their independent Gemini accounting. Failed, interrupted, missing-usage and unsettled attempts consume the full reservation; successful attempts also retain that floor.

Cloudflare's December 14, 2026 pricing lists 10,000 free neurons per account per UTC day; this model costs 18,182 per million input tokens and 27,273 per million output tokens. The adapter sends at most 4,096 serialized ASCII bytes (fixed instructions, finite vocabulary and at most three tool declarations) and requests at most 512 generated tokens. The input reservation of 8,192 leaves generous room for server chat-template serialization over the byte-level tokenizer bound. At the published rates, 8,192 input and 512 output cost 163 neurons rounded up; the permanent 200-neuron floor includes additional margin. The adapter sends the exact size-checked body, requests rejection if upstream is busy, and bounds the response by time and size. It retains reported usage above the floor, including on rejected proposals. New invalid usage reports within the token bounds block Cloudflare dispatch for one hour. Counts beyond the bounds, including conservative estimates on conflicting reports, still block dispatch for 24 hours. When reported totals or reasoning details disagree, the adapter conservatively charges unclassified tokens at the higher output rate and retains the charge before refusing the proposal. These are conservative local bounds based on the documented token parameter and known input; the provider's deployed tokenizer/template, reasoning metering, and cancellation behavior require separately authorized live verification. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) · [Model parameters](https://developers.cloudflare.com/workers-ai/models/gpt-oss-20b/) · [Chat API](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/) · [Usage fields](https://developers.cloudflare.com/workers-ai/api-reference/) · [GPT-OSS message encoding](https://github.com/openai/harmony/blob/main/docs/format.md)

| Limit | Pilot (local default) | Production (deployment template) |
| --- | ---: | ---: |
| Rolling 24 hours plus one minute of dispatch margin | 1,000 neurons | 9,000 neurons |
| Maximum reservations at 200 neurons | 5 per rolling day | 45 per rolling day |
| Shared attempts per minute | 2 | 6 |
| Unsettled recent attempts across accounts | 3 (minute cap effectively 2) | 3 |
| Per account, across logins | Shared pilot limits | 2/minute, 12/rolling day |
| Lifetime pilot reservations | 24 | No production lifetime limit |

### Reading metering diagnostics

Each settled attempt logs one line with its outcome, HTTP status, duration, reply size,
token counts and `estimated_neurons`. The estimate uses the published prices. Cloudflare
documents no per-reply neuron figure, so the dashboard remains the reference. A complete
HTTP 200 reply without valid usage counts as `invalid_metering`:

| Failure | Meaning |
| --- | --- |
| `usage_missing`, `usage_shape`, `usage_counts` | Usage is absent, malformed or incomplete |
| `usage_total`, `usage_zero` | The total does not add up, or a count is zero |
| `usage_reasoning*`, `usage_cached*` | A reported breakdown is malformed or larger than its total |
| `response_json`, `response_media`, `response_size` | The reply is not one complete JSON object within 64 KiB |

| Refused proposal | First broken rule |
| --- | --- |
| `tool_content`, `tool_refusal`, `tool_legacy_call` | Text, a refusal or an old-style call came with the tool call |
| `tool_call_count` | Not exactly one tool call |
| `tool_metadata` | Call type, ID, name or arguments field is missing or has the wrong type |
| `tool_unknown` | The tool was not offered for this turn |
| `tool_args_empty`, `tool_args_json`, `tool_args_shape` | Arguments are blank, not valid JSON or not an object |
| `tool_args_duplicate`, `tool_args_property`, `tool_args_value` | A repeated key, an undeclared argument or an invalid search focus |

These, `response_shape` and `finish_*` refuse the proposal with known usage, so they set no
cooldown. Neither do `timeout` and `network`. They keep the full reservation, which covers the
largest request at the published prices. Records made before P13-B.5 use the single label
`tool_validation`.

Evaluation reports keep the two apart. Each scenario has an `inference` value of `model`,
`mixed`, `failed` or `none`, with failure reasons. In a live run only `model` can pass.
A failed attempt completed in local mode is reported as `inference_failed_local_fallback`.

### Reading cooldown diagnostics

After settlement, the server logs a fixed reason, failure category and UTC deadline.
`invalid_metering` means one hour, `token_bound` means 24 hours, and `rate_limit`
indicates the HTTP 429 minimum of one minute. A longer upstream deadline wins
(`provider_retry_after`). Each timestamp applies to one attempt. The latest active
deadline across both modes controls admission. Previous deadlines remain in force.
Expiry only removes that time restriction. Check rolling consumption, pilot lifetime
and session eligibility independently. No automatic resubmission occurs.

Production leaves 1,000 neurons of daily account headroom under the documented free allowance. The longer rolling window covers the UTC reset and short dispatch delay; switching to production does not reset current pilot usage, and switching back retains the pilot lifetime count. Existing conversation locking, per-owner/peer admission and three process-local turn slots remain. A 429 sets at least a one-minute cooldown with longer upstream Retry-After honored. Exhaustion before dispatch, upstream 429 and valid over-bound usage continue through the deterministic controller, with a visible local-mode message and no automatic retry or provider switch. Invalid proposals and other provider failures also continue there. The reply says the answer comes from local mode without AI, and the attempt record keeps the failure. The 9,000 cap covers this ledger only; external usage, account tier, pricing changes and upstream behavior must be reconciled before live use.

## Before any separately authorized activation

1. Keep AI disabled while verifying the target instance, historical attempts, runtime role restrictions and provider account. Verify the account is on Workers Free, reconcile external usage, check current model pricing and ensure remaining headroom. Disable other writers that cannot share the ledger. The server cannot inspect dashboard settings.
2. Privately configure `CF_ACCOUNT_ID` with the reviewed account and `CF_API_TOKEN` with an account-scoped Workers AI credential. Cloudflare documents Workers AI Read and Edit for a custom REST token. Keep secrets server-side. Set `CF_REVIEW_ACCOUNT_ID` to the reviewed ID, `CF_FREE_ACCOUNT_REVIEWED=true`, and timezone-aware `CF_REVIEW_FROM` and `CF_REVIEW_UNTIL` spanning at most 30 days. [REST authentication](https://developers.cloudflare.com/workers-ai/get-started/rest-api/)
3. Apply the new migration only after approval, on the direct database connection, and verify the resulting trigger and privileges. Extend the restricted runtime role with SELECT, INSERT and DELETE on `cloudflare_session_consents`, for the authenticated consent service. Keep UPDATE/DELETE on ledger metadata and Gemini eligibility denied and attempt privileges unchanged. Test the non-owner runtime, transfer and revocation fences. Do not carry over old Cloudflare pilot eligibility rows as consent; fresh authenticated opt-in is required.
4. After distinct approval for traffic, select `AI_PROVIDER=cloudflare`, `CF_QUOTA_MODE=production` for public evaluation (pilot for bounded developer testing), pin `PROVIDER_LEDGER_ID`, and explicitly enable the global switch on the one reviewed runtime. Invalid mode or review, absent consent and expired grants use deterministic local mode. Evaluators can opt in using their standard signed evaluation token; the token response, MCP schemas and tool execution do not depend on consent or provider availability. The P6/P8 live harnesses remain Gemini-specific.

## What has been verified

- **Automated tests** use a fake transport and disposable PostgreSQL. They cover consent, quotas, metering, refused replies and local fallback.
- **Live service:** the complete reply format, usage counts, consent and fallback worked on the hosted app on 2026-12-25.
- **Not shown:** general model quality or resistance to prompt injection. The sample is 23 requests, and every accepted choice matched the local one.

The statement that the live reply was unverified applied before 2026-12-25 and is superseded.
