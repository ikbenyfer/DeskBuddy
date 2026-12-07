"""Controleert GitHub-releases op een nieuwere versie."""
from __future__ import annotations

import json
import urllib.request
from typing import Optional, Tuple

from . import GITHUB_REPO, VERSION


def _v(s: str) -> Tuple[int, ...]:
    out = []
    for p in s.lstrip("vV").split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        out.append(int(num or 0))
    return tuple(out)


def check() -> Optional[dict]:
    """Geeft {version, url, exe_url} als er een nieuwere release is, anders None."""
    try:
        req = urllib.request.Request("https://api.github.com/repos/%s/releases/latest" % GITHUB_REPO,
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "DeskBuddy-Agent"})
        with urllib.request.urlopen(req, timeout=10) as r:
            rel = json.loads(r.read().decode())
    except Exception:  # noqa: BLE001 - offline of repo niet publiek
        return None
    tag = rel.get("tag_name", "")
    if _v(tag) <= _v(VERSION):
        return None
    exe = next((a["browser_download_url"] for a in rel.get("assets", []) if a["name"].lower().endswith("portable.exe")), None)
    return {"version": tag.lstrip("v"), "url": rel.get("html_url"), "exe_url": exe}
