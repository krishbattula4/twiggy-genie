# Publication and deployment plan

## P6

P6 permits source publication and bounded local developer testing. Before public deployment, verify supported regions, age restrictions including applications likely to be accessed by minors, paid-service requirements for EEA/UK/Swiss users, data rights and one shared usage ledger for every environment. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

## Public source gate

Sitanshu authorized a fresh public krishbattula4/twiggy-genie repository for P2-R. Keep work local until these checks pass.

1. Verify the active GitHub identity, target availability and existing branch, history and remotes. Preserve original work and real timestamps. Do not overwrite a conflicting repository or fabricate history.
2. Review redistribution rights. No affirmative grant was found in the supplied v1 README. Exclude all six originals, archives and all four P1 outputs, including the narrative report. Publish original code, schema references, hashes and acquisition steps only. Keep credentials, environment files other than blank examples, recordings, logs and generated artifacts local.
3. Run the README checks and review evidence and CI. Inspect the complete staged diff, including generated locks. Scan every indexed file for secrets and prohibited content. Resolve findings before commit. Keep scan output free of sensitive values.
4. Create the public repository only after local checks pass. Push main without force. Verify owner, visibility, default branch, HEAD and workflow results separately. Record the remote result in the handoff. If blocked, retain local work and report the exact failure.

## Later deployment gate

Source publication does not authorize a release. No infrastructure, paid service, billing or model traffic is approved. Future deployment needs separate owner approval, verified challenge rules, a zero-cost hosting plan, TLS, restricted database access, managed secrets, request limits, log redaction, recovery testing and migration rollback planning. Confirm evaluation access and data rights before transferring any catalog.

Proposed runtime is a single HTTPS origin with static assets, one ASGI worker and private PostgreSQL. Verify migrations, seed hashes, readiness, stream buffering, provider limits, backups and a rollback to the last compatible application version in an isolated environment first. Stop if cost or rights are uncertain.

## MCP ingress checks for a future Render review

P5 authorizes source publication only. Keep one worker, private PostgreSQL and zero additional spend. Before any later deployment verify current provider terms, capacity and catalog rights. Set MCP_ORIGIN to the single public HTTPS origin without a trailing slash. Preserve Host, Origin, Authorization, Accept, Content-Type and MCP headers to the exact /mcp path. Never forward bearer data elsewhere. Disable request and response logging, caching, redirects and proxy buffering on this route. Trust forwarding information only from a validated proxy. Recheck peer throttling behind the proxy, TLS, cold-start timeout budgets, schema readiness, both client negotiation paths and the complete simulated flow with synthetic data first.
