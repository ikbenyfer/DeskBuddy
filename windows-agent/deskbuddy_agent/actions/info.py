"""Informatie over de pc."""
from __future__ import annotations

import datetime

import psutil

from . import action, result
from ..monitor import MONITOR
from .. import winapi


@action("get_pc_status", "Vraag CPU-, RAM-, schijf-, temperatuur- en batterijstatus op.", category="informatie")
def get_pc_status():
    s = MONITOR.snapshot()
    parts = ["De processor draait op %d procent" % round(s["cpu"]),
             "je gebruikt %.1f van de %.0f gigabyte werkgeheugen (%d procent)" % (s["ram_used_gb"], s["ram_total_gb"], round(s["ram"]))]
    if s["disk"]:
        parts.append("op schijf C is nog %.0f gigabyte vrij" % s["disk"]["free_gb"])
    if s["temp"] is not None:
        parts.append("de temperatuur is %.0f graden" % s["temp"])
    return result(True, ", ".join(parts) + ".", s)


@action("get_storage", "Hoeveel opslagruimte is er nog vrij op elke schijf.", category="informatie")
def get_storage():
    drives = []
    for p in psutil.disk_partitions(all=False):
        if "cdrom" in p.opts or not p.fstype:
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
        except OSError:
            continue
        drives.append({"drive": p.device.rstrip("\\"), "free_gb": round(u.free / 1e9, 1), "total_gb": round(u.total / 1e9, 1)})
    if not drives:
        return result(False, "Ik kan de schijven niet uitlezen.")
    msg = "; ".join("%s heeft nog %.0f van de %.0f gigabyte vrij" % (d["drive"], d["free_gb"], d["total_gb"]) for d in drives)
    return result(True, msg + ".", {"drives": drives})


@action("list_running_programs", "Welke programma's draaien er nu (open vensters en zwaarste processen).", category="informatie")
def list_running_programs():
    wins = winapi.list_windows()
    names = {}
    for w in wins:
        try:
            pname = psutil.Process(w["pid"]).name().replace(".exe", "")
        except psutil.Error:
            pname = "?"
        names.setdefault(pname, w["title"])
    top = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            top.append((p.info["memory_info"].rss, p.info["name"]))
        except (TypeError, AttributeError):
            continue
    top.sort(reverse=True)
    heavy = []
    for rss, n in top:
        if n not in heavy:
            heavy.append(n)
        if len(heavy) >= 5:
            break
    progs = sorted(names)
    msg = "Er draaien %d programma's met een venster: %s." % (len(progs), ", ".join(progs[:10]))
    return result(True, msg, {"programs": progs, "windows": [w["title"] for w in wins], "heaviest": heavy})


@action("get_time", "De huidige datum en tijd op de pc.", category="informatie")
def get_time():
    now = datetime.datetime.now()
    days = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
    months = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
              "oktober", "november", "december"]
    return result(True, "Het is %s %d %s, %02d:%02d." % (days[now.weekday()], now.day, months[now.month - 1], now.hour, now.minute),
                  {"iso": now.isoformat(timespec="seconds")})
