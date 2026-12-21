# PostgreSQL schema and roadmap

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

## Planned tables

Future migrations must extend carts with effective constraints and an owner/cart/merchant unique key before adding line items.

| Table | Key, fields and relationships | Constraints and query paths |
|---|---|---|
| cart_items | PK(cart_id,dish_id), user_id, restaurant_id, quantity | Composite references to cart and dish in same restaurant. Quantity 1–99 |
| order_confirmations | opaque random id PK, user_id, cart_id/version, address_id/revision, snapshot_digest, profile_version, total_paise, expires_at, state, approved_at?, second_at?, consumed_at? | Owned references to carts and addresses, index user/cart/state and expiry. Unique user/cart/version for live quotes only |
| orders | id, user_id → users, confirmation_id, restaurant_id → restaurants, address_snapshot, total_paise, placed_at, status, schedule_version, idempotency_key, request_digest | Owned confirmation unique, unique user/key and user/id/restaurant. Index user/placed_at |
| order_items | PK(order_id,dish_id), user_id, restaurant_id, quantity, name_snapshot, unit_paise, labels_snapshot | Composite references to order and dish as for cart lines. Immutable |
| order_status_history | PK(order_id,sequence), user_id, status, occurred_at | Owned order FK, unique order/status for monotone simulation |
| conversation_sessions | id, user_id → users, updated_at, revision | Index user/updated_at |
| conversation_messages | PK(session_id,sequence), user_id, role, redacted_content, created_at | Owned session FK. Serialize appends by session revision |
| preference_memory | PK(user_id,key), value, source_order_id, expires_at | Owned order FK, opt-in only. Index expiry. Suggestions cannot relax safety |
| api_usage_records | id, user_id → users, project, model, attempt_id, started_at, latency_ms, reserved_tokens, actual_tokens?, outcome, cost_microunits?, currency? | Unique attempt_id, index project/time and user/time. Missing usage stays unknown |

Seed in one transaction after hash, type, cross-file and count checks. Keep original JSON values including integer prices, arrays, decimal coordinates and ratings using exact NUMERIC. Retain raw source outside Git. Reject conflicts on re-seed, allow identical repeat. No unique names or attribute deduplication. Intent records stay evaluation-only.

Calculate with checked BIGINT paise (price × 100 × quantity). No inferred fees, taxes, discounts or stock. Confirm the fee policy before checkout goes live. Use stable lock order profile → address → cart → confirmation. All cart writes increment version under lock, validate effective constraints, invalidate quotes and commit together. Placement repeats checks and writes items, order, history and consumption in one transaction. Serialize cancellation and status simulation on order row. Test contention with two independent connections.

## Availability and delivery

Preserve is_open and open_hours verbatim. In evaluation mode the flag is authoritative regardless of wall time. Hours are informative because the snapshot has no observation time. Exclude closed merchants from orderable search and reject additions, preview and placement when the flag is false. Recheck under lock. Never let a schedule reopen a closed merchant.

An optional schedule mode outside evaluation additionally checks Asia/Kolkata time from an injected clock. For start < end require start ≤ now < end. For overnight intervals allow now ≥ start OR now < end. Thus 18:00–02:00 includes 01:59 and excludes 02:00. Fail closed on equal or malformed endpoints in this mode.

Proposed estimate v1 uses a city proxy for evaluation only. From all restaurants in the profile city, select the existing restaurant point with the smallest sum of great-circle distances to all others in that city. Break ties by ascending official ID. Cache the selected reference ID by dataset digest and city. Do not store it as a user pin or present it as a home address. Ordinary delivery uses an explicitly confirmed, bounded, same-city user pin.

Use haversine distance in km with radius 6371 km and angles in radians. Assume 20 km/h for simulation. Travel minutes = ceil(60 × distance / 20). ETA minutes = max(line prep_minutes) + travel minutes. Assume parallel preparation with no extra quantity delay. Search estimates one dish, preview recomputes the full cart. Return both components, reference type and model version. Missing inputs yield null and cannot satisfy a deadline. Traffic, routing, queues and bulk preparation are unknown. Label every result as an estimate and never promise an arrival time.
