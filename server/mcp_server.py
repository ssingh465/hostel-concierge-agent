"""Sunrise Hostel MCP server (stdio). Exactly two tools.

Context mechanism: the app sends {guest_id, room} in the request `_meta` of every
call_tool (mcp 2.x ClientSession.call_tool(meta=...)); tools read it from
ctx.request_context.meta. The model never supplies or sees it.
"""

import os
import sys
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcp.server.mcpserver import Context, MCPServer  # noqa: E402

from server import store  # noqa: E402

GUESTS_PATH = os.environ.get("GUESTS_PATH", str(ROOT / "data" / "guests.json"))
LOG_PATH = os.environ.get("ACTIONS_LOG_PATH", str(ROOT / "data" / "actions.log.json"))

mcp = MCPServer("sunrise-hostel")


def _context(ctx: Context) -> dict | None:
    meta = ctx.request_context.meta
    if not meta:
        return None
    get = meta.get if isinstance(meta, dict) else lambda k: getattr(meta, k, None)
    guest_id, room = get("guest_id"), get("room")
    return {"guest_id": guest_id, "room": room} if guest_id and room else None


@mcp.tool()
def get_booking(ctx: Context, room: str | None = None) -> dict:
    """Show a booking: room, dates and status. Read-only.

    `room`: only if the guest names a specific room; omit it for their own booking.
    The server only ever returns the logged-in guest's own booking."""
    c = _context(ctx)
    if c is None:
        return {"ok": False, "error": "No guest context: cannot identify the guest."}
    return store.get_booking(c, room, GUESTS_PATH)


@mcp.tool()
def request_booking_action(
    ctx: Context,
    action: Literal["check_in", "check_out"],
    requested_time: str | None = None,
) -> dict:
    """Check the current guest in or out. Changes the booking; requires approval."""
    c = _context(ctx)
    if c is None:
        return {"ok": False, "error": "No guest context: cannot identify the guest."}
    return store.apply_action(c, action, requested_time, GUESTS_PATH, LOG_PATH)


if __name__ == "__main__":
    mcp.run("stdio")
