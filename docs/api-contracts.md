# API contracts

## Implemented HTTP API

Send JSON to the same origin. Protected requests use `Authorization: Bearer <token>`. The server derives ownership. Extra JSON fields are rejected. Responses use no-store caching. The request body limit is 16 KiB.

| Method and path | Input | Success |
| --- | --- | --- |
| GET /api/health | Public | 200 `{"status":"ok"}` without I/O |
| GET /api/ready | Public | 200 `{"status":"ready"}` when PostgreSQL is reachable at revision 0001, otherwise 503 |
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
| place_order | confirmation_id from preview | After independent approval only. Return order_id, immutable receipt and simulated status |
| track_order | order_id | Return own order status, timestamped history and estimate |
| cancel_order | order_id | Optional reason. Cancel only while Placed after advancing due transitions. Repeat cancellation returns prior result |

Apply all active item predicates to the **same dish**. Compute search ETA for one unit of a qualifying dish. Return that dish ID and distinguish the cart estimate. Sort by descending rating then ascending ID and bind cursors to the filters. Bounds are inclusive, with strict language such as “under” enforced separately. Never loosen a profile restriction. Intersect diets, union allergen exclusions and use the tighter spending cap. Reject destination conflicts. Unknown ETA cannot satisfy a hard filter.

For cart edits, add increments the existing line, set replaces it, and remove deletes it. Set with zero also removes. Reject negative, fractional or resulting quantities above 99. Reject mixed merchants without clearing the cart. Resolve ambiguous references with the user. Each accepted change increments the version and invalidates outstanding consent. Optional expected_version detects conflicts. Without it operate on the locked current state.

Support optional idempotency_key on writes. Scope by principal and operation and store the canonical payload digest and result transactionally. A duplicate key with a changed payload conflicts. Otherwise return the first result. Without a key, use the session and stable request ID for a transport retry. A new add request is another increment. Do not blindly retry an ambiguous increment. Reconcile with view_cart. Placement always deduplicates by owner and confirmation, even with a new request ID.

## Delivery simulation and approval

An evaluation destination is a server-owned city record marked simulated, without a street address or personal coordinates. Display “Simulated delivery in {city}” on preview, review and receipt. Use the [versioned estimate](database-design.md#availability-and-delivery). No real fulfillment. Regular users must select a verified owned address.

Genie must enforce [independent approval](security-design.md#independent-approval). The proposed review URL is optional design work. P3 issues no browser pairing, review challenge or approval. An external evaluator may support only preview_order followed by place_order with confirmation_id. Defer the external mechanism to P5 after official verification. Never count generated prose as human consent.
