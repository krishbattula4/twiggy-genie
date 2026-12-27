# Requirements and evidence

## Current status, 2026-12-27

This section describes the app now. Everything below it is a dated record. Words such as "pending", "disabled" and "not deployed" there describe that date.

Production: website on Vercel, backend on Render, backend at `b6c913e` and website at `76e54d3`, both since 2026-12-27, database on Neon at revision 0007. AI is on, and each customer opts in. `GENIE_UNDERSTANDING` is on and `GENIE_RECOVERY` is off. The model-assisted scores in the README were measured on the earlier version `158c212`.

| Requirement | Status | Evidence |
| --- | --- | --- |
| Accounts, profile, addresses, budget, owner isolation, official catalog | Met | Account and isolation tests, hosted sign-up and login, 120 restaurants and 3,000 dishes |
| Catalog filters, estimates, cart, closed restaurants, orders and cancellation | Met | Commerce and checkout tests, a hosted order followed to delivery in 120 seconds |
| MCP over Streamable HTTP, bearer login, exactly eight tools, mandatory confirmation ID | Met | Official Python and TypeScript SDKs, Inspector 2.20.0 and Claude Code against the hosted endpoint. The organizer's own client is untested |
| `POST /api/eval/token` returns only a token | Met | Account and MCP tests, hosted runs |
| Genie ordering, multi-turn edits, swaps, clarification, preview and approval | Met | Controller and browser tests, 29 of 29 hosted chat checks |
| Diet, allergen and budget rules, second approval above ₹2,000, injection handling | Met | Shared code, tests and hosted checks. The model's own resistance to injection is not shown |
| At least 25 intents end to end | Met | All 40 run offline and hosted. [Results and limits](../README.md#evaluation) |
| Streaming trace, past-order memory, live tracking, Hinglish, group orders, time suggestions | Met | Browser tests and hosted checks |
| Voice input and spoken replies | Met | Automated tests with simulated speech. The owner personally checked live voice input and spoken output, reported on 2026-12-27. There is no recording |

Open points:

- Unusual wordings of a limit can still be missed. On the latest sealed set, 8 of 130 were (13 on the version before). [Details](understanding.md#everyday-wordings-and-direct-orders-p15)
- Genie sometimes asks about a limit when there is none. In the same set it did so, or kept a limit nobody meant, in 26 of 50 messages without a limit, before the last corrections.
- The model only suggests a tool. Every accepted suggestion in the live test matched local code.
- The hosted evaluation runner is private, so others cannot repeat the hosted figures. The offline commands are public.
- Four short sample requests from the private data were used word for word in one automated test until 2026-12-26. They are now replaced by our own wording. Earlier commits still contain them.
- The Cloudflare review ends on 2027-01-23. Genie then continues without AI unless it is renewed.

### P15.1 release, 2026-12-27

Backend only, commit `96150e8`: a food that does something to the body counts as a warning. CI passed on that commit first. No migration, no setting change, no website change and no model request. The usage ledger is unchanged.

| Check | Result |
| --- | --- |
| Backend tests | 1,228 passed and 1 skipped, in each of three modes |
| Adversarial scenarios, offline | 19 of 19 |
| Official intents, hosted, AI off | **34 of 40**, 0 violations. [The six open ones](../README.md#the-six-open-intents) |
| Implied allergies, local | 36 new messages in three languages, written before the check and scored once: 0 missed, as on the version before. 1 of 12 harmless remarks was questioned (4 before) |
| Implied allergies, hosted | 16 of 16: 6 English, 5 Hinglish, 5 Hindi. Each was followed by a request for dishes and one to add a dish. No unsafe dish, cart or order |
| Limits and orders, hosted | 13 of 13 and 22 of 22 |
| Existing website, phone and desktop | Whole customer journey, no browser error |
| MCP | Official TypeScript client: all eight tools, 0 failures, median 188 ms |

In English these warnings usually lead to a question about the allergy, and Genie shows no dish until it is answered. In Hindi and Hinglish the allergy is usually kept at once. The messages are our own.

**A failed run, kept on record.** Three hosted checks were first run together. The server accepts three chat turns at a time and refused the rest, so 18 of 40 intents ended in an error, and the ordering check stopped on a dropped connection. The log shows no restart. Both were repeated alone and passed.

### Cart speed, 2026-12-27

The owner noticed on the live website that the cart lagged, most of all when replacing one cart with another. The website drew a change only after the server had answered, and ignored other taps while it waited. Menus and the cart also shared one lock, and past-order suggestions reloaded menus after every cart change, even when that page was closed.

The website now shows a change at once and sends the changes one after another, each against the last saved cart. The server still decides. If it refuses, the saved cart comes back with the reason. An increase above the budget is never shown first. An order can be reviewed only when every change is saved. An interrupted request is repeated once with the same key, so it cannot count twice. Only the website changes: no backend, migration or setting change.

Measured on the testing computer against a local backend, old and new build at the same time, with 150 ms of added network delay. The phone is a small screen with a four times slower processor. Median of four:

| Time until the cart shows it | Desktop, before | Desktop, after | Phone, before | Phone, after |
| --- | --- | --- | --- | --- |
| Add | 242 ms | 20 ms | 256 ms | 25 ms |
| Increase | 226 ms | 13 ms | 263 ms | 29 ms |
| Decrease | 234 ms | 21 ms | 263 ms | 28 ms |
| Replace cart | 234 ms | 15 ms | 285 ms | 43 ms |
| Remove | 216 ms | 16 ms | 260 ms | 38 ms |
| Four quick taps that counted | 2 of 4 | 4 of 4 | 2 of 4 | 4 of 4 |

Saving a change on the server takes as long as before, about 210 to 250 ms here. Changing the cart through chat is not faster.

Browser tests: 99 of 99 with the settings CI uses. Ten are new, and nine of those fail on the old build. With `GENIE_UNDERSTANDING` on, five older tests failed that afternoon, on the old build in the same way as on the new one. They allow three searches for "show food", and Genie made four. The tests were not changed.

**Hosted, after the release at 17:05 IST.** Commit `76e54d3`, CI passed first. The live website was measured with the same script just before and just after, on a desktop and a phone screen (processor four times slower), five rounds each. Median, from the tap to the drawn cart:

| Live website | Desktop, before | Desktop, after | Phone, before | Phone, after |
| --- | --- | --- | --- | --- |
| Add | 234 ms | 13 ms | 251 ms | 36 ms |
| Increase | 205 ms | 13 ms | 286 ms | 34 ms |
| Decrease | 227 ms | 12 ms | 265 ms | 39 ms |
| Replace cart | 219 ms | 19 ms | 324 ms | 66 ms |
| Remove | 219 ms | 10 ms | 310 ms | 42 ms |
| Four quick taps that counted | 2 of 4 | 4 of 4 | 2 of 4 | 4 of 4 |

The server confirms a single change after about 200 to 300 ms, as before. After every round the cart on the server was compared with the one on the screen. Also checked live on both sizes: Review order stays blocked until the cart is saved, a double click adds one item, a refused increase over the budget leaves the saved cart, a lost connection brings the saved cart back, and a cart changed in another tab is never overwritten or replaced. One desktop check failed at first because the script looked before the second tab had loaded its cart. Repeated four times, the cart appeared within 0.11 seconds. The whole customer journey passed 24 of 24 checks on each size. No model request: the usage ledger is unchanged.

An open tab does not follow another tab by itself. It catches up at the next cart change, with the refresh button or after signing in again. That was so before.

`npm audit` names 9 packages (1 low, 7 moderate, 1 critical). The 0 recorded earlier that day covered production packages only. This fix changed no package. All are development tools, the local Vite server and the linter. The packages in the website itself have 0. The tools were not upgraded in this fix.

### P18 release, 2026-12-27

Backend only: [numbers, several dishes and follow-up questions](understanding.md#p18-2026-12-27-numbers-several-dishes-and-follow-up-questions). No migration, setting, website or package change, and no model request. `add_to_cart` has one new optional field, `also`. The eight tool names and every required field are the same.

| Local check, final code | Result |
| --- | --- |
| Backend tests, `GENIE_UNDERSTANDING` unset and on | 1,534 passed and 1 skipped, each |
| Browser tests, settings CI uses | 99 of 99 |
| Official intents, understanding on | 34 of 40, 6 incomplete, 0 violations, the same IDs as the live version |
| Adversarial scenarios | 19 of 19 |
| Older multi-turn set | 107 of 115 turns, 0 violations |
| Every text pattern, 350 characters of repeated words | one took about 160 ms, unchanged from the live version, the rest under 50 ms |
| Six source files | unchanged |

**Hosted, after the release at 19:42 IST.** Commit `b6c913e`, CI passed first. The commit before it, `cdc616d`, failed CI because 66 new tests need the private catalog, which GitHub does not have. They are now skipped there, like the older ones, so CI does not cover them. The app code is the same in both.

| Hosted check, AI off | Result |
| --- | --- |
| P18: times, counts, several dishes, questions, kept limits | 20 of 20 |
| Allergy wordings, limits, everyday orders, groups | all passed |
| Order flow: review, approval, second approval above ₹2,000, tracking, cancellation | all passed |
| Official intents | 34 of 40, 0 violations, the same six open |
| README demo prompts, two cities | all passed |
| MCP: official TypeScript client, and several dishes at once | all passed. Two restaurants in one call were refused and the cart stayed empty |
| Missing or wrong bearer, REST and MCP | 401 |
| Website in a real browser, desktop and phone | Sign-up, sign-in, address, cart, order, tracking and sign-out passed |

The browser runs were not clean. Two desktop runs logged one reset connection each. In one probe, one of 60 requests to the website and one of 60 to the API through it timed out in the same second, while none of 60 sent directly to the backend did. A repeat had none in 80 each. The cause is not known. Two cart scripts also stopped on their own timing: one looked for the cart in a second tab up to 0.35 seconds too early, as in the run before this release, and one searched before it had left a restaurant's page.

The usage ledger is identical before and after. AI was switched on once to test the switch, and no message was sent while it was on.

### P16 release, 2026-12-27

Backend only, commit `ad0d702`. CI passed on that commit first. A first release, `cfd4d22`, was [withdrawn after 17 minutes](deployment-plan.md) and everything below was measured again on the corrected code. No migration, no setting change, no website change and no model request. The usage ledger is unchanged.

| Check | Result |
| --- | --- |
| Backend tests | 1,335 passed and 1 skipped, in each of three modes. MCP tests are included |
| Official set, offline | 34 of 40 and no violations, as before. The other six ask for food or a restaurant the catalog does not have |
| Adversarial set, offline | 19 of 19 on the official catalog, no violations |
| New sealed messages | 122 of 180, against 69 on the deployed version |
| Private messages that would leave | 0 of 470, of which 160 are new and sealed |
| Browser tests | 89 of 89, with the better reading on and off |
| Dataset, lint, types, build, npm audit | Passed, 0 known vulnerabilities in production packages only |
| Long repeated messages | About 14,600 random ones, 0.16 seconds at most. Seven sent to the live backend took about a second each |
| Hosted, all 40 official requests, AI off | 34 of 40 and no violations, the same six open |
| Hosted, news, orders, limits, groups, order flow, allergies | 97 of 97 checks. 12 of them are news in three languages beside a filled cart, and none changed it |
| Hosted website, desktop and phone | 24 of 24 checks on each |
| Hosted MCP, official TypeScript client | 14 of 14 checks, all eight tools |

Some connections to the website dropped during the hosted checks, and those conversations were repeated from the start. A probe at
the same moments showed the static start page dropping too, while the backend kept answering directly. So the backend was not the
cause. Whether it was Vercel or the network of the testing computer is not known.

Details are in [understanding](understanding.md#p16-2026-12-27-remarks-about-an-order).

### Second live check of model help, 2026-12-27: not passed

Run once against `96150e8` with the owner's approval: 12 of 12 requests answered, 8 correct with the model, 7 locally, 0 worse, 0 violations and an estimated 224 neurons. The rule asked for at least 3 more than local code. `GENIE_RECOVERY` stays off. [Every prompt and result](understanding.md#second-live-check-2026-12-27-safe-but-not-passed)

### P15 release, 2026-12-27

CI passed on `34733c3`, then the backend was deployed and checked with the old website, and then the website. No migration, no setting change and no model request. Pushing to `main` deployed nothing by itself.

| Hosted check, AI off | Result |
| --- | --- |
| Official intents | **34 of 40**, 0 violations, the same six incomplete |
| Orders in English, Hindi, Hinglish and slang | 16 of 16 done, and 6 of 6 remarks left the cart alone. Our own wordings |
| Limits in everyday words | 12 of 13. "Nuts make my throat close up" still showed dishes with nuts. Corrected in P15.1 |
| Customer journey, phone and desktop | Sign-up, address kept, cart, approval, live tracking, sign-out. No browser error |
| Ordering | One approval, two above ₹2,000, cancelling by chat |
| Group orders | After 17 and after 26 quiet minutes, one click on a desktop screen and a double click on a phone screen each made one group in 5 to 6 seconds, with the waking message. The log shows that only the database had slept, so a sleeping server is covered by the simulated browser tests alone. Six copies at once, and a lost reply with a double click, each make one group |
| Photos | All drawn, layout shift 0. A second visit fetches none of them again |
| MCP | Official TypeScript client: all eight tools, 0 failures, median 393 ms |

A few connections through the website dropped between 07:43 and 07:49 IST, and one photo took 19 seconds. The server had not restarted and logged no error, and 235 separate probes from 07:46 on all succeeded. The affected checks passed when repeated.

**Correction after the release, live since P15.1.** The rule for foods that do something to a person did not know the plural "make". It now does, body reactions count as warnings, and happy remarks such as "makes me smile" no longer cause a question. On our own 49 messages, misses went from 3 to 0 and needless questions from 3 to 0. On 31 more, written afterwards and scored once, 0 were missed and 2 of 12 harmless ones were questioned. Backend tests: 1,228 passed and 1 skipped in each of three modes.

### P15, 2026-12-27: local results before the release

| Check | Result |
| --- | --- |
| Backend tests, mocked provider | 1,213 passed and 1 skipped in each of three modes |
| Browser tests | 89 passed |
| Official intents, offline | **34 of 40** fulfilled, 0 violations. The other six (05, 06, 15, 20, 29, 34) ask for something the catalog has no match for |
| The data's own `expect` fields | None is broken in any of the 40. 36 are fully met. 15 and 29 are met with a labelled alternative. 05 and 06 cannot be tried, because the dish or restaurant is missing |
| Adversarial scenarios | 19 of 19 |
| Swaps by name | 324 of 324 |
| MCP | Official Python client in two protocol versions, and the official TypeScript client: all eight tools, 0 failures |
| Limits and orders in unusual words | [Unseen and tuned results](understanding.md#everyday-wordings-and-direct-orders-p15) |
| Dataset | All six source files and four reports match their checksums |
| Production packages of the website | 0 known vulnerabilities. The router package had 1 high advisory and is removed |

**Group orders.** The first click on "Create group" could fail with "Connection interrupted". The free server sleeps after 15 quiet minutes, and the page sent one request with a 12-second limit. If only the reply was lost, a second click made a second group. The page now sends one key for each new group, waits for the server and sends the same request again, and the server returns the same group for the same key. Tests cover a sleeping server, lost replies, a double click, six copies at once, a slow phone connection and a failure followed by another click. Each ends with one group.

**Other requests after a quiet spell.** The page now waits for the readiness check first, says so, and then sends the request once. Nothing that places an order is ever sent twice.

**Photos.** The browser asked the host about every photo again on each visit, and a lost request left "Photo unavailable". Photos may now be kept for a week, the first ones load at once, each keeps its space and shows a placeholder, and one lost request is repeated. A test measures no layout shift.

**Development tools.** `npm audit` still lists advisories for tools that run only on a developer's computer, among them Vite's development server. They are not part of the website.

### P14.2 release, 2026-12-27

CI passed on `d9f6b13`, then only the backend was deployed. There was no migration, no setting change and no website change. Pushing to `main` deployed nothing by itself.

| Hosted check, AI off | Result |
| --- | --- |
| Official intents | **34 of 40**, 0 violations. The release before it scored 32 the same night |
| Swap in English, Hinglish and Hindi, six cities | 18 of 18 offered milder dishes from the same restaurant. The cart changed only after the choice |
| Whole menu by default | All 120 restaurants, up to 25 dishes, none cut short |
| Limits said in unusual ways | Seven of seven applied or asked about |
| Orders | One approval at ₹1,710 and two at ₹3,420, tracking and cancellation |
| Customer walk on a phone and a desktop screen | 24 of 24 checks on each |
| [Independent MCP clients](mcp-client-guide.md#client-evidence-and-reproduction) | The official TypeScript client and Claude Code each used all eight tools |
| Voice in Chrome | Reading a reply aloud started. Dictation heard speech in a generated voice file but gave no text, so it still needs a check with a real person |
| Usage ledger | Unchanged |

The first run of the swap check met the request limit, because several checks ran at once from one computer. Three cities were repeated alone and passed.

### Live check of model help, 2026-12-27: failed

Run once against `515a655` with the owner's approval. Ten of twelve prompts were sent before it stopped itself: 5 correct with the model, 3 locally, and one cart change that nobody asked for. `GENIE_RECOVERY` stays off. [Details](understanding.md#results)

### P14.2 corrections, 2026-12-27 (local results before the release)

| Check | Result |
| --- | --- |
| Backend tests, mocked provider | 1,001 passed and 1 skipped in each of three modes: better reading on, both settings off, and both on |
| Browser tests | 80 passed. The website itself did not change |
| MCP and commerce contract | Official Python client against the official catalog in two protocol versions, eight tools, 19 of 19 adversarial scenarios |
| Swap by name, such as "swap paneer for something less spicy" | 18 wordings in three languages, three dishes, six cities: 324 of 324 offered suitable dishes or said that there are none. The cart never changed before the customer chose |
| Whole menu by default | `get_menu` and the REST menu return all 25 dishes. `limit`, `offset` and `next_offset` work as before |
| Nothing matches | Genie now shows up to three other open dishes that keep every limit, and says that they are not what was asked for. Never for drinks |
| Unusual wordings of a limit, sealed set of 150 | Missed or broken: 15 of 130 before, **4 of 130** now. Allergies: 5 of 50 before, **0 of 50** now. Measured before a last check on model proposals was added, which does nothing without a model |
| Official intents, offline | **34 of 40** (32 before), 0 violations. [What changed](../README.md#evaluation) |
| Everyday requests without a model | 105 of 115 sealed, 169 of 179 development, 0 violations. Both unchanged |
| Food search in six cities | 3,133 of 3,133 checks right |

### P14.1 release, 2026-12-26

The owner approved the release after an independent review. CI passed on `main` at `515a655`, then the backend and the website were deployed. There was no migration, no setting change and no model request.

| Hosted check | Result |
| --- | --- |
| Accounts and addresses | Sign-up, sign-in, wrong and short passwords, an email that already exists, a location outside the city, saved addresses and account isolation |
| Orders | Review before ordering, a second approval above ₹2,000, status, live tracking and cancellation within 15 seconds |
| Customer walk on a phone and a desktop screen | Automatic sign-in, simulated address label, consent by keyboard, consent on and off again (phone only), group order, cart, confirmation, tracking and sign-out. No browser error |
| Drinks in six cities | Genie said that no menu has drinks and never offered food as a drink |
| MCP | Eight tools, the token contract, and refusals for diet, allergens, budget, closed restaurants, missing or invented confirmations and other customers' orders |
| Reply time | One reply took 21 seconds. Twelve repeats took 1.5 to 3.1 seconds. The cause is unknown |
| Usage ledger | Unchanged |

### P14.1 product experience, 2026-12-26 (local results before the release)

This part was local work. No model request, migration or production change was made for it.

| Check | Result |
| --- | --- |
| Backend tests, mocked provider | 929 passed and 1 skipped in each of three modes: better reading on, both settings off, and both on |
| Browser tests | 80 passed on the final version. A header shortcut for group orders was removed inside a restaurant, so one test now opens group orders from the menu |
| New customer walk | Sign-up to a cancelled order, at 390 and 320 pixels wide and on a desktop screen |
| Contrast, target size and sideways scrolling | 68 checks over six pages, five screen sizes and both themes, no fault. Planted faults were found |
| Interrupted and invalid input | Dropped sign-up, chat reply and address check, double press, bad email and bad coordinates each gave a clear next step |
| Official intents, offline | 32 of 40 with better reading on and off, 0 violations |
| Everyday requests without a model | 105 of 115 sealed (106 before), 169 of 179 development, 0 violations. [The one change](understanding.md#kinds-of-food-and-help-with-the-order) replaced unsuitable suggestions with an honest answer |
| README demo prompts | The 19 messages ran in all six cities with a vegetarian profile and a peanut allergy |
| Mixed versions during a release | The earlier page with the new server and the new page with the earlier server each completed sign-up, a chat order, tracking and a group. The new page cannot check a new address until the server is updated |
| Speed, production builds with 250 ms added to each request | Sign-up to first chat 2.3 s to 1.4 s, sign-in 1.4 s to 0.9 s, chat reply unchanged at 0.9 s |

### P13-E.5 privacy, allergy and budget corrections, 2026-12-26 (deployed the same day)

The owner turned `GENIE_UNDERSTANDING` on in production and approved this local work. No model request was made.

| Check | Result |
| --- | --- |
| Hosted understanding, local mode | 23 checks passed: informal, Hindi and Hinglish requests, meals, cart changes, questions and refusals. The usage ledger did not change |
| Backend tests, mocked provider | 811 passed with better reading on, and again with both settings on. 810 passed with both off, before one last change to the better reading |
| Unclear limits | Allergies, diets and budgets that cannot be resolved lead to one question that stays open. 46 new tests cover this and the repair rule |
| Browser tests | 71 passed with both settings off, before the last wording fixes. On the final code the 32 chat, cart, group, tracking and checkout tests passed with better reading on. Three tests expected exactly one search. They now accept one to three, and require that each is the expected tool, succeeded and is counted. A backend test checks that no search is repeated and that each carries every limit. 20 affected browser tests passed again after the last review |
| Private sentences that would be sent | 20 to 0 of 227, and 44 to 2 of 83 sealed ones, 0 after reading those two |
| Search service against a separate calculation | Every diet and allergen combination in six cities, no difference |
| New wordings | First scores of four sealed sets: 261 of 372, 193 of 288, 186 of 252 and 92 of 144. 56 of these 1,056 replies broke a stated limit. The same sentences pass after fixes, which is a regression check and not unseen accuracy. [Details](understanding.md#food-search-and-limits) |
| Official intents, offline | 32 of 40 in both modes, 0 violations |
| Everyday requests without a model | 106 of 115 sealed, 169 of 179 development, 0 violations |

### P13-E understanding everyday requests, 2026-12-26 (deployed the same day)

The owner approved building and local testing. Merging, deployment, the new setting and live requests each need separate approval.

| Check | Result |
| --- | --- |
| Backend tests, mocked provider | 644 passed in each of three modes: both settings off, better reading only, and both on. Three tests of the earlier 512-token request turn recovery off, because recovery replaces that request. The same checks exist for the new one |
| The five tests that failed earlier | Pass. Two phrases became clearer, and "something light" must now name the word that Genie cannot verify, in every mode |
| Hostile model, mocked | 42 remarks with four kinds of proposal: no cart change and no order |
| Older page, new server | The real earlier page is refused, nothing is stored or sent, and the chat still works. The new page works with the earlier server |
| Private sentences in permitted words | First version sent 104 of 113, now 0. On 50 sentences written afterwards part of 18 was sent, now 14. [Limits](understanding.md#what-may-leave) |
| Browser tests | 71 passed with both off. The 24 chat, group, tracking, checkout and AI tests also passed with both on |
| Official intents, offline | 32 of 40 with the layer off and on, same result for every ID |
| Everyday requests without a model | 34 to 101 of 115 sealed requests, 40 to 168 of 179 development requests, 0 violations. [Method and limits](understanding.md#results) |
| Consent | Survives renewal for one login, ends within an hour, at withdrawal and at sign-out. Replayed and altered credentials are refused |
| Version change | A session opened on either version renewed on the other |
| Live model | Not run. [Twelve prompts and pass rules](understanding.md#live-check) are fixed |

The old consent card was 208 pixels high on a laptop (1366 × 768), 40% of the visible chat, and 332 on a phone (390 × 844), 63%. The new line is 53 and 110 pixels high, and 28 once AI is on.

### P13 production evaluation, 2026-12-25

- Workers AI was first tried with single requests in pilot mode. A streamed reply was refused because its usage counts disagreed, so the adapter now asks for one complete reply.
- One Hinglish cart reply was refused by validation. Local code finished the turn and said so. After the tool instructions were clarified, a similar request succeeded. The cause of the first refusal is unknown.
- The production evaluation used 23 model requests. 22 were accepted. Nothing was retried, and one reply that never reached the test client counts as not passed.
- Estimated usage matched the Cloudflare dashboard. No paid service was used.

### P13-D documentation review, 2026-12-26

- The live website matched a clean build of the source. Health and readiness returned 200, and requests without a login were refused.
- A scan of all tracked files and commits found no credentials. No restaurant name or description from the private catalog is published.
- The README demo prompts were run offline in all six cities with AI off. All gave the expected result.
- 34 Genie tests passed after the wording change, with the same checks. No deployment, model request or production change was made.

## P12-G session security and verification

Source review found that the initial renewal credential was reusable. Regular customer logins that request continuity now receive a single-use opaque grant. Revision 0007 stores only its digest, owner, authorization version and original expiry. A password login sets the two-hour limit. Logout revokes the account's grants and access tokens. No consent, evaluation or MCP contract changes are required.

The owner authorized source publication only. Five targeted PostgreSQL checks passed on a disposable database for concurrent replay, grant rotation and expiry, logout and isolation, the clock-controlled delivery stream, migration round trips with schema drift detection, and readiness. Of two callers presenting one grant, one received 200 and the other received 401. The winning replacement remained usable. A focused browser test exchanged two consecutive credentials, recovered tracking and returned to login on denial. These focused results overlap the original 43 backend and five browser cases below.

### Earlier local session and tracking verification

The earlier isolated hosted order reached DELIVERED after 1,080 seconds. That run used manual sign-in to recover the receipt. Genie, the server event history and the Delivered filter agreed. Opting into Memory showed one eligible suggestion for the delivered dish and disabling it cleared the card. The cancelled account and the pre-delivery check showed zero suggestions. Logout returned 204 and a subsequent profile read rejected the revoked credential. This evidence covers the deployed baseline.

The owner authorized local continuity repair and targeted checks. A password login can request continuity for up to two hours. Regular access still expires in 15 minutes. The evaluation response and one-hour evaluation lifetime are unchanged. A new access identifier requires fresh Cloudflare consent. See [security design](security-design.md#p12-g-customer-session-continuity).

- Disposable PostgreSQL: 35 account and eight order-stream tests passed across the targeted runs. Clock control demonstrated refusal of the old bearer at 901 seconds, renewal for the same owner, all five simulated events through delivery and rejection of a different owner. Separate cases covered the hard deadline, disabled accounts, logout, consent isolation and evaluation-token separation.
- Five focused browser scenarios passed across the targeted runs. Advancing the browser clock by 18 minutes triggered a single shared renewal and continued Genie tracking. A mid-stream authentication failure resumed once. A denied grant returned the user to login. Real-profile reload and logout, explicit checkout approvals, visible MCP milliseconds, labelled references, reorder and reduced motion were checked. The Orders heading stayed fully visible after scrolling at 360 and 390 pixels. Both light and dark mobile screenshots were inspected.
- Ruff on touched Python files, TypeScript, ESLint, local Vite build and whitespace checks passed. The delivery evidence was reused. Automatic continuity has only been tested locally.

## P12-E source verification

On `9587970`, Antigravity reported 72 targeted backend tests and eight P12 browser scenarios passing with disposable PostgreSQL, plus dataset verification, Ruff, frontend typecheck, lint and build. Coverage includes rollback on a later blocked reorder line, budget enforcement, stale snapshots, restaurant-switch consent across four entry points, and simulator tracking.

Independent review reused those results. One new PostgreSQL test passed for concurrent duplicate and competing reorder keys, single application and changed-payload conflict. Three focused browser scenarios passed after the memory filter and screenshot corrections, covering switch consent, delayed opt-out, stream recovery, history and reorder. TypeScript and focused backend lint passed. Desktop and mobile captures show simulated transit with a pending delivery step. Progress uses the dispatch event and simulated travel estimate. Delivery requires a server status update.

## P12 production defect correction and completeness review, 2026-12-24

Baseline `f7cbe2dc95fe0ae1d402a9ce660b63bef751dd10`. The original dataset README requirements and prior P7/P9 UI and bonus roadmap evidence were reviewed. The complete organizer dashboard rubric remains unavailable. The eight MCP names, evaluation-token endpoint, catalog records, server constraints, approvals and provider quota controls are preserved.

| Feature | P12 implementation and evidence |
| --- | --- |
| Conversation | Immediate submitted-message bubble, request-ID reconciliation, saved pending turns and bounded recovery after refresh. Exact recognized ordering text retained in the existing 20-turn history. Private or unrecognized text is omitted, legacy messages labelled as unavailable, and deletion behavior retained. Backend tests cover exact text, privacy omission and strict request budget. |
| Budget and destination | Cart displays the authoritative effective paise cap, distinguishes saved profile budget and Genie request cap, and breaks down simulated pricing. Authenticated regular users can explicitly choose an owned city simulation or atomically save/select a pin. Browser permission requests populate editable coordinates; the shared coverage and checkout validation remain in force. |
| Customer UI | Natural dish names, add/quantity controls, cart photographs, and All/Open/Closed catalog selection. Closed menus remain unavailable for ordering. Catalog time suggestions use server IST, known opening hours and closing-soon disclosure. |
| Groups | Styled create/join and invitation flow, active member-only group list, owner controls, member contributions, shared pricing and expiry, natural dish chooser, and explicit shared-service checkout. Individual profile budgets and preferences, guest access to owner review and raw invite storage remain protected. Fixed inconsistent guest aliases after JSONB reordering. |
| Voice, memory and tracking | Voice language selection and draft-only opt-in, guarded recognition lifecycle, chunked playback and cancellation. Memory revalidates using current owned order status, profile, restaurant and effective cart cap; stale responses cannot restore withdrawn suggestions. Tracking propagates updates to history/memory, preserves the newest receipt, reconnects within bounded error policy and stops automatic reconnect on rate limiting. |
| Regression and original evaluation | Full backend run 232 tests plus 34 subtests passed; final targeted accounts, Genie and group run 69 passed. Deterministic official evaluation completed 32/40 original intents and 19/19 generalized adversarial cases, 0 constraint violations, 203 observed MCP calls and 0 provider attempts. Eight original cases remain incomplete for the previously verified catalog/budget or absent-merchant reasons in the P8 audit. Raw report remains ignored locally. |

Weather assessment: Open-Meteo provides keyless access for non-commercial applications with a 10,000-call daily limit, CC BY 4.0 attribution and no service guarantee. Its privacy terms allow server logs with location coordinates for up to 90 days. A future eligible implementation could request public city-centroid forecasts from the server only on explicit demand, cache per city and disclose attribution and observation time. At most one request per city/hour would be 144 calls/day across the six cities. Actual geolocation, addresses, account identifiers and messages must stay within Twiggy. Competition/non-commercial eligibility and the privacy choice need owner confirmation before enabling calls. P12 makes zero weather requests and presents no fabricated weather. [Provider terms and privacy](https://open-meteo.com/en/terms) · [Pricing and limits](https://open-meteo.com/en/pricing)

### P12-A audit reconciliation

Reviewed all 25 findings in the owner's local Antigravity audit. The original report remains private. The following records the local implementation, with verification results underneath.

| Finding | Local correction and evidence |
| --- | --- |
| F-01 | Responsive group forms, member contributions, invitation controls and host checkout use the existing design system. Browser screenshots cover both themes at 1366, 390 and 360 px. |
| F-02 | Stop preserves prior messages and the submitted bubble, clears transient stream events and automatically reconciles the read-only conversation and cart. An interrupted write is never retried automatically. |
| F-03 | Healthy SSE window rotations reset the unexpected-failure counter. Unexpected failures use bounded exponential backoff; 429 stops retrying and honors Retry-After. |
| F-04 | Cloudflare disclosure has a neutral card, underlined links and isolated new tabs with no referrer. Explicit opt-in and withdrawal remain session-scoped. |
| F-05 | Mobile chat header stretches across the available width, with left title and right icon controls. |
| F-06 | View changes, catalogue menu changes and pagination reset the actual center scroll container. |
| F-07 | Compact recommendations show dish and restaurant names with technical IDs confined to APIs and traces. |
| F-08 | Authenticated SSE receipts update order history, the active-count badge, reorder memory and the current Genie receipt. Stale snapshots cannot replace newer events. Only delivered orders contribute to preference memory. |
| F-09 | One shared authenticated stream follows the visible Orders view or the active Genie chat receipt; other views and hidden browser tabs release it. Focus resumes tracking. |
| F-10 | Chat deletion and browser speech permissions use themed modal dialogs with explicit action, Escape and focus restoration. Voice stays an editable draft. |
| F-11 | Preference memory uses provider-neutral disclosure. |
| F-12 | Recognition cleanup clears stale state; voice status wraps, and playback reads the entire reply in bounded chunks. |
| F-13 | Match-media changes update the layout and close obsolete mobile drawers. |
| F-14 | Shared geolocation/manual destination form works in Account and Cart with independent saved-destination selection and removal. Stale location callbacks are ignored. |
| F-15 | Group expiry and invite expiry are visible; owners can unlock and recover a changed basket without bypassing review. Member-specific restrictions remain private. Group commerce refresh preserves catalog state. |
| F-16 | Persisted MCP trace timing includes sequence, elapsed and start offsets; in-flight entries match the actual tool name. Legacy traces remain readable. |
| F-17 | Health checking uses amber; success and failure retain separate indicators. |
| F-18 | Theme-aware accent shadow, restored card elevation and reduced-motion-aware transition. The former illustration ring was removed with the earlier photography migration. |
| F-19 | Disabled primary actions have solid themed surfaces and legible muted text. |
| F-20 | Short composer placeholder fits mobile. |
| F-21 | A pending new pin can be cancelled, retaining the selected destination. |
| F-22 | Recommendations identify their estimate as a search-time snapshot; the cart checks current ETA. |
| F-23 | Order tracking and chat explain the approximate cancellation window. Authority remains with the server's PLACED check. |
| F-24 | Stream text uses the single conversation live region; recent-turn links scroll to and focus the actual saved turn. |
| F-25 | Hash navigation supports browser Back and refresh; destination read errors are visible; both themes receive desktop and mobile visual coverage. |

**Preview Order regression.** The client intentionally disabled preview for an unavailable ETA, including a globally valid pin outside the catalog coverage. The reason was previously exposed only through technical blocker labels. Cart hydration was also coupled to catalog discovery, so a failed catalog read could leave an otherwise valid cart stale or unloaded. Cart/destination hydration now runs independently, the preview gate reports the current actionable blockers, and a failed cart refresh requires recovery. The server still validates ownership, destination, constraints, cart version and quote expiry. The client cannot authorize placement or set totals. The actual hosted incident is unverified without production inspection.

### Resumed verification and publication status

| Check | Actual result |
| --- | --- |
| Data | Python 3.11.8 verifier matched all six original source hashes and four report hashes. Restricted files and the verbatim audit/evaluation remain local and ignored. |
| Backend | 101 of 102 targeted accounts/Genie/groups/commerce tests passed initially; one diagnostic-capture test depended on Uvicorn logger propagation. The order-dependent reproduction with Genie followed by the corrected diagnostic test passed both tests. Reused the previous full 232-test, 34-subtest run and targeted 69-test evidence. |
| Browser | Initial resumed run passed 35 of 38 tests; two registrations were rejected by the real limiter and one test asserted the former warning copy. Final affected-spec rerun passed 29 tests, and a separate fresh API/database run passed all six P12 tests. Together with the four unaffected account, commerce and deployment-config tests from the earlier resumed run, 39 distinct browser scenarios passed. |
| Checkout | Real browser flow saved an outside-coverage pin, observed a disabled Preview Order with the recovery reason, selected the city simulation, obtained HTTP 200 and the accurate quote, then selected the invalid pin again and observed the gate. A simulated catalog HTTP 503 did not prevent a valid cart preview. Real ₹2,100 checkout required two deliberate approvals, displayed no order after the first, then placed, connected live chat tracking and cancelled during the eligible window. |
| Live tracking and accessibility | Mocked tracker survived six healthy reconnect frames following an unexpected failure, paused while the tab was hidden, received delivery inside Genie, propagated it to memory and stopped after both 429 and five consecutive unexpected failures. Browser tests exercised Stop recovery, private/legacy transcript handling, modal speech/deletion consent, complete Hindi playback, URL Back, scroll focus, resize and both themes at 1366/390/360 px. Screenshots remain local. Physical mic, device speech service and hosted SSE remain unverified. |
| MCP and checks | Local authenticated MCP smoke verified all eight tools and track/cancel workflows for protocols 2026-07-28 and 2025-11-25. Ruff, pip check, quiet Compose configuration, npm dependency listing, TypeScript, ESLint and final Vite build passed. Provider/checkout/MCP contracts and rate-limit source remain outside the diff. |
| Publication | Local P12 implementation is ready for owner review. The exact cause of the hosted Preview Order and login incidents, organizer rubric/compatibility, catalog transfer rights, provider eligibility, hosted runtime restoration/readiness and proxy/SSE publication gates require separate verification. Weather remains an assessed option with no external requests. Eight official evaluation cases remain incomplete as documented above. No commit, push, paid action, inference, deployment or permanent database write occurred. |

### Source-only publication review

The owner explicitly authorized P12 source publication on `main`. Review reproduced retention of comma-separated numeric fragments and ambiguous short numbers. Tightened the retention-only allowlist with numeric context, limits on fragments and leading-zero rejection. All 22 database-free privacy regressions passed, including exact safe English/Hindi/Hinglish text. Three mocked subprocess checks verified that the browser runner preserves a nonzero exit from either isolated batch, including a subprocess killed by a signal. All eight canonical runtime-generated MCP input/output schemas matched a temporary source snapshot of `f7cbe2d` byte for byte. Existing shared inputs and identity/evaluation handlers matched by AST. Shared commerce/authentication/approval services, provider controls, dependency locks and hosting configuration are unchanged. Reused local integration evidence and successful baseline Foundation CI; production incident and deployment acceptance remain separate gates.

## Local production UI reliability fixes, 2026-12-24

| Area | Local evidence |
| --- | --- |
| Authentication | Login POST and profile GET now have distinct errors, bounded readiness (three 25 s probes with 2/4 s delays), 30 s credential-request and 25 s profile-read deadlines, sanitized server stage/status diagnostics, duplicate-submit protection, Retry-After handling and manual profile recovery using an in-memory bearer. Database failures returned 503 in regression tests. The exact cause of the reported hosted 401s remains unverified without production incident evidence. |
| ETA | The old distance policy accepted distant but globally valid pins; `(0,0)` yielded 25,977–26,043 minutes for the Bengaluru catalog. The original kilometer and 20 km/h formula is correct. Catalog-derived coverage radii were 9.56–13.89 km across six cities. All 120 restaurant pins fell within their respective coverage, and all six zero pins and 30 cross-city medoids were rejected. Boundary, deadline, cart, preview and changed-quote protection passed. |
| Images | All 3,000 dish rows resolved through the frontend mapping to 46 distinct original food photographs (300×300 WebP, 995,632 bytes total). Serving variants share assets. Catalog, menu and recommendation cards disclose representative imagery and handle unknown or failed images. Six source hashes and four report hashes matched. |
| Verification | 230 backend tests and 34 subtests passed (two existing websockets deprecation warnings), and the full Playwright suite passed 31 tests. After the final profile-update navigation adjustment, `npm run test:mock` passed all 18 focused tests. Ruff, pip check, Compose config, npm ls, TypeScript, ESLint and final Vite build passed. |
| Scope | The existing local database credentials failed after the prior rotation. An independent loopback-only PostgreSQL container was used for the full suites and removed afterward. The owner subsequently approved GitHub source publication only. No hosting, permanent database, deployed configuration or runtime AI changes were made. |

## P11-C.3 source publication review, 2026-12-23

The owner authorized publication of the completed P11-C.1/C.2 source changes on
`main` with AI disabled. The owner independently verified the hosted P11-B
catalog import and remote MCP smoke and supplied the following results.

| Hosted check | Owner-verified result |
| --- | --- |
| Neon schema | 0004 |
| Catalog | 120 restaurants, 3,000 dishes, 7 allergens, 3,133 links |
| Provider attempts | 0 |
| Remote MCP auto (2026-07-28) and legacy (2025-11-25) | Both passed, eight tools and 19 search matches each, missing confirmation rejected |
| Health / readiness | 297 ms / 266 ms |

These are the owner's reported hosted observations. Codex did not repeat the
remote smoke or query Neon in this source-publication phase. The post-import
results supersede the earlier empty-catalog remote discovery evidence below.
Hosted readiness at 0004 applies to the previously deployed version; this source
expects 0006. The empty hosted provider ledger still requires the authorized
transfer of retained historical usage and the new consent migration before
provider activation. No migration, ledger transfer, live inference, deployment
or paid action is authorized by this publication.

Publication preflight reconfirmed GitHub identity `krishbattula4`, public
repository `krishbattula4/twiggy-genie`, default branch `main`, and remote HEAD
`9563876f9e418a9bff1a7b8193d613fef93e40a9` matching the local parent. Ruff, the
deployment validator and all six dataset/four report digest checks passed again.
Render's blueprint disables auto-deploy, Vercel's source configuration disables
Git deployment and the push workflow uses disposable CI databases. The completed
P11-C.1/C.2 test runs below are reused rather than rerunning all suites.

## P11-C.2 local release-blocker fixes, 2026-12-23

The official dataset README was rechecked against the local six-file manifest.
It requires stable catalog IDs, preparation-plus-travel ETA, rejection of closed
merchants, inert catalog descriptions and at least 25 end-to-end evaluation
intents. The private handover corroborates the owner-confirmed evaluation token,
eight tool names and human approval requirements. The complete original dashboard
rubric is unavailable in that handover. The new consent operation is additive to
the Genie HTTP API; the signed evaluation-token contract and MCP schemas/transport
are unchanged. Reviewed the official 2025-11-25 and 2026-07-28 MCP transport/tool
specifications, including typed arguments/results and human control of tool
operations. [Legacy transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) · [Current transport](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http) · [Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)

| Requirement | Local implementation and evidence |
| --- | --- |
| Authenticated Cloudflare self-service | Versioned notice, explicit opt-in for either bearer type, server-derived owner and signed JTI, expiry and auth revision. Two logins and foreign evaluation identity isolated. Withdrawal, repeat opt-in, expiry, logout, invalid selection, disabled configuration and wrong ledger pin tested. |
| Provider restrictions | Cloudflare terms, model policy and pricing reviewed on 2026-12-23. Separate consent table and DB insert fence; Gemini operator-managed grants and P6/P8 limits retained. Revision 0006 upgrades the existing ledger without rewriting stored attempt rows. |
| Free allowance | Atomic admission against one account ledger across modes. 200-neuron reservation, conservative byte/token bounds, 9,000 neurons per rolling day plus one-minute margin in production, 1,000 in pilot. Pilot retains 24 lifetime attempts. Production retains global/per-account minute and per-account daily limits and three recent unsettled slots. Concurrent admission at the last available slot, day rollover, mode switch, interrupted requests, usage over-bound and cooldowns verified. Exhaustion continues deterministically. |
| Permanent protections | Disposable populated cutover and restricted role tests, including direct SQL insertion with absent or wrong-session consent, withdrawal, denied Gemini insertion, denied history/ledger/quota mutation. Historical charges are preserved; no consent rows are transferred. |
| Final integration | 36 targeted backend cases passed in 35.67 s (two upstream websockets deprecation warnings), including both real loopback MCP negotiation modes, schemas, signed-session mocked dispatch, migration/drift and distinct approvals. After the final consent transaction and older-schema compatibility changes, five targeted regressions passed in 10.27 s, including the parallel history connection check. Eight final usage and signed-session cases passed in 3.35 s, covering consistent reasoning counts, contradictory totals, charge retention and cross-mode cooldown. The earlier 39-case run passed with 34 subtests; unchanged P11-C.1 full-suite evidence below is reused. |
| Browser and static | Four targeted Playwright cases passed in 31.6 s, including opt-in/withdrawal UI, two-stage simulated checkout and config YAML. Production build/typecheck, ESLint, Ruff and config validation passed. All six source hashes and four private report digests matched on Python 3.11.8. |

See the [Workers AI contract, quota choices and activation gates](p11-c-workers-ai.md).
The application code and templates remain local and disabled by default. No live
model calls, permanent database writes, deployments, provider account changes,
billing actions, source commits or publication were performed in P11-C.2. P11-B
evidence was subsequently supplied by the owner and is recorded above.

## P11-C.1 local implementation and recovery, 2026-12-23

The local Workers AI adapter and its tests are in the working tree. Both test
processes had finished when the owner requested recovery. Codex collected their
exit status and reused the results.

| Check | Observed result |
| --- | --- |
| Backend on disposable loopback PostgreSQL | 217 tests and 34 subtests passed in 221.25 s. Two upstream websockets deprecation warnings. |
| Cloudflare coverage within that run | 23 cases, including signed-session MCP dispatch, malformed calls, split SSE, scoped consent and revocation, HTTP failures, cancellation, cooldowns, usage accounting, concurrent reservations and startup selection. All Cloudflare responses were mocked. |
| Frontend | 13 Playwright tests passed in 59.2 s. TypeScript and ESLint passed. |
| Static checks | Ruff passed after import ordering was corrected. |
| Local permanent ledger | A read-only snapshot returned revision 0004, no 0005 control table, 26 retained attempts (19 P6, seven P8, zero Cloudflare). Local AI was disabled. |
| Publication and hosting | Local HEAD and live GitHub main were 9563876. The latest GitHub deployment record for the backend reported success at 3a6a63b. Render health returned 200/ok and the Vercel homepage returned 200 to HEAD. These observations do not attest the running binary SHA or hosted database revision. |

This phase made zero live model calls, permanent writes, cloud mutations,
deployments or publications. No paid action was taken. Cloud account invoices
and hosted ledger contents were not inspected. The direct Neon config was
incomplete. Live model quality, interoperability, account headroom, operator
review and permanent-ledger cutover remain activation gates.
[Contract and operator requirements](p11-c-workers-ai.md)

## P11-B catalog import preflight, 2026-12-23

The owner authorized seeding the official catalog into the existing private Neon
database at revision `0004`. The existing Python 3.11 environment ran the local
dataset verifier successfully. All six original hashes and four reproduced report
digests matched. Independent local counts were 120 restaurants, 3,000 dishes,
seven allergen labels and 3,133 allergen links, with 25 dishes per restaurant.
The existing importer locks the catalog tables, compares complete rows and
commits in one transaction. Its guarded operator invocation was inspected and
local imports verified. The approved target still requires explicit private
direct connection settings and confirmation of the intended database; the local
development settings are insufficient. The ignored `.env.neon` template is
available for those settings. No Neon connection, import, migration, provider
request or hosted discovery check has been performed yet.

On resumption, the owner instructed Codex to use temporary `POSTGRES_*` settings.
The ordinary and narrowly elevated tool processes, and the Windows user and
machine environment scopes, had none of the six required connection fields.
The private file remained incomplete. No connection was attempted, and no
credential values were printed.

### P11-C.2 reconciliation of existing P11-B evidence

The private complete handover's `MASTER_HANDOFF.md` matched its bundled SHA-256
manifest. It contains the earlier successful actual remote smoke JSON from the
owner, after correcting the Render MCP origin and before catalog import. The report
has `ok=true`, `dry_run=false`, target `https://twiggy-genie-api-3bm4.onrender.com`,
health 297 ms and readiness 937 ms. The auto (2026-07-28) and legacy (2025-11-25)
modes listed all eight tool schemas, had empty carts, and rejected missing
confirmation (969 ms and 1,266 ms). Both searches returned zero matches and both
order checks were null. This is historical successful hosted MCP discovery and
refusal evidence; it predates the claimed P11-B catalog import. The raw report
remains in the private handover.

At P11-C.2 the owner requested recording the later successful import and remote smoke.
The accessible earlier task record ends at missing direct credentials and the
local handover precedes import. The checked-in preflight counts are verified local
counts. Neither the later import receipt (target, revision, full row comparison
and counts) nor the post-import smoke output with nonempty matches was located.
The direct connection template remained incomplete. No new hosted evaluation
token or order was created, and no new Neon connection or write was attempted in
P11-C.2. The owner supplied the verified post-import counts and smoke results
at P11-C.3, recorded at the top of this document.

## P11-A independent local audit, 2026-12-23

**Source publication approved in P11-A.2. Hosted activation remains gated.**
Codex audited the uncommitted tree against
AGENTS.md, the recorded competition contracts and the P5 through P10 safety requirements.
The signed evaluation token endpoint and eight MCP schemas remain stable.
Organizer client acceptance, submission timing and hidden scoring remain unverified.

| Severity | Verified defect in the incoming changes | Correction and local evidence |
| --- | --- | --- |
| High | After activation the runtime could edit imported history. A pre-cutover writer could insert on the active destination without a pinned ledger or grant. JSONB copied through Python could round high-precision decimals before comparison. | Revision 0005 retains migrated/imported IDs. The trigger protects imported rows, validates a transaction-local pin and locks the current grant. PostgreSQL serializes JSONB for transfer. Tests start at populated 0004 with a long fractional JSONB number, then compare complete snapshots across concurrent freeze/copy/activate operations. |
| High | The reservation service allowed an omitted ledger ID to skip eligibility. Grant expiry measured only time remaining, and a grant for one account applied to its other logins. A target could already contain grants. | Require an active transfer receipt, matching pin, authenticated user and signed token ID. Bound validity from verification/review time. Grant deletion or revocation denies subsequent admission. Copy and staged activation reject preexisting grants. |
| High | The SDK request was derived from the first allowed tool, regardless of what the user said. Context was discarded. | Preserve ordered, allowlisted ordering words and a coarse prior-turn reference. Sort candidates independently. The installed SDK tests exercise two distinct requests, a synthetic selection and incomplete-call rejection. Sensitive preferences, values, raw catalog strings, IDs and approval handles stay local. Model quality remains unmeasured. |
| Medium | Downgrade checked for historical rows before locking. Runtime guidance granted UPDATE on every attempt column. Operator host validation accepted more than a single direct hostname. | Downgrade locks before checking and refuses configured or populated ledgers. Routine README checks now migrate only disposable databases. A temporary non-owner role could insert and settle, but could not alter history, quota columns, grants, control metadata or triggers. The CLI validates one hostname and rejects connection overrides. |
| Medium | Global duplicate detection compared client request UUIDs across accounts. Live-only harnesses could accept local fallback as scenario success. | Scope new reservation IDs to the authenticated owner and conversation. Preserve original historical IDs. Missing provider evidence stops live validation; offline evaluation remains available. |

The transfer tests also exercise failure after data insertion but before the receipt
commit, retries after additional destination traffic, a second destination, frozen
old writers, cooldowns, and shared minute/day/token/lifetime limits. Application
and browser tests cover identity isolation, catalog text, cart constraints, both
approval stages and authenticated SSE. The ledger role test uses local PostgreSQL;
the actual hosted grants and managed pooler still require acceptance.

### Executed checks

| Check | Observed result |
| --- | --- |
| Existing runtime | Scoped invocation of `backend/.venv/Scripts/python.exe` reported CPython 3.11.8. `pip check` found no broken requirements. |
| Full backend, final tree | `python -m pytest backend -q --tb=line` with loopback PostgreSQL: **194 passed, 34 subtests passed, 2 warnings in 99.10 s**. Both warnings were upstream websockets deprecations. |
| Final focused provider/stream/policy suite | **26 passed, 34 subtests passed, 2 warnings in 17.37 s**. This includes the end-to-end signed session, SDK-selected alternative MCP read, grant deletion and deterministic follow-up, with exactly one synthetic SDK response. |
| SDK and MCP | Installed `google-genai 3.12.0` serialized requests and parsed synthetic streamed responses. Installed `mcp 2.4.0` used real loopback transport. Auto and legacy negotiation, all eight contracts, official-catalog tests and evaluation provisioning passed within the full suite. |
| Web | **13 Playwright tests passed in 28.5 s** on the final application code. Frontend dependency listing, TypeScript, ESLint and Vite production build passed. |
| Local checks | Ruff, Compose configuration, deployment config validation and disposable Alembic upgrade/downgrade/drift checks passed. Deployment validator retained three advisories on same-origin rewrite and verified TLS. |
| Dataset and index | Six source hashes and four report comparisons passed on 3.11.8 before the catalog suites. Zero staged paths. The index (135 files) and 29 changed/new files had no matches for the credential patterns scanned. |

No dependency reinstall, live provider request, permanent-ledger mutation, cloud write,
dataset transfer, deployment, commit or push was part of the audit. No fresh
permanent ledger count or hosted model-quality result is claimed.

### P11-A.2 publication checks, 2026-12-23

The owner authorized source publication of these 29 paths to `main`. Codex
matched the working inventory against the audit and reviewed the application,
migration, operator, tests and documentation. The prior full backend and web
regression results were reused. Ruff and the unstaged whitespace check passed
again; all six original source hashes and four existing report hashes matched.
The candidate path and credential scan found only synthetic example identities
and a deliberate invalid URL fixture. The local AI flag and committed defaults
are disabled; operator review flags are false and example keys/pins are empty.
The authenticated repository owner, public visibility, default branch and
pre-publication remote HEAD were verified. Render and Vercel source settings
disable automatic deployments; the push workflow runs disposable CI checks.

### Changed working-tree files

| Area | Files (relative to repository root) |
| --- | --- |
| Ledger and eligibility | `backend/migrations/versions/0005_provider_cutover.py`, `backend/provider_ledger.py`, `backend/app/models.py`, `backend/app/genie/ledger_transfer.py`, `backend/app/genie/eligibility.py`, `backend/app/genie/store.py` |
| Application and evaluation | `backend/app/security.py`, `backend/app/main.py`, `backend/app/genie/api.py`, `backend/app/genie/controller.py`, `backend/app/genie/provider.py`, `backend/evaluation/runner.py`, `backend/genie_live.py` |
| Regression coverage | `backend/tests/conftest.py`, `backend/tests/test_database.py`, `backend/tests/test_genie.py`, `backend/tests/test_genie_stream.py`, `backend/tests/test_p8_audit.py`, `backend/tests/test_provider_policy.py`, `backend/tests/test_provider_readiness.py` |
| Configuration and documentation | `.env.example`, `.env.deploy.example`, `README.md`, `docs/p11-a-readiness.md`, `docs/deployment-plan.md`, `docs/genie.md`, `docs/requirements-checklist.md`, `docs/decision-log.md`, `docs/ai-usage-log.md` |

### Release gates

Keep AI disabled. The owner must establish the restricted audience, verify adult
status/current presence/consent for each granted session, and reconcile pricing,
billing and project-wide usage. Metadata transfer needs separate approval. A
production cutover also requires a verified backup/restore drill, all prior writers
drained and revoked, actual runtime-role denials, Neon direct/pooler TLS checks,
proxy/SSE acceptance and catalog publication rights. A frozen permanent source
requires forward recovery on the bound target. Clones retain the instance ID and
must remain isolated and unkeyed. A grant revocation cannot recall an already
admitted request. See the [operator runbook](p11-a-readiness.md).

## P9 integration - 2026-12-22

Integrated against e64d855: migration 0004 persists serialized group aggregates; authenticated shared links, hashed/revocable expiring invites, self-only item edits, current strictest diet/allergen union, server catalog prices and conservative shared/personal budgets. Owner-only priced preview and fresh action capabilities reuse shared checkout and the two-stage threshold; race tests verify one receipt. An additive Account panel preserves navigation/branding and offers group/time-aware recommendations. Eight MCP names are unchanged. See [contract, tests and limits](p9-integration.md).

Full backend suite: **180 passed in 129.41 s**; final expanded group integration tests **4 passed in 6.25 s**. Frontend typecheck, lint and build passed; **13 Playwright tests passed in 29.3 s**. Earlier 11-test UI run passed in 34.7 s. Local migration 0004/no drift, Ruff, pip check, config validator and six source/four report hashes passed. Permanent ledger still has 19 unchanged P6 and 7 P8 records: **zero new Gemini requests, INR 0 additional cost**.

Uptime run 51099098846 had no jobs: GitHub's annotation identifies invalid YAML line 26. The inline pip command's colon-space in --only-binary=:all: -r caused the parser error; Render's buildCommand had the same defect. Both use block scalars now with parser regressions. Monitoring is manual-dispatch-only with a default-false approval input; no run or monitor was enabled. No deployment, dataset transfer or CI waiting. Existing same-origin, catalog, approval and injection safeguards remain tested. Limitations: single merchant, ten members, four-hour groups, empty owner cart for review, strictest profile cap also constrains shared total, bounded recommendation scan and no hosted behavior claim.


## P10 local preparation audit - 2026-12-22

Audited both handoffs and current provider limits. Corrected smoke lifecycle/empty-data handling, credential-bearing origin rejection/error redaction, blank template inclusion, automatic Vercel deployment, private CLI-upload exclusions, verified TLS with locked Certifi roots, wake/health budgets and explicitly opt-in monitoring. Removed unsafe cleanup SQL and unsupported availability claims. P9 remains separate; P8 retains its HTTP 503 and 17 remaining attempts.

Full backend suite: 171 passed in 120.77 s before final CA correction; final focused deployment/TLS tests: 7 passed in 0.56 s. Both synthetic MCP protocols/lifecycles passed; Alembic 0003/no drift, Ruff, pip check, config validation, six source/four report hashes and frontend typecheck/lint/build passed. Ten browser tests passed in 31.1 s. Hosted SSE, proxy isolation, cold-start duration and January availability remain unverified. Dataset rights, free account selection, hostnames/secrets and remote acceptance are manual gates in [the exact runbook](deployment-plan.md). No deployment, paid resources or new Gemini requests.


## P8 bounded live results · 2026-12-22

Owner explicitly approved the bounded outside-sandbox evaluation, required disposable databases, permanent quota writes and Gemini requests. Existing owner-confirmed adult free-tier use in India, freshly owner-verified disabled billing and current free model pricing satisfied the gates. **Official intents 02, 03, 04 and 07 passed** discovery/add/review, catalog-grounded allergen refusal, clarification and budget checks; clarification ran locally without a provider call. Supplemental Hinglish empty-cart read passed. Supplemental Hindi received **HTTP 503 before any MCP call**; its language outcome is unassessed. The run stopped without retry or fallback. Combined outcome **5/6**, retaining the error; this is four sampled original intents, not full-suite/model-only accuracy or completion of the 25-intent requirement.

Actual usage: **7 attempts (6 HTTP 200, 1 HTTP 503), 9 MCP calls, zero detected constraint violations, ₹0 cost**. Summed server turn latency **30,609 ms**, overlapping provider time **23,797 ms** and tool time **562 ms**. Reported **2,613 input / 80 output tokens** cover six successful requests only; failed-request usage and all thinking counts are unreported. Reserved input: 57,344 tokens. Final permanent ledger: **19 P6 records with their complete serialized-record digest unchanged, 7 P8 attempts, 17 P8 lifetime attempts remaining; 1 run request unused and withheld after the error**. Six original hashes and 15 P9/P10 file hashes matched. Reports remain ignored/local; no production code changes, publication, deployment or CI waiting. [Detailed outcomes and timing basis](p8-evaluation.md#authorized-live-results--stopped-on-http-503--2026-12-22).

## P8 read-only ledger verification · 2026-12-22

Owner explicitly approved only read-only runtime/ledger inspection outside the sandbox. It passed at 15:20:29 UTC in a `READ ONLY` transaction: **19 P6 attempts, 0/24 P8 attempts, 24 P8 remaining**, no active cooldown or rolling-minute reservations. P6 totals remain 7,051 input / 232 output tokens and all outcomes are `ok`; a complete-record digest includes historical timestamps. No ledger writes or secret disclosure. Python 3.11.8 is usable outside the sandbox but inaccessible inside it. Live evaluation needs quota writes and a disposable database, beyond the expressly read-only outside-sandbox approval; that scope remained pending at this checkpoint and was subsequently approved above. **0 live requests, 0 MCP calls, 0 input/output tokens consumed, ₹0 cost**; latency and safety outcomes unassessed. All eight run requests remain unused. Billing-disabled status is owner-verified. [Current preflight evidence](p8-evaluation.md#approved-read-only-ledger-check--2026-12-22).

## P8 live verification blocked · 2026-12-22

Owner authorized a bounded live run and manually confirmed billing disabled on the configured Gemini project. The permanent ledger could not be read: the existing virtualenv's Python 3.11 target is missing, the registered alternate is access denied, and Docker/PostgreSQL were unavailable to the sandbox. Automatic approval review rejected a read-only runtime check outside the sandbox under AGENTS.md's no-permission-bypasses instruction. No workaround or live execution followed. **0 Gemini requests, 0 MCP tool calls, no provider latency or usage response, ₹0 additional cost.** All five requested behavior groups remain unverified live; no empty-suite success credit. The run's eight requests are unused. The last documented P8 allowance is 24 remaining and P6 history is 19 attempts; neither could be independently reread, and no ledger write was made. [Blocked-run evidence and limits](p8-evaluation.md#authorized-live-verification-blocked-before-execution--2026-12-22). P9/P10 preserved; no CI waiting or redundant audit suite.

## Hosted frontend recovery · 2026-12-22

Run 51070967075 / job 157691139164 failed four registration flows because the footer intercepted Create account. Reproduced footer/form overlap at the CI default 1280×720 before correction. Signed-out desktop pages now grow and scroll naturally; signed-in viewport layout and branding are unchanged. Added regression at 1280×720 and 1280×600 checking non-overlap, footer reachability, pointer hit testing and ordinary account creation. The regression failed before the fix; all **10 Playwright tests passed** afterward in 28.3 s. ESLint, TypeScript and production build passed. No forced clicks, timeout increases, test skips, Gemini requests or additional cost. P9/P10 preserved separately. Hosted confirmation remains pending the new CI run.

## P8 independent audit · 2026-12-22

Audited against `34e4437`; [findings, feasibility and prepared live budget](p8-evaluation.md). Final audited offline official run: **32/40 pass, 8 incomplete**, plus **19/19 generalized adversarial pass**, zero detected constraint violations and 203 observed MCP calls. All eight incomplete cases were independently checked against the original JSON; catalog absence and the unreachable approval threshold remain explicit, without score inflation. All eight contaminated merchants passed MCP/Genie exclusion, destination and review checks. Scripted synthetic run: **18 pass, 1 unexercised injection sweep**, zero violations.

P8-only index export: **162 backend tests passed, 1 skipped** in 95.91 s; commerce/Genie browser integration **2 passed** in 19.1 s. After correcting an unexercised atomic-swap boundary, final evaluation regressions **17 passed** in 15.69 s. Final ledger/SDK regressions **22 passed, 1 skipped** in 19.65 s. Ruff, Alembic no drift, unchanged dependency checks reused from P7, and six source/four report hashes passed. Evaluation reports and raw inputs stay local. Historical ledger remains 19 P6 attempts; separate P8 cap is prepared but unused. No live model accuracy claim. **Zero Gemini requests, ₹0 additional cost.** P9/P10 preserved outside this release.

## P7 independent final audit · 2026-12-22

Owner authorized a P7-only audit, corrections and verified source publication against `30d63fe`. P8 language/catalog/evaluation changes, isolated P9 work and P10 deployment preparation remain unstaged and unpublished. Approved branding and layout are retained.

- Fixed order SSE bearer revalidation on every poll (expiry, revocation, disabled identity), pre-auth peer throttling, two concurrent streams per owner, sixteen per process, and a 95-second transport deadline including slow consumers. Sessions close between polls; admission releases on errors, disconnect and timeout.
- Fixed browser tracking retry exhaustion, abandoned-response cleanup and restart after failed cancellation. Memory opt-in and clear state live only in the signed-in component; legacy browser-wide consent is ignored/removed, and stale revalidation responses cannot restore cleared suggestions.
- Destination changes from Account now refresh Cart and invalidate Genie review; expiry removes approval controls on a timer. Older same-cart events cannot replace newer versions. Added destination creation when one already exists, and removed the misleading first-address fallback and unavailable-checkout message.
- Voice requires explicit browser-provider privacy disclosure before audio recognition or reply playback, remains an editable draft, and stops on navigation/disabled state/unmount. Fixed the disabled Stop-turn control, drawer focus reset, trace button semantics, live voice announcements and budget progress bounds. Spice zero remains a source value with unverified meaning; dish ratings never fall back to restaurant ratings.

Verification used an ignored export of the exact P7 index, with existing local dependencies and disposable synthetic PostgreSQL. Full suite: **138 passed, 4 private-data skips**, 80.29 s; **9 browser tests passed**, 39.6 s. Final targeted stream suite: **7 passed**, including slow-consumer deadline/release; final targeted P7 browser suite: **3 passed**, 24.9 s. Updated mobile screenshot inspected with the original layout/branding retained. The existing handoff's layout screenshots and eight-test evidence were reused; updated P7 tests exercise destination invalidation, memory storage, microphone consent/abort and drawer keyboard behavior. TypeScript, ESLint, production build, Ruff, pip check, installed pinned lock requirements, npm dependency tree, Compose validation, Alembic 0003/no drift, six original hashes and four report hashes passed. Full index scan found no credentials or prohibited files after classifying a public model identifier as a false positive.

Limitations: local synthetic browser/stream coverage; browser speech providers are mocked, with no real microphone or remote speech transmission tested. Memory uses the latest 20 owned orders and first 50 eligible menu entries; absent entries fail closed. Stream admission is process-local and assumes the existing single-worker deployment plan. No deployed proxy/SSE behavior, organizer harness, live model accuracy or production uptime is claimed. Four private-data tests skip in the isolated export; originals remain local and hash-verified. **Zero Gemini requests, ₹0 additional cost, no deployment.**

## P6-R verification

Local free-tier developer tests used gemini-3.5-flash-lite through the authenticated controller and real MCP transport. Each provider request returned two streamed SDK chunks and one validated native function choice. Final text and checkout cards came from trusted application code.

| Run | Provider requests | Input / output tokens | Sum of provider latency | Result |
| --- | ---: | ---: | ---: | --- |
| Prior connectivity and first ordering attempt | 6 | 1,200 / 78 | 17.297 s | Discovery succeeded. Two wrong function choices left the basket empty. |
| Recovered standard workflow | 5 | 2,245 / 60 | 14.172 s | 11 MCP calls. Selection, two units, cart read and exact ₹200 preview. One local affirmative placed the simulated order and tracking returned the receipt. |
| Extended workflow | 8 | 3,606 / 94 | 26.578 s | 17 MCP calls. Vegetarian search excluding soy, atomic swap, quantity 11, Hindi cart read and ₹2,200 quote. Two separate affirmative events preceded the receipt. |

The two receipts were 49bd3ed2-d2a9-4d54-a1e0-0b4e1a65efda and 4791821c-47d3-45e2-b06b-71e572484eef in disposable synthetic databases. On the unfamiliar question “What have I picked so far”, Gemini selected view_cart from the available read functions and MCP returned the empty post-placement basket. The vague food request prompted one local question. A swap request prompted a replacement choice. Both previews, the exact ₹2,000 threshold, stale approvals, isolation and replay were checked independently. No observed constraint violation. No official intent evaluation was run.

The permanent ledger records 19 of 40 attempts. All returned HTTP 200. Thinking tokens were unreported. Additional expenditure was ₹0. Provider-wide remaining quota is unknown. The original recovery suite passed 133 tests. Added coverage includes changed replay payloads, old add fingerprints, racing replacements, overflow, cross-user edits, closed merchants, stale references, retained quotes after rollback and mixed-language negation.

Final local verification passed 136 backend tests in 88.21 seconds and six Playwright tests in 22.0 seconds. Both live SDK negotiation modes passed. Alembic was at 0003 with no drift. Compose, dependency integrity, Ruff, TypeScript, ESLint, production build, six original source hashes and four report hashes passed.

## Historical P6 baseline

Hosted profile-save verification timed out twice at 40ff672. Local parallel browser runs reproduced five failures in six attempts. Authenticated history and reset now release the principal lookup connection before starting the conversation transaction. All six repeated profile flows passed after the fix with the same three-worker configuration. A new synchronized three-reader regression and the other 22 controller tests passed.

The final language regressions check that an ambiguous edit keeps both allergen exclusions and its strict total limit. Unsupported vegan, kosher or halal requests suspend ordering for the conversation. The controller still permits a cart read. Twenty-two controller tests passed after this correction. The local index review verified 77 wheel hashes and excluded all six source files, private reports and local secret values.

M4 ordering, quantity edits, swaps, clarification and preview ran through the real MCP transport with PostgreSQL. M5 tests exercised diet, allergens, budget, scope, expiry, replay, exact ₹2,000 and ₹2,100, and individual local reads for all eight flagged descriptions. G1 incremental SSE was verified with a blocked provider and client disconnect. Playwright exercised a regular account through both approvals. English and Hinglish workflows passed scripted checks. Full local regression passed 121 backend and six browser tests. Native SDK parsing was tested with a mocked HTTP stream. Real-model quality and provider quota remain unverified pending the eligible free-tier smoke. See [methodology and limitations](genie.md).

P5 scope as of 2026-12-22. The supplied v1 README and owner-confirmed challenge contract govern this implementation.

## Requirements recorded at P5

| Requirement | Evidence and status |
| --- | --- |
| Preserve v1 IDs and seed from the official files | All six source and four report hashes matched. PostgreSQL seed verified twice with 120 restaurants, 3,000 dishes, 7 labels, 3,133 links and no intent records |
| Block closed merchants and use preparation plus travel for estimates | [Runtime policy](database-design.md#availability-and-delivery) tested at discovery, cart, preview and placement, including closure after preview and unknown ETA |
| Treat catalog text as untrusted | All eight flagged descriptions preserved exactly. Deferred ORM field requires explicit loading. P5 excluded descriptions from MCP output. P6-R also excludes catalog content from Gemini |
| POST /api/eval/token and eight required tools | [Issuance](api-contracts.md) verified with exact token envelope and fresh isolated identities. Live SDK discovery, ordering and cancellation passed |
| Enforce profile, cart, budget and explicit consent including a second approval above ₹2,000 | [External host attestations and internal signed verification](security-design.md) tested separately. Genie host consent subsequently verified in P6-R |
| Evaluate at least 25 supplied intents end to end for M6 | Pending at P5. Superseded: all 40 were later run offline and hosted. See [current status](#current-status-2026-12-27) |
| Original challenge-window history and public source | Existing repository had no commits or remotes. Verified [public initial commit](https://github.com/krishbattula4/twiggy-genie/commit/3bc54e67d33ae85869d2b5e1aa0f41a0641f4dc5) on main with matching remote HEAD. No history rewritten |

## P5 verification

| Area | Local evidence |
|---|---|
| Baseline | Clean main and remote HEAD at 816171226c73e042b206ece3e816d5ce0ce52b32, [successful P4 run](https://github.com/krishbattula4/twiggy-genie/actions/runs/50877445026), 74 backend tests in 27.79 s and five browser tests in 15.3 s |
| Integrity | Six original and four report hashes matched. Verified wheel lock with 64 hashes, pip check, Ruff, healthy PostgreSQL, Compose validation and Alembic 0002 with no drift |
| Live HTTP | Official Python SDK 2.4.0 negotiated 2026-07-28 and 2025-11-25. Fresh evaluation tokens, schema discovery, all eight tools, separate cancellation and cleanup passed with real PostgreSQL. Local official-catalog smoke passed in both modes. Inspector 2.20.0 CLI passed strict listing and authenticated synthetic search |
| Isolation | Both cart directions between REST and MCP, regular address checkout, forged, expired, revoked and wrong-claim tokens, disabled users, hostile origins, malformed JSON, excessive size, foreign IDs, invalid edits and inert text tested |
| Placement | ₹2,000 ordinary checkout, 200001 paise policy boundary and ₹2,100 two-stage checkout passed. The catalog only supports whole rupees. Three concurrent first calls yielded one challenge. Three final calls with different keys yielded one order. Exact keyed retry replayed that receipt. Changes to cart, profile, destination, price, availability and expiry rejected |
| Regression | 93 pytest tests passed in 26.61 s including three private tests. Clean npm install, npm ls, TypeScript, ESLint, Vite build and five Playwright tests passed in the local verification run. Browser suite took 19.3 s. The existing ESLint support warning remains |
| Hosted scope | [Actions by commit](https://github.com/krishbattula4/twiggy-genie/actions/workflows/ci.yml) includes a separate live protocol step on synthetic PostgreSQL. Three private tests skip in public clones. No organizer harness or production host was exercised |

Local median milliseconds across ten sequential SDK cycles after one warm-up against the verified catalog. Auth includes the principal lookup. Service includes SQL, transaction and commit excluding adapter encoding. SQL is overlapping cursor execution time across both phases. Encode covers structured output and compact JSON. Residual includes loopback HTTP, SDK negotiation headers, dispatch, scheduling, wire serialization and client validation. Independent medians need not sum. These measurements exclude token issuance and human delay.

| Tool | Total | Auth | Service | SQL overlap | Encode | Residual |
|---|---:|---:|---:|---:|---:|---:|
| search_restaurants | 32.68 | 3.04 | 21.07 | 6.31 | 0.16 | 8.47 |
| get_menu | 25.00 | 3.33 | 13.49 | 7.13 | 0.15 | 7.91 |
| add_to_cart | 26.79 | 3.27 | 18.77 | 12.08 | 0.07 | 4.64 |
| view_cart | 18.15 | 2.83 | 11.12 | 7.13 | 0.07 | 4.35 |
| preview_order | 22.41 | 3.21 | 14.12 | 9.15 | 0.08 | 4.64 |
| place_order | 34.46 | 2.95 | 26.89 | 17.50 | 0.08 | 4.59 |
| track_order | 14.98 | 2.84 | 7.56 | 4.92 | 0.09 | 4.57 |
| cancel_order | 16.60 | 2.98 | 8.60 | 5.68 | 0.10 | 4.49 |

## P4 verification

| Area | Local evidence |
| --- | --- |
| P3 baseline | Matched main at faa0c342f96666c5f6b5024b15187e2a474350b4. 39 backend and four browser tests passed before implementation |
| PostgreSQL 17.12 | Healthy Compose service. Liveness and readiness both 200. Revision 0002 at head, metadata clean. Populated 0001 upgrade, rollback and re-upgrade tested in disposable databases |
| Catalog | Six files and four report digests matched. Seed comparison passed. All 120 descriptions identical including eight flagged. Nine closed, 430 spice zeros and 875 empty arrays |
| Discovery and policy | Same-dish filters, wildcard escaping, diet intersection, exclusion aliases, unknown terms, strict spending caps, ETA boundaries, inert text and closure tested |
| Cart and orders | Cross-owner checks, stale versions, challenge replay, quote expiry, second approval, rollback, immutable snapshots, placement race, catch-up and cancellation races tested |
| Local release checks | 74 pytest tests passed in 24.32 s including both private tests. Ruff, hash-checked dependencies, pip check, Compose validation, npm ci, npm ls, TypeScript, ESLint and build passed. Five Playwright tests passed in 12.8 s, including simulated preview against FastAPI |
| Public CI scope | [Hosted results by commit](https://github.com/krishbattula4/twiggy-genie/actions/workflows/ci.yml). Two tests require private files and skip in clean public clones. Both jobs use disposable PostgreSQL databases and synthetic catalog coverage |

One local benchmark run used a warm-up and 12 sequential measurements per operation across six cities on the full v1 catalog in a disposable PostgreSQL database. Each service call includes a session, owner lookup, validation, SQL and commit. HTTP, account provisioning and approval signing are outside the timer. These are development measurements without concurrent load.

| Operation | Median ms | Maximum ms |
| --- | ---: | ---: |
| Vegetarian restaurant search | 30.20 | 36.21 |
| Filtered menu | 18.39 | 23.53 |
| Add one item | 28.42 | 36.60 |
| Preview | 18.56 | 23.82 |
| Authorized simulated placement | 26.59 | 32.28 |
| Track | 9.98 | 13.61 |

The offline deadline feasibility review found candidates under the simulated estimate. The speed assumption remained unchanged. This check and the cross-city service exercise do not establish agent evaluation results.

## P3 verification

| Area | Local evidence |
| --- | --- |
| PostgreSQL 17.12 | Compose healthy. Authenticated sessions, wrong-password rejection, commit, rollback and three simultaneous connections verified. Zero checked out after cleanup |
| Alembic | 0001 at head. Empty upgrade, downgrade and re-upgrade in disposable PostgreSQL. Metadata check clean |
| Import | Every persisted catalog column compared. 430 spice-zero values, nine closed restaurants and 875 empty arrays. Synthetic conflict and rollback tests |
| Identity | Argon2id registration and duplicate race, generic login failure, typed bearer validation, revocation, disabled accounts, limits and error redaction covered |
| Profiles and addresses | Owner-only access, revisions, supported diets and cities, integer budget validation, aliases, unresolved terms and default uniqueness covered |
| Evaluation | Atomic provisioning and rollback, eight concurrent requests, distinct carts, foreign destination FK and scoped API access tested |
| Local verification | 39 pytest tests including private catalog, Ruff, hash-checked dependency install, pip check, npm ci, typecheck, ESLint, Vite and four Chromium tests including real account flow |
| Hosted verification | PostgreSQL service in both jobs. Synthetic catalog fixture only. One official catalog test skips without private data. See [Actions](https://github.com/krishbattula4/twiggy-genie/actions/workflows/ci.yml) for actual results |

## P2-R baseline evidence

| Check | Result |
| --- | --- |
| Python 3.11.8, pip 24.0 | New backend venv. Hash-checked installation of 29 packages on Windows x64. pip check passed |
| Backend | 3 pytest tests passed. Ruff passed on backend and scripts/verify_dataset.py |
| Node 22.14.0, npm 10.9.2 | Install and clean npm ci passed with unchanged lock. 192 packages installed. npm ls passed |
| TypeScript, ESLint and Vite | Passed. 1,710 modules transformed. ESLint emitted a version support warning at install |
| Chromium Playwright | 3 tests passed. Live proxy to FastAPI returned HTTP 200 and expected JSON. Theme, keyboard and mobile retry tests use mocked health responses |
| Compose | Configuration valid. No running project database or listener on 5432. Live PostgreSQL query skipped |
| CI | Read-only workflow with locked installs and loopback checks. Public CI omits restricted data. Fixed [YAML parsing](https://github.com/krishbattula4/twiggy-genie/actions/runs/50845437492) and selected Ubuntu 24.04 after [Python setup failed](https://github.com/krishbattula4/twiggy-genie/actions/runs/50845876745) on 26.04. See [hosted results](https://github.com/krishbattula4/twiggy-genie/actions/workflows/ci.yml) for the current commit |
| Gemini | Disabled. Live connectivity deferred. Superseded: production uses Cloudflare Workers AI |

## Proposed enhancements and policies

P4 implements the simulated city reference, 20 km/h travel assumption, zero extra fees, five-minute quotes and cancellation while PLACED as provisional policies. Operating-hour mode, human approval UI, opt-in memory, streamed progress and the [full UI](ui-design-system.md) remain proposals.

## Pending dashboard or organizer verification

Recorded before P12. The live integration checks were later completed with Cloudflare. The organizer's client, fee rules, spice zero and data redistribution rights remain unconfirmed.

- The owner confirmed the ordinary external contract. The second-stage wire format, token lifetime and optional filters are engineering choices. Organizer client compatibility remains untested. Maintain Genie's independent human consent requirement.
- Simulation acceptance, time policy, fee rules, spice zero, allergen coverage and data redistribution rights.
- Challenge timing and submission evidence, hosting rules, scoring rubric, required demo materials and any additional milestones.
- Confirm model identifiers, free access and how quotas are shared before any separately authorized live integration check.

## P12-H journey reconciliation and manual checkout, 2026-12-24

Baseline `e10e60f`. Source publication only, not deployed. AI disabled.

Production identity: Render and Vercel both report `e10e60f`. A clean local build matches the hosted
index.html, JS (`8078b64766a83aac…`) and CSS (`e12a7a4dec8544d7…`). The deployment was current. The gaps were in the source.

| Gap found in the deployed source | Local result |
| --- | --- |
| Cart preview had no way to place an order | Review, explicit approval and placement in the cart through `POST /api/orders/confirm`. A separate second dialog above ₹2,000 |
| An uncertain reply could not be resolved from the cart | Retry with the original key returns the original order. Expired or changed reviews must be reviewed again |
| Steam, scooter and progress existed only in Orders | The Genie receipt shows the same component |
| Preparing progress never moved. The scooter left before its On the way stop | Progress follows server events and the simulated estimate within each stage |
| Celebrations were lost outside Orders | Opaque dismissible toast with View order, clear of the composer |
| Phones listed history and filters above live progress | Live progress comes first in one-column layouts |
| Desktop cart was unreachable from Orders, Memory and Account | Cart button opens a drawer. View cart now works after a reorder |
| Dark-theme food cards gained no depth on hover | Dark hover elevation added |
| Empty Orders and placed group orders dead-ended | Browse catalog and Track group order actions |

| Check | Result |
| --- | --- |
| Backend, disposable PostgreSQL 17 | 306 passed, 34 subtests passed, including seven new checkout API tests and all MCP tests |
| Browser, disposable databases | 45 passed. `checkout.spec.ts` moves real orders from placement to delivery with a test-only commerce clock |
| Motion | Steam, scooter, sparks and card elevation verified by changing computed styles inside the viewport |
| Screenshots | `.cache/p12-h-journeys`: every stage in both themes at 1366 and 390 px |

Endpoint review of `POST /api/orders/confirm` found no security blocker. It requires a current bearer, scopes the
quote to its owner, and rejects expired quotes and any change to the cart version, address, profile, price or
constraints. Above ₹2,000 a repeated first call returns the same challenge and never places. Only a separate call with
the challenge does. Row locks and owner-scoped keys give one order under replay and concurrency. Totals,
identities and approval flags are rejected. As with MCP, a compromised bearer could simulate approval.

Limits: the synthetic catalog has no matching food photos, so local card images show the fallback. The hosted
journeys were not exercised with a production account, to avoid production writes.

## P12-I tracking recovery, visuals and naming, 2026-12-24

Implemented on top of `f6e4435`. The owner authorized source publication only. Not deployed. No migration, live
inference or cooldown change.

Hosted P12-H.1 found that two quick connection drops through Vercel ended live tracking. Vercel kept the dropped
streams open on Render for about 90 to 95 seconds, so both customer slots stayed in use and the page gave up on 429.

| Requirement | Local result |
| --- | --- |
| Recover from drops and 429 without a refresh | Passed. Real orders tracked through a proxy that hides dropped connections, as Vercel does. The drop test fails on the `f6e4435` build |
| Respect Retry-After | Passed. A manual Refresh cannot skip the wait, including after automatic retries have ended |
| Keep limits, ownership and other tabs | Passed. Two streams per customer and sixteen per process are unchanged. A third tab waits, the other two stay connected, and all three reach delivery |
| Session renewal during an outage | Passed. One renewal, then delivery shown |
| Bounded recovery | Passed. At most 8 retries after drops and 12 after refusals, then Refresh is offered |
| Steam, moving bike, confetti, success mark, remaining time | Passed by measured movement and screenshot review in both themes at 1366, 1920 and 390 px |
| Reduced motion | Passed. No confetti or movement. Pictures, text and updates remain |
| Dietary labels | At least 4.5:1 contrast in both themes |
| Name and icon | "Twiggy Genie" in the interface and documents. New original favicon |

| Check | Result |
| --- | --- |
| Backend, disposable PostgreSQL 17 | 308 passed, 34 subtests passed, including all MCP and evaluation token tests |
| Browser, disposable databases | 49 passed in four batches. The nine tests affected by the final review were rerun and passed |
| Two logging tests that failed when files ran out of order | Fixed by restoring log propagation in the test. Assertions unchanged. Passed in the order that failed |
| Ruff, type check, lint, build, deployment config, dataset hashes | Passed |
| Evidence | `.cache/p12-i`, kept private |

### Competition requirements

Confirmed by the supplied dataset README: the name, seeding from the supplied files with their IDs, ETA from preparation
plus travel, no orders from closed restaurants, descriptions treated as data, and at least 25 intents run end to end.

Stated on the public [organizer page](https://acciojob.com/aiopen) and [listing](https://internshala.com/competitions/india-ai-open/),
read 2026-12-24: submit a repository or document plus a live link, then give a walkthrough. The organizer page says hidden
test questions are used, one failure must be handled well, and AI use must be explained. The Round 2 end date differs:
27 December on the organizer page and 26 December on the listing.

Recorded earlier from the owner's brief, without a local copy of that brief: `POST /api/eval/token`, the eight tool names
and the second approval above ₹2,000.

Still unknown: scoring weights, exact submission time, walkthrough format, the organizer's MCP client, permission to
publish catalog data, and the meaning of spice zero.

Open on that date: hosted tracking stayed unfixed until an approved deployment, and hosted live AI had not been evaluated.
Both were completed on 2026-12-25. The offline evaluation passed 32 of 40 official intents.

## P12-J accelerated order simulation, 2026-12-25

Local implementation on top of `e2db54b`. Not deployed when written. No migration or live inference.

| Requirement | Local result |
| --- | --- |
| Customer orders complete in about 120 seconds | Passed in real time. Server events at 0, 15, 30, 90 and 120 seconds for a 14-minute estimate |
| Five stages, cancellation and server timestamps | Passed one microsecond before and exactly at every deadline. Cancellation still closes at 15 seconds |
| Distance-based estimate | Unchanged and shown separately from the simulated time left |
| Existing orders | Keep their stored schedule. No migration |
| Account types | Every new order uses the same schedule. The offline official run matched the previous results case by case |
| MCP | All eight schemas identical to `e2db54b` |
| Steam, bike and celebrations in Orders and Genie | Passed in both themes at 1366 and 390 px |

Checks: 317 backend tests with 34 subtests, 50 browser tests, Ruff, type check, lint, deployment config and dataset
hashes passed. Evidence is in `.cache/p12-j`, kept private.

## P12-J group ordering and chat spacing, 2026-12-25

Local implementation on top of `e2db54b`, together with the order simulation above. Not deployed when written. No migration or live inference. Reproduced first with two new local accounts, the official catalog and real API replies.

| Requirement | Before | Local result |
| --- | --- | --- |
| B3 shared group ordering | Group panel at the foot of Account. No dishes after creating a group | Dedicated page. Eligible restaurants and the link appear at once |
| Search and menus | "veg biryani" and cuisines found nothing. No route to the shared menu | Dish, restaurant, cuisine and veg terms. The shared menu opens by itself |
| Adding dishes | Quantity form about 3,000 px below the visible area | Add and quantity controls on each dish |
| Strictest diet and combined allergens | Two members were refused 4 and 9 of 18 suggestions | Every dish offered is accepted by the group |
| Long sessions | Stopped after 100 actions. Ten groups per account for life | Recent actions kept. Ten active groups |
| G3 live tracking for the group | Host only | Both customers saw every stage. Delivered 121 s after placement in real time |
| Chat spacing | Welcome and short chats stuck to the top | Passed at 1366, 1920 and 390 px, with the cart and trace open and closed |

Checks: 322 backend tests with 34 subtests, 52 browser tests, Ruff, type check, lint, build, deployment config and dataset hashes passed. The offline official run and all eight MCP schemas are unchanged. Screenshots and two recordings are in `.cache/p12-j2`, kept private.

### P12-J final review, 2026-12-25

| Review item | Result |
| --- | --- |
| Membership and guest privacy | Non-members get 403. Guests never receive the address, order ID or review |
| Ended accounts | One ended guest account no longer blocks the group. A review that included it must be repeated |
| Concurrent edits | A guest's edit could be dropped while the host tapped quickly. It is now retried, and the version check is unchanged |
| Bounded storage | Ten groups per host, ended groups deleted on the next creation, 30 recent replies per group |
| Bounded polling | Stops after delivery or cancellation. Slows to 30 seconds while requests fail |
| Simulation | The same 120-second schedule for every account type |
| Test access | Test databases only on the local computer. Public smoke runs need a separate confirmation |
| Sign-in | On the first screen of a 390 by 844 phone, in both themes |

Affected regressions only: 85 backend and 47 browser tests passed. The offline official run is unchanged case by case and no MCP tool code changed. The full suites run in CI.

## P12-K allergies, Genie layout and password visibility, 2026-12-25

Local implementation on top of `3ffbd48`. Not committed or deployed when written. No migration, production write or live inference.

| Requirement | Before | Local result |
| --- | --- | --- |
| "sea food" saved as an allergy | Every catalog read returned 422 `allergen_unknown`, shown as "Could not load the catalog" | Explained in Account. Menus open for viewing only. Nothing can be added, grouped or ordered |
| Clear wordings | "no peanut I am allergic with peanut" left Genie asking which allergen | Understood. Unclear terms are asked about until a listed allergen is named |
| Page overflow at 1280 by 620 | 49 px, then 161 px, matching a hidden "Option 3" label | 0 at eight window sizes in both themes |
| Following new replies | Always scrolled to the bottom | Position unchanged while a reply and three order stages arrived. 0 of 27 replies missed after the fix |
| Recommendations | Tall grid at the end of the chat, under unrelated replies | One row under its own reply, with "Show all" |
| Password visibility | None | Eye button on sign-in and registration, by mouse and keyboard |

Checks: 363 backend tests with 34 subtests and 59 browser tests passed, with Ruff, type check, lint, build and dataset hashes. The offline official run matches the P12-J run in all 59 cases (51 decided, 8 incomplete) apart from timings, and all eight MCP schemas are identical. Recordings and screenshots are in `.cache/p12-k`, kept private.

### P12-K regression audit, 2026-12-25

The organizer's full scoring rubric is not available to this project, so this audit covers the features named in the brief. It reuses the test results above.

| Feature | Evidence | Result |
| --- | --- | --- |
| Streaming tool traces | Genie and desktop workspace browser tests, stream tests | Passed |
| Past-order memory | Restaurant switching and reorder browser tests | Passed |
| Live tracking inside chat | Genie order, tracking and reconnection browser tests | Passed |
| Voice | Consent, draft-only and full playback browser tests | Passed |
| Hinglish | Genie language tests and browser chats | Passed |
| Shared-link group ordering | Three group browser tests and the group integration tests | Passed |
| Time-of-day suggestions | Two backend suggestion tests. Disabled only while an allergy is unclear | Passed |
| Tracker position after ordering | Recorded: the chat opens at the top of the tracker, and the reading position stays fixed through later stages | Passed |

No new blocker was found. Eight original evaluation cases remain incomplete, as before P12-K. The tracker position was checked in a recording, not by a permanent test. One new layout test first failed on a 12 px gap below the newest reply. The gap was fixed and the test passed. The checkout, voice panel and catalog suites ran before that last 12 px adjustment.

The first CI run on `5a43d59` passed all backend tests and 58 of 59 browser tests. The password test was refused by the registration limit (HTTP 429), because the general group shares one server and the new tests added sign-ups. Local runs had split the files and did not show it. The new tests now run as their own group. Application code and the limit are unchanged.

## P12-K.1 group creation and duplicate registration, 2026-12-25

Local implementation on top of `9dd363f`. Not committed or deployed when written. No migration, permission change, production write or live inference.

| Requirement | Before | Local result |
| --- | --- | --- |
| Create a group in production | 503 for every customer since P12-J. No group was created after that deployment | Works with production's rights |
| Reused rows | Not applicable | Old link, membership, dishes, invitation, approval and replies are gone. Placed orders and their history are unchanged |
| Limits and concurrency | Ten active groups | Eight simultaneous requests filled exactly three free places. Never more than ten rows. Other hosts' rows untouched |
| Service failure | "Check the submitted details and try again." Nothing logged | Says the service is unavailable and the details are fine. The error code is logged without customer data |
| Duplicate email | Refused correctly, but with an unclear message and the typed email lost | Clear message and "Sign in with this email". Password never carried over |
| Case and concurrency | Correct | Four simultaneous spellings created one account. The existing account was unchanged |

Checks: 97 backend tests (groups, accounts, recommendations, MCP and history privacy) and 31 browser tests (groups, accounts, passwords, shell and sign-in) passed, with Ruff, type check and lint. Three of the group tests fail on the published code. Full suites were not repeated.

## P13-A.1 order status and past orders in chat, 2026-12-25

Local implementation on top of `dcd4f70`. Not committed or deployed when written. No migration, permission change, production write or live inference. The eight MCP tools, descriptions and schemas are identical to the P13-A copy.

| Requirement | Before | Local result |
| --- | --- | --- |
| Order status in plain words | Contractions, Hinglish and Hindi became dish searches or asked for an order ID | 22 tested phrasings call track_order. Orders placed outside chat are found |
| Several orders | Only the last chat order | Up to three in progress are named. An unclear cancellation is refused |
| Past orders | Dish search | Last, usual, show and Hindi/Hinglish forms work through track_order, get_menu, view_cart and add_to_cart |
| Consent | Memory page only | Off by default. When off, no past order is read. Orders from before a Clear are never used |
| Current restrictions | Not applicable | Changed allergy, unclear allergy, diet, budget, closed restaurant, chat restriction and a removed dish each checked |
| Existing cart | Not applicable | Same restaurant asks first, and asks again if the cart changed. Another restaurant needs the switch decision |
| Isolation and confirmation | Enforced | Another customer's order is not found. "Yes" without a review orders nothing. Placement still needs preview and confirmation |

Checks: 193 backend tests, 17 browser tests, Ruff, type check and lint passed. The offline official evaluation gave the same result for all 59 scenarios (32 of 40 official pass, 8 incomplete, no violations). Full suites were not repeated.

Known limitations:

- The vocabulary is fixed, so unusual phrasings can still become a dish search.
- "Mera order cancel karo" asks for an order ID. So does "cancel my order" for an order placed outside chat, until its status is asked for.
- Changes such as "reorder my last order without peanuts" are not applied. The customer edits the cart.
- "Usual" considers the 20 newest orders. Memory turns off after a refresh or sign-out.
- An order of more than ten different dishes is repeated from Orders, not chat.
- Not tested on the live site, which had both gaps when this was written.

## P13-B.2 complete provider replies, 2026-12-25

- The Cloudflare request no longer streams. One complete reply must carry consistent prompt, completion and total counts, or the proposal is refused and the reservation kept. Genie's own replies still stream.
- A failed attempt is never resent. The customer gets a local-mode answer that says it was made without AI.
- Evaluation reports separate `model`, `mixed`, `failed` and `none`. A live scenario that relied on local fallback cannot pass.
- Attempt records and logs hold numbers, fixed labels and the allowlisted tool name only.
- 205 affected provider, ledger, controller and evaluation tests passed locally. The eight MCP tools are unchanged.
- When written, the complete reply had not been verified against the live service. It was verified later that day.

## P13-B.5 clearer tool contract for the model, 2026-12-25

- A live search was answered by the model. A live cart turn was refused by validation with valid usage, and local mode completed it and said so. It does not count as a model success.
- Each validation rule now records its own fixed label. The reason for the earlier refusal is unknown, because raw replies are never kept.
- The model is told that the host supplies options, quantities, prices and IDs, and that only search takes an argument. Validation is unchanged.
- The failed cart turn was replayed offline with nine bad replies and one good one. Each made one request, and none changed the host's own cart.
- A budget typed in chat is remembered without a model and refuses a later cart change that the profile budget would allow.
- 191 affected tests passed locally. The eight MCP tools are unchanged. When written, the new contract had not been verified against the live service. It was verified later that day.
