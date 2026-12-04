# Design note

**Why an agent, not a chatbot.** The model does not just answer; it decides which tool to call (`get_booking`,
`request_booking_action`), reads the result, and decides the next step, repeating until it can answer. A guest asking
"check me out" triggers a real state change through a tool, and the outcome (success, refusal, rejection) feeds back
into the model's next message.

**Where the loop runs.** In the client app, `Agent.handle` in `agent/agent.py`: call Groq -> for each requested tool
call apply the approval gate -> call the MCP server -> append the result -> repeat, up to `max_steps` (default 5)
tool calls per request, then stop with a clear step-limit message. The MCP server only runs the tools; it never
runs the loop or talks to the model.

**How approval is enforced in code.** `config/approval.json` maps each tool to whether it needs approval (unknown
tools default to needing it). Before dispatching any tool call, the loop checks that config; for
`request_booking_action` it shows the proposed action and waits for `approve`/`reject`. A rejection is returned
to the model as a tool result and the call never reaches the server. The system prompt is not what stops the action;
the loop is, regardless of what the model says.

**Guest context.** The app sends `{guest_id, room}` in the MCP request `_meta`. The model never supplies it and the
guest cannot override it by typing. Asking for room 204 is rejected by the server because it differs from the
session's room.
