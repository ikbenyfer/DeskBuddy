"""Volume, media, vergrendelen, slaapstand, afsluiten, helderheid, web."""
from __future__ import annotations

import subprocess
import time
import urllib.parse
import webbrowser

from . import action, result
from .. import winapi

NO_WINDOW = 0x08000000


def _endpoint():
    """IAudioEndpointVolume van de standaard luidsprekers (pycaw), of None."""
    try:
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    except Exception:  # noqa: BLE001
        return None
    try:
        dev = AudioUtilities.GetSpeakers()
        ev = getattr(dev, "EndpointVolume", None)
        if ev is not None:
            return ev
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(iface, POINTER(IAudioEndpointVolume))
    except Exception:  # noqa: BLE001
        return None


def get_volume():
    ev = _endpoint()
    if ev is None:
        return None, None
    return round(ev.GetMasterVolumeLevelScalar() * 100), bool(ev.GetMute())


@action("set_volume", "Zet het systeemvolume op een percentage (0-100).",
        {"percent": {"type": "integer", "minimum": 0, "maximum": 100, "description": "Volume in procent"}},
        ["percent"], category="geluid")
def set_volume(percent: int):
    ev = _endpoint()
    if ev is None:
        return result(False, "Ik kan het volume niet regelen op deze pc.")
    ev.SetMute(0, None)
    ev.SetMasterVolumeLevelScalar(percent / 100.0, None)
    now, _ = get_volume()
    return result(now == percent, "Het volume staat nu op %s procent." % now, {"volume": now}, verified=now == percent)


@action("change_volume", "Zet het volume harder of zachter met een aantal procentpunten.",
        {"delta": {"type": "integer", "minimum": -100, "maximum": 100,
                   "description": "Positief = harder, negatief = zachter. Standaard 10."}},
        ["delta"], category="geluid")
def change_volume(delta: int):
    cur, _ = get_volume()
    if cur is None:
        key = "VOLUME_UP" if delta > 0 else "VOLUME_DOWN"
        for _ in range(max(1, abs(delta) // 2)):
            winapi.press_keys(key)
        return result(True, "Volume %s." % ("harder gezet" if delta > 0 else "zachter gezet"))
    return set_volume(max(0, min(100, cur + delta)))


@action("mute", "Zet het geluid uit (mute) of weer aan.",
        {"mute": {"type": "boolean", "description": "true = dempen, false = weer aan"}}, ["mute"], category="geluid")
def mute(mute: bool):
    ev = _endpoint()
    if ev is None:
        winapi.press_keys("VOLUME_MUTE")
        return result(True, "Geluid omgeschakeld.")
    ev.SetMute(1 if mute else 0, None)
    ok = bool(ev.GetMute()) == mute
    return result(ok, "Het geluid staat uit." if mute else "Het geluid staat weer aan.", verified=ok)


@action("media", "Bedien de mediaspeler: afspelen/pauzeren, volgende of vorige nummer.",
        {"command": {"type": "string", "enum": ["play_pause", "next", "previous", "stop"]}}, ["command"], category="geluid")
def media(command: str):
    key = {"play_pause": "MEDIA_PLAY_PAUSE", "next": "MEDIA_NEXT", "previous": "MEDIA_PREV", "stop": "MEDIA_STOP"}[command]
    winapi.press_keys(key)
    return result(True, {"play_pause": "Afspelen/pauze gedrukt.", "next": "Volgende nummer.",
                         "previous": "Vorige nummer.", "stop": "Gestopt."}[command])


@action("lock_pc", "Vergrendel de pc (Windows-vergrendelscherm).", category="systeem")
def lock_pc():
    ok = winapi.lock_workstation()
    return result(ok, "Je pc is vergrendeld." if ok else "Vergrendelen lukte niet.", verified=ok)


@action("sleep_pc", "Zet de pc in slaapstand.", risk="confirm", category="systeem",
        confirm_text="Zal ik je pc in slaapstand zetten?")
def sleep_pc():
    # Even wachten zodat het antwoord nog naar de telefoon gaat.
    import threading
    threading.Timer(2.0, winapi.suspend).start()
    return result(True, "Welterusten! Je pc gaat over twee seconden in slaapstand.")


def _shutdown_question(mode: str) -> str:
    what = "afsluiten" if mode == "shutdown" else "opnieuw opstarten"
    return "Weet je zeker dat ik je pc moet %s? Niet-opgeslagen werk kan verloren gaan." % what


@action("shutdown_pc", "Sluit Windows af of herstart, met 30 seconden vertraging (te annuleren).",
        {"mode": {"type": "string", "enum": ["shutdown", "restart"]}}, ["mode"], risk="confirm", category="systeem",
        confirm_check=_shutdown_question)
def shutdown_pc(mode: str):
    flag = "/s" if mode == "shutdown" else "/r"
    r = subprocess.run(["shutdown", flag, "/t", "30", "/c", "DeskBuddy: over 30 seconden"],
                       capture_output=True, creationflags=NO_WINDOW)
    if r.returncode != 0:
        return result(False, "Windows weigerde het afsluiten.")
    return result(True, "Je pc gaat over 30 seconden %s. Zeg 'annuleer afsluiten' om te stoppen."
                  % ("uit" if mode == "shutdown" else "opnieuw opstarten"))


@action("cancel_shutdown", "Annuleer een geplande afsluiting of herstart.", category="systeem")
def cancel_shutdown():
    r = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=NO_WINDOW)
    return result(True, "Afsluiten geannuleerd." if r.returncode == 0 else "Er stond geen afsluiting gepland.")


@action("set_brightness", "Zet de schermhelderheid (werkt meestal alleen op laptops).",
        {"percent": {"type": "integer", "minimum": 0, "maximum": 100}}, ["percent"], category="systeem")
def set_brightness(percent: int):
    ps = ("(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
          ".WmiSetBrightness(1,%d)" % percent)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=NO_WINDOW, timeout=15)
    if r.returncode != 0:
        return result(False, "Je scherm ondersteunt helderheid regelen via Windows niet.")
    return result(True, "Helderheid staat op %d procent." % percent)


_SAFE_SCHEMES = ("http://", "https://")


@action("open_website", "Open een website in de standaardbrowser.",
        {"url": {"type": "string", "description": "Volledige URL of domein, bv. youtube.com"}}, ["url"], category="web")
def open_website(url: str):
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    if not url.lower().startswith(_SAFE_SCHEMES) or " " in url:
        return result(False, "Ik open alleen gewone http(s)-websites.")
    webbrowser.open(url)
    return result(True, "Ik heb %s geopend." % url.split("://", 1)[1].split("/")[0])


@action("web_search", "Zoek iets op internet (Google of YouTube).",
        {"query": {"type": "string"}, "site": {"type": "string", "enum": ["google", "youtube"]}}, ["query"], category="web")
def web_search(query: str, site: str = "google"):
    q = urllib.parse.quote_plus(query)
    url = ("https://www.youtube.com/results?search_query=%s" if site == "youtube" else "https://www.google.com/search?q=%s") % q
    webbrowser.open(url)
    return result(True, "Ik zoek '%s' op %s." % (query, "YouTube" if site == "youtube" else "Google"))


SETTINGS_PAGES = {
    "home": "ms-settings:", "display": "ms-settings:display", "sound": "ms-settings:sound",
    "bluetooth": "ms-settings:bluetooth", "wifi": "ms-settings:network-wifi", "update": "ms-settings:windowsupdate",
    "apps": "ms-settings:appsfeatures", "power": "ms-settings:powersleep", "personalization": "ms-settings:personalization",
    "storage": "ms-settings:storagesense", "notifications": "ms-settings:notifications",
}


@action("open_settings", "Open een pagina van Windows-instellingen.",
        {"page": {"type": "string", "enum": sorted(SETTINGS_PAGES)}}, ["page"], category="systeem")
def open_settings(page: str):
    import os
    os.startfile(SETTINGS_PAGES[page])
    return result(True, "Ik heb de instellingen geopend.")


@action("show_message", "Toon een melding (pop-up) op de pc, bijvoorbeeld een herinnering.",
        {"text": {"type": "string"}}, ["text"], category="systeem")
def show_message(text: str):
    winapi.message_box_async("DeskBuddy", text)
    return result(True, "Ik heb het bericht op je pc gezet.")


@action("set_timer", "Zet een timer; na afloop verschijnt een melding op de pc.",
        {"minutes": {"type": "number", "minimum": 0.1, "maximum": 1440}, "label": {"type": "string"}},
        ["minutes"], category="systeem")
def set_timer(minutes: float, label: str = "Je timer is afgelopen!"):
    import threading
    threading.Timer(minutes * 60, lambda: winapi.message_box_async("DeskBuddy timer", label)).start()
    nice = ("%d minuten" % minutes) if minutes >= 1 else ("%d seconden" % round(minutes * 60))
    return result(True, "Timer gezet voor %s." % nice)


@action("empty_recycle_bin", "Leeg de prullenbak (definitief verwijderen).", risk="confirm", category="bestanden",
        confirm_text="De prullenbak legen verwijdert alles daarin definitief. Doorgaan?")
def empty_recycle_bin():
    import ctypes
    r = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)
    return result(r in (0, -2147418113), "De prullenbak is leeg.")
