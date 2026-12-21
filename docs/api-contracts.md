# API contracts

Only `GET /api/health` exists. It returns HTTP 200 and `{"status":"ok"}` for process liveness, without opening a database connection or calling a provider. Unknown paths return 404 and unsupported methods return 405.

## Proposed identity and transport

Preserve `POST /api/eval/token` as the entry point for a fresh isolated evaluation principal. Accept the official profile including city, diet and allergen exclusions. Do not add a required address, password, client ID or registration step. Verify the exact dashboard field names, nesting, diet enum, token response and expiry before implementation. Issue a scoped, expiring bearer, never reuse an account by profile similarity. Persist the profile, empty cart and simulated default destination together. An unsupported city needs clarification.

Use Streamable HTTP at `/mcp`. Authenticate every request. Publish JSON Schemas through tools/list. All tools derive the owner from the bearer. Never accept an owner argument. Use structured results and a readable summary. Report business failures with isError, a stable code, safe message and next action. Protocol errors use MCP errors. These are proposed field names pending evaluator checks.

| Tool | Required input | Optional input and behavior |
| --- | --- | --- |
| search_restaurants | none | city defaults to profile, query, cuisine, diet, allergens, price_band (1–4), min_price and max_price (unit INR), min_rating (restaurant, 0–5), max_eta_minutes, limit (20), cursor. Return open matches with IDs and matching dish estimates |
| get_menu | restaurant_id | Same dish filters and paging. Return IDs, variants, price, labels, prep and orderability. A closed menu stays read-only |
| add_to_cart | dish_id | quantity defaults to 1, operation defaults to add. Infer merchant from dish. Return updated cart |
| view_cart | none | Current cart or empty lines, server totals, constraints, version and any blockers |
| preview_order | none | address_id defaults to owned default. Return priced lines, total, destination type, ETA assumptions, confirmation_id, expiry, required approval count and review URL |
| place_order | confirmation_id from preview | After independent approval only. Return order_id, immutable receipt and simulated status |
| track_order | order_id | Return own order status, timestamped history and estimate |
| cancel_order | order_id | Optional reason. Cancel only while Placed after advancing due transitions. Repeat cancellation returns prior result |

Apply all active item predicates to the **same dish**. Compute search ETA for one unit of a qualifying dish. Return that dish ID and distinguish the cart estimate. Sort by descending rating then ascending ID and bind cursors to the filters. Bounds are inclusive, with strict language such as “under” enforced separately. Never loosen a profile restriction. Intersect diets, union allergen exclusions and use the tighter spending cap. Reject destination conflicts. Unknown ETA cannot satisfy a hard filter.

For cart edits, add increments the existing line, set replaces it, and remove deletes it. Set with zero also removes. Reject negative, fractional or resulting quantities above 99. Reject mixed merchants without clearing the cart. Resolve ambiguous references with the user. Each accepted change increments the version and invalidates outstanding consent. Optional expected_version detects conflicts. Without it operate on the locked current state.

Support optional idempotency_key on writes. Scope by principal and operation and store the canonical payload digest and result transactionally. A duplicate key with a changed payload conflicts. Otherwise return the first result. Without a key, use the session and stable request ID for a transport retry. A new add request is another increment. Do not blindly retry an ambiguous increment. Reconcile with view_cart. Placement always deduplicates by owner and confirmation, even with a new request ID.

## Delivery simulation and approval

An evaluation destination is a server-owned city record marked simulated, without a street address or personal coordinates. Display “Simulated delivery in {city}” on preview, review and receipt. Use the [versioned estimate](database-design.md#availability-and-delivery). No real fulfillment. Regular users must select a verified owned address.

Both clients use the [same approval flow](security-design.md#independent-approval). A review URL starts review only. A fresh evaluation client must retain the separate human session established at token issuance or complete the verified host handoff. Return approval_required until the user acts, approval_expired for stale consent, and require a fresh preview for quote_changed. No extra MCP tool or model-supplied approval flag. Verify support for the independent user channel with the evaluator before implementation.
