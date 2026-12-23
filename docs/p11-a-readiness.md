# P11-A hosted Gemini preparation - 2026-12-22

The owner authorized local preparation in P11-A and source publication to
`main` in P11-A.2. `AI_ENABLED=false` remains the default. Permanent migration,
transfer, deployment and provider traffic require separate approval.

## Reused evidence and remaining limits

Reuse P6's shared commerce/consent services, bounded SDK transport and serialized
quota reservation; P8's permanent attempt accounting and separate budget tags; and
P10's verified TLS, direct-migration/pooler-runtime separation and publication gates.
The eight MCP schemas and `/api/eval/token` are unchanged. Earlier evaluations
remain historical evidence; the revised provider input has no live quality result.

The last documented permanent ledger observation (P8/P9) was 26 rows: 19 historical
P6 and seven P8, including a retained HTTP 503 failure. That is not a fresh count.
P6 has a 40-attempt lifetime cap; P8 has a separate 24-attempt cap. Untagged rows
remain P6. Both models/scopes share 12 attempts and 200,000 reserved input tokens
per rolling minute, 400 attempts per Pacific day and every Retry-After block.
Attempts, including unknown/crashed usage, are never reset to recover quota.

## Eligibility and privacy

Reviewed on 2026-12-22: Google requires adult use and excludes clients likely to
serve minors. Users must be in supported regions; EEA/UK/Swiss availability requires
Paid Services. Unpaid input/output can support product improvement and human
review; personal, confidential and sensitive submissions are prohibited.
[Terms](https://aistudio.google.com/docs/terms),
[available regions](https://aistudio.google.com/docs/available-regions).

This preparation permits only independently verified adult users currently in India,
with reviewed server regions IN/SG/US. Other regions, missing evidence and expired
reviews use local mode. Do not infer location from saved delivery city or untrusted
headers. Do not infer age from account creation. An adult checkbox alone does not
establish that a public food application meets the audience restriction. The owner
must first establish a restricted eligible audience and trusted verification process;
an unrestricted public launch remains blocked even if some accounts have grants.

The operator records `provider_eligibility` in the permanent ledger: authenticated
user UUID, validated access-token ID (jti), adult verification, country, informed
unpaid-processing consent, verification time and expiry within one hour of
verification. No birth date, identity document, address or raw
geolocation is stored there. Renewal requires fresh verification; delete a grant or
set consent false to revoke it. There is deliberately no public grant endpoint, and
client-supplied eligibility fields are rejected. Grants are not transferred from the
source: hosted users must be verified again. A new login requires fresh verification. Server-wide terms/audience/billing
review expires within 30 days of its recorded start. Verify zero pricing, model availability and billing-off
status manually before issuing that review; code cannot inspect the provider account.

On each request, the adapter checks server policy, authenticated owner grant,
active ledger and pinned instance ID, then checks them again during reservation.
Missing keys, unavailable ledger checks, ineligible/uncertain users and inactive
ledgers raise the local-only signal before a model attempt. The controller retains
its deterministic parsed operation and consent path. GET Genie reports local mode
for an ineligible owner. A quota refusal or actual provider failure still stops the
turn; it never triggers a model retry, alternate model or continuation.

The adapter projects the ordered request onto a short allowlist of ordering words
and sends the prior operation, edit, whether options were shown, and any pending
dish, line, quantity or swap reference. For a numeric clarification reply it can
send the word `number`. Other clarification categories, numeric values, names,
diet, allergens, locations, prices, user/token IDs, tool results and free text
stay local. A turn without usable ordering language stays local. Tool declarations
are sorted independently of the host's predicted action. The model can propose
a function and search focus. Parsed authority, constraints and consent still
bound execution. The wire tests exercise the installed SDK with synthetic
responses. The revised prompt has no measured live model accuracy.

## Transfer protocol and failure recovery

Revision `0005` adds a singleton ledger control row with distinct instance and
lineage UUIDs. Every new/migrated database starts **unconfigured**, blocking provider
reservations without touching attempt rows. No automatic adoption/bootstrap exists.
Only disposable test fixtures activate fresh synthetic ledgers directly.

`backend/provider_ledger.py` is a manual operator, not application startup code.
It never migrates schemas, seeds catalogs or calls Gemini. It requires explicit
`LEDGER_SOURCE_*` and `LEDGER_TARGET_*` secrets with no `.env` fallback. Source is
loopback-only; target must be a direct `.neon.tech` host (not `-pooler`) with
`verify-full` and locked Certifi roots. Errors print one fixed category, never SQL,
connection strings or rows. Status prints only IDs/state/count/digest metadata.

1. **Freeze source transaction.** After all writers have stopped/drained and their
   access is revoked, take the shared quota advisory lock and an exclusive attempt
   table lock. Bind one transfer UUID to one destination instance UUID.
   Record a complete-row digest/count and freeze time without changing an attempt.
   Commit this durable fence first. Repeating the identical freeze is a no-op;
   another destination/transfer is refused. Empty sources are refused.
2. **Copy destination transaction.** Verify the source's committed frozen receipt
   and complete snapshot. Refuse a nonempty/unrelated destination. Reject a target with pre-existing grants. Copy all seven
   original attempt columns using PostgreSQL text for lossless JSONB numerics, including UUIDs, microsecond timestamps, JSONB
   results/tags, reservations and nullable retry timestamps. Compare every row and
   the digest before committing the destination as **staged**. The temporary active
   state needed by its insert trigger is inside this same transaction and cannot
   become visible independently. An exception rolls back inserts and metadata.
3. **Activate destination transaction, separately.** Recheck the still-frozen source,
   pinned destination, receipt and exact staged snapshot, then mark destination
   **active**. Repeating copy/activate validates the same historical rows and never
   overwrites newer attempts. A different destination is refused.

There is no atomic transaction spanning local PostgreSQL and Neon. Monotonic
freeze-first ordering intentionally accepts an availability gap, keeping at most
one authorized ledger writable. Lock waits are bounded at five seconds and SQL
statements at 30 seconds. A failed/ambiguous freeze/copy/activation is investigated
using status and retried with the **same** IDs; never create a fresh ledger, thaw
the source or merge conflicting rows. Database triggers reject INSERT/UPDATE/DELETE
on frozen/staged/unconfigured attempts, including older application writers.
TRUNCATE is always refused. A frozen control row cannot be edited/deleted/thawed.
An internal ID table protects migrated and imported records after activation, including unsettled rows. A transferred target checks the transaction-local writer pin and locks the matching current session grant at insertion. A completed reservation is the dispatch boundary. Revocation fences subsequent reservations and cannot recall a request already admitted. Downgrade locks the affected tables and refuses a configured ledger, existing grant or attempt.

Quiescence is an explicit operational prerequisite, not proof inferred from a
CLI flag: no table lock can stop a provider request already reserved and about to
leave an old process. Stop every app, evaluator and developer process, remove their
provider credentials, drain in-flight work and revoke/terminate old DB sessions
before freezing. Retain incomplete reservations unchanged; investigate them privately.
Runtime roles must not own these tables/functions, be superusers, alter triggers,
write ledger metadata/eligibility or create schemas. Operator/owner compromise is
outside this application fence. Never run an AI-enabled restored snapshot/Neon
branch/clone: a physical clone also copies the instance UUID. Restores remain
isolated, credential-free and AI-disabled until separately reconciled and approved.

## Exact manual sequence after separate owner approval

Do not run these steps during P11-A preparation. Do not activate with pending tests.

1. Use the existing Python 3.11.8 project venv. On Windows grant narrowly scoped
   execution of the named check when the sandbox cannot reach its base interpreter.
   Run README checks and the targeted command below against local disposable PostgreSQL. Verify all
   six originals before any catalog regeneration. Resolve every failure and review
   the complete diff. Confirm catalog rights, hosting approvals, zero-cost plan,
   Neon TLS/pooler interoperability, proxy trust, SSE and P10 remote acceptance.
   Any model traffic needs its own bounded authorization; no smoke runs implicitly.
2. Establish the adult-only eligible audience and current regional/privacy consent
   process. Verify current terms/pricing, exact project/key, billing disabled and
   all out-of-band usage. Use the same single provider project for every authorized
   environment. Stop if its historical usage cannot be reconciled. No paid fallback.
3. With AI disabled everywhere and all old writers drained/revoked as above, back
   up the permanent source privately. Obtain separate authorization for transferring
   usage metadata to Neon; this procedure transfers **no catalog or user grants**.
   Use an operator role distinct from runtime. Apply Alembic through `0006` for
   P11-C.2, including revision `0005`, to the source and approved empty target
   (target via direct host, `PGSSLMODE=verify-full`).
   Run `current` and `check` on each. The P10 `0004` expectation is superseded.
4. In an operator shell set `AI_ENABLED=false`. Supply **all** of these variables
   privately (no credentials on command lines or in chat):
   `LEDGER_SOURCE_HOST`, `LEDGER_SOURCE_PORT`, `LEDGER_SOURCE_DB`,
   `LEDGER_SOURCE_USER`, `LEDGER_SOURCE_PASSWORD`, and corresponding
   `LEDGER_TARGET_HOST/PORT/DB/USER/PASSWORD`. Source host must be `127.0.0.1` or
   `localhost`; target host must be Neon direct. These prefixes apply only to the
   transfer CLI. Alembic separately uses the ordinary `POSTGRES_*` settings.

   ```powershell
   $python = 'backend/.venv/Scripts/python.exe'
   $env:AI_ENABLED = 'false'
   & $python backend/provider_ledger.py status --side source
   & $python backend/provider_ledger.py status --side target
   $transferId = [guid]::NewGuid().ToString()
   $destinationId = '<target instance_id from status>'
   & $python backend/provider_ledger.py freeze --transfer-id $transferId --destination-id $destinationId --confirm-quiesced
   & $python backend/provider_ledger.py copy --transfer-id $transferId
   & $python backend/provider_ledger.py status --side source
   & $python backend/provider_ledger.py status --side target
   ```

   Stop after any nonzero exit. Retain IDs/digests privately for recovery. Require
   source `frozen`, target `staged`, identical current digests/counts and matching
   transfer/lineage/destination receipt. Reconcile current counts with historical
   P6/P8 evidence privately; do not assume the old count is current. No AI traffic.
5. Review that evidence and confirm every environment is still disabled. Execute
   the separate ledger activation (this does **not** enable AI):

   ```powershell
   & $python backend/provider_ledger.py activate --transfer-id $transferId
   & $python backend/provider_ledger.py status --side source
   & $python backend/provider_ledger.py status --side target
   ```

   Source must remain frozen, target active, original rows/digest unchanged. Do not
   downgrade the source or restore it into an active environment. After activation,
   failures keep AI off on both sides; fix forward on this destination. A subsequent
   move needs another reviewed freeze/copy, not restoration of the earlier source.
6. Configure a restricted runtime role on the target, distinct from table owner.
   In addition to reviewed commerce grants, it needs SELECT on `provider_ledger`
   and `provider_eligibility`. Grant SELECT and INSERT on `provider_attempts` and
   UPDATE only on its `result` and `retry_at` columns. Give the runtime no privileges
   on `provider_retained_attempts`. P11-C.2 needs SELECT, INSERT and DELETE on
   `cloudflare_session_consents` for the separately scoped authenticated
   Cloudflare service. See [Cloudflare activation](p11-c-workers-ai.md). Check for broader inherited and PUBLIC grants
   using the actual runtime credentials.
   Revoke ledger metadata/eligibility writes, attempt DELETE/TRUNCATE, schema CREATE,
   migration and database-creation privileges. Test actual role denials, including
   trigger alteration; never test using the operator owner as runtime. Keep source
   runtime access revoked. All authorized provider callers must use this destination
   and pin `PROVIDER_LEDGER_ID` to its **instance_id**, not lineage or source ID.
7. For each independently verified authenticated user, use the private operator SQL
   console on the permanent target. Obtain the authenticated user UUID and token
   jti from the verified signed session in the trusted operator workflow. Record
   only those identifiers after verifying current presence, age and consent.

   ```sql
   INSERT INTO provider_eligibility
     (user_id,token_id,adult_verified,country,unpaid_consent,expires_at)
   VALUES ('<verified authenticated user UUID>','<verified token UUID>',true,'IN',true,now()+interval '1 hour')
   ON CONFLICT (user_id) DO UPDATE SET token_id=EXCLUDED.token_id,
     verified_at=EXCLUDED.verified_at,adult_verified=EXCLUDED.adult_verified,
     country=EXCLUDED.country,unpaid_consent=EXCLUDED.unpaid_consent,
     expires_at=EXCLUDED.expires_at;
   ```

   No public signup/evaluation identity is automatically eligible. Grant only the
   verified restricted session; revoke immediately when location/consent changes.
   If current presence or audience controls are uncertain, leave grants absent.
8. In the server secret manager manually set the verified key/model, target runtime
   `POSTGRES_*` (pooler only after acceptance), `PGSSLMODE=verify-full`,
   `PROVIDER_LEDGER_ID`, `GEMINI_ADULT_ONLY_REVIEWED=true`,
   `GEMINI_BILLING_DISABLED=true`, `GEMINI_SERVER_REGION` to the verified IN/SG/US
   egress country. Set `GEMINI_UNPAID_REVIEW_FROM` and `GEMINI_UNPAID_REVIEW_UNTIL`
   to aware ISO timestamps spanning at most 30 days from the actual review. Keep `AI_ENABLED=false` while checking missing/expired/revoked eligibility
   in local mode. No flag is evidence of account billing or audience compliance.
9. Only after **distinct final approval for model traffic/deployment**, enable AI
   manually on the one approved runtime and restart it. Keep all local/evaluation
   copies disabled and unkeyed. Execute only the separately approved bounded test,
   reconcile its permanent reservation, and stop on an error. The old P6/P8 CLI
   opt-in flags alone no longer authorize a call: the new global policy, pinned
   transferred ledger and owner grant also apply. No unbounded hosted production
   allowance is added; the original P6/P8 caps remain. Disable AI and remove the key
   immediately if eligibility or accounting is uncertain; never switch ledgers.

   The historical P6/P8 automated live utilities also require a loopback permanent
   ledger and create new disposable identities without operator grants. They cannot
   be used as the hosted activation test. They remain blocked after this cutover;
   a future evaluator adaptation needs separate review. Use an authenticated hosted
   session granted manually before sending its explicitly authorized test request.

## Local checks and blockers

Targeted regression command using the existing venv (SDK network is mocked):

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests/test_provider_readiness.py backend/tests/test_provider_policy.py backend/tests/test_genie.py backend/tests/test_genie_stream.py backend/tests/test_p8_audit.py backend/tests/test_mcp.py backend/tests/test_mcp_live.py backend/tests/test_database.py -q
```

The independent audit in [the requirements checklist](requirements-checklist.md)
records local tests, restricted-role coverage and remaining release gates. The
earlier interpreter failure was specific to sandbox access. Hosted database,
network and model acceptance require separate approval.

Other blockers: independent audience/age/current-region/consent verification,
fresh billing/pricing/quota reconciliation, owner authorization to transfer ledger
metadata, hosted role-denial/recovery tests and all outstanding P10 deployment and
catalog-rights gates. This phase authorizes none of them. Stop for owner approval.
