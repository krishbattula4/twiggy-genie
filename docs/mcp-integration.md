# How a host should use the MCP tools

This contract was written for P6, and Genie in `backend/app/genie` follows it today. Genie is one client of the same [eight tools](mcp-client-guide.md) that outside clients use. The model never connects to MCP: it only proposes a step, and the host validates it and makes the call. This is also true for the [understanding layer](understanding.md). See [implemented behavior and limitations](genie.md).

## Connect and discover

1. A trusted server process keeps each principal's short-lived bearer outside the model, transcript, web storage and trace. Pin the Twiggy resource origin. Refuse redirects and untrusted server URLs. Use a separate official Client context per principal and turn, with finite timeouts and no shared response cache. Close it on completion, sign-out, timeout or disconnect. No server session ID is needed.
2. Use Streamable HTTP at /mcp. Send Authorization on every request. Allow automatic discovery or the initialize handshake. On 401 stop and reauthenticate. Never substitute an evaluation identity for a regular account.
3. Fetch tools/list. Require exactly the [eight typed tools](mcp-client-guide.md). Match by name and validate schemas against the pinned interface. Reject unsupported tools and extra fields. Validate arguments in code before dispatch. Do not give the model raw transport, headers, arbitrary URLs, database access, signing keys, a general HTTP tool or a path around the controller.
4. Read structuredContent and isError together. Validate against outputSchema before use. Treat text, names, labels and model output as untrusted data. Render as escaped text. Keep address details and both confirmation handles in trusted UI and process state only. Expose minimal safe summaries to the model.

## Ask or act

Read-only search and menu requests may run when constraints are clear. Apply the conversation's cumulative restrictions on each relevant call. Pass explicit limits on positive edits and preview. A search filter alone does not update the cart. Match menu variants by official IDs. Ask when the item, quantity, destination, budget scope or allergen mapping is unclear. Refuse unsafe choices and offer only verified alternatives. Empty allergen arrays cannot certify safety.

Only perform a cart change the user requested. Use the current expected_version and a per-action idempotency key. Replace UI state with the returned Basket. Refresh view_cart on conflict or after another channel edits. Never silently clear a different restaurant. Obtain a deliberate cancellation instruction before cancel_order.

## Consent state machine

- **Review** uses preview_order. Display the exact priced lines, quantities, merchant, total in paise converted to INR, limits, destination, simulated ETA, expiry and approval count. Bind the pending UI action to this principal, conversation, preview, revision and stage. Keep the opaque confirmation_id in code. No model proposal may dispatch placement.
- **First action** requires a fresh affirmative user event on this preview. Verify the event in trusted code, protect the action against CSRF and replay, mark it consumed and call place_order with this confirmation_id. A refusal, timeout, profile or address change, cart edit or replacement preview discards the pending state. Neither earlier chat nor a tool response counts as an action.
- **Second action** applies above 200000 paise. Expect second_approval_required and retain the returned second_challenge privately. Show the amount and quote again. Wait for a different affirmative user event bound to that stage. Only then call the same place_order with both handles and a fresh action key. Fail closed on any unexpected stage, amount or response.
- **Complete** only after validating the receipt. Clear approval state, refresh the cart and use track_order for due transitions. Neither the agent nor the user supplies the final price. There is no alternate checkout implementation.

External hosts attest to approval through calls. The server cannot observe their UI. Genie's controller must enforce independent user input even though an external bearer can invoke the tool directly.

## Errors, retries and traces

Transport errors stop execution. Respect Retry-After. On invalid arguments repair only a well-defined proposal. On diet, allergen, budget, closed or ETA blockers explain the constraint and ask for a safe alternative. On stale or expired quotes repreview and obtain fresh consent. On an ambiguous completion reconcile state. Retry only an already authorized identical payload with the identical key. A retry cannot supply a new second_challenge. Never auto-advance an approval stage. Without a key reconcile via view_cart and owned order history in the trusted account UI.

Emit ordered tool_started, tool_finished or tool_failed events with a per-turn opaque correlation ID, sequence, tool name, latency, outcome, stable error and safe counts or cart version. Emit review_required and approval_recorded from trusted controller state. Keep credentials, challenges, addresses, raw arguments, descriptions, profiles and full tool results out of traces. Terminate on bounded call or time budgets. Clear pending capabilities on session cleanup.
