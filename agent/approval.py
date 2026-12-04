"""Config-driven human-approval gate. Enforced in the agent loop, not the prompt."""

import json
from pathlib import Path


def load_config(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def needs_approval(config: dict, tool_name: str) -> bool:
    """Tools absent from the config require approval (safe default)."""
    return config.get("approval", {}).get(tool_name, True)


def cli_approver(tool_name: str, args: dict) -> bool:
    print(f"\n[approval needed] The assistant wants to run {tool_name} with {args}")
    while True:
        answer = input("Approve? (approve/reject): ").strip().lower()
        if answer in ("approve", "reject"):
            return answer == "approve"
        print("Please type 'approve' or 'reject'.")
