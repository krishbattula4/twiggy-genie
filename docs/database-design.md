# PostgreSQL schema and roadmap

## P6

Revision 0003 adds genie_sessions, genie_requests and provider_attempts. A session row lock serializes revision claims. The composite request key prevents replay after history trimming. The persistent project ledger accounts for attempts independently of conversation deletion. See [retention and recovery](genie.md#persistence-and-streaming).

Alembic revision 0001 implements the first nine tables using SQLAlchemy 2. Resources use UUIDs and timezone-aware creation timestamps. Profiles share the user's primary key. Arrow targets denote foreign keys. See the [migration](../backend/migrations/versions/0001_foundation.py) and [commands](../README.md).

| Table | Key, fields and relationships | Constraints and query paths |
|---|---|---|
| users | id, kind, normalized_email?, password_hash?, auth_version, disabled, expires_at? | Unique email where present. Evaluators have expiry and no password. Index expiry |
| user_profiles | user_id PK → users, city, diet, default_budget_paise?, version | Four contract diets. Positive cap |
| addresses | id, user_id → users, revision, city, address_text?, lat?, lng?, source, is_default, active | Unique owner/id. One active default per owner by partial unique index. Simulated records have no street or pin. User pins are bounded and unverified |
| restaurants | official id text PK, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band | Check R + three digits, rating 0–5, band 1–4. Index city/is_open/cuisine. ORM requires explicit loading of untrusted descriptions |
| dishes | official id text PK, restaurant_id → restaurants, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating | D + four digits. Positive integer rupees and prep, spice 0–5. JSONB allergen array. Unique restaurant_id/id. Index restaurant_id/veg_type/price |
| allergens | token text PK | Source vocabulary verbatim |
| dish_allergens | PK(dish_id → dishes, token → allergens) | Reverse index token/dish_id. Retain source array independently |
| profile_allergens | PK(user_id → user_profiles, original_term), token? → allergens | Null token preserves an unresolved term |
| carts | id, user_id → users, restaurant_id? → restaurants, destination_id?, state, version | One active per user. Composite owner/destination FK to addresses and unique owner/id |

The migration installs the seven canonical tokens for profiles without needing a private seed. The offline importer checks the same vocabulary and locks catalog tables while inserting or comparing all rows. Profile mutations and default selection lock the owner's profile. Profile and address revisions increment on changes. A later checkout must reject stale revisions.

## Commerce revision 0002

The [second migration](../backend/migrations/versions/0002_commerce.py) adds an empty JSONB constraint object to existing carts and a unique owner/cart/merchant key. It leaves revision 0001 intact. Existing carts retain their versions. The migration test inserts a P3 cart before upgrading, then checks both rollback paths on a disposable database.

| Table | Key, fields and relationships | Constraints and query paths |
|---|---|---|
| cart_items | PK(cart_id,dish_id), user_id, restaurant_id, quantity | Composite references to cart and dish in same restaurant. Quantity 1–99 |
| order_confirmations | opaque id PK, user_id, cart_id/version, address_id/revision, profile_version, snapshot, total_paise, created_at, expires_at, state, challenge and approval/consumption timestamps | Owned cart and address references. Partial unique index permits one live quote per owner/cart. Expiry index |
| orders | id, user_id, confirmation_id, restaurant_id, snapshot, total_paise, created_at, schedule | Unique confirmation and composite owner reference. Index owner/time/id. Status derives from history |
| order_items | PK(order_id,dish_id), user_id, restaurant_id, quantity, name, unit_paise, labels | Composite references to order and dish as for cart lines. Immutable |
| order_status_history | PK(order_id,sequence), user_id, status, occurred_at | Owned order FK, unique order/status for monotone simulation |
| commerce_replays | PK(user_id,operation,key), digest, result | Canonical payload SHA-256 and original JSON response. No token or approval assertion |

The quote snapshot contains the priced cart, effective and explicit constraints, profile version, destination and private pin where applicable. Its digest binds the approval assertion. Order rows store the exact snapshot and a frozen schedule of elapsed seconds. Database triggers reject updates and deletes of receipts, order lines and history. Status insertion requires a legal sequence, an existing non-cancelled predecessor and non-decreasing event time. Replay rows and order snapshots contain private user information and need a retention policy before deployment.

## Future tables

| Table | Key, fields and relationships | Constraints and query paths |
|---|---|---|
| conversation_sessions | id, user_id → users, updated_at, revision | Index user/updated_at |
| conversation_messages | PK(session_id,sequence), user_id, role, redacted_content, created_at | Owned session FK. Serialize appends by session revision |
| preference_memory | PK(user_id,key), value, source_order_id, expires_at | Owned order FK, opt-in only. Index expiry. Suggestions cannot relax safety |
| api_usage_records | id, user_id → users, project, model, attempt_id, started_at, latency_ms, reserved_tokens, actual_tokens?, outcome, cost_microunits?, currency? | Unique attempt_id, index project/time and user/time. Missing usage stays unknown |

Seed in one transaction after hash, type, cross-file and count checks. Keep original JSON values including integer prices, arrays, decimal coordinates and ratings using exact NUMERIC. Retain raw source outside Git. Reject conflicts on re-seed, allow identical repeat. No unique names or attribute deduplication. Intent records stay evaluation-only.

Prices remain whole rupees. Compute line paise as price × 100 × quantity using integers. The simulation adds zero fees, taxes and discounts. Lock the current user, profile, active destination, cart and confirmation in order. Re-read catalog rows under shared locks for final validation. Edits and quote creation serialize per owner. A successful edit increments the version and voids any live quote. Placement consumes the quote, seals the cart, inserts the immutable records and initial event, creates a replacement active cart and writes any replay result in one transaction. Tracking and cancellation lock owned orders before advancing events. History locks a bounded page in consistent descending time and ID order.

## Availability and delivery

Preserve is_open and open_hours verbatim. In evaluation mode the flag is authoritative regardless of wall time. Hours are informative because the snapshot has no observation time. Exclude closed merchants from orderable search and reject additions, preview and placement when the flag is false. Recheck under lock. Never let a schedule reopen a closed merchant.

Operating-hour enforcement is deferred. If later enabled outside evaluation, use Asia/Kolkata and half-open intervals. For overnight intervals allow now ≥ start OR now < end. Thus 18:00–02:00 includes 01:59 and excludes 02:00. Never override a false open flag.

The simulated-v1 estimate uses a city proxy for evaluation only. Among the restaurants in the profile city, select the existing point with the smallest sum of great-circle distances to all others in that city. Break ties by ascending official ID. The bounded process cache uses the ordered city IDs and exact coordinates. The point is never stored as a home address. Regular users supply a bounded, unverified same-city pin.

Use haversine distance in km with radius 6371 km and angles in radians. Assume 20 km/h for simulation. Travel minutes = ceil(60 × distance / 20). ETA minutes = max(line prep_minutes) + travel minutes. Assume parallel preparation with no extra quantity delay. Search estimates one dish, preview recomputes the full cart. Return both components, reference type and model version. Missing inputs yield null and cannot satisfy a deadline. Traffic, routing, queues and bulk preparation are unknown. Label every result as an estimate and never promise an arrival time.

## MCP persistence in P5

Revision 0002 remains the head. The same active cart and confirmation row serve REST and MCP. A private external stage tag fits the existing text nonce column. A second challenge is derived on demand and never stored in plaintext replay results. Completed MCP placements use the mcp_place replay operation and a digest of the confirmation and optional challenge. Stage-one requests always revalidate. Existing unique confirmation, row locks and immutable history apply. No MCP session table or new migration.
