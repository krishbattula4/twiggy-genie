# Twiggy Genie

## P6

P6 implements authenticated conversation revisions, SSE, a replaceable provider and an official MCP SDK client. The client forwards the request's validated bearer only to the pinned Twiggy origin. See [the implemented architecture](docs/genie.md) for the current behavior. Earlier sections below record the phased design.

P4 runs React through Vite and FastAPI against PostgreSQL 17. The API validates bearer identity, loads current account state and scopes every resource query to its owner. SQLAlchemy sessions span one request. Writes commit before the response, and failures roll back. The application creates the engine on startup and disposes it on shutdown. GET /api/health checks liveness and GET /api/ready queries the schema revision.

Alembic revision 0001 creates nine tables. A separate offline importer verifies P1 and seeds the catalog. No application path imports the evaluator or P1 audit. The browser stores its short-lived token in memory. See [implemented routes](docs/api-contracts.md) and the [schema](docs/database-design.md).

## Implemented commerce path

Revision 0002 adds six commerce tables. The [REST adapter](backend/app/commerce_api.py) passes typed commands to [shared services](backend/app/commerce/) without HTTP objects. Context owns transaction scope, account checks, destination resolution and retry records. Catalog uses one bounded join and tests every active condition on the same dish before paging. The policy module computes the diet intersection, allergen union, tightest budget, travel estimate and blockers. Cart and checkout reuse these rules with current database values. Orders persist due transitions on demand.

P5 adds [an exact ASGI route](backend/app/mcp_transport.py) at /mcp. FastAPI creates a fresh official SDK StreamableHTTPSessionManager per lifespan and shuts it down before disposing the engine. The transport is stateless with JSON responses. Every request authenticates before dispatch. The [eight bindings](backend/app/mcp_tools.py) validate typed inputs, offload a short synchronous transaction to a worker thread and return typed results. The authentication connection is released before tool execution. No model has database access.

The external placement adapter records host attestations under the same profile and quote locks and calls the shared placement service. The internal signed verifier remains separate. Only tests provision a signer. The customer cart places orders through `POST /api/orders/confirm`, which calls the same service and requires the same second approval above ₹2,000. Revision 0003 persists owner-scoped conversations, request claims and the shared provider ledger. The agent reads the current basket through MCP. For edits, it binds the version read before model dispatch. Reference-based edits also check the cart last displayed to the user.

## Context

```mermaid
flowchart LR
  U[Customer] --> W[React web]
  W --> T[Twiggy Genie]
  E[Evaluator] -->|fresh token| T
  X[External MCP client] -->|bearer over HTTPS| T
  T -->|minimal context| G[Gemini]
  D[Verified local v1] -->|offline seed| T
```

## Components and trust boundaries

```mermaid
flowchart TD
  UI[Vite SPA] --> API[FastAPI routes]
  API --> A[Identity and policy]
  API --> S[Session and SSE]
  S --> Agent[Genie loop]
  Agent <--> Provider[Google Gen AI adapter]
  Agent --> Client[Official MCP client]
  Client -->|Streamable HTTP| M
  External[External callers] --> M["/mcp SDK transport"]
  M --> A
  A --> C[Commerce services]
  C --> Guard[Deterministic safety and consent]
  C --> DB[(PostgreSQL)]
  S --> DB
```

One ASGI process, one database, one migration history. Routes and tools resolve a principal before entering the same transactional services. The agent module has no commerce repository or direct mutation interface. Static assets and API share an origin in production. Public inputs, model traffic and imported text cross separate trust boundaries. Only the server controls writes, availability, prices and consent. See [security](docs/security-design.md).

## Deployment

```mermaid
flowchart LR
  Browser --> TLS[Single HTTPS origin]
  TLS --> Static[Versioned web assets]
  TLS --> App[One ASGI worker]
  App -->|bounded pool| PG[(Private PostgreSQL)]
  App -->|fixed HTTPS destination| Google[Gemini]
  Migration[Manual migration and verified seed] --> PG
```

Local development proxies /api from Vite. Production hosting remains undecided. Cap database connections at three per worker initially. Never retain a connection while awaiting model or HTTP traffic. A small catalog favors indexed relational filtering and deterministic ranking. Stateless MCP requests simplify scaling but require durable application sessions. A single worker minimizes cost and increases sensitivity to cold starts. Use asynchronous transport and offload blocking database units. No queue, vector store or orchestration service. See [deployment](docs/deployment-plan.md).

## Data ownership

```mermaid
erDiagram
  USER ||--o| PROFILE : has
  USER ||--o{ ADDRESS : owns
  USER ||--o{ CART : owns
  RESTAURANT ||--o{ DISH : lists
  DISH ||--o{ DISH_ALLERGEN : declares
  ALLERGEN ||--o{ DISH_ALLERGEN : labels
  PROFILE ||--o{ PROFILE_ALLERGEN : excludes
  ALLERGEN ||--o{ PROFILE_ALLERGEN : names
  RESTAURANT ||--o{ CART : supplies
  CART ||--o{ CART_ITEM : contains
  DISH ||--o{ CART_ITEM : identifies
  CART ||--o{ CONFIRMATION : quotes
  ADDRESS ||--o{ CONFIRMATION : binds
  CONFIRMATION ||--o| ORDER : authorizes
  USER ||--o{ ORDER : owns
  ORDER ||--|{ ORDER_ITEM : snapshots
  DISH ||--o{ ORDER_ITEM : identifies
  ORDER ||--|{ STATUS_HISTORY : records
  USER ||--o{ SESSION : owns
  SESSION ||--o{ MESSAGE : orders
  USER ||--o{ MEMORY : controls
  USER ||--o{ API_USAGE : accounts
```

[Schema, indexes and time assumptions](docs/database-design.md)

## Authentication and tool execution

```mermaid
sequenceDiagram
  actor User
  participant API
  participant Genie
  participant Model
  participant MCP
  participant Commerce
  User->>API: Login or evaluator profile
  API-->>User: Scoped credential
  User->>API: Authenticated turn
  API->>Genie: Owner context and delegated access
  Genie->>Model: Minimal context and typed tools
  Model-->>Genie: Proposed arguments
  Genie->>MCP: SDK request with user bearer
  MCP->>MCP: Check origin, audience, expiry, scope and schema
  MCP->>Commerce: Validated command with principal
  Commerce-->>MCP: Owner-scoped result
  MCP-->>Genie: Typed result
  Genie-->>API: Sanitized events
  API-->>User: SSE and authoritative quote
  User->>API: Independent review and first approval
  opt Total above ₹2,000
    User->>API: Separate second approval
  end
  MCP->>Commerce: Place only with valid approved quote
```

Login verifies Argon2id and establishes a secure session. Evaluation issuance creates an isolated principal and a simulated city destination. External clients initialize and call tools at /mcp with their bearer on every request. Genie forwards the authenticated request bearer to the pinned Twiggy origin and runs the identical SDK protocol. No credential enters model context. Missing information stops the loop for a user turn.

The [eight implemented tools](docs/mcp-client-guide.md) accept external host attestations. The [Genie controller](docs/mcp-integration.md) captures independent, quote-specific user actions before dispatch. The implemented [estimate](docs/database-design.md#availability-and-delivery) uses a city reference for evaluation without storing a personal pin.

## Lifecycles

- Cart starts empty. First add chooses one restaurant. Further edits use the current version and exact dish ID. Final removal releases the restaurant and request restrictions. Successful placement seals the cart and creates its empty successor immediately.
- Preview prices the whole cart. Consent moves from pending to approved, or pending to first approval to approved above ₹2,000. Expiry or material change voids all approvals. Placement consumes approval atomically. See [contracts](docs/api-contracts.md).
- Simulated orders follow the graph below. On reads and cancellation lock the order and append all due transitions in order under an injected UTC clock. Base deadlines on the original placement time and a versioned simulation schedule. This avoids background workers. Late polling never extends the cancellation window. A missing ETA must stay unknown even if the simulation advances.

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

Each order stores its own schedule as offsets from placement. ACCEPTED occurs at 15 seconds and PREPARING at 30 seconds in both versions, so cancellation always closes at 15 seconds. Every new order uses the accelerated schedule v2, whatever the account type: DELIVERED occurs at 120 seconds, and OUT_FOR_DELIVERY between 75 and 90 seconds according to the travel share of the estimate. Orders placed before v2 keep their stored v1 deadlines: OUT_FOR_DELIVERY at the longest prep duration and DELIVERED at prep plus simulated travel, where zero travel allows both last events at the same instant. The prep and distance estimate itself is never shortened. The service accepts an injected clock and simulation parameters. Cancellation is terminal and available strictly before acceptance. Repetition returns the cancelled receipt. No refund or actual delivery occurs.

## Streaming and failure handling

Use authenticated fetch POST with text/event-stream. Emit sequenced turn events (progress, tool summary, validated answer, quote, error, done), heartbeats and bounded buffering. Never stream unvalidated tool fragments to execution. Cancel generation on disconnect and reconcile committed mutations by request ID. Resume by fetching saved messages and order state. No automatic replay of writes. Disable proxy buffering. Poll order status only while visible until a live stream is justified.

Return stable public errors, a correlation ID and retry advice. Translate service failures consistently across REST and MCP. Roll back failed transactions. On uncertain writes read by idempotency key. On provider exhaustion keep manual commerce available. See [AI limits](docs/ai-usage-log.md).
