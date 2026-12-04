import subprocess
import sys
from pathlib import Path

from agent.cli import build_ctx

ROOT = Path(__file__).resolve().parent.parent
SEED = str(ROOT / "data" / "guests.seed.json")


def test_build_ctx_known_guest():
    assert build_ctx(SEED, "G305") == {"guest_id": "G305", "room": "305"}


def test_build_ctx_unknown_returns_none():
    assert build_ctx(SEED, "G999") is None


def test_cli_unknown_guest_exits_nonzero():
    r = subprocess.run(
        [sys.executable, "-m", "agent.cli", "--guest", "G999"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode != 0
    assert "G999" in (r.stdout + r.stderr)


def test_cli_missing_api_key_exits_cleanly(monkeypatch):
    env = {**__import__("os").environ, "GROQ_API_KEY": ""}  # empty beats any .env value
    r = subprocess.run(
        [sys.executable, "-m", "agent.cli", "--guest", "G305"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )
    assert r.returncode != 0
    assert "GROQ_API_KEY" in (r.stdout + r.stderr)
    assert "Traceback" not in r.stderr


def test_load_env_sets_missing_vars_only(tmp_path, monkeypatch):
    from agent.cli import load_env

    f = tmp_path / ".env"
    f.write_text('# comment\nGROQ_API_KEY="abc123"\nEXISTING=new\n\n')
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("EXISTING", "keep")
    load_env(str(f))
    import os

    assert os.environ["GROQ_API_KEY"] == "abc123"
    assert os.environ["EXISTING"] == "keep"


def test_load_env_missing_file_is_fine(tmp_path):
    from agent.cli import load_env

    load_env(str(tmp_path / "nope.env"))


def test_configure_stdio_survives_non_ascii_on_cp1252_stream(monkeypatch):
    import io
    import sys

    from agent.cli import configure_stdio

    buf = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buf, encoding="cp1252"))
    configure_stdio()
    print("6\u202fPM \U0001f389")  # would raise UnicodeEncodeError on a bare cp1252 stream
    sys.stdout.flush()
    assert b"6" in buf.getvalue()
