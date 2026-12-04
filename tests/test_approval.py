from pathlib import Path

from agent import approval

CFG = {"max_steps": 5, "approval": {"get_booking": False, "request_booking_action": True}}


def test_needs_approval_true_for_action_tool():
    assert approval.needs_approval(CFG, "request_booking_action") is True


def test_needs_approval_false_for_read_tool():
    assert approval.needs_approval(CFG, "get_booking") is False


def test_unknown_tool_defaults_to_requiring_approval():
    assert approval.needs_approval(CFG, "something_new") is True


def test_load_config_reads_shipped_file():
    cfg = approval.load_config(
        str(Path(__file__).resolve().parent.parent / "config" / "approval.json")
    )
    assert cfg["max_steps"] == 5
    assert cfg["approval"]["request_booking_action"] is True


def test_cli_approver_reprompts_then_accepts(monkeypatch, capsys):
    answers = iter(["maybe", "approve"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    assert approval.cli_approver("request_booking_action", {"action": "check_out"}) is True
    assert "check_out" in capsys.readouterr().out


def test_cli_approver_reject(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _="": "reject")
    assert approval.cli_approver("request_booking_action", {"action": "check_out"}) is False
