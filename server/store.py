"""Mock-data access for the Sunrise Hostel. Pure functions, no MCP or LLM knowledge."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

_VALID_FROM = {"check_in": "booked", "check_out": "checked-in"}
_NEW_STATUS = {"check_in": "checked-in", "check_out": "checked-out"}


def _err(msg: str) -> dict:
    return {"ok": False, "error": msg}


def load_guests(path: str) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _save_guests(path: str, guests: list[dict]) -> None:
    Path(path).write_text(json.dumps(guests, indent=2), encoding="utf-8")


def _find(guests: list[dict], guest_id: str) -> dict | None:
    return next((g for g in guests if g["id"] == guest_id), None)


def _norm_room(room) -> str:
    r = str(room).strip()
    return r[5:].strip() if r.lower().startswith("room ") else r


def get_booking(ctx: dict, room: str | None, path: str) -> dict:
    guest = _find(load_guests(path), ctx.get("guest_id", ""))
    if guest is None:
        return _err("Booking not found for the current guest.")
    if room is not None and _norm_room(room) != guest["room"]:
        return _err(f"Access denied: you can only view your own booking (room {guest['room']}).")
    return {"ok": True, "booking": guest}


def apply_action(
    ctx: dict, action: str, requested_time: str | None, path: str, log_path: str
) -> dict:
    if action not in _VALID_FROM:
        return _err(f"Unknown action '{action}'. Use check_in or check_out.")
    guests = load_guests(path)
    guest = _find(guests, ctx.get("guest_id", ""))
    if guest is None:
        return _err("Booking not found for the current guest.")
    if guest["status"] != _VALID_FROM[action]:
        return _err(
            f"Cannot {action.replace('_', ' ')}: your booking status is '{guest['status']}'."
        )
    guest["status"] = _NEW_STATUS[action]
    _save_guests(path, guests)
    log_file = Path(log_path)
    log = json.loads(log_file.read_text(encoding="utf-8")) if log_file.exists() else []
    log.append(
        {
            "guest_id": guest["id"],
            "action": action,
            "requested_time": requested_time,
            "timestamp": datetime.now(UTC).isoformat(),
        }
    )
    log_file.write_text(json.dumps(log, indent=2), encoding="utf-8")
    return {"ok": True, "booking": guest, "requested_time": requested_time}


def reset_data(seed_path: str, path: str, log_path: str) -> None:
    shutil.copy(seed_path, path)
    Path(log_path).write_text("[]", encoding="utf-8")
