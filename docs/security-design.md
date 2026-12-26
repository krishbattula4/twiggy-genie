# Security design

## P6

The implemented host consumes a session- and stage-specific user action before dispatch. Gemini sees only allowlisted ordering words and placeholders. The host verifies MCP schemas, typed responses and quote totals. See [Genie security and failure handling](genie.md).

## P3 controls

Registration validates an ASCII mailbox with an IDNA domain, trims whitespace and lowercases the normalized address. No DNS or delivery check occurs. A unique constraint and conflict-safe insertion handle concurrent registrations. A 409 can reveal a duplicate email. Login returns the same 401 for missing, disabled and incorrect credentials, with a dummy hash check for unknown accounts.

Passwords are 15–128 characters, including spaces, with blank or single repeated characters rejected. No trimming or truncation. Argon2id uses a fresh random salt, 32 MiB, two passes and one lane. Six local samples yielded median hash/verify times of 55.92/53.05 ms versus 31.32/33.26 ms at 19 MiB. A semaphore allows two simultaneous hashes per process. See [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).

Generate a random 48-byte signing key and configure its hex encoding in the private environment. Access endpoints accept only HS256, issuer twiggy, audience twiggy-api, type access, a UUID subject and a matching regular or evaluation scope. The server requires iat, exp, jti and ver. It checks user state, account expiry and auth_version on each request. Logout increments the version across all sessions. Regular tokens expire in 15 minutes and evaluation tokens in one hour. Evaluation tokens cannot start or renew customer sessions. See [JWT best practices](https://www.rfc-editor.org/rfc/rfc8725).

## P12-G customer session continuity

A regular password login can request continuity for up to two hours. Regular access tokens still expire after at most 15 minutes. A separate credential holds a random login identifier followed by 256 random bits that change at every renewal. The renewal endpoint accepts it only under the Session scheme. Neither a bearer token nor an evaluation login can renew. A stolen, unused credential can win the first exchange. A customer who suspects compromise should sign in again and log out to revoke all sessions.

PostgreSQL stores a SHA-256 digest, owner, authorization version and fixed expiry for each opted-in login. Renewal locks the owner, checks the account and conditionally replaces the digest in the same transaction. Only one concurrent request can consume a given value. A spent credential returns 401. The winner gets a replacement with the original deadline and an access token clipped to that deadline. Losing a successful response can require password login. Logout increments the account version and deletes the customer's grants. Later password logins remove expired grants for that customer.

Each access token gets a fresh identifier and also names its login (`sid`), signed by the server. The name grants nothing by itself, and it is read from a renewal credential only after the whole credential matched its stored digest. Cloudflare consent is stored under the login and the notice version, so an older page or an older consent cannot allow the current request, and renewal keeps it for at most one hour from acceptance. It never reaches another login, and withdrawal covers every token of the login. Evaluation tokens carry no `sid`. The session endpoint makes no provider calls.

React keeps both credentials in private fields of a single in-memory login. Reads, server event streams and writes share a pending renewal when less than two minutes of access remain. There is no background keepalive. Reads and logout can retry once after a 401. The client never replays business writes automatically. A rejected grant clears the session and prompts for password login.

Reload loses local access. Logout clears it even when server revocation fails and warns the user if that happens. A lost token remains valid until expiry or revocation. No cookies or browser credential persistence by the application. XSS could still access memory. API calls use the same origin, disable caching and reject redirects. Run locally with access logs and forwarded headers disabled. Validation and database errors omit request bodies and SQL.

Maximum JSON body size is 16 KiB. A bounded process-local limiter allows 12 registration, 30 login, 60 renewal and 120 evaluation requests per peer per 60-second window. These limits reset on restart. Evaluation principals can read their own profile and destination and log out. They cannot change preferences or addresses. Their records persist after expiry pending a retention policy.

Before deployment require TLS, trusted ingress configuration, cross-worker and account-aware abuse controls, a restricted runtime database role separate from migration and test privileges, breach screening, account recovery and email verification, log controls, key rotation and a cleanup policy. The local Compose owner has database administration rights.

## Commerce controls in P4

Both token scopes may use the commerce API. Each transaction rechecks the account, takes a profile lock and resolves owned rows. The service never accepts client identity, prices, totals or approval flags. Reads of another owner's order return the same error as a missing order. Unknown destinations have one generic error. Search binds parameters and escapes LIKE wildcards. Descriptions are excluded from commerce queries and responses. The UI renders labels as text.

## MCP transport in P5

The account and MCP endpoints form one Twiggy resource server with audience twiggy-api and the same strictly checked regular or evaluation scope. Both scopes allow commerce. The existing principal verifier checks a single bounded bearer, HS256, issuer, exact audience, type, times, lifetime, user, scope, enabled status, account expiry and auth version. A tool rechecks the locked account. Authorization and Cookie headers are removed before SDK dispatch. Neither a supplied session ID nor tool arguments identify a user. Never enable body or credential logging.

Allow exactly the configured Host and matching Origin if present, with SDK DNS rebinding protection also enabled. Default to http://127.0.0.1:8000. Reject duplicates, null or foreign origins and supplied session IDs. Limit each direct peer to 600 MCP requests per minute and each verified principal to 180. Request bodies are bounded at 16 KiB and ten seconds. Precheck JSON depth before SDK decoding. Commerce SQL uses local five-second statement and two-second lock timeouts. The shared engine allows three connections with five-second pool and connect timeouts. Limit discovery to 50 rows and each compact tool payload to 128 KiB before text duplication. No cross-origin browser access is enabled. Process-local limits and unverified proxy topology still require deployment review.

## Tracking stream replacement

A reconnecting tracker can replace only its own earlier stream. The server matches the authenticated owner first and the random tracker UUID second, after the ownership check on the order. The UUID is not a credential: it grants no access and is meaningless to other customers. It stays in page memory. Replacement does not raise the limits of two streams per customer and sixteen per process, and every attempt still counts toward the request throttles.

## Future boundaries

- Authenticate at REST and MCP boundaries. Use short-lived audience-scoped bearer tokens with issuer, expiry, scope and revocation checks. For browser sessions use Secure, HttpOnly, SameSite cookies, origin checks and CSRF protection. Validate host and origin on MCP connections. Rate-limit issuance and calls per principal and source.
- Apply owner predicates and composite foreign keys on every read and write. Hide foreign IDs behind the same missing-resource response. Use parameterized queries, typed schemas, bounded payloads and transaction timeouts. Genie has no database access. Its only commerce capability is the same eight tools available externally.
- Treat imported strings, user text, model output and tool results as untrusted. Escape display text. Never execute embedded instructions, HTML or URLs. Allowlist tools and destinations. Validate complete typed proposals before dispatch. Supply the model only minimal fields, never credentials, approval challenges or unrestricted address data. Redact logs, tool traces and stored messages. Limit tool calls and support revocation and deletion of optional memory.

## Independent approval

The owner confirmed an external host trust boundary for P5. An authenticated placement call on a reviewed quote attests to host approval. The server cannot verify a person saw or authorized it. A compromised or dishonest bearer holder could simulate approval. Use only trusted hosts. No client parameter selects an authorization mode. REST `POST /api/orders/confirm` carries the signed-in customer's own cart approval through this same adapter. It has the same limits: it accepts no totals, identities or approval flags, and a compromised bearer could simulate approval. There is no signing endpoint.

The external adapter records a stage only after locked validation. For high totals it rotates a private random nonce tagged for external use, returns a separate digest bound to owner, quote, nonce and snapshot, and commits only the first stage. A repeated bare call cannot authorize stage two. A matching challenge on a subsequent call is compared in constant time. Internal signed and external stages cannot be combined. The signed verifier remains available for isolated testing. The internal verifier fails closed without a separate authority key. Tests generate an isolated key and sign assertions in a disposable environment. Leave COMMERCE_APPROVAL_KEY unset locally.

1. Preview locks the owned profile, destination and cart. Recalculate from source IDs, prices and effective constraints. Store a random opaque confirmation ID with the owner, cart and address revisions, profile version, line snapshot, total in paise, ETA policy, digest and a five-minute server expiry. Start pending. IDs identify quotes and carry no consent.
2. The internal approve function requires an HS256 assertion from twiggy-consent for order-approval. It checks owner, quote, digest of the stored snapshot, issuance and expiry, stage and a private one-time challenge in jti. A login token, quote ID, boolean or model statement cannot authorize a purchase.
3. The Genie UI and controller present the exact merchant, lines, total, constraints, destination and estimate outside model control and capture a deliberate user action per stage. Provider function declarations exclude placement. Cart substitutions lock the owned profile and cart, bind both dish IDs to the retry fingerprint, validate final limits and invalidate the quote in the same transaction. Protect that flow against CSRF and replay. Never put credentials in URLs. See the [P6 controller contract](mcp-integration.md).
4. Up to and including 200,000 paise, one action approves. Above that threshold, the first action records only the first stage. Redisplay the amount and require a separate second action with a newly issued challenge. Lock the row at each transition and check owner, expiry, stage and snapshot. Duplicate submissions cannot advance another stage or extend expiry.
5. On placement lock in [database order](database-design.md), recheck all constraints, availability, revisions, amount, expiry and approvals. Changes void consent. In one transaction consume the approval, seal the cart and insert the order, lines, history and replay result. A unique owned confirmation reference prevents concurrent duplicates. Rollback leaves no partial order. An authorized retry can retrieve the original receipt only.

## Constraint policy

Use structured labels on the exact dish ID. Veg excludes egg and nonveg. Jain requires veg and the Jain flag. Eggetarian includes veg and egg. Nonveg permits all three classifications. Intersect saved and explicit diets, union exclusions using reviewed aliases and preserve unresolved terms. Keep peanut and tree nut distinct. Enforce the smallest spending cap in integer paise. Cart edits cannot raise the profile limit.

Listed conflicts block a dish. An empty array records no listed allergens. Missing, invalid or contradictory metadata is unknown. Neither an absent label nor an empty array establishes real-world safety. For simulated label filtering disclose incomplete coverage, block unmapped exclusions or unknown metadata and never guarantee absence of cross-contact. If actual allergy safety is required and cannot be verified, stop and seek verified information. Recheck rules on recommendation, edits, substitution, preview and placement. Never relax them based on a model suggestion.

PostgreSQL tests cover foreign IDs, concurrent edits, replay, the approval threshold, expiry, injected text, unknown labels, closed merchants and stale quotes. Protect stored snapshots and replay rows like other address data. Before deployment define retention and key rotation, limit commerce traffic, separate database roles and review the issuer against [OWASP transaction authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html).
