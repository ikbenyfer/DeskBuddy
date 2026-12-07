"""Tests voor de offline taalparser (voert geen echte acties uit)."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deskbuddy_agent.brain import BrainSession, Turn  # noqa: E402
from deskbuddy_agent.brain.rules import RuleBrain  # noqa: E402


def run(texts, ctx=None):
    brain, session, calls, said = RuleBrain(), BrainSession(), [], []

    async def tool(name, params):
        calls.append((name, dict(params)))
        if name == "search_files":
            return {"ok": True, "message": "1 resultaat", "data": {"results": [{"path": "C:/x/project.txt"}]}}
        return {"ok": True, "message": "ok"}

    async def say(t):
        said.append(t)

    replies = []
    for t in texts:
        replies.append(asyncio.run(brain.handle(Turn(t, ctx or {}, tool, say), session)))
    return calls, replies, said


def one(text):
    calls, _, _ = run([text])
    return calls


def test_open_apps():
    assert one("DeskBuddy, open Steam.") == [("open_app", {"name": "steam"})]
    assert one("Start Minecraft") == [("open_app", {"name": "minecraft"})]
    assert one("Open Chrome") == [("open_app", {"name": "chrome"})]
    assert one("Open Verkenner") == [("open_app", {"name": "verkenner"})]
    assert one("hey deskbuddy kun je spotify openen") == [("open_app", {"name": "spotify"})]


def test_intro_spoken():
    _, _, said = run(["DeskBuddy, open Steam."])
    assert "Steam" in said[0]


def test_close():
    assert one("Sluit Notepad.") == [("close_app", {"name": "notepad"})]
    assert one("close chrome") == [("close_app", {"name": "chrome"})]


def test_files():
    assert one("Maak een nieuwe map op mijn bureaublad genaamd Projecten") == [
        ("create_folder", {"name": "Projecten", "location": "desktop"})]
    assert one("Open mijn Downloads.") == [("open_folder", {"location": "downloads"})]
    assert one("Zoek naar een bestand genaamd project.") == [("search_files", {"query": "project"})]
    assert one("Maak een tekstbestand met de naam ideeën.") == [
        ("create_text_file", {"name": "ideeën", "location": "desktop"})]


def test_folder_asks_name():
    calls, replies, _ = run(["Maak een nieuwe map op mijn bureaublad.", "Vakantiefoto's"])
    assert "heten" in replies[0].say
    assert calls == [("create_folder", {"name": "Vakantiefoto's", "location": "desktop"})]


def test_windows_system():
    assert one("Maak het volume zachter.") == [("change_volume", {"delta": -10})]
    assert one("Zet het volume op 50 procent.") == [("set_volume", {"percent": 50})]
    assert one("set the volume to 30 percent") == [("set_volume", {"percent": 30})]
    assert one("Vergrendel mijn pc.") == [("lock_pc", {})]
    assert one("Zet mijn pc in slaapstand.") == [("sleep_pc", {})]
    assert one("Minimaliseer alle vensters.") == [("minimize_all", {})]
    assert one("Zet Chrome op volledig scherm.") == [("window_state", {"name": "chrome", "state": "fullscreen"})]
    assert one("Wissel naar het andere venster.") == [("switch_window", {})]
    assert one("Maak een screenshot.") == [("screenshot", {})]
    assert one("Open mijn bureaublad.") == [("show_desktop", {})]
    assert one("Verplaats dit venster naar mijn tweede monitor.") == [("move_window_to_monitor", {"name": ""})]
    assert one("Sluit de pc af") == [("shutdown_pc", {"mode": "shutdown"})]


def test_info():
    assert one("Hoeveel RAM gebruik ik?")[0][0] == "get_pc_status"
    assert one("Hoeveel opslagruimte heb ik nog?") == [("get_storage", {})]
    assert one("Hoeveel CPU wordt gebruikt?")[0][0] == "get_pc_status"
    assert one("Welke programma's draaien momenteel?") == [("list_running_programs", {})]


def test_gaming_suggestion_then_yes():
    calls, replies, _ = run(["Ik wil gamen.", "Ja."])
    assert "Steam" in replies[0].say and replies[0].say.endswith("?")
    assert calls == [("open_app", {"name": "Steam"})]


def test_suggestion_uses_favorite_and_no():
    calls, replies, _ = run(["ik wil gamen", "nee"], {"favorites": {"game": "Epic Games"}})
    assert "Epic Games" in replies[0].say and calls == []


def test_multi_step():
    assert one("open steam en daarna zet het volume op 20 procent") == [
        ("open_app", {"name": "steam"}), ("set_volume", {"percent": 20})]
    assert one("open chrome en spotify") == [("open_app", {"name": "chrome"}), ("open_app", {"name": "spotify"})]


def test_search_then_open():
    calls, _, _ = run(["zoek naar een bestand genaamd project", "open het"])
    assert calls[-1] == ("open_file", {"path": "C:/x/project.txt"})


def test_memory():
    _, replies, _ = run(["Noem jezelf Robbie"])
    assert replies[0].memory_updates == [{"kind": "buddy_name", "value": "Robbie"}]
    _, replies, _ = run(["Ik heet Yfer"])
    assert replies[0].memory_updates[0]["kind"] == "user_name"


def test_unknown():
    calls, replies, _ = run(["blablabla flurp"])
    assert calls == [] and replies[0].mood == "confused"


def test_extra_actions():
    assert one("zet donkere modus aan") == [("dark_mode", {"on": True})]
    assert one("lichte modus") == [("dark_mode", {"on": False})]
    assert one("zet het scherm uit") == [("screen_off", {})]
    assert one("ruim mijn bureaublad op") == [("organize_desktop", {})]
    assert one("welke games heb ik") == [("list_steam_games", {})]
    assert one("speel lofi hiphop op youtube") == [("youtube_play", {"query": "lofi hiphop"})]
    assert one("wat voor weer is het in Utrecht") == [("weather", {"city": "Utrecht"})]
    assert one("wat staat er op mijn klembord") == [("clipboard_get", {})]
    assert one("typ Hallo wereld") == [("type_text", {"text": "Hallo wereld", "press_enter": False})]
    assert one("nieuw tabblad") == [("press_shortcut", {"shortcut": "new_tab"})]
    assert one("kopieer") == [("press_shortcut", {"shortcut": "copy"})]
    assert one("herinner me om 15:30 aan de tandarts") == [("remind_at", {"time": "15:30", "text": "de tandarts"})]
    # bestaande opdrachten mogen niet kapot gaan
    assert one("zet het volume weer op 40 procent") == [("set_volume", {"percent": 40})]
    assert one("open steam") == [("open_app", {"name": "steam"})]


def test_weather_asks_city():
    calls, replies, _ = run(["hoe is het weer", "Rotterdam"])
    assert "plaats" in replies[0].say
    assert calls == [("weather", {"city": "Rotterdam"})]
