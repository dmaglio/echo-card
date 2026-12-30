"""Opzioni di Echo Card, salvate in ~/.config/echocard.json."""
import json
import os
from pathlib import Path

FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "echocard.json"
DEFAULTS = {"language": None, "check_updates": True, "auto_update": False, "last_check": 0, "icons": False}


def load():
    try:
        saved = json.loads(FILE.read_text("utf-8"))
        return {**DEFAULTS, **saved}
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)


def save(**values):
    data = {**load(), **values}
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(data, indent=1), "utf-8")
    except OSError:
        pass  # le scelte valgono comunque fino alla chiusura
