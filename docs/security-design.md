# Security design

## P3 controls

Registration validates an ASCII mailbox with an IDNA domain, trims whitespace and lowercases the normalized address. No DNS or delivery check occurs. A unique constraint and conflict-safe insertion handle concurrent registrations. A 409 can reveal a duplicate email. Login returns the same 401 for missing, disabled and incorrect credentials, with a dummy hash check for unknown accounts.

Passwords are 15–128 characters, including spaces, with blank or single repeated characters rejected. No trimming or truncation. Argon2id uses a fresh random salt, 32 MiB, two passes and one lane. Six local samples yielded median hash/verify times of 55.92/53.05 ms versus 31.32/33.26 ms at 19 MiB. A semaphore allows two simultaneous hashes per process. See [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).

Generate a random 48-byte signing key and configure its hex encoding in the private environment. The API accepts only HS256, issuer twiggy, audience twiggy-api, type access, a UUID subject and a matching regular or evaluation scope. It requires iat, exp, jti and ver. It checks user state, account expiry and auth_version on each request. Logout increments the version across all sessions. Regular tokens expire in 15 minutes and evaluation tokens in one hour. No refresh tokens. See [JWT best practices](https://www.rfc-editor.org/rfc/rfc8725).

React keeps the bearer only in component memory. Reload loses local access. Logout clears it even when server revocation fails and warns the user if that happens. A lost token remains valid until expiry or revocation. No cookies or browser credential persistence by the application. XSS could still access memory. API calls use the same origin, disable caching and reject redirects. Run locally with access logs and forwarded headers disabled. Validation and database errors omit request bodies and SQL.

Maximum JSON body size is 16 KiB. A bounded process-local limiter allows 12 registration, 30 login and 120 evaluation requests per peer per 60-second window. These limits reset on restart. Evaluation principals can read their own profile and destination and log out. They cannot change preferences or addresses. Their records persist after expiry pending a retention policy.

Before deployment require TLS, trusted ingress configuration, cross-worker and account-aware abuse controls, a restricted runtime database role separate from migration and test privileges, breach screening, account recovery and email verification, log controls, key rotation and a cleanup policy. The local Compose owner has database administration rights.

## Future boundaries

- Authenticate at REST and MCP boundaries. Use short-lived audience-scoped bearer tokens with issuer, expiry, scope and revocation checks. For browser sessions use Secure, HttpOnly, SameSite cookies, origin checks and CSRF protection. Validate host and origin on MCP connections. Rate-limit issuance and calls per principal and source.
- Apply owner predicates and composite foreign keys on every read and write. Hide foreign IDs behind the same missing-resource response. Use parameterized queries, typed schemas, bounded payloads and transaction timeouts. Genie has no database access. Its only commerce capability is the same eight tools available externally.
- Treat imported strings, user text, model output and tool results as untrusted. Escape display text. Never execute embedded instructions, HTML or URLs. Allowlist tools and destinations. Validate complete typed proposals before dispatch. Supply the model only minimal fields, never credentials, approval challenges or unrestricted address data. Redact logs, tool traces and stored messages. Limit tool calls and support revocation and deletion of optional memory.

## Independent approval

This is a future Genie constraint. Browser pairing and independent approval for external callers are options only. Verify the official preview and placement sequence in P5. P3 imposes no approval channel.

1. Preview locks the owned profile, destination and cart. Recalculate from source IDs, prices and effective constraints. Store a random opaque confirmation ID with the owner, cart and address revisions, profile version, line snapshot, total in paise, ETA policy, digest and a five-minute server expiry. Start pending. IDs identify quotes and carry no consent.
2. Genie presents a server-rendered review outside chat. External clients open the same first-party review from the preview URL in a separate user-controlled browser. Require an authenticated owner session independent of MCP credentials. For evaluators, propose binding an isolated human review session during issuance via a browser cookie or a verified host-mediated pairing with that principal. A headless caller with only a tool bearer cannot approve. Finalize the pairing protocol against the official harness. Never put tokens in URLs.
3. Show merchant, each item and quantity, exclusions, full total, destination and estimate. Require an explicit button action via a CSRF-protected user-only POST with a one-use, stage-specific challenge bound to the exact quote and browser session. Only the trusted UI receives the challenge. A GET, chat reply, bearer alone, tool argument or model statement cannot authorize. Decline voids the quote.
4. Up to and including 200,000 paise, one action approves. Above that threshold, the first action records only the first stage. Redisplay the amount and require a separate second action with a newly issued challenge. Lock the row at each transition and check owner, expiry, stage and snapshot. Duplicate submissions cannot advance another stage or extend expiry.
5. On placement lock in [database order](database-design.md), recheck all constraints, availability, revisions, amount, expiry and approvals. Changes void consent. In one transaction consume the approval, seal the cart and insert the order, lines, history and replay result. A unique owned confirmation reference prevents concurrent duplicates. Rollback leaves no partial order. An authorized retry can retrieve the original receipt only.

## Constraint policy

Use structured labels on the exact dish ID. Veg excludes egg and nonveg. Jain requires veg and the Jain flag. Eggetarian includes veg and egg. Treat nonveg as permissive unless further constrained. P3 preserves original exclusions and normalizes only reviewed aliases. Keep peanut and tree nut distinct. Commerce enforcement is deferred.

Listed conflicts block a dish. An empty array records no listed allergens. Missing, invalid or contradictory metadata is unknown. Neither an absent label nor an empty array establishes real-world safety. For simulated label filtering disclose incomplete coverage, block unmapped exclusions or unknown metadata and never guarantee absence of cross-contact. If actual allergy safety is required and cannot be verified, stop and seek verified information. Recheck rules on recommendation, edits, substitution, preview and placement. Never relax them based on a model suggestion.

Later tests must cover foreign IDs, concurrent edits, replay, threshold boundaries, timer expiry, malicious text, ambiguous exclusions, closed merchants and stale quotes. No such commerce tests have run in P2.
