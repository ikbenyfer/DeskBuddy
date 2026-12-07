"""Gedeelde helpers voor LLM-breinen."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from .. import actions
from .prompts import REMEMBER_TOOL


def tool_specs(disabled: List[str]) -> List[Dict[str, Any]]:
    out = []
    for a in actions.REGISTRY.values():
        if a.name in disabled:
            continue
        desc = a.description + (" (De gebruiker moet dit bevestigen; dat gaat automatisch.)" if a.risk == "confirm" else "")
        out.append({"name": a.name, "description": desc, "parameters": a.schema()})
    out.append(REMEMBER_TOOL)
    return out


def remember_to_update(args: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in args.items() if k in ("kind", "key", "value") and v is not None}


def compact_result(res: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """Maakt een tool-resultaat klein genoeg voor het model en haalt een eventuele afbeelding eruit."""
    res = json.loads(json.dumps(res, default=str))
    image = None
    data = res.get("data")
    if isinstance(data, dict) and "image_jpeg_b64" in data:
        image = data.pop("image_jpeg_b64")
        data["image"] = "(screenshot is naar de telefoon gestuurd)"
    text = json.dumps(res, ensure_ascii=False)
    if len(text) > 6000:
        text = text[:6000] + "...(ingekort)"
    return text, image


def trim_history(history: List[Any], is_user_text, keep_turns: int = 12) -> List[Any]:
    starts = [i for i, m in enumerate(history) if is_user_text(m)]
    if len(starts) > keep_turns:
        return history[starts[-keep_turns]:]
    return history
