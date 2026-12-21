# API contracts

## Implemented HTTP API

Send JSON to the same origin. Protected requests use `Authorization: Bearer <token>`. The server derives ownership. Extra JSON fields are rejected. Responses use no-store caching. The request body limit is 16 KiB.

| Method and path | Input | Success |
| --- | --- | --- |
| GET /api/health | Public | 200 `{"status":"ok"}` without I/O |
| GET /api/ready | Public | 200 `{"status":"ready"}` when PostgreSQL is reachable at revision 0002, otherwise 503 |
| POST /api/auth/register | Email, password and preferences | 201 with id, normalized email and kind |
| POST /api/auth/login | Email and password | 200 with token, valid for 15 minutes |
| GET /api/auth/me | Either bearer | 200 with id, email (null for evaluation) and kind |
| POST /api/auth/logout | Either bearer | 204. Revokes all access tokens for that principal |
| GET /api/profile | Either bearer | 200 with user_id, preferences, known_allergens, unknown_allergens and version |
| PUT /api/profile | Regular bearer, full preferences and current version | 200 with updated profile. A city change clears the default address |
| GET /api/addresses | Either bearer | 200 with active owned addresses |
| GET /api/addresses/{id} | Either bearer | 200 with one active owned address |
| POST /api/addresses | Regular bearer, city, address_text, lat and lng | 201 with address. Becomes default if none exists |
| PUT /api/addresses/{id} | Regular bearer, same fields and current revision | 200 with updated address |
| PUT /api/addresses/{id}/default | Regular bearer, no body | 200 with selected address. Revises both affected defaults |
| DELETE /api/addresses/{id} | Regular bearer | 204. Deactivates and clears any default without automatic replacement |
| POST /api/eval/token | Public, preferences only | 200 with only token, valid for one hour |

Preferences require city, diet and allergens. Cities are Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune. Diet is veg, jain, eggetarian or nonveg. Supply up to 32 nonblank allergen terms of up to 64 characters each. Exact duplicates after trimming collapse. Original terms remain available alongside the canonical and unresolved lists. Budget is an optional whole number of rupees from 1 through 100,000. Omitted or null clears the default cap. Clarify spending before future purchases. Never infer permission from a missing cap.

User addresses require nonblank text up to 300 characters, profile city, and numeric latitude and longitude in ±90 and ±180 degrees respectively. Address results include id, revision, city, address_text, lat, lng, is_default, source and coordinates_verified. Coordinates are user-supplied and unverified. The evaluation-only simulated record contains null text and coordinates. For local simulation, issue an evaluation token and read the address list. No geocoder or real destination is needed.

Errors return a short code such as `{"error":"unauthorized"}`. Expect 401 for a failed login or invalid token, 403 for insufficient scope, 404 for an unknown or foreign resource, 409 for duplicate registration or a revision conflict, 413 for oversized bodies, 422 for validation, 429 for rate limits and 503 for database failures.

### Examples

POST /api/eval/token creates a fresh principal, profile, simulated city default and isolated empty cart in one transaction. The known brief requires no other identifiers or credentials.

```json
{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}
```

```json
{"token":"<generated-user-token>"}
```

For registration supply the additional fields shown below. Replace the password placeholder locally. Login uses only email and password and returns the same token envelope.

```json
{"email":"member@example.org","password":"<private passphrase>","diet":"jain","city":"Pune","allergens":[]}
```

An example profile replacement and response follow.

```json
{"version":1,"city":"Pune","diet":"eggetarian","allergens":["Peanuts","other term"],"budget":600}
```

```json
{"user_id":"<uuid>","version":2,"city":"Pune","diet":"eggetarian","allergens":["Peanuts","other term"],"known_allergens":["peanut"],"unknown_allergens":["other term"],"budget":600}
```

## Commerce HTTP API in P4

All routes require a current regular or evaluation bearer. Success is HTTP 200. Field names and bounds are defined in [contracts.py](../backend/app/commerce/contracts.py). Unknown body fields are rejected. Use the IDs from discovery responses.

| Method and path | Input | Result |
| --- | --- | --- |
| GET /api/restaurants | Query filters below | One matching dish per restaurant |
| GET /api/restaurants/{restaurant_id}/menu | Official restaurant ID and query filters | Merchant and matching dishes, including read-only closed menus |
| GET /api/cart | None | Current basket, including empty or blocked lines |
| POST /api/cart/items | dish_id, optional quantity (default 1), limits and write options | Basket after increment |
| PUT /api/cart/items/{dish_id} | quantity, optional limits and write options | Replaced quantity, zero removes |
| DELETE /api/cart/items/{dish_id} | Write options in query | Basket after removal |
| DELETE /api/cart | Write options in query | Empty basket |
| POST /api/orders/preview | Optional JSON with address_id, limits and write options | Five-minute quote using the owned default unless another owned active address is selected |
| GET /api/orders | limit 1–50 (default 20), offset 0–100000 | Receipts newest first |
| GET /api/orders/{order_id} | UUID | Receipt with all elapsed transitions |
| POST /api/orders/{order_id}/cancel | UUID, no body | Cancelled receipt, including repeat requests. Late requests return 409 after recording elapsed transitions |

**Filters.** Use city (profile by default), query (up to 80 characters), cuisine (up to 60), min_price and max_price (inclusive whole rupees per dish), min_rating (0–5), price_band (1–4), spice_level (0–5), jain_friendly and the limits below. Search matches restaurant or dish names and filters restaurant rating. Menu matches dish names and filters dish rating. Only discovery applies availability (open by default, closed or all). A different city is browse-only. Use offset 0–3000 and limit 1–50 (default 20). Rating descends, then merchant ID, price and dish ID ascend.

**Limits.** Set diet, allergens (repeated query parameter or JSON array), budget, under, max_total_paise or max_eta_minutes (1–1440). Use whole rupees 1–100000 for budget and under. For example budget 300 allows 30000 paise and under 300 allows 29999. The exact cap can be 1–10000000 paise. The tightest cap wins. Discovery checks one unit. Positive edits retain stricter explicit limits until the last line leaves. Profile limits are always reloaded. Discovery filters apply to that query and preview limits to that quote. Pass desired limits on add to persist them. Unknown ETA cannot satisfy a deadline.

**Writes.** Supply optional expected_version and idempotency_key in JSON except on DELETE. Keys are 1–100 ASCII letters, digits, dots, underscores, colons or hyphens. Repeating the same owner, operation, key and payload returns the original response, even if the cart later changes or a quote expires. A changed payload conflicts. Use a new key for a new action. Without a key each add increments. Quantities must be integers and the resulting line must be 1–99. Mixed restaurants conflict. Missing destinations permit edits without a deadline but block preview. Removal and clearing remain available for recovery.

For example, request `GET /api/restaurants?diet=veg&under=300&limit=5` then send the selected official dish ID in a POST to /api/cart/items.

```json
{"dish_id":"<selected dish ID>","quantity":1,"limits":{"under":300},"idempotency_key":"example-add-1"}
```

- Discovery returns restaurant (null for search), matches with restaurant, dish, eta and orderable, next_offset, constraints and limitation. Dish price is source INR. ETA includes prep_minutes, travel_minutes, total_minutes, destination_type, model and assumptions.
- A basket contains cart_id, version, restaurant, lines (dish, quantity, unit_paise, subtotal_paise, blockers), total_paise, additional_fees_paise (zero), constraints, blockers, eta and limitation.
- Send `{}` to preview. The response carries confirmation_id, cart, destination, profile_version, approvals_required (two above 200000 paise, otherwise one), expires_at and simulated. A new preview replaces the previous one. The ID alone confers no authorization.
- Receipts include order_id, placed_at, status, events with status and occurred_at, cart, destination and simulated. See the [schedule](../ARCHITECTURE.md#lifecycles). No public approval or placement route exists.
- Business failures include a stable code and safe message, for example `{"error":"closed","message":"This restaurant is closed."}`. Unknown restaurant, dish, line or order returns 404. Unresolved exclusions, missing label metadata or quantity overflow return 422. Conflicts such as diet_conflict, allergen_conflict, different_restaurant, over_budget, cart_changed, key_conflict, too_late and not_cancellable return 409.

## Proposed MCP transport

P3 validates evaluation and regular tokens at the API boundary. The future MCP transport must validate a specific accepted audience and scope. Verify the dashboard lifetime and audience rules before P5. No MCP calls are available yet.

Use Streamable HTTP at `/mcp`. Authenticate every request. Publish JSON Schemas through tools/list. All tools derive the owner from the bearer. Never accept an owner argument. Use structured results and a readable summary. Report business failures with isError, a stable code, safe message and next action. Protocol errors use MCP errors. These are proposed field names pending evaluator checks.

| Tool | Required input | Optional input and behavior |
| --- | --- | --- |
| search_restaurants | none | city defaults to profile, query, cuisine, diet, allergens, price_band (1–4), min_price and max_price (unit INR), min_rating (restaurant, 0–5), max_eta_minutes, limit (20), cursor. Return open matches with IDs and matching dish estimates |
| get_menu | restaurant_id | Same dish filters and paging. Return IDs, variants, price, labels, prep and orderability. A closed menu stays read-only |
| add_to_cart | dish_id | quantity defaults to 1, operation defaults to add. Infer merchant from dish. Return updated cart |
| view_cart | none | Current cart or empty lines, server totals, constraints, version and any blockers |
| preview_order | none | address_id defaults to owned default. Return priced lines, total, destination type, ETA assumptions, confirmation_id, expiry, required approval count and review URL |
| place_order | confirmation_id from preview | Require validated authorization under the P5 protocol still to be verified. Return order_id, immutable receipt and simulated status |
| track_order | order_id | Return own order status, timestamped history and estimate |
| cancel_order | order_id | Optional reason. Cancel only while Placed after advancing due transitions. Repeat cancellation returns prior result |

Apply all active item predicates to the **same dish**. Compute search ETA for one unit of a qualifying dish. Return that dish ID and distinguish the cart estimate. Sort by descending rating then ascending ID and bind cursors to the filters. Bounds are inclusive, with strict language such as “under” enforced separately. Never loosen a profile restriction. Intersect diets, union allergen exclusions and use the tighter spending cap. Reject destination conflicts. Unknown ETA cannot satisfy a hard filter.

For cart edits, add increments the existing line, set replaces it, and remove deletes it. Set with zero also removes. Reject negative, fractional or resulting quantities above 99. Reject mixed merchants without clearing the cart. Resolve ambiguous references with the user. Each accepted change increments the version and invalidates outstanding consent. Optional expected_version detects conflicts. Without it operate on the locked current state.

Support optional idempotency_key on writes. Scope by principal and operation and store the canonical payload digest and result transactionally. A duplicate key with a changed payload conflicts. Otherwise return the first result. Without a key, use the session and stable request ID for a transport retry. A new add request is another increment. Do not blindly retry an ambiguous increment. Reconcile with view_cart. Placement always deduplicates by owner and confirmation, even with a new request ID.

## Delivery simulation and approval

An evaluation destination is a server-owned city record marked simulated, without a street address or personal coordinates. Use the [versioned estimate](database-design.md#availability-and-delivery). No real fulfillment. Regular users select an owned address with an unverified pin.

Genie must enforce [independent approval](security-design.md#independent-approval). The proposed review URL is optional design work. An external evaluator may support only preview_order followed by place_order with confirmation_id. Defer the external mechanism to P5 after official verification. Never count generated prose as human consent.
