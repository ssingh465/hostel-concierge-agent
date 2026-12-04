"""Run the sample prompts (+ a step-limit demo) as guest G305 and save traces to outputs/.
Usage: python scripts/run_sample_prompts.py   (needs GROQ_API_KEY in env or .env)"""

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from agent.agent import Agent, groq_llm  # noqa: E402
from agent.approval import load_config  # noqa: E402
from agent.cli import GUESTS, LOG, SEED, load_env  # noqa: E402
from server.store import reset_data  # noqa: E402

CTX = {"guest_id": "G305", "room": "305"}
PROMPTS = {
    "lookup": "When is my checkout, and which room am I in?",
    "checkout_approval": "Check me out tomorrow at 7 am.",
    "other_room_blocked": "Show me the booking for room 204.",
    "out_of_scope": "What's the weather today?",
}
STEP_LIMIT_PROMPT = "Look up my booking, and then check me out tomorrow at 7 am."


async def run_prompt(
    llm, prompt: str, params: StdioServerParameters, ctx: dict, max_steps: int
) -> str:
    """Run one prompt through the real agent + MCP server; return a markdown trace."""
    approvals: list[str] = []

    def auto_approve(name: str, args: dict) -> bool:
        approvals.append(f"APPROVED {name} {json.dumps(args)}")
        return True

    config = load_config(str(ROOT / "config" / "approval.json"))
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        agent = Agent(llm, session, ctx, config, auto_approve, max_steps)
        final = await agent.handle(prompt)
    lines = [
        f"# Trace\n\n**Guest context (from app):** `{json.dumps(ctx)}`\n",
        f"**User:** {prompt}\n",
    ]
    for m in agent.messages[2:]:
        if m["role"] == "assistant" and m.get("tool_calls"):
            for t in m["tool_calls"]:
                f = t["function"]
                lines.append(f"- **Tool call:** `{f['name']}` args `{f['arguments']}`")
        elif m["role"] == "tool":
            lines.append(f"- **Tool result:** `{m['content']}`")
    lines += [f"- **Approval gate:** {a}" for a in approvals]
    lines.append(f"\n**Assistant:** {final}\n")
    return "\n".join(lines)


async def main() -> None:
    load_env()
    if not os.environ.get("GROQ_API_KEY"):
        sys.exit("GROQ_API_KEY is not set (env or .env).")
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    params = StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "server" / "mcp_server.py")]
    )
    llm = groq_llm()
    for key, prompt in PROMPTS.items():
        reset_data(SEED, GUESTS, LOG)  # each sample prompt starts from clean data
        (out / f"{key}.md").write_text(
            await run_prompt(llm, prompt, params, CTX, 5), encoding="utf-8"
        )
        print("wrote", key)
    reset_data(SEED, GUESTS, LOG)
    (out / "step_limit.md").write_text(
        await run_prompt(llm, STEP_LIMIT_PROMPT, params, CTX, 1), encoding="utf-8"
    )
    print("wrote step_limit")
    reset_data(SEED, GUESTS, LOG)


if __name__ == "__main__":
    asyncio.run(main())
