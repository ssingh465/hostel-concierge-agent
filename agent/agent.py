"""The agent loop. Everything that makes this an agent happens in Agent.handle:
model call -> approval gate -> MCP tool call (with app-supplied context) -> repeat,
bounded by max_steps."""

import asyncio
import datetime
import json
import os
import sys
from collections.abc import Callable

from agent.approval import needs_approval

SYSTEM_PROMPT = (
    "You are the concierge assistant for Sunrise Hostel, helping the currently logged-in guest "
    "with THEIR OWN booking, check-in and checkout only. The app already knows who the guest is: "
    "never ask for a guest id or room number. Use get_booking to look up the booking and "
    "request_booking_action to request check_in or check_out (the guest is asked to approve it). "
    "If the guest does not say whether they want check-in or checkout, ask which one. "
    "If the guest asks about a specific room, pass that room as the `room` argument of get_booking "
    "exactly as asked; the server decides whether it is allowed, so never refuse or substitute it "
    "yourself. Resolve words like 'tomorrow' using today's date, given below, and quote full dates "
    "with the year. "
    "If a tool returns an error, explain it clearly and simply. "
    "After a successful action, confirm in one or two plain sentences what was done: the action "
    "and the requested time exactly as recorded. The booking status changes immediately, so do "
    "not say the action is 'scheduled' for later. Do not offer, suggest or mention anything "
    "beyond looking up the booking, check-in and checkout: no receipts, late checkout, "
    "extensions, room changes, reminders or other services. "
    "Politely decline anything unrelated to the guest's booking, check-in or checkout."
)


class ToolCallRejected(Exception):
    """The model provider refused the model's tool call as malformed (Groq 'tool_use_failed')."""


def groq_llm(model: str | None = None) -> Callable[[list[dict], list[dict]], dict]:
    from groq import BadRequestError, Groq

    client = Groq()
    model = model or os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")

    def llm(messages: list[dict], tools: list[dict]) -> dict:
        try:
            resp = client.chat.completions.create(
                model=model, messages=messages, tools=tools, tool_choice="auto", temperature=0
            )
        except BadRequestError as e:
            if "tool_use_failed" in str(e):
                raise ToolCallRejected(str(e)) from e
            raise
        m = resp.choices[0].message
        return {
            "content": m.content,
            "tool_calls": [
                {"id": t.id, "name": t.function.name, "arguments": t.function.arguments}
                for t in (m.tool_calls or [])
            ],
        }

    return llm


def _result(payload: dict) -> str:
    return json.dumps(payload)


def _clean_args(args: dict) -> dict:
    """Llama often sends null, "", numbers or padded strings for optional params."""
    out = {}
    for k, v in args.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            v = str(v)
        if isinstance(v, str):
            v = v.strip()
        if v is None or v == "":
            continue
        out[k] = v
    return out


class Agent:
    def __init__(
        self, llm, session, ctx: dict, config: dict, approver, max_steps: int | None = None
    ):
        self.llm, self.session, self.ctx = llm, session, ctx
        self.config, self.approver = config, approver
        self.max_steps = max_steps if max_steps is not None else config.get("max_steps", 5)
        self.messages: list[dict] = [
            {
                "role": "system",
                "content": f"{SYSTEM_PROMPT} Today's date is {datetime.date.today().isoformat()}.",
            }
        ]
        self._tools: list[dict] | None = None

    async def _tool_specs(self) -> list[dict]:
        if self._tools is None:
            listed = await self.session.list_tools()
            self._tools = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description or "",
                        "parameters": t.input_schema,
                    },
                }
                for t in listed.tools
            ]
        return self._tools

    def _approved(self, name: str, args: dict) -> bool:
        try:
            return bool(self.approver(name, args))
        except (Exception, KeyboardInterrupt):  # no answer means no approval
            return False

    async def _run_tool(self, name: str, raw_args: str, known: set[str]) -> str:
        if name not in known:
            return _result({"ok": False, "error": f"Unknown tool '{name}'."})
        try:
            args = json.loads(raw_args or "{}")
            if not isinstance(args, dict):
                raise ValueError("arguments must be an object")
        except ValueError:
            return _result({"ok": False, "error": "Error: tool arguments were not valid JSON."})
        args = _clean_args(args)
        if needs_approval(self.config, name) and not self._approved(name, args):
            return _result(
                {"ok": False, "error": "The guest rejected this action. Nothing was changed."}
            )
        try:
            res = await self.session.call_tool(name, args, meta=self.ctx)
            return res.content[0].text
        except Exception as e:  # tool/transport failure becomes a result, never a crash
            return _result({"ok": False, "error": f"Tool call failed: {e}"})

    def _limit_reached(self) -> str:
        text = (
            f"I've reached the step limit ({self.max_steps} tool calls) for this request, "
            "so I stopped. Please try rephrasing or ask again."
        )
        self.messages.append({"role": "assistant", "content": text})
        return text

    async def handle(self, user_text: str) -> str:
        self.messages.append({"role": "user", "content": user_text})
        tools = await self._tool_specs()
        known = {t["function"]["name"] for t in tools}
        steps = 0
        while True:
            try:
                reply = await asyncio.to_thread(self.llm, self.messages, tools)
            except ToolCallRejected as e:
                if steps >= self.max_steps:
                    return self._limit_reached()
                steps += 1
                self.messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your last tool call was invalid: {e}. Call the tool again with valid "
                            "JSON arguments matching the schema, or answer without a tool."
                        ),
                    }
                )
                continue
            except Exception as e:
                print(f"[agent] model call failed: {type(e).__name__}: {e}", file=sys.stderr)
                return "Sorry, I'm having trouble right now. Please try again in a moment."
            calls = reply.get("tool_calls") or []
            if not calls:
                text = reply.get("content") or "Sorry, I didn't catch that. Could you rephrase?"
                self.messages.append({"role": "assistant", "content": text})
                return text
            if steps >= self.max_steps:
                return self._limit_reached()
            self.messages.append(
                {
                    "role": "assistant",
                    "content": reply.get("content") or "",
                    "tool_calls": [
                        {
                            "id": c["id"],
                            "type": "function",
                            "function": {"name": c["name"], "arguments": c["arguments"]},
                        }
                        for c in calls
                    ],
                }
            )
            skipped = False
            for c in calls:
                if steps >= self.max_steps:
                    skipped = True
                    out = _result({"ok": False, "error": "Skipped: step limit reached."})
                else:
                    out = await self._run_tool(c["name"], c["arguments"], known)
                    steps += 1
                self.messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
            if skipped:
                return self._limit_reached()
