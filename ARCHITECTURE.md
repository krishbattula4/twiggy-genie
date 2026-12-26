# Architecture

This page describes the app as it runs today. [Earlier designs](#earlier-designs) are listed at the end. All ordering is simulated.

## System

```mermaid
flowchart LR
  Customer[Customer browser] -->|HTTPS| Vercel[Vercel: React app]
  Vercel -->|forwards /api| Render[Render: FastAPI, one worker]
  Client[External MCP client] -->|bearer token, /mcp| Render
  Evaluator -->|POST /api/eval/token| Render
  Render -->|verified TLS, restricted login| Neon[(Neon PostgreSQL)]
  Render -->|opted-in customers only, ordering words| CF[Cloudflare Workers AI: gpt-oss-20b]
```

| Part | Role |
| --- | --- |
| Vercel | Serves the React app and forwards `/api` to Render, so the browser sees one address. It does not serve MCP. |
| Render | Runs the API, the Genie controller and the MCP server in one FastAPI process. |
| Neon PostgreSQL | Stores accounts, catalog, carts, orders, conversations and the AI usage ledger. |
| Cloudflare Workers AI | Suggests one tool for a chat message. It never receives the full message and never runs a tool. |

Vercel, Render and Neon run on free plans, and Workers AI on the Workers Free plan. Render sleeps when idle, so a first request can take about a minute. Deployments are manual.

## Inside the backend

```mermaid
flowchart TD
  Web[React app] --> API[FastAPI routes]
  External[External MCP client] --> MCP["/mcp: eight typed tools"]
  API --> Genie[Genie controller]
  API --> Services
  Genie --> Parser[Local parser: intent, limits, references]
  Genie -->|optional| Projection[Privacy projection]
  Projection --> Ledger[Consent and quota check]
  Ledger --> Model[Workers AI proposal]
  Model --> Check[Proposal validation]
  Check --> Genie
  Genie -->|official MCP client, customer's bearer| MCP
  MCP --> Services[Commerce services]
  Services --> Rules[Diet, allergen, budget, hours and approval rules]
  Services --> DB[(PostgreSQL)]
```

- REST routes and MCP tools call the same [commerce services](backend/app/commerce/). There is one set of prices, limits and approval rules.
- Every request identifies the customer from a verified token. Every query is limited to that customer.
- Genie has no database access to carts or menus. It uses the [eight tools](backend/app/mcp_tools.py) through the official MCP client. The one exception is reading the customer's own order references, because no tool lists orders.
- MCP is stateless Streamable HTTP. Each request authenticates, and the input and output are checked against typed schemas.
- Catalog descriptions are never sent to the model, to MCP clients or to the chat.

## A Genie turn

```mermaid
sequenceDiagram
  actor Customer
  participant Genie
  participant Model as Workers AI
  participant MCP
  participant Services as Commerce services
  Customer->>Genie: Message
  Genie->>Genie: Parse intent, limits and references
  opt Customer opted in, quota left and an allowlisted word is present
    Genie->>Model: Ordering words, coarse context, up to three tools
    Model-->>Genie: One proposed tool
    Genie->>Genie: Validate, or fall back to the local choice
  end
  Genie->>MCP: Tool call with the customer's bearer
  MCP->>Services: Checked command
  Services-->>MCP: Result after all rules
  MCP-->>Genie: Typed result
  Genie-->>Customer: Streamed reply, cards, cart and tool trace
  Customer->>Genie: Approve the review
  opt Total above ₹2,000
    Genie-->>Customer: Ask again
    Customer->>Genie: Second approval
  end
  Genie->>MCP: place_order with the valid confirmation ID
```

Genie is a hybrid agent. Local code reads the message first and works out the operation, limits, quantities and which option is meant. The model then chooses among the tools offered for that turn: the local choice, search and view cart. For a search it can also set the search focus.

If the model agrees, the turn continues. It can turn a search into a cart view, or a menu request into a search. Any other disagreement makes Genie ask a question instead of acting. If the model is off, limited or invalid, the local choice continues and the reply says so.

This design limits what the model contributes. In our live test every accepted proposal matched the local choice. See the [evaluation](README.md#what-this-does-not-show).

## Model choice

We use `@cf/openai/gpt-oss-20b` on Cloudflare Workers AI.

| Reason | Detail |
| --- | --- |
| Tool calling | It accepts function definitions and returns a structured tool call, which is the only output we need. |
| Terms | The Cloudflare terms we reviewed on 2026-12-23 allow an app with end users who opt in for themselves. Our earlier Gemini free-tier setup needed each user to be checked as an adult in India, which does not suit public evaluation. |
| Data handling | Cloudflare states, with listed exceptions, that it does not train on this traffic. Unpaid Gemini traffic can be used to improve Google's products. |
| Cost | The free plan includes 10,000 neurons a day. Our live requests used about 14 each. |
| Open weights | The publisher licenses the weights under Apache 2.0, so the same model could be hosted elsewhere. |

Tradeoffs:

- A 20-billion-parameter model is less capable than larger ones. We keep its task small and check every reply.
- It spends output tokens on reasoning. One of 23 live requests reached the 512-token limit and was refused.
- The free plan supports only about 45 requests a day under our limits.
- We did not benchmark it against other models. The choice rests on terms, cost and tool support.

## Safeguards

**Privacy projection.** The server sends only words from a [short public list](backend/app/genie/provider.py), such as "add", "first" or "dikhao", and a few fixed labels about the previous turn. Dish names, diets, allergens, amounts, addresses, cart contents and IDs stay on the server. A message with no listed word is never sent.

**Consent.** AI is off for each login until the customer allows it. The permission belongs to one password login. The signed token names that login, so the permission survives a token renewal but never reaches another login. It ends when the customer withdraws it, signs out, or after one hour. It is also tied to the version of the notice, so a page that showed an older text cannot turn AI on. An evaluation token has its own permission. Memory of past orders has its own separate switch.

**Deterministic enforcement.** Shared code applies the strictest diet, all allergens and the lowest budget, and refuses closed restaurants. An unknown allergen blocks suggestions until the customer clarifies it. The model cannot change any of this.

**Approval.** A preview creates a random confirmation ID that lasts five minutes and covers one exact cart, price and destination. Any change cancels it. Totals above ₹2,000 need a second, separate approval. For outside MCP clients, the client confirms that its user approved, because the server cannot see that person.

**Quota.** Before each request the server reserves 200 neurons in a permanent ledger.

| Limit | Value |
| --- | --- |
| All customers | 6 requests a minute and 9,000 neurons, or 45 requests, in a rolling day |
| Each account | 2 requests a minute and 12 in a rolling day |
| Each request | One attempt, 15 seconds, 512 output tokens, no retry |

Uncertain usage pauses new requests. The account review also expires after at most 30 days, and Genie then stays in local mode until it is renewed. Details are in [consent and limits](docs/p11-c-workers-ai.md).

**Understanding layer.** `GENIE_UNDERSTANDING` adds a local reader for everyday requests. `GENIE_RECOVERY` lets the model help with the unclear ones, with more operations to choose from and 1,024 output tokens within the same 200-neuron reservation. Both default to off. The first is on in production. The second failed its live check on 2026-12-27 and stays off. `phrases.py` rewrites amounts and avoided foods into one form before either parser runs, `exchange.py` splits a swap into the dish that leaves and the wish, and `nothing.py` explains an empty result from what the menus contain and offers other dishes that keep every limit. Turning the first off restores the path described above. See [Understanding everyday requests](docs/understanding.md).

## Sessions

- A login returns an access token for 15 minutes. The website also gets a single-use renewal credential, so a customer can stay signed in for up to two hours. Each renewal replaces it, and only its hash is stored.
- Both stay in page memory. A refresh or sign-out ends the session. Signing out revokes every token of that account.
- `POST /api/eval/token` creates a separate evaluation customer for one hour. It returns only a token and cannot be renewed.

## Group orders

A host creates a group and shares a link that expires after 30 minutes. Up to ten signed-in friends add dishes to one basket, and each sees their own subtotal. The combined rules use the strictest diet, every member's allergens and the lowest budget. The host reviews and approves through the same checkout. Members see progress but not the address. See [group ordering](docs/p9-integration.md).

## Memory and suggestions

Past-order memory is off by default and is not saved between sessions. When it is on, Genie can repeat the last or usual delivered order. Today's menu, diet, allergens and budget are checked again, and the order only reaches the cart. **Suggestions for this time** uses the server clock in India, opening hours and simple meal rules, not a model.

## Live updates

- Chat replies and tool traces stream from `POST /api/genie/turn` as server-sent events.
- Order progress streams from `GET /api/orders/{id}/stream`. The server checks the order every 1.5 seconds and closes the stream after 90 seconds. The page reconnects by itself within fixed limits.
- Each customer can hold two tracking streams, and the server sixteen.
- Writes are never repeated automatically. After a lost reply the page reads the saved state.

## Lifecycles

- A cart belongs to one restaurant. Changing restaurant needs a clear decision. Each edit checks the cart version, so two tabs cannot overwrite each other.
- A review goes from pending to approved, or through a first approval when two are needed. Placing the order uses it up.
- An order follows this graph:

```mermaid
stateDiagram-v2
  [*] --> Placed
  Placed --> Cancelled
  Placed --> Accepted
  Accepted --> Preparing
  Preparing --> OutForDelivery
  OutForDelivery --> Delivered
  Delivered --> [*]
  Cancelled --> [*]
```

Each order stores its own schedule. The restaurant accepts at 15 seconds, which ends cancellation. Preparation starts at 30 seconds, delivery starts between 75 and 90 seconds, and the order arrives at 120 seconds. Orders placed before this schedule existed keep their original times. Due steps are saved when someone reads the order, so no background worker is needed. The delivery estimate is separate: preparation time plus distance at 20 km/h.

## Data

```mermaid
erDiagram
  USER ||--o| PROFILE : has
  USER ||--o{ ADDRESS : owns
  PROFILE ||--o{ PROFILE_ALLERGEN : excludes
  RESTAURANT ||--o{ DISH : lists
  DISH ||--o{ DISH_ALLERGEN : declares
  ALLERGEN ||--o{ DISH_ALLERGEN : labels
  USER ||--o{ CART : owns
  RESTAURANT ||--o{ CART : supplies
  CART ||--o{ CART_ITEM : contains
  DISH ||--o{ CART_ITEM : identifies
  CART ||--o{ CONFIRMATION : quotes
  ADDRESS ||--o{ CONFIRMATION : binds
  CONFIRMATION ||--o| ORDER : authorizes
  ORDER ||--|{ ORDER_ITEM : snapshots
  ORDER ||--|{ STATUS_HISTORY : records
  USER ||--o{ GROUP_ORDER : hosts
  USER ||--o| CONVERSATION : has
  USER ||--o{ SESSION_GRANT : renews
  USER ||--o{ AI_CONSENT : gives
  PROVIDER_LEDGER ||--o{ PROVIDER_ATTEMPT : accounts
```

- A conversation keeps the latest 20 turns. Message text is saved only when every word is on a public ordering list.
- A group order stores its members, dishes and review in one locked row.
- Attempt records hold numbers and fixed labels, never prompts or replies.
- Alembic revisions 0001 to 0007 build the schema. A verified import loads the catalog. The app's own login cannot change the schema.

[Schema and indexes](docs/database-design.md) · [Security design](docs/security-design.md) · [API contracts](docs/api-contracts.md) · [Genie guide](docs/genie.md)

## Limits of this design

- One small worker handles three chat turns at once.
- Rate limits are kept in memory, so they reset on restart. Behind the hosting proxy, separate visitors can share one limit.
- Chat uses a fixed vocabulary, so unusual wording can be read as a dish search.
- Free hosting has no uptime guarantee.

## Earlier designs

These are kept for the record and do not describe production.

| Period | Design | Status |
| --- | --- | --- |
| 21 to 22 December | One origin for the website and API, with hosting undecided | Replaced by Vercel, Render and Neon |
| 22 December | Google Gemini through its SDK, used in developer tests | Never enabled on the hosted app. The adapter remains in the code and is not selected in production |
| 23 to 25 December | Cloudflare requests that streamed their usage counts | Replaced by one complete reply, because the counts disagreed |
| Before 25 December | Orders that took as long as their estimate | Replaced by the two-minute schedule |

The [decision log](docs/decision-log.md) and [requirements record](docs/requirements-checklist.md) hold the original entries.
