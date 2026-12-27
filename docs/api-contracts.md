# API contracts

## P6

The cart item addition command accepts an optional replace_dish_id. It removes the entire specified line and adds the requested units of dish_id in one transaction. It also accepts an optional also list of up to four more dishes, each with dish_id and quantity 1–99, from the same restaurant. All are added in one transaction or none is. A repeated dish, or also together with replace_dish_id, is refused as invalid_arguments. Ordinary add payloads retain their original replay fingerprints. The authenticated MCP adapter exposes this field on add_to_cart. See [wire semantics](mcp-client-guide.md).

Authenticated GET and DELETE /api/genie read and clear a conversation. POST /api/genie/turn streams request-scoped events. See [payloads, revisions and reconnection](genie.md#persistence-and-streaming).

## Implemented HTTP API

Send JSON to the same origin. Protected requests use `Authorization: Bearer <token>`. The server derives ownership. Extra JSON fields are rejected. Responses use no-store caching. The request body limit is 16 KiB.

| Method and path | Input | Success |
| --- | --- | --- |
| GET /api/health | Public | 200 `{"status":"ok"}` without I/O |
| GET /api/ready | Public | 200 `{"status":"ready"}` when PostgreSQL is reachable at revision 0007, otherwise 503 |
| GET /api/allergens | Public | 200 with labels, reviewed synonyms, terms that need clarification and the message for other terms |
| POST /api/auth/register | Email, password and preferences | 201 with id, normalized email and kind |
| POST /api/auth/login | Email and password. Optional `X-Session-Continuity: 1` for regular customers | 200 with `token`, valid for 15 minutes. Opt-in also returns `renewal` and `expires_in` (access seconds) |
| POST /api/auth/renew | `Authorization: Session <renewal>` only, empty body | 200 with `token`, `expires_in` and a replacement `renewal`. Each grant works once. The deadline stays two hours after password login. 401 on replay, expiry, logout or disabled account. No consent transfer |
| GET /api/auth/me | Either bearer | 200 with id, email (null for evaluation) and kind |
| POST /api/auth/logout | Either bearer | 204. Revokes all access tokens and renewal grants for that principal |
| GET /api/profile | Either bearer | 200 with user_id, preferences, known_allergens, unknown_allergens and version |
| PUT /api/profile | Regular bearer, full preferences and current version | 200 with updated profile. A city change clears the default address |
| GET /api/addresses | Either bearer | 200 with active owned addresses |
| GET /api/addresses/{id} | Either bearer | 200 with one active owned address |
| POST /api/addresses | Regular bearer, city, address_text, lat and lng, optional make_default | 201 with address. Becomes default if none exists or explicitly requested. The same address text in the same city updates the saved address. 409 with `outside_delivery_area` when the spot is outside the delivery area |
| POST /api/addresses/check | Regular bearer, city, lat and lng | Says whether the spot can be served. Saves nothing |
| POST /api/addresses/simulated | Regular bearer, no body | 201 with existing or new owned simulated city destination, selected as default |
| PUT /api/addresses/{id} | Regular bearer, same fields and current revision | 200 with updated address |
| PUT /api/addresses/{id}/default | Regular bearer, no body | 200 with selected address. Revises both affected defaults |
| DELETE /api/addresses/{id} | Regular bearer | 204. Deactivates and clears any default without automatic replacement |
| POST /api/eval/token | Public, preferences only | 200 with only token, valid for one hour |

Preferences require city, diet and allergens. Cities are Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune. Diet is veg, jain, eggetarian or nonveg. Supply up to 32 nonblank allergen terms of up to 64 characters each. Exact duplicates after trimming collapse. Original terms remain available alongside the canonical and unresolved lists. Budget is an optional whole number of rupees from 1 through 100,000. Omitted or null clears the default cap. Clarify spending before future purchases. Never infer permission from a missing cap.

User addresses require nonblank text up to 300 characters, profile city, and numeric latitude and longitude in ±90 and ±180 degrees respectively. Address results include id, revision, city, address_text, lat, lng, is_default, source, coordinates_verified and deliverable. `deliverable` is false for an address saved earlier that is outside the delivery area. Coordinates are user-supplied and unverified. The simulated record contains null text and coordinates and uses the catalog medoid. An evaluation token provisions its simulated destination automatically. Regular users can explicitly select a city simulation or save their own pin after granting browser location permission or entering coordinates manually. Coverage is checked by shared commerce services.

Errors return a short code such as `{"error":"unauthorized"}`. Expect 401 for a failed login or invalid token, 403 for insufficient scope, 404 for an unknown or foreign resource, 409 for duplicate registration or a revision conflict, 413 for oversized bodies, 422 for validation, 429 for rate limits and 503 for database failures.

### Examples

POST /api/eval/token creates a fresh principal, profile, simulated city default and isolated empty cart in one transaction. The known brief requires no other identifiers or credentials.

```json
{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}
```

```json
{"token":"<generated-user-token>"}
```

For registration supply the additional fields shown below. Replace the password placeholder locally. Login uses the same token envelope by default. For password login with continuity, replace both in-memory credentials after each successful exchange. Discard the old grant. Never send a grant as a bearer or store it in a URL.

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
| POST /api/orders/confirm | confirmation_id, idempotency_key (UUID), optional second_challenge. Extra fields such as totals return 422 | `placed` with the receipt, or `second_approval_required` with second_challenge above ₹2,000 |
| GET /api/orders | limit 1–50 (default 20), offset 0–100000 | Receipts newest first |
| GET /api/orders/{order_id} | UUID | Receipt with all elapsed transitions |
| POST /api/orders/{order_id}/cancel | UUID, no body | Cancelled receipt, including repeat requests. Late requests return 409 after recording elapsed transitions |

**Filters.** Use city (profile by default), query (up to 80 characters), cuisine (up to 60), min_price and max_price (inclusive whole rupees per dish), min_rating (0–5), price_band (1–4), spice_level (0–5), jain_friendly and the limits below. Search matches restaurant or dish names and filters restaurant rating. Menu matches dish names and filters dish rating. Only discovery applies availability (open by default, closed or all). A different city is browse-only. Use offset 0–3000 and limit 1–50 (default 20 for search, 50 for a menu, which holds every dish of an official restaurant). Rating descends, then merchant ID, price and dish ID ascend.

**Viewing with an unclear allergy.** An unresolved allergen term returns 422 `allergen_unknown` from discovery, suggestions, group menus, cart additions and checkout. The two restaurant reads accept `view_only=true` for the website. They then list dishes with `orderable` false on every match, hide labels the term might include, and still return the term in `constraints.unresolved`. MCP tools have no such option.

**Limits.** Set diet, allergens (repeated query parameter or JSON array), budget, under, max_total_paise or max_eta_minutes (1–1440). Use whole rupees 1–100000 for budget and under. For example budget 300 allows 30000 paise and under 300 allows 29999. The exact cap can be 1–10000000 paise. The tightest cap wins. Discovery checks one unit. Positive edits retain stricter explicit limits until the last line leaves. Profile limits are always reloaded. Discovery filters apply to that query and preview limits to that quote. Pass desired limits on add to persist them. Unknown ETA cannot satisfy a deadline.

**Writes.** Supply optional expected_version and idempotency_key in JSON except on DELETE. Keys are 1–100 ASCII letters, digits, dots, underscores, colons or hyphens. Repeating the same owner, operation, key and payload returns the original response, even if the cart later changes or a quote expires. A changed payload conflicts. Use a new key for a new action. Without a key each add increments. Quantities must be integers and the resulting line must be 1–99. Mixed restaurants conflict. Missing destinations permit edits without a deadline but block preview. Removal and clearing remain available for recovery.

For example, request `GET /api/restaurants?diet=veg&under=300&limit=5` then send the selected official dish ID in a POST to /api/cart/items.

```json
{"dish_id":"<selected dish ID>","quantity":1,"limits":{"under":300},"idempotency_key":"example-add-1"}
```

- Discovery returns restaurant (null for search), matches with restaurant, dish, eta and orderable, next_offset, constraints and limitation. Dish price is source INR. ETA includes prep_minutes, travel_minutes, total_minutes, destination_type, model and assumptions.
- User-supplied destination pins are eligible for simulated estimates within the city's catalog radius (the farthest restaurant from its medoid). This conservative radius supports simulation only. Outside it, `destination_type` is `outside_catalog_coverage`, travel and total are null, and deadline filtering and preview reject with `eta_unknown`. Evaluation continues to use its city medoid and the 20 km/h simulation.
- A basket contains cart_id, version, restaurant, lines (dish, quantity, unit_paise, subtotal_paise, blockers), total_paise, additional_fees_paise (zero), constraints, blockers, eta and limitation.
- Send `{}` to preview. The response carries confirmation_id, cart, destination, profile_version, approvals_required (two above 200000 paise, otherwise one), expires_at and simulated. A new preview replaces the previous one. The ID alone confers no authorization.
- Receipts include order_id, placed_at, status, events with status and occurred_at, cart, destination and simulated. See the [schedule](../ARCHITECTURE.md#lifecycles). Order history, single-order reads and the status stream also include `simulation` with `server_time` and `due`, the simulator's deadline for each stage. It drives the on-screen countdown and is separate from the real-world estimate in `cart.eta`. Checkout replies and MCP receipts do not include it. The customer cart approves through POST /api/orders/confirm, which uses the same validation, stages and idempotent placement as MCP place_order. After an uncertain response, repeat the identical request with its original idempotency_key.
- Business failures include a stable code and safe message, for example `{"error":"closed","message":"This restaurant is closed."}`. Unknown restaurant, dish, line or order returns 404. Unresolved exclusions, missing label metadata or quantity overflow return 422. Conflicts such as diet_conflict, allergen_conflict, different_restaurant, over_budget, cart_changed, key_conflict, too_late and not_cancellable return 409.

## Authenticated MCP in P5

See the [wire contract and safe workflow](mcp-client-guide.md) for all eight tools, arguments, typed responses, error codes and retries. Use POST /mcp with the same regular or evaluation bearer as REST. The backend has one strictly checked audience. Per-user authentication also applies to discovery, initialization and notifications. There is no transport session or request-ID replay cache.

Preview returns a five-minute owner-bound confirmation_id. It does not order. After review and approval the external host deliberately invokes place_order with the ID. Above ₹2,000 wait for a second approval before returning the server's second_challenge on a second invocation. No client claim can waive validation. Exact completed keyed retries replay the original receipt. Other attempts to reuse a consumed quote fail with confirmation_used. This is a simulated host attestation protocol. See [consent boundaries](security-design.md#independent-approval).

## P7 order status stream

`GET /api/orders/{order_id}/stream` requires the same bearer as other owner-scoped REST reads. Missing/invalid authentication returns 401; missing or foreign orders return 404. Sends `order_status` with the trusted receipt and a connection-local sequence, `tracking_complete` at DELIVERED/CANCELLED, and `reconnect` when the 90-second window ends. Sequence restarts on reconnect; each connection starts with the latest snapshot, not replayed event IDs. A 15-second comment heartbeat keeps idle connections active. Authorization is revalidated at each 1.5-second poll; expiry/revocation/disablement emits an `error` event and closes. No bearer goes in a URL.

Responses use no-store and disable proxy buffering. Admission allows two concurrent streams per owner, sixteen per process, thirty connection attempts per owner/minute and sixty per direct peer/minute; exhausted admission returns 429 with Retry-After. When the stream slots are full, Retry-After is the time until the relevant oldest stream must end. For request throttles it is 60 seconds. A 95-second transport deadline also bounds blocked writes. Short-lived database sessions close between polls. These process-local limits assume one worker; proxy behavior must be verified before deployment.

A client may send `X-Tracking-Connection`, a random UUID identifying one tracker on one page. When the same customer reconnects with the same UUID, the server closes that tracker's earlier stream with a `replaced` event and reuses its slot. This is needed because a proxy can hide a dropped connection from the server. Authentication, ownership and throttles are checked first. Another customer, or another tab with its own UUID, is never affected. An invalid UUID returns 422. Without the header the previous behavior applies.

The browser reconnects by itself after a drop, a refused request or 40 seconds of silence. It allows up to 8 retries after drops and 12 after refusals, and starts counting again once a connection has been stable for 10 seconds. It never retries before Retry-After has passed. After each wait it reads the order once, so a missed delivery is still shown. When the limit is reached, it stops and offers Refresh.

## P8 discovery additions

REST and MCP discovery/menu filters accept inclusive `min_spice` and `max_spice` in 0–5, alongside the existing exact `spice_level`. Reject reversed ranges or an exact value outside the requested range. Spice zero remains source metadata with unverified meaning. An optional `conflict_summary` accompanies an empty first page when verified safety/total exclusions exist: aggregate diet/allergen/unknown-metadata/budget/ETA counts only. It never exposes excluded item names, IDs, prices or descriptions. A missing item does not imply an allergen conflict. The eight MCP tool names, required arguments and evaluation token endpoint remain unchanged.

## Group menu and progress

`GET /api/groups/{id}/menu` lists open restaurants and dishes that suit every member. Members only. Optional parameters are `query` (dish, restaurant, cuisine or veg terms), `restaurant_id`, `suggested` and `limit` (1 to 60). Once the basket has a dish, the reply always covers that restaurant and `fixed` is true. Each dish has `affordable`, which is false when one more would exceed the group cap or a saved budget. The combined restrictions are not returned, because they could reveal another member's profile.

`needs_clarification` in a group reply is true when a member's allergy term is unresolved. It does not name the member or the term.

`GET /api/groups/{id}` includes `progress` for every member after placement. It holds `status`, `placed_at`, `events`, `simulation` and `cart.eta`. The order ID and destination stay with the host. Group reads and edits have separate rate limits.
