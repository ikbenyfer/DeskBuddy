"""Langetermijngeheugen, overgenomen uit Mark-XLVI (memory/memory_manager.py, CC BY-NC 4.0, FatihMakes).

Aangepast: opslag in de DeskBuddy-datamap in plaats van naast het script.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from ..config import data_dir

_lock = Lock()
MAX_VALUE_LENGTH = 380
MEMORY_MAX_CHARS = 2200
CATEGORIES = ("identity", "preferences", "projects", "relationships", "wishes", "notes")


def memory_path() -> str:
    return os.path.join(data_dir(), "long_term_memory.json")


def _empty() -> Dict[str, Dict[str, Any]]:
    return {c: {} for c in CATEGORIES}


def load_memory() -> Dict[str, Any]:
    p = memory_path()
    if not os.path.exists(p):
        return _empty()
    with _lock:
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:  # noqa: BLE001
            return _empty()
    if not isinstance(data, dict):
        return _empty()
    for c in CATEGORIES:
        data.setdefault(c, {})
    return data


def _entries(memory: Dict[str, Any]) -> List[Tuple[str, str, Dict[str, Any]]]:
    out = []
    for cat, items in memory.items():
        if isinstance(items, dict):
            for key, entry in items.items():
                if isinstance(entry, dict) and "value" in entry:
                    out.append((cat, key, entry))
    return out


def _trim(memory: Dict[str, Any]) -> Dict[str, Any]:
    if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
        return memory
    entries = sorted(_entries(memory), key=lambda t: t[2].get("updated", "0000-00-00"))
    for cat, key, _ in entries:
        if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
            break
        del memory[cat][key]
    return memory


def save_memory(memory: Dict[str, Any]) -> None:
    memory = _trim(memory)
    with _lock:
        tmp = memory_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(memory, f, indent=2, ensure_ascii=False)
        os.replace(tmp, memory_path())


def remember(category: str, key: str, value: str) -> Dict[str, Any]:
    category = category if category in CATEGORIES else "notes"
    key = "".join(ch if ch.isalnum() else "_" for ch in str(key).strip().lower())[:60].strip("_") or "note"
    value = str(value).strip()
    if len(value) > MAX_VALUE_LENGTH:
        value = value[:MAX_VALUE_LENGTH].rstrip() + "…"
    memory = load_memory()
    if not value:
        return memory
    old = memory[category].get(key)
    if not isinstance(old, dict) or old.get("value") != value:
        memory[category][key] = {"value": value, "updated": datetime.now().strftime("%Y-%m-%d")}
        save_memory(memory)
    return memory


def forget(category: str, key: str) -> bool:
    memory = load_memory()
    if key in memory.get(category, {}):
        del memory[category][key]
        save_memory(memory)
        return True
    return False


def format_for_prompt(memory: Optional[Dict[str, Any]]) -> str:
    if not memory:
        return ""
    lines: List[str] = []
    ident = memory.get("identity", {})
    order = ["name", "age", "birthday", "city", "job", "language", "school", "nationality"]
    for key in order + [k for k in ident if k not in order]:
        e = ident.get(key)
        val = e.get("value") if isinstance(e, dict) else e
        if val:
            lines.append("%s: %s" % (key.replace("_", " ").title(), val))
    for cat, title, limit in (("preferences", "Preferences", 15), ("projects", "Active projects / goals", 8),
                              ("relationships", "People in their life", 10), ("wishes", "Wishes / plans", 8),
                              ("notes", "Other notes", 8)):
        items = memory.get(cat, {})
        rows = []
        for key, e in list(items.items())[:limit]:
            val = e.get("value") if isinstance(e, dict) else e
            if val:
                rows.append("  - %s: %s" % (key.replace("_", " "), val))
        if rows:
            lines += ["", title + ":"] + rows
    if not lines:
        return ""
    text = "[WHAT YOU KNOW ABOUT THIS PERSON - use naturally, never recite it as a list]\n" + "\n".join(lines)
    return (text[:1997] + "…" if len(text) > 2000 else text) + "\n"
