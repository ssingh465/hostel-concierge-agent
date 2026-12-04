import json
import shutil
from pathlib import Path

import pytest

from server import store

SEED = Path(__file__).resolve().parent.parent / "data" / "guests.seed.json"
CTX = {"guest_id": "G305", "room": "305"}


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "guests.json"
    shutil.copy(SEED, data)
    return str(data), str(tmp_path / "actions.log.json")


def test_get_booking_own_room(paths):
    r = store.get_booking(CTX, None, paths[0])
    assert r["ok"] is True
    assert r["booking"]["room"] == "305"
    assert r["booking"]["status"] == "checked-in"


def test_get_booking_unknown_guest_returns_error(paths):
    r = store.get_booking({"guest_id": "NOPE", "room": "999"}, None, paths[0])
    assert r["ok"] is False
    assert "not found" in r["error"].lower()


def test_get_booking_other_room_blocked(paths):
    r = store.get_booking(CTX, "204", paths[0])
    assert r["ok"] is False
    assert "305" in r["error"]
    assert "Ben" not in r["error"]


def test_check_out_requires_checked_in(paths):
    r = store.apply_action({"guest_id": "G101", "room": "101"}, "check_out", None, *paths)
    assert r["ok"] is False
    assert "booked" in r["error"]


def test_check_in_refused_when_checked_out(paths):
    r = store.apply_action({"guest_id": "G110", "room": "110"}, "check_in", None, *paths)
    assert r["ok"] is False
    assert "checked-out" in r["error"]


def test_check_out_success_updates_status_and_logs_time(paths):
    r = store.apply_action(CTX, "check_out", "7 am", *paths)
    assert r["ok"] is True
    assert store.get_booking(CTX, None, paths[0])["booking"]["status"] == "checked-out"
    log = json.loads(Path(paths[1]).read_text())
    assert log[-1]["requested_time"] == "7 am"
    assert log[-1]["guest_id"] == "G305"


def test_reset_restores_seed(paths):
    store.apply_action(CTX, "check_out", None, *paths)
    store.reset_data(str(SEED), paths[0], paths[1])
    assert store.get_booking(CTX, None, paths[0])["booking"]["status"] == "checked-in"
    assert not Path(paths[1]).exists() or json.loads(Path(paths[1]).read_text()) == []


def test_get_booking_accepts_room_prefix_and_whitespace(paths):  # I4
    for raw in ("Room 305", " 305 ", "room 305"):
        assert store.get_booking(CTX, raw, paths[0])["ok"] is True, raw
