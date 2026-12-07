"""Gemini-brein tegen een nagebootste Live API-server (geen echte sleutel nodig)."""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deskbuddy_agent import actions  # noqa: E402
from deskbuddy_agent.brain import BrainSession, Turn  # noqa: E402
from deskbuddy_agent.brain import llm_gemini  # noqa: E402

actions.load_all()


def test_schema_is_gemini_compatible():
    decls = llm_gemini.function_declarations([])
    names = {d["name"] for d in decls}
    assert {"open_app", "set_volume", "remember"} <= names
    for d in decls:
        p = d.get("parameters")
        if p:
            assert set(p) <= llm_gemini._SCHEMA_KEYS
            for prop in p["properties"].values():
                assert "default" not in prop and "additionalProperties" not in prop


def test_live_session_with_tool_call_and_audio_fallback():
    from websockets.asyncio.server import serve
    seen = {"setups": [], "texts": [], "tool_responses": []}

    async def handler(ws):
        setup = json.loads(await ws.recv())["setup"]
        seen["setups"].append(setup)
        if setup["generationConfig"]["responseModalities"] == ["TEXT"]:
            await ws.close(1007, "Response modality TEXT is not supported by this model")
            return
        await ws.send(json.dumps({"setupComplete": {}}).encode())  # Live API stuurt vaak binaire frames
        msg = json.loads(await ws.recv())
        if "clientContent" in msg:
            msg = json.loads(await ws.recv())
        seen["texts"].append(msg["realtimeInput"]["text"])
        await ws.send(json.dumps({"serverContent": {"outputTranscription": {"text": "Even kijken. "}}}))
        await ws.send(json.dumps({"toolCall": {"functionCalls": [{"id": "c1", "name": "set_volume", "args": {"percent": 30}}]}}))
        seen["tool_responses"].append(json.loads(await ws.recv())["toolResponse"])
        await ws.send(json.dumps({"serverContent": {"outputTranscription": {"text": "Het volume staat op 30 procent. [happy]"}}}))
        await ws.send(json.dumps({"serverContent": {"turnComplete": True}}))
        await asyncio.sleep(0.2)

    calls, said = [], []

    async def tool(name, params):
        calls.append((name, params))
        return {"ok": True, "message": "Volume 30", "verified": True}

    async def say(t):
        said.append(t)

    async def main():
        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            llm_gemini.LIVE_WS = "ws://127.0.0.1:%d/live" % port
            brain = llm_gemini.GeminiBrain({"gemini_api_key": "test", "gemini_model": "gemini-test-flash-live"})
            session = BrainSession()
            r1 = await brain.handle(Turn("zet het volume op 30", {}, tool, say), session)
            r2 = await brain.handle(Turn("en nu?", {}, tool, say), session)
            return r1, r2, session

    r1, r2, session = asyncio.run(main())
    assert calls[0] == ("set_volume", {"percent": 30})
    assert said == ["Even kijken.", "Even kijken."]  # mock antwoordt beide beurten hetzelfde
    assert r1.say == "Het volume staat op 30 procent." and r1.mood == "happy"
    assert r1.actions[0]["ok"] is True
    assert seen["tool_responses"][0]["functionResponses"][0]["id"] == "c1"
    # eerst TEXT geprobeerd, daarna AUDIO met transcriptie; de tweede beurt gebruikt meteen AUDIO
    mods = [s["generationConfig"]["responseModalities"][0] for s in seen["setups"]]
    assert mods == ["TEXT", "AUDIO", "AUDIO"]
    assert "outputAudioTranscription" in seen["setups"][1]
    assert seen["setups"][1]["model"] == "models/gemini-test-flash-live"
    assert seen["texts"] == ["zet het volume op 30", "en nu?"]
    assert len(session.history) == 4


def test_bad_key_gives_friendly_reply():
    from websockets.asyncio.server import serve

    async def handler(ws):
        await ws.recv()
        await ws.close(1008, "API key not valid. Please pass a valid API key.")

    async def main():
        async with serve(handler, "127.0.0.1", 0) as server:
            llm_gemini.LIVE_WS = "ws://127.0.0.1:%d/live" % server.sockets[0].getsockname()[1]
            brain = llm_gemini.GeminiBrain({"gemini_api_key": "bad", "gemini_model": "x-live"})

            async def noop(*a):
                return {"ok": True}
            return await brain.handle(Turn("hoi", {}, noop, noop), BrainSession())

    r = asyncio.run(main())
    assert "sleutel" in r.say.lower()
