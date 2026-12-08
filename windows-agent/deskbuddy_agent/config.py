"""Configuratie en opslag in %APPDATA%\\DeskBuddy."""
from __future__ import annotations

import json
import os
import socket
import threading
import uuid
from typing import Any, Dict

from . import WS_PORT


def data_dir() -> str:
    base = os.environ.get("DESKBUDDY_HOME") or os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "DeskBuddy")
    os.makedirs(base, exist_ok=True)
    return base


DEFAULT_CONFIG: Dict[str, Any] = {
    "pc_id": "",
    "pc_name": "",
    "port": WS_PORT,
    "paused": False,
    "autostart": True,
    "start_minimized": False,
    "devices": {},          # device_id -> {name, token_hash, paired_at, last_seen}
    "disabled_actions": [],  # allowlist: acties die de gebruiker heeft uitgezet
    "ai": {
        "provider": "offline",     # offline | anthropic | gemini | openai
        "anthropic_api_key": "",
        "anthropic_model": "claude-opus-5-5",
        "anthropic_effort": "low",
        "gemini_api_key": "",
        "gemini_model": "gemini-3.1-flash-live-preview",
        "openai_base_url": "http://localhost:11434/v1",
        "openai_api_key": "",
        "openai_model": "llama3.1",
    },
    "check_updates": True,
    "usb_cable": True,      # tablet ook via de USB-kabel (adb reverse)
    "adb_path": "",         # leeg = automatisch zoeken
}


class Config:
    """Thread-safe JSON-config."""

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(data_dir(), "config.json")
        self._lock = threading.RLock()
        self.data: Dict[str, Any] = json.loads(json.dumps(DEFAULT_CONFIG))
        self.load()

    def load(self) -> None:
        with self._lock:
            if os.path.isfile(self.path):
                try:
                    with open(self.path, encoding="utf-8") as f:
                        stored = json.load(f)
                    for k, v in stored.items():
                        if isinstance(v, dict) and isinstance(self.data.get(k), dict) and k != "devices":
                            self.data[k].update(v)
                        else:
                            self.data[k] = v
                except (OSError, ValueError):
                    pass
            changed = False
            if not self.data.get("pc_id"):
                self.data["pc_id"] = uuid.uuid4().hex
                changed = True
            if not self.data.get("pc_name"):
                self.data["pc_name"] = socket.gethostname()
                changed = True
            if changed:
                self.save()

    def save(self) -> None:
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self.data[key] = value
            self.save()

    def ai(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.data["ai"])

    def update_ai(self, values: Dict[str, Any]) -> None:
        with self._lock:
            for k, v in values.items():
                if k in DEFAULT_CONFIG["ai"]:
                    self.data["ai"][k] = v
            self.save()
