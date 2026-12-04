import json
from types import SimpleNamespace

from agent.agent import Agent

CTX = {"guest_id": "G305", "room": "305"}
CFG = {"max_steps": 5, "approval": {"get_booking": False, "request_booking_action": True}}


class FakeSession:
    def __init__(self, result=None):
        self.calls = []
        self.result = result or {"ok": True}

    async def list_tools(self):

        def mk(n):
            return SimpleNamespace(
                name=n, description=n, input_schema={"type": "object", "properties": {}}
            )

        return SimpleNamespace(tools=[mk("get_booking"), mk("request_booking_action")])

    async def call_tool(self, name, arguments=None, meta=None, **kw):
        self.calls.append({"name": name, "arguments": arguments, "meta": meta})
        return SimpleNamespace(content=[SimpleNamespace(text=json.dumps(self.result))])


def tc(name, args="{}", id="1"):
    return {"id": id, "name": name, "arguments": args}


def scripted(*replies):
    it = iter(replies)
    seen = []

    def llm(messages, tools):
        seen.append(list(messages))
        return next(it)

    llm.seen = seen
    return llm


def say(text):
    return {"content": text, "tool_calls": []}


def call(*calls):
    return {"content": None, "tool_calls": list(calls)}


def make(llm, session=None, approver=lambda n, a: True, max_steps=None):
    s = session or FakeSession()
    return Agent(llm, s, CTX, CFG, approver, max_steps), s


async def test_read_tool_runs_without_approval_and_sends_meta():
    asked = []
    agent, s = make(
        scripted(call(tc("get_booking")), say("Room 305.")),
        approver=lambda n, a: asked.append(n) or True,
    )
    assert await agent.handle("my room?") == "Room 305."
    assert asked == []
    assert s.calls[0]["meta"] == CTX


async def test_action_tool_asks_approver_then_calls():
    asked = []
    args = json.dumps({"action": "check_out", "requested_time": "7 am"})
    agent, s = make(
        scripted(call(tc("request_booking_action", args)), say("Done.")),
        approver=lambda n, a: asked.append((n, a)) or True,
    )
    await agent.handle("check me out")
    assert asked == [("request_booking_action", {"action": "check_out", "requested_time": "7 am"})]
    assert s.calls[0]["name"] == "request_booking_action"


async def test_rejected_action_not_executed():
    llm = scripted(
        call(tc("request_booking_action", '{"action": "check_out"}')), say("Okay, cancelled.")
    )
    agent, s = make(llm, approver=lambda n, a: False)
    assert await agent.handle("check me out") == "Okay, cancelled."
    assert s.calls == []
    tool_msg = next(m for m in llm.seen[1] if m["role"] == "tool")
    assert "rejected" in tool_msg["content"].lower()


async def test_step_limit_stops_with_message():
    llm = scripted(*[call(tc("get_booking", id=str(i))) for i in range(10)])
    agent, s = make(llm, max_steps=2)
    reply = await agent.handle("loop")
    assert "step limit" in reply.lower()
    assert len(s.calls) == 2


async def test_malformed_arguments_become_tool_error():
    llm = scripted(call(tc("get_booking", "{not json")), say("Sorry, try again."))
    agent, s = make(llm)
    assert await agent.handle("x") == "Sorry, try again."
    assert s.calls == []
    assert "error" in next(m for m in llm.seen[1] if m["role"] == "tool")["content"].lower()


async def test_unknown_tool_name_becomes_tool_error():
    llm = scripted(call(tc("delete_everything")), say("I can't do that."))
    agent, s = make(llm)
    assert await agent.handle("x") == "I can't do that."
    assert s.calls == []


async def test_llm_exception_returns_friendly_message():
    def boom(messages, tools):
        raise RuntimeError("rate limited")

    agent, _ = make(boom)
    reply = await agent.handle("hi")
    assert "try again" in reply.lower()


async def test_memory_persists_across_turns():
    llm = scripted(say("You are in 305."), say("Still 305."))
    agent, _ = make(llm)
    await agent.handle("what is my room?")
    await agent.handle("and my room again?")
    second_call_messages = llm.seen[1]
    assert any(m.get("content") == "what is my room?" for m in second_call_messages)
    assert any(m.get("content") == "You are in 305." for m in second_call_messages)


async def test_model_supplied_room_is_passed_but_meta_unchanged():
    llm = scripted(call(tc("get_booking", '{"room": "204"}')), say("Only your own room."))
    agent, s = make(llm)
    await agent.handle("show room 204")
    assert s.calls[0]["arguments"] == {"room": "204"}
    assert s.calls[0]["meta"] == CTX


async def test_call_beyond_step_limit_in_one_response_is_skipped_not_run():
    llm = scripted(call(tc("get_booking", id="a"), tc("get_booking", id="b")))
    agent, s = make(llm, max_steps=1)
    reply = await agent.handle("x")
    assert "step limit" in reply.lower()
    assert len(s.calls) == 1


# --- final-review fixes ---
from agent.agent import ToolCallRejected  # noqa: E402


async def test_answer_after_last_allowed_tool_call_is_returned():  # I2
    llm = scripted(call(tc("get_booking")), say("Room 305, checkout 6 Dec."))
    agent, s = make(llm, max_steps=1)
    assert await agent.handle("when is checkout?") == "Room 305, checkout 6 Dec."
    assert len(s.calls) == 1


async def test_limit_stops_only_when_model_wants_another_call():  # I2
    llm = scripted(
        call(tc("get_booking")), call(tc("request_booking_action", '{"action": "check_out"}'))
    )
    agent, s = make(llm, max_steps=1)
    assert "step limit" in (await agent.handle("lookup then checkout")).lower()
    assert [c["name"] for c in s.calls] == ["get_booking"]


async def test_groq_tool_use_failed_is_fed_back_and_counts_a_step():  # I1
    attempts = []

    def llm(messages, tools):
        attempts.append(1)
        if len(attempts) == 1:
            raise ToolCallRejected("room must be a string")
        assert "invalid" in messages[-1]["content"].lower()
        return say("Let me try that again: room 305.")

    agent, _ = make(llm)
    assert await agent.handle("x") == "Let me try that again: room 305."


async def test_repeated_tool_use_failed_hits_step_limit():  # I1
    def llm(messages, tools):
        raise ToolCallRejected("bad")

    agent, _ = make(llm, max_steps=2)
    assert "step limit" in (await agent.handle("x")).lower()


async def test_approver_eof_is_treated_as_rejection():  # I3
    def approver(n, a):
        raise EOFError

    llm = scripted(call(tc("request_booking_action", '{"action": "check_out"}')), say("Cancelled."))
    agent, s = make(llm, approver=approver)
    assert await agent.handle("check me out") == "Cancelled."
    assert s.calls == []


async def test_session_survives_llm_failure():
    replies = iter([RuntimeError("boom"), say("Hello again.")])

    def llm(messages, tools):
        r = next(replies)
        if isinstance(r, Exception):
            raise r
        return r

    agent, _ = make(llm)
    assert "try again" in (await agent.handle("hi")).lower()
    assert await agent.handle("hi") == "Hello again."


async def test_room_argument_is_normalised():  # I4
    for raw, expected in [
        ('{"room": 305}', {"room": "305"}),
        ('{"room": ""}', {}),
        ('{"room": " 305 "}', {"room": "305"}),
    ]:
        agent, s = make(scripted(call(tc("get_booking", raw)), say("ok")))
        await agent.handle("x")
        assert s.calls[0]["arguments"] == expected, raw


async def test_empty_model_reply_gets_default_text():
    agent, _ = make(scripted({"content": None, "tool_calls": []}))
    assert (await agent.handle("hi")).strip() != ""


async def test_llm_failure_reason_is_logged_to_stderr(capsys):
    def boom(messages, tools):
        raise RuntimeError("model_not_found")

    agent, _ = make(boom)
    await agent.handle("hi")
    assert "model_not_found" in capsys.readouterr().err


async def test_system_prompt_contains_todays_date_and_room_forwarding_rule():
    import datetime

    agent, _ = make(scripted(say("hi")))
    prompt = agent.messages[0]["content"]
    assert datetime.date.today().isoformat() in prompt
    assert "room" in prompt.lower() and "server" in prompt.lower()


async def test_system_prompt_forbids_offering_out_of_scope_services():
    agent, _ = make(scripted(say("hi")))
    prompt = agent.messages[0]["content"].lower()
    assert "do not offer" in prompt
    assert "receipt" in prompt and "late" in prompt
    assert "scheduled" in prompt  # told not to claim a checkout is merely "scheduled"
