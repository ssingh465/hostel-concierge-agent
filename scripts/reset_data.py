import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server.store import reset_data  # noqa: E402

if __name__ == "__main__":
    d = ROOT / "data"
    reset_data(str(d / "guests.seed.json"), str(d / "guests.json"), str(d / "actions.log.json"))
    print("Data reset to seed.")
