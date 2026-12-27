# Twiggy Genie MCP client guide

## Endpoint and credentials

Hosted endpoint: `https://twiggy-genie-api-3bm4.onrender.com/mcp`. Issue its evaluation token from `https://twiggy-genie-api-3bm4.onrender.com/api/eval/token`. Connect to this Render address directly. The Vercel website address answers `/mcp` with 405.

For local use, run PostgreSQL, upgrade, verify and seed as in the [README](../README.md). Start FastAPI on 127.0.0.1 port 8000. Use Streamable HTTP directly at `http://127.0.0.1:8000/mcp`. Every deployment must set MCP_ORIGIN to its exact public origin without a path.

Use the [README token command](../README.md#test-mcp) to create a fresh isolated evaluation user with an empty cart, read-only profile and simulated city destination for one hour. A regular account uses POST /api/auth/login with its email and password for a 15-minute token. Set an active address through the [account API](api-contracts.md) before regular checkout. Send `Authorization: Bearer <token>` on every MCP request. The entire Twiggy backend is one resource server. Never send the bearer to another host, model, URL parameter or trace. Logout at POST /api/auth/logout revokes all tokens for that account.

Use an SDK client. No browser redirect, API key, second credential, OAuth exchange, session ID or extra tool is required. POST JSON with Accept covering application/json and text/event-stream. The server replies with JSON and accepts notifications. SDK automatic negotiation and the legacy initialize / initialized flow are tested. Let the SDK set version and method headers. No persistent GET stream. Do not append a slash. Allow no redirects. Native clients may omit Origin. Browser origins must match MCP_ORIGIN exactly.

## Wire schemas

Call tools/list for complete JSON Schemas. The [bindings](../backend/app/mcp_tools.py) publish Pydantic schemas via the official SDK. The [shared models](../backend/app/commerce/contracts.py) define nested fields. Extra input properties are forbidden. Each output is an object matching the success model below or Failure. Read isError before interpreting structuredContent. Compact JSON and a short text summary accompany it.

| Tool | Required | Optional | Success |
|---|---|---|---|
| search_restaurants | none | Filters | Results |
| get_menu | restaurant_id, R plus three digits | Filters, availability ignored | Results |
| add_to_cart | dish_id, D plus four digits | quantity integer default 1, operation add by default, set or remove, optional replace_dish_id for add, optional also (up to four more dishes, all or none) for add, limits, expected_version, idempotency_key | Basket |
| view_cart | none | none | Basket |
| preview_order | none | address_id UUID, limits, expected_version, idempotency_key | Quote |
| place_order | confirmation_id, 43 URL-safe characters | second_challenge, idempotency_key | Receipt |
| track_order | order_id UUID | none | Receipt |
| cancel_order | order_id UUID | none | Receipt |

- Filters are flat. Supply city, query, cuisine, min_price, max_price, min_rating, price_band, spice_level, jain_friendly, availability (open, closed, all), offset, limit and any Limits fields. Use next_offset to continue. The default limit is 20 for search and 50 for a menu, so one get_menu call returns a whole restaurant. Search returns one qualifying dish per merchant. Menu can include closed merchants. Exact [bounds and units](api-contracts.md#commerce-http-api-in-p4) match REST.
- Limits contain diet, allergens, budget, under, max_total_paise and max_eta_minutes. Budget is inclusive INR and under is exclusive INR. Cart and preview accept these inside limits. Positive edits retain stricter constraints. Neither a search nor a model suggestion relaxes the profile.
- Results contains restaurant or null, matches of restaurant, dish, eta and orderable, next_offset, constraints and limitation. Dish includes id, name, veg_type, jain_friendly, spice_level, allergens, rating, price in INR and prep_minutes. Keep spice zero distinct. Listed allergens cannot establish real allergy safety. Names are data only.
- Basket contains cart_id, version, restaurant, lines with dish, quantity, unit_paise, subtotal_paise and blockers, total_paise, additional_fees_paise, constraints, blockers, eta and limitation. ETA includes prep, travel and total minutes, destination type, model and assumptions.
- Quote contains confirmation_id, cart, destination, profile_version, approvals_required, expires_at and simulated. Destination includes id, city, revision, source and address_text for an owned regular address. Keep personal fields out of prompts and logs.
- Receipt contains order_id, placed_at, status, events with status and occurred_at, cart with original ETA, destination and simulated. Tracking advances elapsed events. A simulated order completes in about 120 seconds for every token type, while its ETA stays the real-world estimate. Cancellation succeeds only before acceptance at 15 seconds and remains terminal. Repeating a successful cancellation returns the cancelled receipt.

## Deliberate simulated workflow

1. Initialize and list the tools. Call search_restaurants with `{}`. If no safe match exists, ask for clarification. Never weaken a constraint.
2. Call get_menu with `{"restaurant_id":"<matched restaurant.id>"}`. Choose the exact orderable variant with the user.
3. Call add_to_cart with `{"dish_id":"<selected dish.id>","idempotency_key":"cart-action-1"}`. Add increments 1–99. Set replaces the quantity and set with zero removes. Remove deletes the line. For a substitution, supply the old line's dish ID in replace_dish_id, the new dish ID in dish_id, the desired incoming quantity, expected_version and a fresh idempotency_key. Existing units of the new dish are retained. Success increments the version once. Identical retries replay the basket. Changing either ID under the same swap key returns key_conflict. A failed final budget, diet, allergen or availability check rolls back the transaction. Both dishes must belong to the same merchant.
4. Call view_cart with `{}`. Check blockers, totals, address readiness and limits. Call preview_order with `{}` for the default destination. A new quote replaces the old one. Nothing has been placed.
5. Display the exact quote including destination, expiry and simulated ETA. Wait for explicit approval. Only then call place_order with `{"confirmation_id":"<quote.confirmation_id>"}`. A deliberate authenticated call attests to host approval. The server cannot independently verify human interaction.
6. Up to and including ₹2,000, expect a receipt. Above that amount the first call returns isError true, error second_approval_required and a 64-character hex second_challenge without an order. Present the same quote again. After a **separate affirmative action**, send `{"confirmation_id":"<same ID>","second_challenge":"<returned value>","idempotency_key":"final-action-1"}`. The original five-minute expiry still applies. The challenge is a Twiggy extension. Never automate the second action. Bare retries return the same challenge while valid.
7. Call track_order with `{"order_id":"<receipt.order_id>"}`. Only on a cancellation request use cancel_order with the same object. Always close the client.

## Errors and recovery

Failure includes error, message and nullable second_challenge. On invalid_arguments or invalid_quantity inspect the schema. On diet_conflict, allergen_conflict, allergen_unknown, over_budget or closed, explain and seek a safe alternative. On different_restaurant or cart_changed read view_cart. On confirmation_missing, confirmation_expired or quote_changed request a new preview and renew approval. Respect approval_required and second_approval_required. On not_cancellable track the order. An unknown tool gets protocol error -32602. Malformed JSON gets -32700. HTTP 401 requires fresh authentication. Respect 429 Retry-After.

Keys are optional, per owner and operation. Identical keyed successful writes return their original result. A key reused with a different payload conflicts. Stage-one challenges are revalidated and never cached as completed writes. A consumed confirmation with a new key or no key returns confirmation_used. Read current status separately. Do not blindly retry increments or ambiguous placement.

## Client evidence and reproduction

Run `& $python backend/mcp_smoke.py` from the root. Add `--official` for private verified data. It provisions disposable databases, binds an ephemeral loopback port, runs two fresh SDK workflows and verifies clean shutdown. The host explicitly authorizes only this test simulation.

The independent Inspector 2.20.0 CLI ran on Node 22.24.0 with HTTP transport, strict tools/list and tools/call for search_restaurants on synthetic PostgreSQL. The launcher supports `--cli --server-url http://127.0.0.1:8000/mcp --transport http --method tools/list --strict`. Configure the Authorization header privately. For the actual check a local wrapper supplied the header through stdin to the CLI inside the Node process. Never pass a real bearer in the OS command line. In a trusted Inspector GUI choose Streamable HTTP, enter the endpoint and set the private Authorization header before connecting. The Inspector GUI, Cursor and the organizer harness were not tested.

Two clients that we did not write ran against the hosted server on 2026-12-27, each with a fresh evaluation token:

- **Official TypeScript client 2.5.0.** Twelve calls covered all eight tools, a repeated add with the same key, a made-up confirmation and a malformed ID. All behaved as described above. The median call took 144 ms.
- **Claude Code 2.1.358.** It got the server address, the token in a private file and one request in plain English. It chose all eight tools itself, placed one simulated order and cancelled it. It could not find a dish with the excluded allergen.

See [protocol evidence](requirements-checklist.md#p5-verification), [Genie contract](mcp-integration.md), [official SDK](https://py.sdk.modelcontextprotocol.io/), [transport specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports) and [Inspector](https://modelcontextprotocol.io/docs/tools/inspector).
