"""Stemmodus tegen een nagebootste Gemini Live-server: tablet-audio erin, audio + transcript + tool eruit."""
import asyncio
import base64
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DESKBUDDY_HOME"] = tempfile.mkdtemp(prefix="dbvoice")

from deskbuddy_agent import actions  # noqa: E402
from deskbuddy_agent.brain import llm_gemini  # noqa: E402
from deskbuddy_agent.config import Config  # noqa: E402
from deskbuddy_agent.jarvis import live, memory  # noqa: E402

actions.load_all()


class FakeAgent:
    def __init__(self):
        self.config = Config()
        self.config.update_ai({"gemini_api_key": "test", "gemini_model": "gemini-test-flash-live"})
        self.tools = []

    def emit(self, *a, **k):
        pass

    async def run_tool(self, client, rid, name, params):
        self.tools.append((rid, name, params))
        return {"ok": True, "message": "Volume 30"}


class FakeClient:
    name = "tablet"

    def __init__(self):
        self.msgs, self.audio = [], bytearray()

    async def send(self, m):
        self.msgs.append(m)

    async def send_bytes(self, b):
        self.audio += b


def test_declarations_have_voice_tools_and_no_phone_memory():
    names = {d["name"] for d in live.declarations([])}
    assert {"save_memory", "search_answer", "look_at_screen", "set_volume"} <= names
    assert "remember" not in names
    assert "set_volume" not in {d["name"] for d in live.declarations(["set_volume"])}


def test_voice_model_choice():
    assert live.voice_model({"gemini_model": "gemini-3.1-flash-live-preview"}) == "gemini-3.1-flash-live-preview"
    assert live.voice_model({"gemini_model": "gemini-2.5-flash"}) == live.DEFAULT_VOICE_MODEL
    assert live.voice_model({"voice_model": "models/gemini-2.5-flash-native-audio-preview-12-2025"}).startswith("gemini-2.5")


def test_voice_session_roundtrip():
    from websockets.asyncio.server import serve
    seen = {"setup": None, "audio": b"", "tool_resp": None}
    pcm_out = bytes(range(256)) * 8

    async def handler(ws):
        seen["setup"] = json.loads(await ws.recv())["setup"]
        await ws.send(json.dumps({"setupComplete": {}}).encode())
        msg = json.loads(await ws.recv())
        seen["audio"] = base64.b64decode(msg["realtimeInput"]["audio"]["data"])
        assert msg["realtimeInput"]["audio"]["mimeType"] == "audio/pcm;rate=16000"
        await ws.send(json.dumps({"serverContent": {"inputTranscription": {"text": "zet volume op 30"}}}))
        await ws.send(json.dumps({"toolCall": {"functionCalls": [
            {"id": "a", "name": "set_volume", "args": {"percent": 30}},
            {"id": "b", "name": "save_memory", "args": {"category": "preferences", "key": "favorite_game", "value": "Minecraft"}},
        ]}}))
        seen["tool_resp"] = json.loads(await ws.recv())["toolResponse"]
        await ws.send(json.dumps({"serverContent": {"modelTurn": {"parts": [
            {"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": base64.b64encode(pcm_out).decode()}}]},
            "outputTranscription": {"text": "Volume staat op 30."}}}))
        await ws.send(json.dumps({"serverContent": {"turnComplete": True}}))
        await asyncio.sleep(1)

    async def main():
        async with serve(handler, "127.0.0.1", 0) as server:
            llm_gemini.LIVE_WS = "ws://127.0.0.1:%d/live" % server.sockets[0].getsockname()[1]
            agent, client = FakeAgent(), FakeClient()
            vs = live.VoiceSession(agent, client)
            vs.start()
            for _ in range(50):
                if vs.state == "listening":
                    break
                await asyncio.sleep(0.05)
            vs.feed_audio(b"\x01\x02" * 320)
            for _ in range(60):
                if any(m["type"] == "voice_turn_done" for m in client.msgs):
                    break
                await asyncio.sleep(0.05)
            await vs.stop()
            return agent, client

    agent, client = asyncio.run(main())
    setup = seen["setup"]
    assert setup["generationConfig"]["responseModalities"] == ["AUDIO"]
    assert setup["model"] == "models/gemini-test-flash-live"
    assert "inputAudioTranscription" in setup and "outputAudioTranscription" in setup
    assert seen["audio"] == b"\x01\x02" * 320
    assert agent.tools == [("voice", "set_volume", {"percent": 30})]
    ids = [r["id"] for r in seen["tool_resp"]["functionResponses"]]
    assert ids == ["a", "b"]
    assert bytes(client.audio) == pcm_out
    logs = [(m["who"], m["text"]) for m in client.msgs if m["type"] == "voice_log"]
    assert logs == [("user", "zet volume op 30"), ("buddy", "Volume staat op 30.")]
    states = [m["state"] for m in client.msgs if m["type"] == "voice_state"]
    assert states[:2] == ["connecting", "listening"] and "thinking" in states and "speaking" in states
    assert memory.load_memory()["preferences"]["favorite_game"]["value"] == "Minecraft"


def test_cards_for_tools():
    res = {"ok": True, "message": "x", "data": {"place": "Utrecht", "desc": "bewolkt",
           "current": {"temperature_2m": 7.4, "weather_code": 3, "wind_speed_10m": 12},
           "days": [{"date": "2026-12-07", "min": 3, "max": 8, "code": 3, "rain": 40}]}}
    c = live.make_card("weather", {"city": "Utrecht"}, res)
    assert c["kind"] == "weather" and c["temp"] == 7.4 and c["max"] == 8 and c["days"][0]["code"] == 3
    assert live.make_card("set_timer", {"minutes": 2}, {"ok": True, "message": "ok"})["seconds"] == 120
    assert live.make_card("set_volume", {"percent": 30}, {"ok": True, "message": "ok"})["percent"] == 30
    assert live.make_card("weather", {}, {"ok": False, "message": "geen internet"}) is None
    assert live.make_card("open_app", {"name": "x"}, {"ok": True, "message": "ok"}) is None
    assert "show_on_tablet" in {d["name"] for d in live.declarations([])}


def test_visual_helpers():
    import io
    from PIL import Image
    from deskbuddy_agent.jarvis import visuals
    buf = io.BytesIO()
    Image.new("RGBA", (2000, 1000), (255, 0, 0, 128)).save(buf, "PNG")
    b64, w, h = visuals.to_jpeg_b64(buf.getvalue())
    assert (w, h) == (960, 480) and len(base64.b64decode(b64)) > 100
    x, y = visuals._tile_xy(0.0, 0.0, 1)
    assert abs(x - 1) < 1e-9 and abs(y - 1) < 1e-9
    names = {d["name"] for d in live.declarations([])}
    assert {"show_globe", "show_map", "show_picture", "show_diagram", "generate_image"} <= names


def test_search_falls_back_when_gemini_quota_is_empty(monkeypatch):
    from deskbuddy_agent.jarvis import search

    def boom(key, q):
        raise RuntimeError("HTTP 429 quota")
    monkeypatch.setattr(search, "_gemini", boom)
    monkeypatch.setattr(search, "duckduckgo", lambda q: [])
    monkeypatch.setattr(search, "wikipedia", lambda q: [{"title": "Fortnite", "snippet": "Een spel."}])
    r = search.search("key", "fortnite")
    assert r["source"] == "Wikipedia" and "Een spel." in r["text"]
    r = search.search("key", "fortnite", prefer_free=False)
    assert r["source"] == "Wikipedia"
    monkeypatch.setattr(search, "wikipedia", lambda q: [])
    import pytest
    with pytest.raises(RuntimeError):
        search.search("key", "fortnite")


def test_voice_falls_back_to_simpler_model_on_quota():
    from websockets.asyncio.server import serve
    live._voice_blocked.clear()
    models = []

    async def handler(ws):
        setup = json.loads(await ws.recv())["setup"]
        models.append(setup["model"])
        if setup["model"] == "models/gemini-3.1-flash-live-preview":
            await ws.close(1011, "RESOURCE_EXHAUSTED: You exceeded your current quota (429)")
            return
        await ws.send(json.dumps({"setupComplete": {}}).encode())
        await asyncio.sleep(2)

    async def main():
        async with serve(handler, "127.0.0.1", 0) as server:
            llm_gemini.LIVE_WS = "ws://127.0.0.1:%d/live" % server.sockets[0].getsockname()[1]
            agent, client = FakeAgent(), FakeClient()
            agent.config.update_ai({"gemini_model": "gemini-3.1-flash-live-preview"})
            vs = live.VoiceSession(agent, client)
            vs.start()
            for _ in range(120):
                if vs.state == "listening" or vs.state == "error":
                    break
                await asyncio.sleep(0.05)
            st = vs.state
            await vs.stop()
            return vs, st, client

    vs, st, client = asyncio.run(main())
    assert st == "listening"
    assert models[0] == "models/gemini-3.1-flash-live-preview"
    assert models[1] == "models/gemini-2.5-flash-native-audio-latest"
    assert vs.model == "gemini-2.5-flash-native-audio-latest"
    assert any("eenvoudiger model" in m.get("message", "") for m in client.msgs)
    live._voice_blocked.clear()


def test_picture_is_checked_before_showing(monkeypatch):
    import io
    import pytest
    from PIL import Image
    from deskbuddy_agent.jarvis import visuals
    buf = io.BytesIO()
    Image.new("RGB", (50, 40), (0, 200, 0)).save(buf, "PNG")
    png = buf.getvalue()
    cands = [{"url": "u%d" % i, "title": t, "text": "", "credit": "Wikimedia Commons"}
             for i, t in enumerate(["Plain fries", "Fries with onions"])]
    monkeypatch.setattr(visuals, "candidates", lambda q, k, n: cands)
    monkeypatch.setattr(visuals, "_download_all", lambda c: [(x, png) for x in c])
    seen = {}

    def check(key, request, images, titles):
        seen["request"] = request
        return verdict[0]
    monkeypatch.setattr(visuals, "check_pictures", check)
    verdict = [1]
    r = visuals.picture("fries onions", key="k", request="patat met uitjes")
    assert r["title"] == "Fries with onions" and r["checked"] and seen["request"] == "patat met uitjes"
    verdict = [-1]
    with pytest.raises(visuals.VisualError, match="NO_MATCH"):
        visuals.picture("fries onions", key="k", request="patat met uitjes")
    verdict = [None]   # controleren lukte niet: titel die het best past
    r = visuals.picture("fries onions", key="k")
    assert r["title"] == "Fries with onions" and not r["checked"]


def test_watch_screen_streams_frames_only_on_change(monkeypatch):
    frames = iter([(b"A", bytes(64 * 36)), (b"A2", bytes(64 * 36)), (b"B", bytes([200]) * (64 * 36))] * 50)
    monkeypatch.setattr(live, "grab_screen_frame", lambda *a: (lambda f: (f[0].decode(), f[1]))(next(frames)))
    monkeypatch.setattr(live, "WATCH_FPS", 20.0)
    assert live.frame_changed(None, b"x") and not live.frame_changed(bytes(10), bytes(10))

    class WS:
        def __init__(self):
            self.sent = []

        async def send(self, m):
            self.sent.append(json.loads(m)["realtimeInput"]["video"]["data"])

    async def main():
        agent, client = FakeAgent(), FakeClient()
        vs = live.VoiceSession(agent, client)
        vs.ws = WS()
        res = await vs._run_tool(vs.ws, "watch_screen", {"on": True})
        await asyncio.sleep(0.3)
        res2 = await vs._run_tool(vs.ws, "watch_screen", {"on": False})
        return vs, client, res, res2

    vs, client, res, res2 = asyncio.run(main())
    assert res["ok"] and res2["ok"]
    assert vs.ws.sent[:2] == ["A", "B"]          # "A2" is hetzelfde beeld: niet opnieuw gestuurd
    assert [m["on"] for m in client.msgs if m["type"] == "voice_watch"] == [True, False]
