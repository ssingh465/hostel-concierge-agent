import json
import shutil
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
CTX = {"guest_id": "G305", "room": "305"}


@pytest.fixture
def params(tmp_path):
    data = tmp_path / "guests.json"
    shutil.copy(ROOT / "data" / "guests.seed.json", data)
    return StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "server" / "mcp_server.py")],
        env={"GUESTS_PATH": str(data), "ACTIONS_LOG_PATH": str(tmp_path / "log.json")},
    )


async def call(params, name, args, meta=CTX):
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        res = await s.call_tool(name, args, meta=meta)
        return json.loads(res.content[0].text)


async def test_meta_reaches_tool(params):
    out = await call(params, "get_booking", {})
    assert out["ok"] is True
    assert out["booking"]["room"] == "305"


async def test_cross_room_lookup_blocked(params):
    out = await call(params, "get_booking", {"room": "204"})
    assert out["ok"] is False
    assert "Ben" not in json.dumps(out)


async def test_missing_context_error(params):
    out = await call(params, "get_booking", {}, meta=None)
    assert out["ok"] is False
    assert "context" in out["error"].lower()


async def test_action_tool_uses_context_room(params):
    out = await call(
        params, "request_booking_action", {"action": "check_out", "requested_time": "7 am"}
    )
    assert out["ok"] is True
    assert out["booking"]["status"] == "checked-out"


async def test_tool_list_is_exactly_two(params):
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = (await s.list_tools()).tools
    assert sorted(t.name for t in tools) == ["get_booking", "request_booking_action"]
    props = {t.name: set(t.input_schema.get("properties", {})) for t in tools}
    assert props == {
        "get_booking": {"room"},
        "request_booking_action": {"action", "requested_time"},
    }
