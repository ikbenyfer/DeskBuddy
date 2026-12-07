"""Extra acties: sneltoetsen, typen, klembord, donkere modus, achtergrond, bestandsbeheer, Steam, YouTube, weer.

Geïnspireerd op de acties uit het Mark-XLVI-project, maar opnieuw geschreven voor de DeskBuddy-allowlist:
geen exec/eval, geen AI-gegenereerde code, en bestandsacties alleen binnen de gebruikersmappen.
"""
from __future__ import annotations

import ctypes
import datetime
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from typing import Dict, List, Optional

import psutil

from . import action, result
from .files import LOCATIONS, LOC_NL, _inside_user_dirs, _safe_name, _unique, _user_roots
from .. import winapi

NO_WINDOW = 0x08000000
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) DeskBuddy/1.0", "Accept-Language": "nl,en;q=0.8"}

# ---------------------------------------------------------------- sneltoetsen
VKS = {"CTRL": 0x11, "SHIFT": 0x10, "ALT": 0x12, "WIN": 0x5B, "TAB": 0x09, "ENTER": 0x0D, "ESC": 0x1B,
       "SPACE": 0x20, "PGUP": 0x21, "PGDN": 0x22, "END": 0x23, "HOME": 0x24, "LEFT": 0x25, "UP": 0x26,
       "RIGHT": 0x27, "DOWN": 0x28, "F5": 0x74, "PLUS": 0xBB, "MINUS": 0xBD, "0": 0x30,
       **{c: ord(c) for c in "ACFNSTVWXYZ"}}
SHORTCUTS: Dict[str, List[str]] = {
    "copy": ["CTRL", "C"], "paste": ["CTRL", "V"], "cut": ["CTRL", "X"], "undo": ["CTRL", "Z"],
    "redo": ["CTRL", "Y"], "select_all": ["CTRL", "A"], "save": ["CTRL", "S"], "find": ["CTRL", "F"],
    "new_tab": ["CTRL", "T"], "close_tab": ["CTRL", "W"], "reopen_tab": ["CTRL", "SHIFT", "T"],
    "next_tab": ["CTRL", "TAB"], "prev_tab": ["CTRL", "SHIFT", "TAB"], "refresh": ["F5"],
    "back": ["ALT", "LEFT"], "forward": ["ALT", "RIGHT"], "zoom_in": ["CTRL", "PLUS"], "zoom_out": ["CTRL", "MINUS"],
    "zoom_reset": ["CTRL", "0"], "snap_left": ["WIN", "LEFT"], "snap_right": ["WIN", "RIGHT"],
    "task_manager": ["CTRL", "SHIFT", "ESC"], "play_pause_video": ["SPACE"], "scroll_up": ["PGUP"],
    "scroll_down": ["PGDN"], "top": ["HOME"], "bottom": ["END"], "escape": ["ESC"], "enter": ["ENTER"],
}
SHORTCUT_NL = {"copy": "Gekopieerd", "paste": "Geplakt", "cut": "Geknipt", "undo": "Ongedaan gemaakt",
               "redo": "Opnieuw gedaan", "select_all": "Alles geselecteerd", "save": "Opgeslagen",
               "new_tab": "Nieuw tabblad geopend", "close_tab": "Tabblad gesloten", "refresh": "Ververst",
               "zoom_in": "Ingezoomd", "zoom_out": "Uitgezoomd", "snap_left": "Venster naar links",
               "snap_right": "Venster naar rechts", "task_manager": "Taakbeheer geopend"}

_BLOCKED_PROCS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "conhost.exe",
                  "openconsole.exe", "regedit.exe", "mmc.exe", "wsl.exe", "bash.exe", "putty.exe"}


def _foreground_blocked() -> Optional[str]:
    """Voorkomt dat typen/Enter gebruikt wordt om via een terminal of Uitvoeren-venster commando's te draaien."""
    hwnd = winapi.foreground_window()
    if not hwnd:
        return None
    buf = ctypes.create_unicode_buffer(256)
    winapi.user32.GetClassNameW(hwnd, buf, 256)
    cls = buf.value
    title = winapi.window_title(hwnd).lower()
    try:
        pname = psutil.Process(winapi.window_pid(hwnd)).name().lower()
    except psutil.Error:
        pname = ""
    if cls in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS") or pname in _BLOCKED_PROCS:
        return "Uit veiligheid typ ik niet in een terminal of opdrachtvenster."
    if cls == "#32770" and title in ("uitvoeren", "run"):
        return "Uit veiligheid typ ik niet in het Uitvoeren-venster."
    return None


@action("press_shortcut", "Druk een veelgebruikte sneltoets in het actieve venster (kopiëren, plakken, nieuw tabblad, "
        "verversen, zoomen, scrollen, venster links/rechts vastzetten, ...).",
        {"shortcut": {"type": "string", "enum": sorted(SHORTCUTS)},
         "times": {"type": "integer", "minimum": 1, "maximum": 10}}, ["shortcut"], category="toetsenbord")
def press_shortcut(shortcut: str, times: int = 1):
    if shortcut == "enter":
        blocked = _foreground_blocked()
        if blocked:
            return result(False, blocked)
    for _ in range(times):
        winapi.press_keys(*[VKS[k] if k in VKS else ord(k) for k in SHORTCUTS[shortcut]])
        time.sleep(0.08)
    return result(True, "%s." % SHORTCUT_NL.get(shortcut, "Sneltoets uitgevoerd"))


@action("type_text", "Typ tekst in het actieve venster (bv. in een zoekbalk of document).",
        {"text": {"type": "string"}, "press_enter": {"type": "boolean"}}, ["text"], category="toetsenbord")
def type_text(text: str, press_enter: bool = False):
    blocked = _foreground_blocked()
    if blocked:
        return result(False, blocked)
    text = text.replace("\r", "")
    INPUT_KEYBOARD, KEYEVENTF_UNICODE, KEYEVENTF_KEYUP = 1, 0x0004, 0x0002

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                    ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
        _anonymous_ = ("u",)
        _fields_ = [("type", ctypes.c_ulong), ("u", _U)]

    for ch in text:
        if ch == "\n":
            winapi.press_keys(VKS["SHIFT"], VKS["ENTER"])
            continue
        raw = ch.encode("utf-16-le")
        for unit in struct.unpack("<%dH" % (len(raw) // 2), raw):  # UTF-16-eenheden (ook emoji)
            for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
                inp = INPUT(type=INPUT_KEYBOARD)
                inp.ki = KEYBDINPUT(0, unit, flags, 0, 0)
                ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.008)
    if press_enter:
        winapi.press_keys(VKS["ENTER"])
    return result(True, "Getypt.")


# ---------------------------------------------------------------- klembord
def _ps(script: str, stdin: Optional[str] = None, timeout: int = 15) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          input=stdin.encode("utf-8") if stdin is not None else None,
                          capture_output=True, timeout=timeout, creationflags=NO_WINDOW)


@action("clipboard_get", "Lees de tekst die nu op het klembord van de pc staat.", category="toetsenbord")
def clipboard_get():
    r = _ps("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw")
    text = r.stdout.decode("utf-8", "ignore").strip()
    if not text:
        return result(True, "Het klembord is leeg (of bevat geen tekst).", {"text": ""})
    return result(True, "Op het klembord staat: %s" % (text[:300] + ("…" if len(text) > 300 else "")), {"text": text[:4000]})


@action("clipboard_set", "Zet tekst op het klembord van de pc (bv. om vanaf de telefoon iets te plakken).",
        {"text": {"type": "string"}}, ["text"], category="toetsenbord")
def clipboard_set(text: str):
    r = _ps("[Console]::InputEncoding=[Text.Encoding]::UTF8; $t=[Console]::In.ReadToEnd(); Set-Clipboard -Value $t", stdin=text)
    return result(r.returncode == 0, "Staat op het klembord. Plakken met Ctrl+V." if r.returncode == 0 else "Klembord lukte niet.")


# ---------------------------------------------------------------- Windows-uiterlijk
@action("dark_mode", "Zet de donkere modus van Windows aan of uit.",
        {"on": {"type": "boolean", "description": "true = donker, false = licht"}}, ["on"], category="systeem")
def dark_mode(on: bool):
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 0 if on else 1)
        val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
    # Laat open vensters het nieuwe thema oppakken
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 0x0002, 1000, None)
    ok = val == (0 if on else 1)
    return result(ok, "Donkere modus staat aan." if on else "Lichte modus staat aan.", verified=ok)


@action("screen_off", "Zet het beeldscherm uit (de pc blijft aan; bewegen met de muis zet het weer aan).", category="systeem")
def screen_off():
    def off():
        time.sleep(1.0)
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
    threading.Thread(target=off, daemon=True).start()
    return result(True, "Ik zet je scherm uit. Beweeg de muis om het weer aan te zetten.")


IMAGE_EXT = (".jpg", ".jpeg", ".png", ".bmp")


@action("set_wallpaper", "Stel een afbeelding uit de gebruikersmappen in als bureaubladachtergrond.",
        {"path": {"type": "string", "description": "Pad naar een .jpg/.png (bv. uit search_files)"}}, ["path"],
        category="bureaublad")
def set_wallpaper(path: str):
    if not (os.path.isfile(path) and path.lower().endswith(IMAGE_EXT) and _inside_user_dirs(path)):
        return result(False, "Ik kan alleen een afbeelding uit je eigen mappen als achtergrond gebruiken.")
    ok = bool(ctypes.windll.user32.SystemParametersInfoW(20, 0, os.path.abspath(path), 3))
    return result(ok, "Nieuwe achtergrond ingesteld!" if ok else "Achtergrond instellen lukte niet.", verified=ok)


# ---------------------------------------------------------------- bestanden
def _fmt_size(b: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return "%.0f %s" % (b, unit)
        b /= 1024
    return "%.1f TB" % b


@action("list_folder", "Laat zien wat er in een map staat (bureaublad, downloads, documenten, ...).",
        {"location": {"type": "string", "enum": LOCATIONS}}, ["location"], category="bestanden")
def list_folder(location: str):
    folder = winapi.known_folder(location)
    items = []
    for e in os.scandir(folder):
        if e.name.startswith(".") or e.name.lower() == "desktop.ini":
            continue
        try:
            st = e.stat()
        except OSError:
            continue
        items.append({"name": e.name, "folder": e.is_dir(), "size": 0 if e.is_dir() else st.st_size, "modified": st.st_mtime,
                      "path": e.path})
    items.sort(key=lambda i: -i["modified"])
    if not items:
        return result(True, "Je %s is leeg." % LOC_NL[location], {"items": []})
    names = ", ".join(i["name"] for i in items[:6])
    return result(True, "In je %s staan %d items. De nieuwste: %s." % (LOC_NL[location], len(items), names),
                  {"items": items[:60]})


@action("largest_files", "Vind de grootste bestanden in een map (handig om ruimte vrij te maken).",
        {"location": {"type": "string", "enum": LOCATIONS}, "count": {"type": "integer", "minimum": 1, "maximum": 25}},
        ["location"], category="bestanden")
def largest_files(location: str, count: int = 8):
    folder = winapi.known_folder(location)
    files = []
    deadline = time.time() + 10
    for root, dirs, fs in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("appdata", "node_modules")]
        for f in fs:
            p = os.path.join(root, f)
            try:
                files.append((os.path.getsize(p), p))
            except OSError:
                pass
        if time.time() > deadline:
            break
    files.sort(reverse=True)
    top = files[:count]
    if not top:
        return result(True, "Geen bestanden gevonden.")
    spoken = ", ".join("%s (%s)" % (os.path.basename(p), _fmt_size(s)) for s, p in top[:4])
    return result(True, "De grootste bestanden in je %s: %s." % (LOC_NL[location], spoken),
                  {"files": [{"path": p, "size": s, "size_text": _fmt_size(s)} for s, p in top]})


ORGANIZE = {
    "Afbeeldingen": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico", ".heic"},
    "Documenten": {".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".odt", ".rtf", ".md"},
    "Video's": {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".webm", ".m4v"},
    "Muziek": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"},
    "Archieven": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".cpp", ".java", ".cs", ".sh", ".kt"},
    "Installers": {".exe", ".msi"},
}


@action("organize_desktop", "Ruim het bureaublad op: zet losse bestanden in mappen per soort (snelkoppelingen blijven staan).",
        risk="confirm", category="bestanden",
        confirm_text="Zal ik de losse bestanden op je bureaublad in mappen per soort zetten (Afbeeldingen, Documenten, ...)?")
def organize_desktop():
    desk = winapi.known_folder("desktop")
    moved = 0
    for e in list(os.scandir(desk)):
        if e.is_dir() or e.name.startswith(".") or e.name.lower().endswith((".lnk", ".url", ".ini")):
            continue
        ext = os.path.splitext(e.name)[1].lower()
        target = next((f for f, exts in ORGANIZE.items() if ext in exts), "Overig")
        os.makedirs(os.path.join(desk, target), exist_ok=True)
        dest = _unique(os.path.join(desk, target, e.name))
        try:
            shutil.move(e.path, dest)
            moved += 1
        except OSError:
            pass
    return result(True, "Bureaublad opgeruimd: %d bestanden in mappen gezet." % moved if moved else "Je bureaublad was al netjes!",
                  {"moved": moved}, verified=True)


@action("rename_file", "Geef een bestand of map (uit de gebruikersmappen) een nieuwe naam.",
        {"path": {"type": "string"}, "new_name": {"type": "string"}}, ["path", "new_name"], category="bestanden")
def rename_file(path: str, new_name: str):
    if not (os.path.exists(path) and _inside_user_dirs(path)):
        return result(False, "Dat bestand kan ik niet vinden in je gebruikersmappen.")
    try:
        new_name = _safe_name(new_name)
    except ValueError:
        return result(False, "Die naam kan ik niet gebruiken.")
    if os.path.isfile(path) and not os.path.splitext(new_name)[1]:
        new_name += os.path.splitext(path)[1]
    dest = _unique(os.path.join(os.path.dirname(path), new_name))
    os.rename(path, dest)
    ok = os.path.exists(dest)
    return result(ok, "Hernoemd naar %s." % os.path.basename(dest), {"path": dest}, verified=ok)


@action("move_file", "Verplaats een bestand of map naar een andere gebruikersmap (bureaublad, documenten, ...).",
        {"path": {"type": "string"}, "location": {"type": "string", "enum": LOCATIONS}}, ["path", "location"],
        category="bestanden")
def move_file(path: str, location: str):
    if not (os.path.exists(path) and _inside_user_dirs(path)):
        return result(False, "Dat bestand kan ik niet vinden in je gebruikersmappen.")
    dest = _unique(os.path.join(winapi.known_folder(location), os.path.basename(path)))
    shutil.move(path, dest)
    ok = os.path.exists(dest)
    return result(ok, "Verplaatst naar je %s." % LOC_NL[location], {"path": dest}, verified=ok)


TEXT_EXT = (".txt", ".md", ".csv", ".json", ".log", ".py", ".js", ".html", ".css", ".xml", ".ini", ".kt", ".java", ".cs")


@action("read_text_file", "Lees (het begin van) een tekstbestand uit de gebruikersmappen voor, of om samen te vatten.",
        {"path": {"type": "string"}}, ["path"], category="bestanden")
def read_text_file(path: str):
    if not (os.path.isfile(path) and _inside_user_dirs(path) and path.lower().endswith(TEXT_EXT)):
        return result(False, "Ik kan alleen tekstbestanden uit je eigen mappen lezen.")
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read(6000)
    return result(True, "Ik heb %s gelezen." % os.path.basename(path), {"text": text})


# ---------------------------------------------------------------- Steam-games
def _steam_path() -> Optional[str]:
    import winreg
    for hive, key, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                           (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(hive, key) as k:
                p, _ = winreg.QueryValueEx(k, val)
                if p and os.path.isdir(p):
                    return os.path.normpath(p)
        except OSError:
            continue
    return None


def steam_games() -> List[Dict[str, str]]:
    sp = _steam_path()
    if not sp:
        return []
    libs = [sp]
    vdf = os.path.join(sp, "steamapps", "libraryfolders.vdf")
    if os.path.isfile(vdf):
        with open(vdf, encoding="utf-8", errors="ignore") as f:
            libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
    games, seen = [], set()
    for lib in libs:
        apps = os.path.join(lib, "steamapps")
        if not os.path.isdir(apps):
            continue
        for fn in os.listdir(apps):
            if fn.startswith("appmanifest_") and fn.endswith(".acf"):
                try:
                    with open(os.path.join(apps, fn), encoding="utf-8", errors="ignore") as f:
                        txt = f.read()
                except OSError:
                    continue
                appid = re.search(r'"appid"\s+"(\d+)"', txt)
                name = re.search(r'"name"\s+"([^"]+)"', txt)
                if appid and name and appid.group(1) not in seen:
                    n = name.group(1)
                    if any(w in n.lower() for w in ("redistributable", "steamworks", "proton", "runtime")):
                        continue
                    seen.add(appid.group(1))
                    games.append({"appid": appid.group(1), "name": n})
    return sorted(games, key=lambda g: g["name"].lower())


@action("list_steam_games", "Welke Steam-games zijn er geïnstalleerd.", category="games")
def list_steam_games():
    games = steam_games()
    if not games:
        return result(True, "Ik vind geen geïnstalleerde Steam-games.", {"games": []})
    return result(True, "Je hebt %d Steam-games, zoals %s." % (len(games), ", ".join(g["name"] for g in games[:6])),
                  {"games": [g["name"] for g in games]})


@action("launch_steam_game", "Start een geïnstalleerde Steam-game op naam.",
        {"name": {"type": "string"}}, ["name"], category="games")
def launch_steam_game(name: str):
    import difflib
    games = steam_games()
    if not games:
        return result(False, "Ik vind geen Steam-games op deze pc.")
    q = name.lower().strip()
    match = next((g for g in games if g["name"].lower() == q), None) or \
        next((g for g in games if q in g["name"].lower()), None)
    if match is None:
        close = difflib.get_close_matches(q, [g["name"].lower() for g in games], n=1, cutoff=0.6)
        match = next((g for g in games if close and g["name"].lower() == close[0]), None)
    if match is None:
        return result(False, "Ik vind geen Steam-game die '%s' heet." % name)
    os.startfile("steam://rungameid/%s" % match["appid"])
    return result(True, "%s wordt gestart via Steam. Veel plezier!" % match["name"], {"game": match["name"]})


# ---------------------------------------------------------------- YouTube & weer
def _get(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


@action("youtube_play", "Zoek een video op YouTube en speel de eerste meteen af.",
        {"query": {"type": "string"}}, ["query"], category="web")
def youtube_play(query: str):
    search = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
    try:
        html = _get(search)
        vid = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
    except Exception:  # noqa: BLE001
        vid = None
    if vid:
        webbrowser.open("https://www.youtube.com/watch?v=%s" % vid.group(1))
        return result(True, "Ik speel '%s' af op YouTube." % query)
    webbrowser.open(search)
    return result(True, "Ik heb YouTube geopend met zoekresultaten voor '%s'." % query)


WMO_NL = {0: "onbewolkt", 1: "vrijwel onbewolkt", 2: "half bewolkt", 3: "bewolkt", 45: "mistig", 48: "mist met rijp",
          51: "lichte motregen", 53: "motregen", 55: "dichte motregen", 61: "lichte regen", 63: "regen", 65: "zware regen",
          66: "ijzel", 67: "zware ijzel", 71: "lichte sneeuw", 73: "sneeuw", 75: "zware sneeuw", 77: "korrelsneeuw",
          80: "lichte buien", 81: "buien", 82: "zware buien", 85: "sneeuwbuien", 86: "zware sneeuwbuien",
          95: "onweer", 96: "onweer met hagel", 99: "zwaar onweer met hagel"}


@action("weather", "Het actuele weer en de verwachting voor vandaag in een plaats (vereist internet).",
        {"city": {"type": "string", "description": "Plaatsnaam, bv. Amsterdam"}}, ["city"], category="informatie")
def weather(city: str):
    try:
        geo = json.loads(_get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=nl&name=" +
                              urllib.parse.quote(city)))
        loc = (geo.get("results") or [None])[0]
        if not loc:
            return result(False, "Ik ken geen plaats die '%s' heet." % city)
        w = json.loads(_get("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto"
                            "&current=temperature_2m,weather_code,wind_speed_10m,precipitation"
                            "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code&forecast_days=4"
                            % (loc["latitude"], loc["longitude"])))
    except Exception:  # noqa: BLE001
        return result(False, "Ik kan het weer nu niet ophalen. Is er internet?")
    cur, day = w["current"], w["daily"]
    desc = WMO_NL.get(int(cur["weather_code"]), "wisselend")
    msg = ("In %s is het nu %.0f graden en %s. Vandaag tussen de %.0f en %.0f graden, %d procent kans op neerslag."
           % (loc["name"], cur["temperature_2m"], desc, day["temperature_2m_min"][0], day["temperature_2m_max"][0],
              day["precipitation_probability_max"][0] or 0))
    days = []
    for i, d in enumerate(day.get("time") or []):
        days.append({"date": d, "min": day["temperature_2m_min"][i], "max": day["temperature_2m_max"][i],
                     "code": (day.get("weather_code") or [None] * 4)[i], "rain": day["precipitation_probability_max"][i]})
    return result(True, msg, {"place": loc["name"], "current": cur, "desc": desc, "days": days})


# ---------------------------------------------------------------- herinnering op tijdstip
@action("remind_at", "Toon op een bepaald tijdstip vandaag (of morgen) een herinnering op de pc.",
        {"time": {"type": "string", "description": "Tijd als HH:MM, bv. 15:30"}, "text": {"type": "string"}},
        ["time", "text"], category="systeem")
def remind_at(time: str, text: str):  # noqa: A002 - naam komt uit het schema
    m = re.match(r"^\s*(\d{1,2})[:.u ]?(\d{2})?\s*$", time)
    if not m:
        return result(False, "Ik snap de tijd '%s' niet. Gebruik bijvoorbeeld 15:30." % time)
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        return result(False, "Dat is geen geldige tijd.")
    now = datetime.datetime.now()
    target = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if target <= now:
        target += datetime.timedelta(days=1)
    secs = (target - now).total_seconds()
    threading.Timer(secs, lambda: winapi.message_box_async("DeskBuddy herinnering", text)).start()
    when = "morgen om" if target.date() != now.date() else "om"
    return result(True, "Ik herinner je %s %02d:%02d aan: %s. (De agent moet dan wel aan staan.)" % (when, h, mi, text))
