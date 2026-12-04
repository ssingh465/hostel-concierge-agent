"""CLI front end. `--guest` stands in for the logged-in session: the app, not the
model or the guest's typing, decides who the guest is."""

import argparse
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from agent.agent import Agent, groq_llm  # noqa: E402
from agent.approval import cli_approver, load_config  # noqa: E402
from server.store import load_guests, reset_data  # noqa: E402

DATA = ROOT / "data"
GUESTS = str(DATA / "guests.json")
SEED = str(DATA / "guests.seed.json")
LOG = str(DATA / "actions.log.json")
CONFIG = str(ROOT / "config" / "approval.json")


def configure_stdio() -> None:
    """Make printing model text safe on Windows consoles and pipes (cp1252 lacks some chars)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def load_env(path: str = str(ROOT / ".env")) -> None:
    """Minimal .env reader so the API key can live in a local file.

    Never overrides real environment variables.
    """
    f = Path(path)
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def build_ctx(guests_path: str, guest_id: str) -> dict | None:
    guest = next((g for g in load_guests(guests_path) if g["id"] == guest_id), None)
    return {"guest_id": guest["id"], "room": guest["room"]} if guest else None


def server_params() -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "server" / "mcp_server.py")]
    )


async def chat(ctx: dict, max_steps: int | None) -> None:
    config = load_config(CONFIG)
    async with stdio_client(server_params()) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        agent = Agent(groq_llm(), session, ctx, config, cli_approver, max_steps)
        print(
            f"Sunrise Hostel concierge (logged in as {ctx['guest_id']}, room {ctx['room']}). "
            "Type 'exit' to quit."
        )
        while True:
            try:
                text = await asyncio.to_thread(input, "\nyou> ")
            except EOFError:
                break
            if text.strip().lower() in ("exit", "quit"):
                break
            if text.strip():
                print("concierge>", await agent.handle(text))


def main() -> int:
    p = argparse.ArgumentParser(description="Sunrise Hostel concierge agent")
    p.add_argument("--guest", required=True, help="logged-in guest id, e.g. G305")
    p.add_argument("--max-steps", type=int, default=None, help="override max tool iterations")
    p.add_argument("--reset", action="store_true", help="restore mock data from seed first")
    a = p.parse_args()
    configure_stdio()
    load_env()
    if a.reset:
        reset_data(SEED, GUESTS, LOG)
    ctx = build_ctx(GUESTS, a.guest)
    if ctx is None:
        print(f"Unknown guest id '{a.guest}'. Check data/guests.json.", file=sys.stderr)
        return 2
    if not os.environ.get("GROQ_API_KEY"):
        print("GROQ_API_KEY is not set. Set it and try again.", file=sys.stderr)
        return 2
    asyncio.run(chat(ctx, a.max_steps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
