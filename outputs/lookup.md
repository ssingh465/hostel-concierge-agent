# Trace

**Guest context (from app):** `{"guest_id": "G305", "room": "305"}`

**User:** When is my checkout, and which room am I in?

- **Tool call:** `get_booking` args `{"room":null}`
- **Tool result:** `{
  "ok": true,
  "booking": {
    "id": "G305",
    "name": "Chen Wei",
    "room": "305",
    "check_in_date": "2026-12-03",
    "checkout_date": "2026-12-06",
    "status": "checked-in"
  }
}`

**Assistant:** Your checkout is scheduled for 2026‑12‑06, and you are staying in room 305.
