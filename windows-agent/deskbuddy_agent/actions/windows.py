"""Vensterbeheer."""
from __future__ import annotations

import time

from . import action, result
from .apps import _matching_processes, norm
from .. import winapi


def _find_window(name: str):
    wins = winapi.list_windows()
    if not name or norm(name) in ("dit venster", "this window", "huidige venster", "current", "actief"):
        fg = winapi.foreground_window()
        return next((w for w in wins if w["hwnd"] == fg), wins[0] if wins else None)
    pids = {p.pid for p in _matching_processes(name)}
    words = [w for w in norm(name).split() if len(w) > 1]
    for w in wins:
        if w["pid"] in pids:
            return w
    for w in wins:
        t = norm(w["title"])
        if words and all(word in t for word in words):
            return w
    return None


@action("minimize_all", "Minimaliseer alle vensters.", category="vensters")
def minimize_all():
    winapi.press_keys("LWIN", "M")
    time.sleep(0.4)
    left = [w for w in winapi.list_windows() if not w["minimized"]]
    for w in left:
        winapi.user32.ShowWindow(w["hwnd"], winapi.SW_MINIMIZE)
    return result(True, "Alle vensters zijn geminimaliseerd.", verified=True)


@action("window_state", "Maximaliseer, minimaliseer, herstel, focus of zet een venster op volledig scherm.",
        {"name": {"type": "string", "description": "Programma- of venstertitel; leeg = actieve venster"},
         "state": {"type": "string", "enum": ["maximize", "minimize", "restore", "focus", "fullscreen"]}},
        ["state"], category="vensters")
def window_state(state: str, name: str = ""):
    w = _find_window(name)
    if w is None:
        return result(False, "Ik zie geen open venster van %s." % name)
    h = w["hwnd"]
    if state == "minimize":
        winapi.user32.ShowWindow(h, winapi.SW_MINIMIZE)
    elif state == "restore":
        winapi.user32.ShowWindow(h, winapi.SW_RESTORE)
        winapi.focus_window(h)
    elif state == "focus":
        winapi.focus_window(h)
    else:
        winapi.focus_window(h)
        winapi.user32.ShowWindow(h, winapi.SW_MAXIMIZE)
        if state == "fullscreen":
            time.sleep(0.3)
            winapi.press_keys("F11")
    time.sleep(0.3)
    nl = {"maximize": "gemaximaliseerd", "minimize": "geminimaliseerd", "restore": "hersteld",
          "focus": "naar voren gehaald", "fullscreen": "op volledig scherm gezet"}[state]
    ok = True
    if state == "maximize":
        ok = bool(winapi.user32.IsZoomed(h))
    elif state == "minimize":
        ok = bool(winapi.user32.IsIconic(h))
    return result(ok, "%s is %s." % (w["title"][:60], nl), verified=ok)


@action("switch_window", "Wissel naar het vorige/andere venster (Alt+Tab).", category="vensters")
def switch_window():
    winapi.press_keys("MENU", "TAB")
    time.sleep(0.3)
    fg = winapi.foreground_window()
    title = winapi.window_title(fg) if fg else ""
    return result(True, "Gewisseld naar %s." % (title[:60] or "het andere venster"))


@action("move_window_to_monitor", "Verplaats een venster naar het volgende (tweede) beeldscherm.",
        {"name": {"type": "string", "description": "Leeg = actieve venster"},
         "monitor": {"type": "integer", "minimum": 1, "maximum": 8, "description": "Schermnummer (optioneel)"}},
        category="vensters")
def move_window_to_monitor(name: str = "", monitor: int = 0):
    mons = winapi.list_monitors()
    if len(mons) < 2:
        return result(False, "Ik zie maar één beeldscherm.")
    w = _find_window(name)
    if w is None:
        return result(False, "Ik vind dat venster niet.")
    h = w["hwnd"]
    cur = winapi.monitor_of_window(h)
    idx = next((i for i, m in enumerate(mons) if m["handle"] == cur), 0)
    target = mons[monitor - 1] if 0 < monitor <= len(mons) else mons[(idx + 1) % len(mons)]
    was_max = bool(winapi.user32.IsZoomed(h))
    if was_max or winapi.user32.IsIconic(h):
        winapi.user32.ShowWindow(h, winapi.SW_RESTORE)
    l, t, r, b = winapi.window_rect(h)
    sl, st, sr, sb = mons[idx]["work"]
    tl, tt, tr, tb = target["work"]
    width, height = min(r - l, tr - tl), min(b - t, tb - tt)
    nx = tl + max(0, min(l - sl, (tr - tl) - width))
    ny = tt + max(0, min(t - st, (tb - tt) - height))
    winapi.user32.MoveWindow(h, nx, ny, width, height, True)
    if was_max:
        winapi.user32.ShowWindow(h, winapi.SW_MAXIMIZE)
    time.sleep(0.2)
    ok = winapi.monitor_of_window(h) == target["handle"]
    num = mons.index(target) + 1
    return result(ok, "%s staat nu op scherm %d." % (w["title"][:50], num), verified=ok)


@action("list_windows", "Geef de open vensters.", category="vensters")
def list_windows_action():
    wins = winapi.list_windows()
    return result(True, "Er zijn %d vensters open." % len(wins), {"windows": [w["title"] for w in wins]})
