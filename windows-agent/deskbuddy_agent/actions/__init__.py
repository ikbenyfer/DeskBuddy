"""Allowlist van acties die DeskBuddy op Windows mag uitvoeren.

Alleen functies die hier met @action geregistreerd zijn kunnen worden aangeroepen,
door de app, de offline-parser of een AI-model. Er wordt nooit een willekeurig
shell-commando uitgevoerd.
"""
from __future__ import annotations

import inspect
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger("deskbuddy.actions")


@dataclass
class Action:
    name: str
    description: str
    params: Dict[str, Any]
    required: List[str]
    risk: str  # "safe" of "confirm"
    category: str
    func: Callable[..., Dict[str, Any]]
    confirm_check: Optional[Callable[..., Optional[str]]] = None
    confirm_text: str = ""

    def schema(self) -> Dict[str, Any]:
        return {"type": "object", "properties": self.params, "required": self.required}

    def describe(self) -> Dict[str, Any]:
        return {"name": self.name, "description": self.description, "risk": self.risk,
                "category": self.category, "parameters": self.schema()}


REGISTRY: Dict[str, Action] = {}


def action(name: str, description: str, params: Optional[Dict[str, Any]] = None,
           required: Optional[List[str]] = None, risk: str = "safe", category: str = "algemeen",
           confirm_text: str = "", confirm_check: Optional[Callable[..., Optional[str]]] = None):
    def deco(fn):
        REGISTRY[name] = Action(name, description, params or {}, required or [], risk, category,
                                fn, confirm_check, confirm_text)
        return fn
    return deco


def result(ok: bool, message: str, data: Any = None, verified: Optional[bool] = None) -> Dict[str, Any]:
    r: Dict[str, Any] = {"ok": ok, "message": message}
    if data is not None:
        r["data"] = data
    if verified is not None:
        r["verified"] = verified
    return r


class ActionError(Exception):
    pass


def validate_params(act: Action, params: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(params, dict):
        raise ActionError("Parameters moeten een object zijn.")
    clean: Dict[str, Any] = {}
    for key, spec in act.params.items():
        if key not in params or params[key] is None:
            continue
        val = params[key]
        t = spec.get("type")
        try:
            if t == "integer":
                val = int(float(val))
            elif t == "number":
                val = float(val)
            elif t == "boolean":
                val = val if isinstance(val, bool) else str(val).lower() in ("1", "true", "ja", "yes")
            elif t == "string":
                val = str(val)[:500]
        except (TypeError, ValueError):
            raise ActionError("Ongeldige waarde voor '%s'." % key)
        if "enum" in spec and val not in spec["enum"]:
            raise ActionError("'%s' moet een van %s zijn." % (key, ", ".join(map(str, spec["enum"]))))
        if t in ("integer", "number"):
            if "minimum" in spec:
                val = max(spec["minimum"], val)
            if "maximum" in spec:
                val = min(spec["maximum"], val)
        clean[key] = val
    for req in act.required:
        if req not in clean or clean[req] in ("", None):
            raise ActionError("Parameter '%s' ontbreekt." % req)
    return clean


def confirmation_needed(act: Action, params: Dict[str, Any]) -> Optional[str]:
    """Geeft een bevestigingsvraag terug als deze actie met deze parameters bevestiging vereist."""
    if act.confirm_check is not None:
        msg = act.confirm_check(**params)
        if msg:
            return msg
    if act.risk == "confirm":
        text = act.confirm_text or ("Weet je zeker dat ik '%s' moet uitvoeren?" % act.name)
        try:
            return text.format(**params)
        except (KeyError, IndexError):
            return text
    return None


def run_action(name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    act = REGISTRY.get(name)
    if act is None:
        return result(False, "Onbekende actie: %s" % name)
    try:
        clean = validate_params(act, params or {})
        sig = inspect.signature(act.func)
        clean = {k: v for k, v in clean.items() if k in sig.parameters}
        return act.func(**clean)
    except ActionError as e:
        return result(False, str(e))
    except Exception as e:  # noqa: BLE001 - acties mogen de agent nooit laten crashen
        log.exception("Actie %s faalde", name)
        return result(False, "Er ging iets mis: %s" % e)


def load_all() -> None:
    from . import apps, extra, files, info, screen, system, windows  # noqa: F401
