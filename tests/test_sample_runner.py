import json
import shutil
import sys
from pathlib import Path

from mcp import StdioServerParameters

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from run_sample_prompts import run_prompt

ROOT = Path(__file__).resolve().parent.parent
CTX = {"guest_id": "G305", "room": "305"}


def params(tmp_path):
    data = tmp_path / "guests.json"
    shutil.copy(ROOT / "data" / "guests.seed.json", data)
    return StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "server" / "mcp_server.py")],
        env={"GUESTS_PATH": str(data), "ACTIONS_LOG_PATH": str(tmp_path / "log.json")},
    )


def scripted(*replies):
    it = iter(replies)
    return lambda messages, tools: next(it)


async def test_run_prompt_traces_tool_call_and_approval(tmp_path):
    args = json.dumps({"action": "check_out", "requested_time": "7 am"})
    llm = scripted(
        {
            "content": None,
            "tool_calls": [{"id": "1", "name": "request_booking_action", "arguments": args}],
        },
        {"content": "You're checked out.", "tool_calls": []},
    )
    md = await run_prompt(llm, "Check me out tomorrow at 7 am.", params(tmp_path), CTX, max_steps=5)
    assert "Check me out tomorrow at 7 am." in md
    assert "request_booking_action" in md
    assert "APPROVED" in md
    assert "You're checked out." in md
    assert "checked-out" in md


async def test_run_prompt_traces_blocked_lookup(tmp_path):
    llm = scripted(
        {
            "content": None,
            "tool_calls": [{"id": "1", "name": "get_booking", "arguments": '{"room": "204"}'}],
        },
        {"content": "I can only show your own booking.", "tool_calls": []},
    )
    md = await run_prompt(
        llm, "Show me the booking for room 204.", params(tmp_path), CTX, max_steps=5
    )
    assert "Access denied" in md
    assert "Ben" not in md
