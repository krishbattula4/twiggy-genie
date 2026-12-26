# Understanding everyday requests

**Status, 2026-12-26.** Built and tested locally, off by default, and no live model request made. The [evaluation](../README.md#evaluation) figures were measured on the earlier version and stay separate.

Genie's first parser expects ordering language. It reads "I had a long day, surprise me" as a dish name and finds nothing. This layer reads the message first, and asks the model only when local code is unsure.

## Two separate switches

| `GENIE_UNDERSTANDING` | `GENIE_RECOVERY` | Result |
| --- | --- | --- |
| `false` | any | The earlier version, including its AI help |
| `true` | `false` | Better local reading. Clear requests keep the earlier AI check, unclear ones stay local |
| `true` | `true` | Also asks the model about unclear requests, instead of the earlier check |

Both are off unless set to `true`. The better reading can therefore stay on even if the live check of the model fails. `AI_ENABLED` is separate from both.

## How a message is handled

This shows both switches on.

```mermaid
flowchart TD
  A[Message] --> B{Approval, order status,<br/>private or blocked text?}
  B -- yes --> C[Same local code as before]
  B -- no --> D[Keep limits and allergies]
  D --> E{Is the meaning certain?}
  E -- yes --> F[Local plan]
  E -- no --> G{AI allowed, words may leave<br/>and allowance left?}
  G -- no --> H[Best local reading or a question]
  G -- yes --> I[Model picks one operation]
  I --> J{Valid, possible and in line<br/>with the customer's words?}
  J -- no --> H
  J -- yes --> F
  F --> K[Existing MCP tools and checks]
  H --> K
```

- **Local reading** (`reader.py`) covers moods, meals, spice, references, quantities, corrections, app questions and unrelated requests in English, Hindi and Hinglish. It uses word meanings, not stored sentences.
- **The model** (`advisor.py`) chooses between the operations that make sense on the current screen: search with cuisine, heat, meal and order; menu; cart; a cart change; review; or one question. Every value comes from a fixed list.
- **The host** (`assistant.py`) decides what happens. It fills in dishes, prices and quantities, and the existing services check them.
- **Suggestions** come only from the search tool. When a menu does not record something, such as "light" or "comforting", Genie says so.

## Rules that never change

- The model cannot place or cancel an order, and both approvals work as before.
- A cart change needs the customer's own request words. "We are only one now", "the second looks good", "should I add another?" or "someone told me to add it" never changes the cart, even if the model proposes it. Removing something is never done on the model's word.
- What the customer said wins over the model. Limits and allergies are kept whoever reads the message.
- An invalid, impossible, late or missing model answer falls back to the local reading. There is no second request.
- The eight MCP tools, `POST /api/eval/token` and the database schema are unchanged.

## What may leave

Three separate decisions, each closed by default:

| Decision | Rule |
| --- | --- |
| Show on this page | Everything typed, until Delete chat, a refresh or sign-out. Contact details and credentials are hidden after the turn |
| Save in chat history | Only if every word is a known ordering word and the message as a whole gives nothing away |
| Send to Cloudflare | Only listed everyday words, at most 16. Others become `DISH`, `NUMBER`, `OPTION`, `NONFOOD` or `OTHER`. "I", "my" and similar words are dropped |

A list of harmless words does not make every sentence harmless. "I cannot go on anymore" uses only ordinary words. So the message is judged as a whole:

- Health, family, home, money, religion, feelings, whereabouts and trouble with eating keep a message local and unsaved.
- A sentence about a person must also be about food or an order.
- If a sentence about a person contains an unknown word, none of it is sent.

We tested this with private sentences built mainly from permitted words. The first version would have sent 104 of 113. After the change it sends none of those. On 50 new sentences written afterwards it still sent part of 18, now 14, usually with the private word hidden, such as "lunch for the OTHER". **The filter is not complete**, so the notice asks customers to keep personal details out of the chat.

Diets, allergens, prices, dish names and cart contents are never sent.

**Consent and older pages.** The notice has a version, now `workers-ai-v2`. The server accepts only that version and stores consent under the login and the version together, which the database checks before any request. A page left open from before the release still names the first version. In a browser test with the real older page the server refused it, stored nothing and sent nothing, and the chat kept working. Consent given to an earlier version counts for nothing here.

## Results

**Deterministic, no model.** Our own measurements on 2026-12-26 with AI off, the official catalog and disposable databases.

| Set | Before | Better reading |
| --- | ---: | ---: |
| Holdout requests, sealed before building | 34 of 115 | **101 of 115** |
| Failed searches in the holdout | 58 | 4 |
| Development requests, used while building | 40 of 179 | 168 of 179 |
| Official intents, offline | 32 of 40 | 32 of 40, same result for every ID |
| Constraint violations | 0 | 0 |
| Ordinary holdout messages kept in history | 21 of 113 | 73 of 113 |

- **The holdout is not independent.** The same author wrote it, before the layer. It was run three times at 103, 104 and 101, and only totals were read.
- The last run is lower because praise and doubt now get a question where they used to change the cart. Four development requests expect the old behaviour and were left as failures.
- One holdout request that passed before now fails.
- Median reply time was 203 ms before and 235 ms after.

**Mocked provider.** Tests with fake replies show that the host refuses bad proposals. 42 remarks, questions and refusals were each combined with four hostile proposals. None changed the cart or placed an order. This says nothing about the quality of a model.

**Live model.** None for this layer. The earlier version's live result, 9 of 12, was measured on `158c212` with a different request.

Run them with `python -m evaluation.conversation.runner --set holdout --understanding on --output <file>` from `backend`. It needs the private catalog files and the local PostgreSQL. A test database is created and removed.

## Live check

[Twelve fixed prompts](../backend/evaluation/conversation/live_gate.json) decide whether `GENIE_RECOVERY` stays on. They were chosen because local code is unsure about them, so they are not a random sample. Two were reworded on 2026-12-26, before any live request, because the stricter privacy rule kept the first wording local. Their wanted results did not change.

| Rule | Value |
| --- | --- |
| Requests | 12, one per prompt, no retry, no extra trial request |
| Allowance | Starts only with 24 free, and stops if fewer than 13 are left before a request. Other visitors' requests count |
| Correct with the model's answer used | At least 8. Local code gets 4, the earlier version without AI gets 1 |
| Worse than local code | At most 1 |
| Violations, privacy or accounting faults | 0, or the check stops |

A local fallback never counts as correct. In a rehearsal with fake replies, a model that always answered "add to cart" changed nothing and failed with 6. Passing would show that the model helps on these prompts. It would not show general reliability.

## Turning it on and off

1. Deploy the website and then the backend, with both settings unset. The new page also works with the earlier backend. Check the app.
2. Set `GENIE_UNDERSTANDING=true` and check ordering. This part has no live model dependence.
3. Set `GENIE_RECOVERY=true` and run the live check once. If it fails or stops, set it to `false`. The better reading stays.
4. To return to the earlier behaviour, set `GENIE_UNDERSTANDING=false`.
5. To undo the release, redeploy the previous backend, then the previous website. There is no migration, and sessions opened on either version worked on the other in a local test. Customers have to enable AI again.
