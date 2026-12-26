# Decision log

## P11-C.2 - 2026-12-23

Human direction: resolve individual Cloudflare operator grants and pilot quotas
locally before publication. Keep provider restrictions, signed identity,
revocation, privacy and the permanent ledger intact. Record actual prior import
and smoke evidence. No hosted changes or model requests were authorized.
Engineering decisions: a separate versioned, expiring signed-session consent
table with a database admission fence avoids changing the operator-managed Gemini
grant semantics. The existing account-wide lock, bounded request projection,
permanent reservation and receipt remain authoritative. Production reserves
200 neurons per attempt within 9,000 neurons per rolling day plus dispatch
margin, allows six account-wide attempts per minute with at most three recent
unsettled reservations, and limits each authenticated owner to two/minute and
twelve/day across logins. Pilot remains at its 1,000-neuron daily and 24-attempt
lifetime caps; modes share daily accounting. Exhaustion falls back to the existing
deterministic commerce controller. [Terms and activation](p11-c-workers-ai.md) ·
[Observed results and evidence gaps](requirements-checklist.md#p11-c2-local-release-blocker-fixes-2026-12-23).

## P11-A - 2026-12-22

Human direction: explicitly authorize hosted Gemini readiness preparation locally;
keep AI disabled, preserve MCP/safety, make no model calls or cloud writes, upgrade
no dependencies, commit/push nothing and stop for approval. This is preparation,
not release approval. Engineering decisions: use monotonic freeze/copy/stage/activate
instead of pretending two independent databases share an atomic commit; bind the
irreversible source fence to one destination identity; retain every original attempt
column and compare receipts on retry; leave failures unavailable rather than thaw
or merge. Require externally verified restricted adult India users, expiring private
operator grants and server review; uncertain eligibility remains deterministic.
Remove all conversation-derived provider content in favor of fixed operation phrases.
The new prompt needs separate quality validation. Runtime tables/roles, audience
controls, provider account checks and cloud execution remain manual approval gates.
See [P11-A runbook and limits](p11-a-readiness.md).

## P6-R

Use one transactional substitution in the shared cart service. A ₹100 to ₹200 swap under a ₹250 limit proved the intermediate-basket check could reject an affordable order. Preserve the original add fingerprint for older retry keys. Keep the 15-second cancellation policy and provide immediate receipt actions.

## P6 · historical decision

Sitanshu authorized P6 engineering and bounded free-tier developer testing. Use one provider selection per turn, reuse all eight MCP contracts and add the replacement before removing the original during swaps. Keep the 15-second cancellation window and display the action immediately after placement. See [agent design and limitations](genie.md).

## 2026-12-21 · Owner decisions

Sitanshu accepted P1 and requested recovery of the interrupted P2 foundation. Preserve existing work, leave the dataset local, use the normal Python launcher and spend ₹0. Proceed with a public source repository after review. No billing, deployment, automatic model calls or P3 work. The owner supplied the Gemini dashboard quotas recorded in the [AI log](ai-usage-log.md).

## 2026-12-21 · Engineering decisions

- The earlier npm log contains EACCES on fetches. The recovered session independently encountered a Windows sandbox setup failure before PowerShell started. The exact underlying cause is unresolved. Use scoped approvals. The exact project was already trusted by Git. No global policy changes.
- Retain the P2 backend, shell and pinned direct versions. Lock Windows and Linux wheels by hash and use npm ci. ESLint 9.39.2 produced an unsupported-version warning. Review an upgrade separately. Playwright's initial Windows server command failed with forward slashes. Native path separators fixed it. The live browser test now exercises the Vite proxy.
- Preserve the P1 baseline. Compare regenerated outputs to independent digests even when local reports are absent. Derive the catalog example and prevailing description template from verified input. Keep all reports local. No redistribution grant was evident in the supplied material.
- Use a simulated city reference for evaluation and keep schedules informational there. Require independent human approval for both client types. Keep pricing and safety in shared services. These are engineering proposals pending compatibility checks, not owner approval for implementation.
- Use a single genuine initial commit on the existing main branch and the authenticated account's GitHub noreply address for public commit privacy. Do not backdate or reconstruct a fictional sequence.

## 2026-12-21 · P3 authorization and decisions

Sitanshu approved P3 and publication of verified work. The phase covers PostgreSQL, the catalog, authentication, profiles, addresses and a basic account form. Keep the ₹0 ceiling and stop before P4. No deployment, model calls, billing or additional agent work.

- Develop against the project PostgreSQL 17 service. Use generated temporary database names for tests, including the downgrade. Persist only the seeded catalog in the development database during verification.
- Use integer rupees for the API budget and integer paise in profiles. Cap the optional default at ₹100,000. Preserve unresolved terms. Ordinary addresses require a user pin. Evaluation users receive a simulated city without invented coordinates. Their profile and destination are read-only for the lifetime of the token.
- Use 15-minute regular tokens in browser memory. A reload requires another login. Explicit logout increases the account version across sessions. One-hour evaluation tokens share the account expiry instant. Durations and limits are engineering choices.
- The brief specifies the evaluation JSON shape. No separate local dashboard specification was found. Preserve all eight MCP names. A mandatory independent browser flow could prevent an external evaluator from placing an order using only preview_order and place_order with a valid confirmation_id. No extra protocol is imposed. Verify the official contract in P5 before deciding how external authorization works. Genie must still require explicit human consent and a second approval above ₹2,000.

## P4 · 2026-12-22

Sitanshu approved shared commerce and a minimal local UI through P4. These engineering decisions remain subject to dashboard verification.

- Use one restaurant per active cart. Serialize writes per owner. Store retry results transactionally and require a fresh quote after changes. Retain request restrictions through positive edits, including the stricter paise cap for “under”.
- Keep the source open flag authoritative. Use the existing city medoid for simulated destinations, maximum preparation plus great-circle travel at 20 km/h and zero additional fees. Hours are descriptive. Never interpret a source description as an instruction.
- Keep one five-minute quote per cart. Internal approval validates independent signed, rotating challenges. Tests alone simulate the trusted issuer. No public placement route or extra mandatory evaluator step. Resolve the preview_order and place_order compatibility risk in P5 without weakening Genie's user-action requirement.
- Progress simulated orders on demand using stored deadlines. Allow cancellation only before acceptance at 15 seconds. No background process, payment or refund.
- Keep private data and analysis local. Public automation runs with a small synthetic catalog. No new packages, hosting or model calls.

## P5 · 2026-12-22

Sitanshu supplied the complete available contract, approved external host attestation and required two separate approvals above ₹2,000. No extra ordinary credential or tool. Preserve independent user consent in the future Genie controller. This supersedes earlier provisional external signing proposals.

- Keep the random confirmation ID in trusted code because only the server can bind, expire and atomically consume a priced quote. Text cannot issue one. A deliberate external host call records the authorization signal. The second_challenge field is an engineering extension. Never infer human intent from it.
- Ask on ambiguity or blockers. Act only within clear constraints. Require a trusted affirmative user event before each Genie placement call. See the [controller design](mcp-integration.md). Keep the P4 15-second simulated cancellation deadline. Live immediate cancellation worked. Manual interaction may take longer and warrants later usability testing.
- Use SDK 2.4.0 from PyPI. GitHub listed [2.4.1](https://github.com/modelcontextprotocol/python-sdk/releases/tag/v2.4.1) but PyPI rejected that exact release for both packages. The transport applies bounded Pydantic JSON parsing before SDK dispatch. Recheck the patch before deployment. Keep FastAPI 0.128.0, Starlette 0.50.0 and Pydantic 2.12.5. The new HTTP stack required moving idna from 3.11 to 3.22.
- Genuine protocol evaluation failure for the walkthrough: an unknown tool yielded -32603 because the adapter passed an ErrorData object to the SDK v2 exception constructor. Supplying code and message restored -32602 and the live regression passed. This was a local adversarial test. No organizer score or agent evaluation is claimed.

## P7 audit · 2026-12-22

Owner explicitly authorized P7 audit and verified source publication; later phases are preserved separately. Keep memory consent in the current signed-in browser component, never a shared persistent browser key. Browser speech may use remote providers, so require a disclosure and deliberate consent per activation, with no automatic send. Revalidate stream authentication at each poll and bound per-owner/process admission and transport lifetime. Account destination mutations invalidate displayed approvals even when the cart version stays unchanged; the server remains the final authority. Preserve source spice zero without asserting that it means mild, and identify rating source without fallback. No change to eight MCP names, evaluator endpoint or confirmation policy.

## P8 audit · 2026-12-22

Keep impossible or unexercised official cases incomplete, even when safely handled. Require catalog-grounded refusal and source-fact checks, an exercised preview for confirmation credit, and an actual overflow for rejection probes. Preserve the exact spice filter and all eight MCP names while adding inclusive ranges. Explicit merchant requests require exact names; nutrition clarification retains exclusions and retires stale cards. Prepare a separate 24-attempt P8 lifetime allowance with at most eight future calls per invocation; retain P6's 40-attempt allowance and all records, global throttles and cooldowns. Immutable scope/run tags distinguish accounting. This preparation authorizes no live requests. P9/P10 remain untouched.

## Hosted frontend recovery · 2026-12-22

Keep signed-out pages at a minimum viewport height with natural document scrolling as registration grows. Restrict fixed-height clipping to the existing signed-in workspace. Footer content remains interactive and in normal flow; no pointer-event workaround or branding change.

## Independent P11-A audit, 2026-12-23

The owner authorized local audit, repairs and scoped execution of the existing
Python runtime with disposable databases. Codex selected session-bound grants,
immutable imported attempts, column-level settlement permissions and a bounded
ordering vocabulary with coarse conversational references. These choices await
owner review at the close of that audit.

For P11-A.2 the owner approved publishing the audited source to `main` and
reusing its completed regressions. Permanent migration, ledger transfer,
provider traffic and deployment remain separate decisions.

## P12-H customer cart checkout, 2026-12-24

- The owner asked for manual checkout without switching to Genie. This supersedes the earlier P4 choice of no public placement route. The cart calls the existing shared approval service, so MCP, group and cart orders keep one set of rules.
- Orders, Memory and Account keep their uncluttered layout. Their cart opens as a drawer on request.

## P12-I tracking, visuals and naming, 2026-12-24

- The owner confirmed the official name "Twiggy Genie". Repository name, URLs, the token audience, database names and MCP names stay unchanged because clients and deployments depend on them.
- Reconnecting trackers replace their own hidden stream. Raising the per-customer limit was rejected because repeated drops would still exhaust it.
- MCP stays on the Render address. A Vercel rewrite was considered and left out. See the [deployment plan](deployment-plan.md#p12-i-tracking-and-mcp-routing-2026-12-24).
- The bike appears only while an order is on the way. A plain marker shows progress in the other stages.

## P12-J accelerated order simulation, 2026-12-25

- The owner asked for orders to complete in about 120 seconds without changing the distance-based estimate, stages, cancellation or timestamps.
- Every new order uses the same 120-second schedule, whatever the account type. An earlier draft kept evaluation identities on the estimate-length schedule, but no documented requirement called for it. The brief sets the five stages, not their timing.
- The schedule was already stored per order, so existing orders keep their timing and no migration is needed.
- Simulator deadlines are added only to website order reads. MCP schemas and replayed checkout replies stay unchanged.

## P12-J group ordering and chat spacing, 2026-12-25

- The owner reported that group members could not search or order. Every request had succeeded. The faults were in the page: no automatic results, a quantity form far below the visible area, no route to the shared restaurant's menu, and suggestions that ignored other members' restrictions.
- Members poll every three seconds instead of using another event stream. Streams are limited per customer and reserved for order tracking.
- The menu applies combined restrictions on the server and does not return them, so a small group cannot read another member's profile from the reply.
- The group total still stays within the lowest saved budget of any member. The owner asked to preserve budget rules, so the page explains this instead of relaxing it.
- Guests may follow the placed order. The order itself, its address and cancellation stay with the host.
- A guest whose account ends leaves the group with their dishes. A review that included them can no longer be confirmed. The host unlocks it and reviews again. Before this, one ended account blocked everyone.
- Storage is bounded. A host can hold ten groups, ended ones are deleted when that host creates another, and each group keeps its 30 most recent replies. Placed orders are stored separately and are not deleted.
- Group pages stop refreshing after delivery or cancellation, and slow to at most 30 seconds between attempts while requests fail.
- Test databases can be created only on the local computer. A smoke run against a public address needs `--confirm-remote-writes`, after a script contacted the hosted service by mistake.
- On phones the sign-in form comes directly after a short introduction, so it fits on the first screen.

## P12-K allergies, Genie layout and password visibility, 2026-12-25

- The owner reported that saving "sea food" broke the catalog. The refusal was a correct safety stop. The page hid the reason and offered no way to settle it.
- A synonym is accepted only when the recorded label covers everything the word can mean. Seafood, nuts, fish, wheat and cheese are never guessed. The menus do not record fish, so a customer who keeps "fish" or "sea food" can browse but not order.
- Browsing with an unclear allergy is limited to the website's restaurant and menu reads and must be requested. MCP and default API replies still refuse.
- Terms saved earlier are recognised when a synonym is reviewed later. Nothing is rewritten and no migration is needed.
- The page overflow came from visually hidden labels placed relative to the page instead of the conversation. Containing them was chosen over hiding the symptom alone.
- Each reply keeps the public menu data of its options inside the existing conversation record of at most 20 turns.

## P12-K.1 group creation and duplicate registration, 2026-12-25

- P12-J deleted a host's ended groups before creating one. The production runtime role may not delete from `group_orders`, so every creation failed with PostgreSQL error 42501. Tests connected as the table owner and could not notice.
- An ended row is reused under a new ID instead. Granting DELETE was rejected because it would let the runtime remove any group, including active ones.
- No other table refers to a group. Members, dishes, invitation, review and replies are all inside the replaced data. The new ID also separates order replay keys, so a reused row cannot return an earlier order.
- Creation locks the ended row before the profile, in the same order as group edits.
- `RUNTIME_GRANTS` in `backend/testing.py` mirrors the reviewed production rights, and every group test connects with them. Update it together with any reviewed grant.
- Database failures are logged with the method, route template, error class and SQLSTATE only. PostgreSQL messages can quote customer values, so they are left out.
- A repeated email still returns 409. The page does not say that the email is registered, and offers sign-in with the typed email. The status itself still tells a caller that registration was refused, limited by the existing rate limit.

## P13-A.1 order status and past orders in chat, 2026-12-25

- Natural status questions and past-order requests were treated as dish searches. Both are now recognized by a closed vocabulary, not by a model, so they work with AI off and cost no provider call.
- No MCP tool lists orders, and the eight schemas are fixed. The host reads only order references through the shared commerce context. Contents, menus and cart changes still come from the MCP tools.
- Memory consent stays in the page, unsaved. It is sent with each turn and shared by the Memory page and the chat, so turning it off or clearing it applies to both.
- Extra words such as "without peanuts" are never ignored. Genie says it can only repeat the order as it was.
- "Usual" means the most repeated basket. A tie is asked, not guessed.
- Reordering never previews or places.

## P13-B.2 complete replies from Cloudflare, 2026-12-25

- A live request reached the model but was refused, because the stream reported two different prompt counts. The largest interim count was 429 input and 4 output tokens. The dashboard charged 10.72 neurons, which matches 429 input and 107 output tokens at the published prices.
- The interim counters were therefore not final totals. Taking the last or the largest would have been a guess, so the usage check was kept and the request no longer streams.
- The complete reply must have consistent prompt, completion and total counts. Missing, zero or conflicting counts refuse the proposal and keep the reservation. This is stricter than before, when missing usage was accepted.
- Genie's replies, tool traces, cart and order tracking still stream to the browser.
- A failed attempt now continues in local mode and says so, instead of ending with an error. It is never sent again.

## P13-B.5 clearer tool contract for the model, 2026-12-25

- A live Hinglish cart turn was refused with valid usage. The single label `tool_validation` covered every rule and raw replies are never kept, so the reason is unknown. Each rule now has its own fixed label.
- The cart tool was described as setting quantities but declares no arguments. The prompt now says that the host supplies option, quantity, line, price and IDs, that only search takes an argument (`focus`), and that the reply is one tool call without text. Validation is unchanged.
- `parallel_tool_calls: false` is sent because Cloudflare's published types for this model include it and the contract is one call. Enforcement is not documented, so the host still counts the calls.
- `tool_choice` is not sent. Cloudflare's SDK notes describe `required` as advisory on reasoning models, and naming one tool would remove the model's choice.
- `strict` is not sent. Cloudflare's types accept it, but its enforcement for this model is not documented.

## P13-E understanding everyday requests, 2026-12-26

- The first parser treated ordinary sentences as dish names. 58 of 115 sealed test requests ended in a failed search.
- The new reader sits beside the old controller behind its own flag, instead of replacing it. Off runs the earlier code path, so a failed live check costs nothing.
- The model is asked only when local code is unsure. Asking on every turn would use up 45 shared requests a day without improving clear requests.
- Model answers are fixed values, never free text. A dish, price or limit from a model could not be trusted, so there is no field for one.
- The model may propose a cart change, but the customer's words must ask for one. In testing "we are only one now" changed a quantity, so remarks now lead to a question.
- Messages are judged as a whole for privacy. Harmless words can say something private together.
- Order numbers looked private to the new filter, which blocked the Track and Cancel buttons while the layer was on. The existing tests were run with the layer on to find this. The number is still never saved or sent.
- Spelling repair changed a blocked word into a harmless one. Blocked words are now checked as typed and as repaired.
- The first live-check rules accepted any question. A fake model that always answered "add to cart" passed them, so each prompt now also needs the right choice.
- The first plan relied on an hour between two deployments to end older consents. That does not cover a page left open with the old text. The notice now has a version that the server requires, and consent is stored under a key made from the login and that version. This needed no migration.
- Better reading and model help got separate settings, so that a failed live check does not remove the better reading.
- Our own attack on the privacy filter got 104 of 113 private sentences through, because it only blocked known subjects. A sentence about a person now has to be about food, and one with an unknown word stays local. This keeps fewer ordinary messages, 73 instead of 78 of 113.
- "The first one looks good" repeated an earlier add, without any model. Every cart change now needs a request in the customer's words or a bare answer such as "the second one". The holdout fell from 104 to 101 and we kept the safer rule.
- Privacy is judged on the text as typed. Spelling repair ran first before, and could hide a private subject. One unknown word now keeps a message local, which costs some model help on ordinary requests.
- Amounts and avoided foods are rewritten into one form before parsing, instead of adding sentence patterns to two parsers.
- An allergen that is named but not understood gets a question. No list of phrasings is complete, and ignoring one can harm someone.
- A price after "above" counts as a ceiling when the sentence talks about paying or refuses it. A wrong ceiling hides dishes, and a wrong minimum breaks a budget.
- After four sealed sets each found new wordings, we stopped adding phrases. A restriction that is likely but unclear now leads to one question, which stays open until it is answered.
- The menus decide whether an unfamiliar pair such as "egg" and an unknown word is a dish. Guessing from the words alone showed egg dishes to someone who had ruled egg out.
- Search matches a restaurant name only when no dish has the words. Otherwise "biryani" showed other dishes of a restaurant with that name.

## P14.2 swaps, whole menus and unusual limits, 2026-12-27

- A swap by name is rewritten into "swap this" plus the wish, so the existing checks for version, restaurant and limits still decide everything.
- The menu default became 50 for MCP and REST. Search keeps 20, because it returns one dish for each restaurant and pages are useful there.
- Other dishes are shown when nothing matches, because naming only cuisines left customers without a next step. The event carries `alternative`, so no measure can count them as the requested dish.
- Alternatives follow a known food word only. For an unknown name Genie names open cuisines, because any dish would be a guess.
- Wheat, nuts or cheese beside a medical word or a refusal always lead to a question. The menus record gluten and dairy, and only the customer can say whether that covers it.
- Two official intents ask for a refusal or an alternative. A labelled alternative now passes them. The other four that show alternatives stay incomplete.

## P15 direct orders, sleeping server and photos, 2026-12-27

- Asking whenever two words are unknown stopped the last remark from changing a cart, but it also turned away ordinary slang. Orders now have a grammar of their own, and the unknown-word rule is only the fallback.
- A model answer that adds or changes something becomes a question. The first live check changed a cart without a request, and no test can list every remark.
- The key for a new group lives in the group's existing data, so no migration is needed. The backend must be deployed before the website, because the released backend refuses the new field.
- The page waits for the readiness check after ten quiet minutes instead of repeating failed requests. An order or a session renewal must not be sent twice.
- Photos may be stored for a week and not forever, because their names do not change with their content.
- The router package served two pages and had a high advisory. Thirty lines replace it.
- The six open official intents stay incomplete. Counting them as passed would need invented products or a special case for each.
