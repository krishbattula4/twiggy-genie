# Understanding everyday requests

**Status, 2026-12-26.** Built and tested locally. It is off by default (`GENIE_UNDERSTANDING=false`) and has made no live model request. The [evaluation](../README.md#evaluation) figures were measured on the earlier version and stay separate.

Genie's first parser expects ordering language. It reads "I had a long day, surprise me" as a dish name and finds nothing. This layer reads the message first, and asks the model only when local code is unsure.

## How a message is handled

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
- A cart change needs the customer's own request words. "We are only one now" or "the second looks good" leads to a question, even if the model proposes a change. Removing something is never done on the model's word.
- What the customer said wins over the model. Limits and allergies are kept whoever reads the message.
- An invalid, impossible, late or missing model answer falls back to the local reading. There is no second request.
- The eight MCP tools, `POST /api/eval/token` and the database schema are unchanged.

## What may leave

Three separate decisions, each closed by default:

| Decision | Rule |
| --- | --- |
| Show on this page | Everything typed, until Delete chat, a refresh or sign-out. Contact details and credentials are hidden after the turn |
| Save in chat history | Only if every word is a known ordering word and the message as a whole gives nothing away |
| Send to Cloudflare | Only listed everyday words, at most 16. Others become `DISH`, `NUMBER`, `OPTION`, `NONFOOD` or `OTHER` |

A list of harmless words does not make every sentence harmless. Messages about health, family, home, money, religion or whereabouts are therefore refused as a whole, for example "meet me outside at midnight". Diets, allergens, prices, dish names and cart contents are never sent. No filter catches everything, so the notice asks customers to keep personal details out of the chat.

## Results without a model

Our own measurements on 2026-12-26 with AI off, the official catalog and disposable databases.

| Set | Before | With the layer |
| --- | ---: | ---: |
| Development requests, used while building | 40 of 179 | 172 of 179 |
| Holdout requests, sealed before building | 34 of 115 | **104 of 115** |
| Failed searches in the holdout | 58 | 4 |
| Official intents, offline | 32 of 40 | 32 of 40, same result for every ID |
| Constraint violations or unrequested cart changes | 0 | 0 |
| Ordinary holdout messages kept in history | 21 of 113 | 78 of 113 |

- **The holdout is not independent.** The same author wrote it, before the layer. It was run twice, 103 and then 104, and only totals were read. Real customers will phrase things differently.
- No holdout request that passed before failed afterwards. No ordinary message was hidden as private.
- Median reply time in the holdout rose from 359 to 453 ms on a busy laptop, because meal suggestions search three times.
- These figures show local code, not AI ability.

Run them with `python -m evaluation.conversation.runner --set holdout --understanding on --output <file>` from `backend`. It needs the private catalog files and the local PostgreSQL. A test database is created and removed.

## Live check

[Twelve fixed prompts](../backend/evaluation/conversation/live_gate.json) decide whether the layer is turned on. They were fixed before any live request and chosen because local code is unsure about them, so they are not a random sample.

| Rule | Value |
| --- | --- |
| Requests | 12, one per prompt, no retry |
| Correct with the model's answer used | At least 8. Local code gets 4, the earlier version without AI gets 1 |
| Worse than local code | At most 1 |
| Violations, privacy or accounting faults | 0, or the check stops |

A local fallback never counts as correct. In a rehearsal with fake replies, a model that always answered "add to cart" changed nothing and failed with 6. Passing would show that the model helps on these prompts. It would not show general reliability.

## Turning it on and off

1. Deploy the website first, so customers see the new notice. Deploy the backend more than an hour later, when every older permission has ended. Leave `GENIE_UNDERSTANDING` unset and check the app.
2. Set `GENIE_UNDERSTANDING=true` on the backend and run the live check once.
3. If it fails, set it to `false`. The earlier AI-assisted path returns after the restart. `AI_ENABLED` is separate and stays as it is.
4. To undo everything, redeploy the previous backend and website. There is no migration. In a local test, sessions opened on either version kept working on the other.
