"""Mappen en bestanden: openen, aanmaken, zoeken, (naar de prullenbak) verwijderen."""
from __future__ import annotations

import os
import re
import time
from typing import List

from . import action, result
from .. import winapi

LOCATIONS = ["desktop", "downloads", "documents", "pictures", "music", "videos", "home"]
LOC_NL = {"desktop": "bureaublad", "downloads": "Downloads", "documents": "Documenten", "pictures": "Afbeeldingen",
          "music": "Muziek", "videos": "Video's", "home": "gebruikersmap"}
EXECUTABLE = (".exe", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".msi", ".scr", ".com",
              ".lnk", ".reg", ".hta", ".cpl", ".jar", ".pif")
_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_last_search: List[str] = []


def _safe_name(name: str) -> str:
    name = _INVALID.sub("", name).strip().strip(".")
    if not name or name in ("..", "."):
        raise ValueError("Ongeldige naam.")
    return name[:120]


def _unique(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.exists("%s (%d)%s" % (base, i, ext)):
        i += 1
    return "%s (%d)%s" % (base, i, ext)


def _user_roots() -> List[str]:
    roots = [winapi.known_folder(k) for k in LOCATIONS if k != "home"]
    od = os.environ.get("OneDrive")
    if od:
        roots.append(od)
    seen, out = set(), []
    for r in roots:
        r = os.path.normcase(os.path.abspath(r))
        if r not in seen and os.path.isdir(r):
            seen.add(r)
            out.append(r)
    return out


def _inside_user_dirs(path: str) -> bool:
    p = os.path.normcase(os.path.abspath(path))
    home = os.path.normcase(os.path.expanduser("~"))
    return p.startswith(home + os.sep) or any(p.startswith(r + os.sep) for r in _user_roots())


@action("open_folder", "Open een map in Verkenner (bureaublad, downloads, documenten, afbeeldingen, muziek, video's, thuismap).",
        {"location": {"type": "string", "enum": LOCATIONS}}, ["location"], category="bestanden")
def open_folder(location: str):
    path = winapi.known_folder(location)
    os.startfile(path)
    return result(True, "Ik heb je %s geopend." % LOC_NL[location], {"path": path})


@action("show_desktop", "Laat het bureaublad zien (alle vensters minimaliseren / Win+D).", category="bureaublad")
def show_desktop():
    winapi.press_keys("LWIN", "D")
    return result(True, "Hier is je bureaublad.")


@action("create_folder", "Maak een nieuwe map aan.",
        {"name": {"type": "string"}, "location": {"type": "string", "enum": LOCATIONS}}, ["name"], category="bestanden")
def create_folder(name: str, location: str = "desktop"):
    try:
        name = _safe_name(name)
    except ValueError:
        return result(False, "Die mapnaam kan ik niet gebruiken.")
    path = _unique(os.path.join(winapi.known_folder(location), name))
    os.makedirs(path)
    ok = os.path.isdir(path)
    return result(ok, "Map '%s' staat op je %s." % (os.path.basename(path), LOC_NL[location]), {"path": path}, verified=ok)


@action("create_text_file", "Maak een tekstbestand (.txt), optioneel met inhoud, en open het.",
        {"name": {"type": "string"}, "location": {"type": "string", "enum": LOCATIONS},
         "content": {"type": "string"}, "open": {"type": "boolean"}}, ["name"], category="bestanden")
def create_text_file(name: str, location: str = "desktop", content: str = "", open: bool = True):  # noqa: A002
    try:
        name = _safe_name(name)
    except ValueError:
        return result(False, "Die bestandsnaam kan ik niet gebruiken.")
    if not name.lower().endswith(".txt"):
        name += ".txt"
    path = _unique(os.path.join(winapi.known_folder(location), name))
    with open_file_write(path) as f:
        f.write(content)
    if open:
        os.startfile(path)
    ok = os.path.isfile(path)
    return result(ok, "Tekstbestand '%s' gemaakt op je %s." % (os.path.basename(path), LOC_NL[location]),
                  {"path": path}, verified=ok)


def open_file_write(path):
    import builtins
    return builtins.open(path, "w", encoding="utf-8")


@action("search_files", "Zoek bestanden of mappen op naam in de gebruikersmappen (bureaublad, documenten, downloads, enz.).",
        {"query": {"type": "string"}}, ["query"], category="bestanden")
def search_files(query: str):
    global _last_search
    q = query.lower().strip()
    if len(q) < 2:
        return result(False, "Geef een iets langere zoekterm.")
    hits = []
    deadline = time.time() + 8
    for root_dir in _user_roots():
        for root, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("node_modules", "appdata", "$recycle.bin")]
            for n in dirs + files:
                if q in n.lower():
                    p = os.path.join(root, n)
                    try:
                        mtime = os.path.getmtime(p)
                    except OSError:
                        mtime = 0
                    hits.append({"name": n, "path": p, "folder": os.path.isdir(p), "modified": mtime})
            if time.time() > deadline or len(hits) > 200:
                break
    hits.sort(key=lambda h: -h["modified"])
    hits = hits[:15]
    _last_search = [h["path"] for h in hits]
    if not hits:
        return result(True, "Ik heb niets gevonden met '%s' in de naam." % query, {"results": []})
    first = hits[0]["name"]
    msg = ("Ik vond %d resultaten. De nieuwste is %s." % (len(hits), first)) if len(hits) > 1 else ("Gevonden: %s." % first)
    return result(True, msg, {"results": hits})


def _open_check(path: str):
    if path.lower().endswith(EXECUTABLE):
        return "'%s' is een programma of script. Weet je zeker dat ik het moet starten?" % os.path.basename(path)
    return None


@action("open_file", "Open een bestand of map uit de zoekresultaten (pad), met het standaardprogramma.",
        {"path": {"type": "string"}}, ["path"], category="bestanden", confirm_check=_open_check)
def open_file(path: str):
    if not os.path.exists(path):
        return result(False, "Dat bestand bestaat niet (meer).")
    if not (_inside_user_dirs(path) or path in _last_search):
        return result(False, "Ik open alleen bestanden uit je eigen gebruikersmappen.")
    os.startfile(path)
    return result(True, "Ik heb %s geopend." % os.path.basename(path), verified=True)


@action("delete_file", "Verplaats een bestand of map naar de prullenbak.",
        {"path": {"type": "string"}}, ["path"], risk="confirm", category="bestanden",
        confirm_text="Weet je zeker dat ik '{path}' naar de prullenbak moet verplaatsen?")
def delete_file(path: str):
    if not os.path.exists(path):
        return result(False, "Dat bestand bestaat niet.")
    if not _inside_user_dirs(path) or os.path.normcase(os.path.abspath(path)) in [os.path.normcase(r) for r in _user_roots()]:
        return result(False, "Uit veiligheid verwijder ik alleen bestanden binnen je gebruikersmappen.")
    ok = winapi.recycle(path)
    return result(ok, "Verplaatst naar de prullenbak." if ok else "Verwijderen lukte niet.", verified=ok)
