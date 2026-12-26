# Genie ordering

This guide describes the current app. The hosted app uses Cloudflare Workers AI for customers who allow it. A local copy keeps AI off. Text about Google Gemini is under [Earlier Gemini setup](#earlier-gemini-setup) and is historical. See [Architecture](../ARCHITECTURE.md) for the overview.

A signed-in customer can search, select an option, change a quantity, substitute a dish and review a simulated purchase. Open the chat above the catalog. Start with “Suggest mild vegetarian food under ₹650”, select an option, then try “set quantity to three”. A new account starts with a simulated address in its city, labelled **Simulated address**. The address button at the top of the chat, catalog and cart changes it. Ask for a preview, inspect the lines and approve each displayed stage separately. Track or cancel the owned order using its receipt. Cancellation closes 15 seconds after placement. This short window is practical for the immediate UI action and difficult after reading a long receipt.

## Interpretation and execution

The API claims a conversation revision in PostgreSQL. Local code resolves quantity, ordinal references, restrictions and user authority. The optional Workers AI model selects one declared function with a constrained search-focus argument. The controller resolves local IDs, binds the current cart version, delegates the authenticated bearer to the pinned P5 origin and checks the exact eight discovered schemas. It validates both arguments and structured results. Prices, cards, receipts and user-visible progress come from the host. Catalog strings are rendered as text. A new result set replaces the previous option list. A swap replaces one owned line in a single versioned MCP edit. Commerce checks the resulting basket against the retained limits. A rejected substitution preserves the original lines, revision and pending quote.

Clear reads and directed cart edits can proceed immediately. Unknown allergens, approximate budgets, ambiguous dishes, quantities, cart lines and missing destinations lead to one focused question. Profile restrictions are enforced again by commerce at each relevant operation. English, Hindi and Romanized Hindi share this path. For example, “Cart dikhao” reads the basket and “Pehla wala do kar do” selects two units of the first option. Open-ended phrasing, culinary synonyms, ingredient composition and clock-time deadlines have limited coverage. Listed allergen metadata cannot establish cross-contact safety.

## Consent and recovery

A preview moves IDLE through REVIEW_REQUIRED to AWAITING_FIRST_APPROVAL. The private review stores the server quote and confirmation ID. The UI receives the quote, stage and a fresh action UUID. A new authenticated turn must supply the same session, current revision and action, plus a whole-message affirmative such as “yes”, “haan” or “हाँ”. A button submits the same event. A row lock consumes the review before dispatch. Each request ID can be claimed once per session. Replacing a preview, editing or dismissing it invalidates that UI action.

PLACING calls the MCP placement tool. Above ₹2,000 its challenge moves the turn to AWAITING_SECOND_APPROVAL. The host stores the challenge and presents the same total with a new action. Only another matching event advances placement. At ₹2,000 one approval suffices. Commerce revalidates the snapshot, profile, destination, price and expiry. A confirmed receipt enters PLACED and triggers a cart read. Expiry enters EXPIRED. A dismissed review or interrupted submission can enter CANCELLED. A transport loss after a write may leave its outcome unknown. Refresh the basket and consult owned order history before submitting another mutation. A quote capability belongs in trusted code because disclosure could allow an external MCP caller to attest to approval.

## Provider, privacy and usage

The hosted app uses `@cf/openai/gpt-oss-20b` on Cloudflare Workers AI. Each customer turns it on for the current login. The controller, MCP tools and approval steps are the same in every mode.

- **What is sent.** Words from a short public list, coarse labels about the previous turn and up to three tool descriptions. Names, addresses, amounts, diets, allergens, catalog results, cart contents, IDs and the conversation stay local. A message with no listed word is not sent.
- **What comes back.** One tool name, plus a search focus for searches. The reply must be one complete tool call with consistent usage counts. It is validated and then discarded.
- **What the host decides.** The operation, dish, quantity, line, price, limits and approvals. If the model picks an incompatible tool, Genie asks a question.
- **When the model is not used.** Approvals, order status, past orders, blocked text and unclear limits are always handled locally.
- **Failure.** Each turn makes at most one request and never repeats it. Genie then continues in local mode and says so.
- **Limits.** 2 requests a minute and 12 in a rolling day for each account. 6 a minute and 45 a day for everyone. See [consent and limits](p11-c-workers-ai.md).

`GENIE_UNDERSTANDING=true` adds better local reading of everyday requests and keeps this selection for clear ones. `GENIE_RECOVERY=true` replaces it with a wider one for unclear requests. Both default to off. The first is on in production. See [Understanding everyday requests](understanding.md).

Each reply in the chat says **AI-assisted reply** or **Local reply**. A message that the server does not save stays visible on the page until Delete chat, a refresh or sign-out, marked **Not saved**. Contact details and credentials are hidden.

One tool choice per turn keeps the quota small and leaves room for questions. A turn allows six sequential tools (a past order may add one per dish, up to ten more), 350 input characters, 35 seconds and five displayed options. Three turns can run at once on the worker.

### Earlier Gemini setup

This part is historical. Gemini was used only in local developer tests. It is not selected in production, and no Gemini request was made from the hosted app.

P11-A superseded the activation instructions below: see [hosted readiness](p11-a-readiness.md).
The real adapter projects ordered request words and coarse prior-turn references onto a finite grammar and requires expiring operator eligibility
plus one pinned, transferred permanent ledger. Unknown/ineligible requests use
deterministic local mode. Existing P6/P8 measurements describe the earlier prompt.

Use Python 3.11 and the hash-locked Google Gen AI SDK 3.12.0. The committed default is AI_ENABLED=false. In that mode the UI identifies local interpretation. Model/key configuration alone does not authorize traffic: complete the separately approved P11-A cutover, audience, billing and expiring user-eligibility gates first. Model selection remains server-only; gemini-3.1-flash-lite requires manual configuration rather than fallback. [Google SDK](https://pypi.org/project/google-genai/3.12.0/) · [API terms](https://ai.google.dev/gemini-api/terms)

Free-tier traffic can be used for product improvement. The adapter sends allowlisted ordering words, coarse references and static declarations. It sorts candidate tool names independently of its local intent estimate. Names, addresses, coordinates, amounts, catalog results, secrets, profile records, preferences, actual capabilities and conversation history stay local. Candidate IDs, cart revisions and quote capabilities stay with the host. The SDK retains a fixed Google destination, explicit functions, disabled function execution, retries and automatic continuation. Function-call IDs and signatures stay in the original response content in memory. Each plan ends locally so there is no provider continuation round trip.

One selection per turn leaves room for each user turn to clarify and reduces quota use. The controller permits six sequential tools (a past order may add one per dish, up to ten more), three concurrent active turns per worker, 35 seconds per turn, 350 input characters, 70 provider symbols, 512 output tokens, 128 KiB per structured MCP result and five displayed options. PostgreSQL serializes attempt reservations across both models. The ceilings are 12 requests and 200,000 reserved input tokens per rolling minute, 400 attempts per Pacific calendar day and 40 cumulative P6 attempts. P8 evaluations use a separate 24-attempt allowance, sharing all rate/token/cooldown checks; see [P8 budget](p8-evaluation.md#persistent-live-budget-and-limits). Reserve 8,192 input tokens per bounded prompt including declarations. Retain actual reported input, output and thinking counts separately. A failure or crash retains its reservation. Retry-After blocks new provider calls through the shared ledger. Every process using the project must use the same permanent ledger. Out-of-band project usage and remaining Google allowance cannot be inferred locally. [Quota documentation](https://ai.google.dev/gemini-api/docs/rate-limits)

## Persistence and streaming

Each owner has one active conversation. The latest 20 minimized turns include intent, deterministic replies, request ID, tool timings, reasons for clarification and provider-attempt metadata. P12 retains the exact submitted text only when it passes the existing privacy block and a conservative public ordering-word and bounded-number allowlist. Numbers must be explicit ordering amounts, quantities, selection references, or short standalone clarification answers. Separated numeric fragments, ambiguous numbers and leading-zero identifiers are omitted. Unknown or private text is omitted and older records without text are labelled honestly. The browser displays a submitted message immediately in component memory. A claimed turn is recorded before the stream runs, then replaced by its completed record; a crashed turn can show that no reply was recorded. Structured memory holds active restrictions and at most five candidates. Only the current private review holds placement capabilities. The UI can delete the conversation and its request IDs. Account, cart, order history and project-wide attempt accounting persist separately. Abandoned sessions persist until deletion. Request IDs survive history trimming. A 60-second lease recovers a crashed worker.

Authenticated GET /api/genie loads history, cards, active review and revision. POST /api/genie/turn takes session, revision, request_id, text, optional action and optional past_orders. DELETE /api/genie takes session and revision. Fetch SSE delivers per-turn IDs, elapsed_ms and request_id. turn_started and assistant_delta precede work. tool_started, tool_finished or tool_failed identify real MCP execution. recommendations, cart_updated, clarification_required, review_required, second_approval_required, order_placed and order_status carry typed display data. turn_completed ends a successful stream. error identifies a stale submission, quota or interruption. On reconnect issue GET. No automatic POST replay. A trace never includes raw arguments, provider thoughts or approval handles.

## Reproducing the checks

The `genie_live.py` steps below belong to the historical Gemini setup. The current results and commands are in the [README](../README.md#evaluation).

Run the README commands. The PostgreSQL controller tests run a real loopback server and official MCP client against synthetic data with a scripted provider. A separate offline SDK stream test checks conversion and rejects incomplete calls. With the verified private data, all eight suspicious records receive individual menu reads locally. Playwright exercises a regular account through both approval stages. The scenario driver in backend/genie_harness.py records attempts, tool outcomes, timing, clarification, forbidden calls and order outcomes. Cost is unknown unless verified separately. Deterministic results do not measure model accuracy.

For manually authorized developer testing, run the project Python with backend/genie_live.py connect --eligible-free-project, then workflow or extended with the same flag. Skip connectivity when already established. Each run verifies expected events and synthetic cart totals and stops on unexpected results. The harness uses a temporary synthetic commerce database and the permanent development database for every real reservation. It stops on provider errors. Inspect status and recorded metrics before changing configuration. Never run it automatically in CI. Verify a free-tier project with billing off, eligible adult developer use and supported region before invoking it. No official evaluation prompts are included. P8 offline evaluation and its unexecuted live budget are documented in [the P8 audit](p8-evaluation.md); P7 tracking is documented below.

## Order status and past orders in chat

A closed list of English, Hindi and Hinglish words recognizes these requests before dish search and before any provider. Anything else goes to ordinary ordering.

- **Status.** The host reads the owner's 20 newest order references (ID, time, state, restaurant ID and dish IDs) through the shared commerce context. It then calls track_order for each order in progress, at most three, or for the newest order when none is. With several orders in progress, "cancel my order" asks the customer to use the button on the right one.
- **Consent.** Status needs no memory consent. Past orders do. The page sends `past_orders: {"since": time or null}` only while memory is on. `since` is the last Clear. Without the field Genie reads nothing, says memory is off and offers a button to turn it on.
- **Choice.** Only delivered orders count. "Last" is the newest. "Usual" is the most repeated basket, and a tie asks one question with up to three choices.
- **Rules.** track_order supplies the contents, get_menu applies today's profile and chat restrictions, view_cart protects the current cart and add_to_cart checks each dish again. Dishes that no longer fit are named. Genie asks first when something is missing or the cart has items. Another restaurant's cart needs the existing switch decision.
- **Placement.** A past order only reaches the cart. Preview and confirmation stay separate.

Limitations:

- The vocabulary is fixed, so unusual phrasings can still become a dish search.
- The catalog has no drinks. Genie says so and names the kinds of food that are open within the customer's limits. It does not offer food as a drink.
- "Make my budget 500" and "no limit" change only the limit set in this chat. A budget saved in the profile still applies.
- Genie never takes an address in chat. It points to the address button.
- "Mera order cancel karo" asks for an order ID. So does "cancel my order" for an order placed outside chat, until its status is asked for.
- Changes such as "reorder my last order without peanuts" are not applied. The customer edits the cart.
- "Usual" considers the 20 newest orders. Memory turns off after a refresh or sign-out.
- An order of more than ten different dishes is repeated from Orders, not chat.

## P7 workspace and privacy

The cart and the MCP steps open independently from their summary buttons; Catalog, Orders, Memory and Account have dedicated views. Cart previews lead to Review with Genie for explicit simulated checkout approval. **Where should we deliver?** opens from the address button in the chat, catalog, cart, group page and Account. It checks a spot before saving it and offers the simulated address when location is blocked. Changing the address requires a fresh review.

Memory is off by default. Enabling it computes suggestions from owned order history, revalidates current filters and keeps consent only for this signed-in component lifetime. Clear excludes older history; Disable removes suggestions. Nothing is stored in browser storage except theme. Refresh/sign-out resets memory consent. The same consent covers [past orders in chat](#order-status-and-past-orders-in-chat). Only the latest 20 orders and first 50 eligible menu items are considered; unavailable candidates stay blocked.

Voice is optional and browser-dependent. Before dictation or playback, a consent dialog explains that the browser's speech provider may process audio or reply text remotely. Dictation only edits a draft; Send remains deliberate. Navigation stops voice. Keep personal details and secrets out of drafts. Spice 0 is shown as catalog data with unverified meaning, and menu dish ratings are kept distinct from restaurant ratings.

Order tracking uses authenticated, no-store SSE with 1.5-second polling, a 90-second event window and a 95-second transport deadline. Bearers and account state are checked each poll. Admission is limited to two streams per owner and sixteen per process, plus peer/owner request throttles. The browser reconnects by itself within fixed limits, respects Retry-After and offers Refresh on exhaustion. See the [stream contract](api-contracts.md#p7-order-status-stream). Limits assume one worker. Hosted tracking has been followed to delivery, including a reconnect. Separate visitors behind the hosting proxy may share a request limit.
