"""Programma's zoeken, openen en sluiten (met controle of het gelukt is)."""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
import subprocess
import threading
import time
import unicodedata
from typing import Dict, List, Optional, Tuple

import psutil

from . import action, result
from .. import winapi

log = logging.getLogger("deskbuddy.apps")
NO_WINDOW = 0x08000000

# Ingebouwde aliassen (Nederlands + Engels) -> (doel, procesnaam voor controle)
ALIASES: Dict[str, Tuple[str, str]] = {
    "verkenner": ("explorer.exe", "explorer.exe"), "file explorer": ("explorer.exe", "explorer.exe"),
    "explorer": ("explorer.exe", "explorer.exe"), "bestandsverkenner": ("explorer.exe", "explorer.exe"),
    "kladblok": ("notepad.exe", "notepad.exe"), "notepad": ("notepad.exe", "notepad.exe"),
    "rekenmachine": ("calc.exe", "calculatorapp.exe"), "calculator": ("calc.exe", "calculatorapp.exe"),
    "taakbeheer": ("taskmgr.exe", "taskmgr.exe"), "task manager": ("taskmgr.exe", "taskmgr.exe"),
    "taakbeheerder": ("taskmgr.exe", "taskmgr.exe"),
    "paint": ("mspaint.exe", "mspaint.exe"), "instellingen": ("ms-settings:", "systemsettings.exe"),
    "settings": ("ms-settings:", "systemsettings.exe"), "edge": ("microsoft-edge:", "msedge.exe"),
    "microsoft edge": ("microsoft-edge:", "msedge.exe"), "knipprogramma": ("ms-screenclip:", ""),
    "snipping tool": ("ms-screenclip:", ""), "configuratiescherm": ("control.exe", ""),
    "control panel": ("control.exe", ""), "terminal": ("wt.exe", "windowsterminal.exe"),
    "opdrachtprompt": ("cmd.exe", "cmd.exe"), "command prompt": ("cmd.exe", "cmd.exe"),
    "word": ("winword.exe", "winword.exe"), "excel": ("excel.exe", "excel.exe"),
    "powerpoint": ("powerpnt.exe", "powerpnt.exe"), "outlook": ("outlook.exe", "outlook.exe"),
}
# Bekende app-namen die vaak anders in het startmenu staan
SYNONYMS = {"chrome": "google chrome", "minecraft": "minecraft launcher", "vscode": "visual studio code",
            "vs code": "visual studio code", "teams": "microsoft teams", "firefox": "mozilla firefox",
            "store": "microsoft store", "winkel": "microsoft store", "xbox": "xbox", "foto's": "foto's",
            "obs": "obs studio", "whatsapp": "whatsapp", "spotify": "spotify", "discord": "discord",
            "epic": "epic games launcher", "epic games": "epic games launcher"}
URI_FALLBACKS = {"steam": "steam://open/main", "spotify": "spotify:", "discord": "discord://",
                 "minecraft launcher": "minecraft:", "xbox": "xbox:", "microsoft store": "ms-windows-store:"}
# Procesnamen voor controle/afsluiten
PROCESS_HINTS = {"steam": ["steam.exe", "steamwebhelper.exe"], "google chrome": ["chrome.exe"],
                 "minecraft launcher": ["minecraft.exe", "minecraftlauncher.exe", "javaw.exe"],
                 "discord": ["discord.exe"], "spotify": ["spotify.exe"], "mozilla firefox": ["firefox.exe"],
                 "visual studio code": ["code.exe"], "microsoft teams": ["ms-teams.exe", "teams.exe"],
                 "obs studio": ["obs64.exe"], "epic games launcher": ["epicgameslauncher.exe"],
                 "kladblok": ["notepad.exe"], "notepad": ["notepad.exe"]}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class AppIndex:
    def __init__(self):
        self.entries: Dict[str, Dict] = {}  # norm naam -> {name, target, kind}
        self.lock = threading.Lock()
        self.ready = threading.Event()

    def refresh(self) -> None:
        found: Dict[str, Dict] = {}
        dirs = [os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
                os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
                winapi.known_folder("desktop"), os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop")]
        for d in dirs:
            for root, _dirs, files in os.walk(d):
                for f in files:
                    if f.lower().endswith((".lnk", ".url")):
                        name = os.path.splitext(f)[0]
                        low = name.lower()
                        if any(w in low for w in ("uninstall", "verwijder", "readme", "help", "website")):
                            continue
                        found.setdefault(norm(name), {"name": name, "target": os.path.join(root, f), "kind": "file"})
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                "Get-StartApps | ConvertTo-Json -Compress"],
                               capture_output=True, timeout=30, creationflags=NO_WINDOW)
            apps = json.loads(r.stdout.decode("utf-8", "ignore") or "[]")
            if isinstance(apps, dict):
                apps = [apps]
            for a in apps:
                name, appid = a.get("Name"), a.get("AppID")
                if name and appid:
                    found.setdefault(norm(name), {"name": name, "target": appid, "kind": "appid"})
        except Exception as e:  # noqa: BLE001
            log.warning("Get-StartApps mislukt: %s", e)
        with self.lock:
            self.entries = found
        self.ready.set()
        log.info("App-index: %d programma's", len(found))

    def names(self) -> List[str]:
        with self.lock:
            return sorted(e["name"] for e in self.entries.values())

    def find(self, query: str) -> Tuple[Optional[Dict], List[str]]:
        """Geeft (beste match, alternatieven)."""
        self.ready.wait(timeout=20)
        q = norm(query)
        q = norm(SYNONYMS.get(q, q))
        with self.lock:
            entries = dict(self.entries)
        if q in entries:
            return entries[q], []
        starts = [k for k in entries if k.startswith(q + " ") or k.startswith(q)]
        if len(starts) == 1:
            return entries[starts[0]], []
        if starts:
            starts.sort(key=len)
            # Kortste naam is meestal het hoofdprogramma (bv. 'steam' vs 'steam support')
            return entries[starts[0]], [entries[k]["name"] for k in starts[1:4]]
        contains = [k for k in entries if q in k.split() or (len(q) > 3 and q in k)]
        if len(contains) == 1:
            return entries[contains[0]], []
        if contains:
            contains.sort(key=len)
            return None, [entries[k]["name"] for k in contains[:5]]
        close = difflib.get_close_matches(q, list(entries), n=3, cutoff=0.75)
        if close:
            return entries[close[0]], [entries[k]["name"] for k in close[1:]]
        return None, [entries[k]["name"] for k in difflib.get_close_matches(q, list(entries), n=3, cutoff=0.5)]


INDEX = AppIndex()


def _proc_names() -> set:
    out = set()
    for p in psutil.process_iter(["name"]):
        n = (p.info.get("name") or "").lower()
        if n:
            out.add(n)
    return out


def _window_titles() -> List[Dict]:
    try:
        return winapi.list_windows()
    except Exception:  # noqa: BLE001
        return []


def _verify_started(label: str, procs: List[str], before_pids: set, timeout: float = 10.0) -> bool:
    words = [w for w in norm(label).split() if len(w) > 2 and w not in ("microsoft", "launcher", "google")]
    deadline = time.time() + timeout
    while time.time() < deadline:
        names = _proc_names()
        if procs and any(p in names for p in procs):
            return True
        for w in _window_titles():
            t = norm(w["title"])
            if w["pid"] not in before_pids and any(word in t for word in words):
                return True
            if any(word in t for word in words) and words:
                return True
        time.sleep(0.5)
    return False


@action("open_app", "Open een programma of game op de pc (bijv. Steam, Chrome, Minecraft, Kladblok, Verkenner).",
        {"name": {"type": "string", "description": "Naam van het programma zoals de gebruiker het zegt"}},
        ["name"], category="programma's")
def open_app(name: str):
    key = norm(name)
    before = {w["pid"] for w in _window_titles()}
    if key in ALIASES:
        target, proc = ALIASES[key]
        os.startfile(target)
        ok = _verify_started(name, [proc] if proc else [], before, 6) if proc and proc != "explorer.exe" else True
        return result(True, "%s is geopend." % name.capitalize() if ok else "Ik heb %s gestart." % name, verified=ok)
    entry, alts = INDEX.find(name)
    if entry is None:
        uri = URI_FALLBACKS.get(norm(SYNONYMS.get(key, key)))
        if uri:
            os.startfile(uri)
            return result(True, "Ik heb %s gestart." % name, verified=False)
        # Misschien een Steam-game zonder snelkoppeling?
        from .extra import launch_steam_game, steam_games
        if any(key in norm(g["name"]) for g in steam_games()):
            return launch_steam_game(name)
        if alts:
            return result(False, "Ik weet niet precies welk programma je bedoelt. Bedoel je %s?" % " of ".join(alts[:3]),
                          {"candidates": alts})
        return result(False, "Ik kan geen programma vinden dat '%s' heet." % name)
    if entry["kind"] == "appid":
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + entry["target"]], creationflags=NO_WINDOW)
    else:
        os.startfile(entry["target"])
    procs = PROCESS_HINTS.get(norm(entry["name"]), PROCESS_HINTS.get(key, []))
    ok = _verify_started(entry["name"], procs, before)
    msg = ("%s is geopend." % entry["name"]) if ok else ("Ik heb %s gestart, maar ik zie nog geen venster." % entry["name"])
    return result(True, msg, {"app": entry["name"]}, verified=ok)


def _matching_processes(name: str) -> List[psutil.Process]:
    key = norm(name)
    key = norm(SYNONYMS.get(key, key))
    hints = set(PROCESS_HINTS.get(key, []))
    if key in ALIASES and ALIASES[key][1]:
        hints.add(ALIASES[key][1])
    compact = key.replace(" ", "")
    out = []
    for p in psutil.process_iter(["name", "pid"]):
        n = (p.info.get("name") or "").lower()
        if not n or n in ("explorer.exe", "deskbuddyagent.exe", "python.exe", "pythonw.exe"):
            if n not in hints:
                continue
        if n in hints or (len(compact) >= 3 and n.replace(".exe", "") == compact) or \
                (len(compact) >= 4 and n.startswith(compact)):
            out.append(p)
    return out


@action("close_app", "Sluit een programma netjes af (zoals op het kruisje klikken).",
        {"name": {"type": "string"}}, ["name"], category="programma's")
def close_app(name: str):
    procs = _matching_processes(name)
    pids = {p.pid for p in procs}
    words = [w for w in norm(name).split() if len(w) > 2]
    closed = 0
    for w in _window_titles():
        if w["pid"] in pids or (words and all(word in norm(w["title"]) for word in words)):
            winapi.user32.PostMessageW(w["hwnd"], winapi.WM_CLOSE, 0, 0)
            pids.add(w["pid"])
            closed += 1
    if not closed and not pids:
        return result(False, "Ik zie geen programma dat '%s' heet." % name)
    deadline = time.time() + 5
    while time.time() < deadline:
        if not any(psutil.pid_exists(p) for p in pids):
            break
        time.sleep(0.3)
    still = [p for p in pids if psutil.pid_exists(p)]
    if still:
        return result(False, "%s vraagt misschien of je wilt opslaan, of reageert niet. Zal ik het geforceerd afsluiten?"
                      % name.capitalize(), {"still_running": len(still)}, verified=False)
    return result(True, "%s is afgesloten." % name.capitalize(), verified=True)


@action("force_close_app", "Sluit een programma geforceerd af (niet-opgeslagen werk gaat verloren).",
        {"name": {"type": "string"}}, ["name"], risk="confirm", category="programma's",
        confirm_text="Geforceerd afsluiten van {name}? Niet-opgeslagen werk gaat verloren.")
def force_close_app(name: str):
    procs = _matching_processes(name)
    if not procs:
        return result(False, "Ik zie geen programma dat '%s' heet." % name)
    for p in procs:
        try:
            p.kill()
        except psutil.Error:
            pass
    gone, alive = psutil.wait_procs(procs, timeout=5)
    return result(not alive, "%s is geforceerd afgesloten." % name.capitalize() if not alive
                  else "Niet alles kon worden afgesloten.", verified=not alive)


@action("list_installed_apps", "Geef de lijst met programma's die ik kan openen.", category="programma's")
def list_installed_apps():
    names = INDEX.names()
    return result(True, "Ik ken %d programma's." % len(names), {"apps": names[:400]})
