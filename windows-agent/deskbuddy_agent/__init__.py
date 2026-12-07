"""DeskBuddy Windows-agent."""
import os
import sys

def _read_version() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (getattr(sys, "_MEIPASS", ""), here, os.path.join(here, "..", "..")):
        p = os.path.join(base, "VERSION")
        if base and os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return f.read().strip()
    return "0.0.0"

VERSION = _read_version()
PROTOCOL_VERSION = 1
WS_PORT = 47811
DISCOVERY_PORT = 47810
GITHUB_REPO = "ikbenyfer/DeskBuddy"
