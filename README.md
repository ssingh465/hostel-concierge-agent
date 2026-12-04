# Sunrise Hostel Concierge Agent

A command-line AI agent (Groq, `openai/gpt-oss-120b`) that helps a logged-in hostel guest with their
booking, check-in and checkout. Its tools are served over MCP, and any action that changes a booking needs
the guest's explicit approval, enforced in code. The hostel and all data are fictional.

## What it does
- Shows the guest's own room, dates and booking status.
- Requests check-in or checkout, shows the proposed action, and waits for `approve` or `reject` before anything changes.
- Refuses requests that don't fit the booking (for example, checking out a guest who hasn't arrived).
- Asks which action the guest wants when it isn't clear.
- Replies clearly to errors, and politely declines anything unrelated to the booking.
- Remembers the conversation, so follow-ups like "and what is my room again?" work.

## Setup (Windows, Python 3.12+, [uv](https://docs.astral.sh/uv/))
```
uv sync                      # creates .venv from pyproject.toml / uv.lock (runtime + dev deps)
copy .env.example .env       # then put your key in .env:  GROQ_API_KEY=...
```
Optional: set `GROQ_MODEL` to use a different Groq model.

## Run
```
uv run python -m agent.cli --guest G305 --reset
```
- `--guest <id>` stands in for the logged-in session. Available guests are in `data/guests.json`
  (G101, G204, G305, G110, G212).
- `--reset` restores `data/guests.json` from `data/guests.seed.json` first
  (also available as `uv run python scripts/reset_data.py`).
- `--max-steps N` overrides the maximum number of tool calls per request (default 5, set in `config/approval.json`).

Example prompts to try as guest G305:
- "When is my checkout, and which room am I in?"
- "Check me out tomorrow at 7 am." (asks for approval)
- "Show me the booking for room 204." (blocked: only your own booking is available)
- "What's the weather today?" (declined as out of scope)

## How it works
| Path | Role |
|---|---|
| `server/mcp_server.py` | MCP server (stdio) with exactly two tools: `get_booking` (read-only) and `request_booking_action` (needs approval) |
| `server/store.py` | Booking logic over the mock data (pure functions) |
| `agent/agent.py` | The agent loop: model call, approval gate, MCP tool call, repeat, up to the step limit |
| `agent/approval.py`, `config/approval.json` | Which tools need approval, and `max_steps` |
| `agent/cli.py` | Command-line front end |
| `data/` | Mock guests (`guests.seed.json` is the pristine copy) and the log of requested actions |
| `scripts/run_sample_prompts.py` | Runs the example prompts and a step-limit demo, writing traces to `outputs/` |
| `DESIGN_NOTE.md` | Short design write-up |

**Guest context.** The app builds `{guest_id, room}` from `--guest` and sends it in the MCP request `_meta` of
every tool call (`ClientSession.call_tool(..., meta=ctx)`, mcp 2.x). The server reads it from
`ctx.request_context.meta`. The model never supplies it, and the guest can't override it by typing. Tool schemas
shown to the model contain no guest id. `get_booking` takes an optional `room`; if it differs from the session's
room, the server rejects the request.

**Approval.** `config/approval.json` maps each tool to whether it needs approval, and unknown tools default to
needing it. The agent loop checks this before every tool call, so approval doesn't depend on the system prompt.
A rejected action is reported back to the model and never reaches the server.

**Step limit.** Each tool call counts as one step. If the model asks for another call after the limit, the agent
stops with a clear message.

## Tests
```
uv run pytest -v
```
No API key is needed; the model is scripted in tests.

## Lint and format
```
uv run ruff check .
uv run ruff format .
```
Configuration is in `pyproject.toml`.

## Sample traces
`uv run python scripts/run_sample_prompts.py` runs the example prompts above as guest G305, plus a
`--max-steps 1` run, and writes the traces to `outputs/` (needs `GROQ_API_KEY`).
