"""Realtime stemgesprek met Gemini Live, naar het voorbeeld van JarvisLive in Mark-XLVI (main.py).

Verschil met Mark-XLVI: microfoon en luidspreker zitten niet op de pc maar op de tablet.
De tablet stuurt ruwe PCM16 (16 kHz mono) als binaire WebSocket-frames; wij sturen Gemini's
audio (PCM16, 24 kHz mono) als binaire frames terug. Alle pc-acties lopen via de bestaande
allowlist van DeskBuddy (met bevestiging op de tablet), nooit via vrije shell-commando's.
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
import ssl
import time
import urllib.parse
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from ..brain import llm_gemini
from ..brain.llm_gemini import API, GeminiError, _http_json, clean_schema
from ..brain.llm_common import compact_result, tool_specs
from . import memory as mem
from .prompt import PROMPT

if TYPE_CHECKING:  # pragma: no cover
    from ..server import Agent, Client

log = logging.getLogger("deskbuddy.voice")

DEFAULT_VOICE_MODEL = "gemini-3.1-flash-live-preview"
DEFAULT_VOICE = "Charon"           # stem van Mark-XLVI
IN_MIME = "audio/pcm;rate=16000"
_CTRL_RE = re.compile(r"<ctrl\d+>", re.IGNORECASE)

EXTRA_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "save_memory",
        "description": (
            "Save an important personal fact about the user to long-term memory. Call this silently whenever "
            "the user reveals something worth remembering: name, age, city, job, preferences, hobbies, "
            "relationships, projects or plans. Do NOT call it for one-time commands. Never announce it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": list(mem.CATEGORIES),
                             "description": "identity | preferences | projects | relationships | wishes | notes"},
                "key": {"type": "string", "description": "Short snake_case key, e.g. name, favorite_game"},
                "value": {"type": "string", "description": "Concise value"},
            },
            "required": ["category", "key", "value"],
        },
    },
    {
        "name": "search_answer",
        "description": "Searches the web (Google) and returns a short factual answer. Use for facts, news, "
                       "prices, scores and anything recent. Summarize the result when speaking.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "Search question"}},
                       "required": ["query"]},
    },
    {
        "name": "look_at_screen",
        "description": "Takes a screenshot of the PC screen and shows it to you, so you can see and describe "
                       "what is on the screen or help with it.",
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string", "description": "What the user wants to know about the screen"}}},
    },
]


def clean_transcript(text: str) -> str:
    text = _CTRL_RE.sub("", text)
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", text)


def voice_model(cfg: Dict[str, Any]) -> str:
    m = (cfg.get("voice_model") or cfg.get("gemini_model") or "").strip()
    m = m[7:] if m.startswith("models/") else m
    if "live" in m or "native-audio" in m:
        return m
    return DEFAULT_VOICE_MODEL


def declarations(disabled: List[str]) -> List[Dict[str, Any]]:
    out = []
    for t in tool_specs(disabled) + EXTRA_TOOLS:
        if t["name"] == "remember":      # het oude telefoon-geheugen; hier vervangen door save_memory
            continue
        d: Dict[str, Any] = {"name": t["name"], "description": t["description"]}
        params = clean_schema(t.get("parameters") or {"type": "object", "properties": {}})
        if params.get("properties"):
            d["parameters"] = params
        out.append(d)
    return out


def search_answer(key: str, query: str) -> str:
    """Webzoeken via Gemini met Google Search-grounding (zoals _gemini_search in Mark-XLVI)."""
    url = "%s/models/gemini-2.5-flash:generateContent?key=%s" % (API, urllib.parse.quote(key))
    data = _http_json(url, {"contents": [{"role": "user", "parts": [{"text": query}]}],
                            "tools": [{"google_search": {}}]}, timeout=40)
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts).strip()
    return text[:3000] or "Geen resultaat gevonden."


def grab_screen_jpeg(max_side: int = 1280) -> str:
    from PIL import ImageGrab
    img = ImageGrab.grab()
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=70)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class VoiceSession:
    """Eén doorlopend stemgesprek tussen één tablet en Gemini Live."""

    def __init__(self, agent: "Agent", client: "Client"):
        self.agent = agent
        self.client = client
        self.cfg = agent.config.ai()
        self.key = (self.cfg.get("gemini_api_key") or "").strip()
        self.model = voice_model(self.cfg)
        self.voice = (self.cfg.get("voice_name") or DEFAULT_VOICE).strip()
        self.audio_q: "asyncio.Queue[bytes]" = asyncio.Queue(maxsize=200)
        self.ws = None
        self.task: Optional[asyncio.Task] = None
        self.resume_handle: Optional[str] = None
        self.state = ""
        self.closed = False
        self.in_buf: List[str] = []
        self.out_buf: List[str] = []
        self.speaking = False

    # ------------------------------------------------------------------ bediening
    def start(self) -> None:
        if self.task is None or self.task.done():
            self.closed = False
            self.task = asyncio.ensure_future(self._run())

    async def stop(self) -> None:
        self.closed = True
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        self.task = None
        self.ws = None

    def feed_audio(self, pcm: bytes) -> None:
        if self.ws is None or self.closed:
            return
        try:
            self.audio_q.put_nowait(pcm)
        except asyncio.QueueFull:
            pass  # liever een stukje microfoon kwijt dan vertraging opbouwen

    async def send_text(self, text: str) -> None:
        if self.ws is not None:
            await self.ws.send(json.dumps({"realtimeInput": {"text": text}}))

    # ------------------------------------------------------------------ naar de tablet
    async def _state(self, state: str, message: str = "") -> None:
        if state != self.state or message:
            self.state = state
            await self.client.send({"type": "voice_state", "state": state, "message": message, "model": self.model})

    # ------------------------------------------------------------------ Gemini
    def _setup(self) -> Dict[str, Any]:
        now = datetime.now().strftime("%A %d %B %Y, %H:%M")
        parts = ["[CURRENT DATE & TIME]\nRight now it is: %s\n" % now,
                 "The PC is called '%s'.\n" % (self.agent.config.get("pc_name") or "pc")]
        m = mem.format_for_prompt(mem.load_memory())
        if m:
            parts.append(m)
        parts.append(PROMPT)
        setup: Dict[str, Any] = {
            "model": "models/" + self.model,
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.voice}}},
            },
            "systemInstruction": {"parts": [{"text": "\n".join(parts)}]},
            "tools": [{"functionDeclarations": declarations(self.agent.config.get("disabled_actions") or [])}],
            "inputAudioTranscription": {},
            "outputAudioTranscription": {},
            "sessionResumption": {"handle": self.resume_handle} if self.resume_handle else {},
            "contextWindowCompression": {"slidingWindow": {}},
        }
        return setup

    async def _run(self) -> None:
        from websockets.asyncio.client import connect
        from websockets.exceptions import ConnectionClosed

        if not self.key:
            await self._state("error", "Er is nog geen Gemini API-key ingesteld op de pc.")
            return
        backoff = 2.0
        while not self.closed:
            await self._state("connecting")
            url = llm_gemini.LIVE_WS + "?key=" + urllib.parse.quote(self.key)
            started = time.time()
            try:
                kw = {"ssl": ssl.create_default_context()} if url.startswith("wss:") else {}
                async with connect(url, max_size=16 << 20, open_timeout=20, **kw) as ws:
                    await ws.send(json.dumps({"setup": self._setup()}))
                    first = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
                    if "setupComplete" not in first:
                        raise GeminiError(str(first.get("error") or first)[:200])
                    self.ws = ws
                    while not self.audio_q.empty():
                        self.audio_q.get_nowait()
                    self.agent.emit("log", text="Stemgesprek actief met %s (%s)" % (self.client.name, self.model), level="ok")
                    await self._state("listening")
                    backoff = 2.0
                    sender = asyncio.ensure_future(self._pump_audio(ws))
                    try:
                        await self._receive(ws)
                    finally:
                        sender.cancel()
            except asyncio.CancelledError:
                raise
            except ConnectionClosed as e:
                reason = (e.rcvd.reason if e.rcvd else "") or str(e)
                log.info("Live-verbinding gesloten: %s", reason)
                if self._fatal(reason):
                    return
            except GeminiError as e:
                log.warning("Live-fout: %s", e)
                if self._fatal(str(e)):
                    return
            except (OSError, asyncio.TimeoutError) as e:
                log.warning("Gemini Live onbereikbaar: %s", e)
                await self._state("connecting", "Kan Gemini niet bereiken, ik probeer het opnieuw…")
            finally:
                self.ws = None
                self.speaking = False
            if self.closed:
                return
            # Snelle herverbinding na een normale sessie-wissel (goAway / tijdslimiet), anders terugvallen.
            if time.time() - started < 10:
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)

    def _fatal(self, reason: str) -> bool:
        low = reason.lower()
        msg = ""
        if "api key" in low or "api_key" in low or "permission" in low or "401" in low or "403" in low:
            msg = "De Gemini API-key werkt niet. Controleer hem in de AI-instellingen op de pc."
        elif "not found" in low or "404" in low or ("model" in low and "support" in low):
            msg = "Het model %s ondersteunt geen live spraak met jouw sleutel. Kies een Live-model op de pc." % self.model
        elif "quota" in low or "429" in low or "resource_exhausted" in low:
            msg = "Het Gemini-limiet is bereikt. Probeer het later opnieuw."
        if not msg:
            if "handle" in low or "resum" in low:
                self.resume_handle = None
            return False
        self.closed = True
        self.agent.emit("log", text="Stemgesprek gestopt: %s" % msg, level="fail")
        asyncio.ensure_future(self._state("error", msg))
        return True

    async def _pump_audio(self, ws) -> None:
        while True:
            pcm = await self.audio_q.get()
            # Kleine stukjes samenvoegen scheelt berichten.
            while not self.audio_q.empty() and len(pcm) < 6400:
                pcm += self.audio_q.get_nowait()
            await ws.send(json.dumps({"realtimeInput": {"audio": {
                "mimeType": IN_MIME, "data": base64.b64encode(pcm).decode("ascii")}}}))

    async def _receive(self, ws) -> None:
        async for raw in ws:
            msg = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8"))
            if "error" in msg:
                raise GeminiError(str(msg["error"])[:300])
            sc = msg.get("serverContent")
            if sc:
                await self._server_content(sc)
            if "toolCall" in msg:
                await self._tool_call(ws, msg["toolCall"].get("functionCalls") or [])
            upd = msg.get("sessionResumptionUpdate")
            if upd and upd.get("resumable") and upd.get("newHandle"):
                self.resume_handle = upd["newHandle"]
            if "goAway" in msg:
                log.info("Gemini vraagt om opnieuw te verbinden")
                return

    async def _server_content(self, sc: Dict[str, Any]) -> None:
        for p in (sc.get("modelTurn") or {}).get("parts") or []:
            inline = p.get("inlineData")
            if inline and inline.get("data"):
                if not self.speaking:
                    self.speaking = True
                    await self._state("speaking")
                await self.client.send_bytes(base64.b64decode(inline["data"]))
        t = (sc.get("inputTranscription") or {}).get("text")
        if t:
            self.in_buf.append(clean_transcript(t))
        t = (sc.get("outputTranscription") or {}).get("text")
        if t:
            self.out_buf.append(clean_transcript(t))
        if sc.get("interrupted"):
            self.speaking = False
            await self.client.send({"type": "voice_interrupt"})
        if sc.get("turnComplete"):
            await self._flush_transcripts()
            self.speaking = False
            await self.client.send({"type": "voice_turn_done"})
            await self._state("listening")

    async def _flush_transcripts(self) -> None:
        said = "".join(self.in_buf).strip()
        reply = "".join(self.out_buf).strip()
        self.in_buf, self.out_buf = [], []
        if said:
            self.agent.emit("log", text="%s: \"%s\"" % (self.client.name, said), level="cmd")
            await self.client.send({"type": "voice_log", "who": "user", "text": said})
        if reply:
            self.agent.emit("log", text="DeskBuddy: %s" % reply, level="reply")
            await self.client.send({"type": "voice_log", "who": "buddy", "text": reply})

    async def _tool_call(self, ws, calls: List[Dict[str, Any]]) -> None:
        await self._state("thinking")
        responses = []
        for c in calls:
            name, args = c.get("name", ""), c.get("args") or {}
            if not isinstance(args, dict):
                args = {}
            try:
                resp = await self._run_tool(ws, name, args)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.exception("Tool %s faalde", name)
                resp = {"ok": False, "message": "Tool faalde: %s" % e}
            r: Dict[str, Any] = {"name": name, "response": resp}
            if c.get("id"):
                r["id"] = c["id"]
            responses.append(r)
        await ws.send(json.dumps({"toolResponse": {"functionResponses": responses}}))

    async def _run_tool(self, ws, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        if name == "save_memory":
            await loop.run_in_executor(None, mem.remember, str(args.get("category", "notes")),
                                       str(args.get("key", "")), str(args.get("value", "")))
            self.agent.emit("log", text="Onthouden: %s = %s" % (args.get("key"), args.get("value")), level="info")
            return {"result": "ok", "silent": True}
        if name == "search_answer":
            q = str(args.get("query", "")).strip()
            self.agent.emit("log", text="Zoeken: %s" % q, level="run")
            await self.client.send({"type": "action_started", "id": "voice", "action": "web_search", "params": {"query": q}})
            try:
                text = await loop.run_in_executor(None, search_answer, self.key, q)
                ok = True
            except Exception as e:  # noqa: BLE001
                text, ok = "Zoeken mislukte: %s" % e, False
            await self.client.send({"type": "action_done", "id": "voice", "action": "web_search", "ok": ok, "message": q})
            return {"ok": ok, "result": text}
        if name == "look_at_screen":
            if self.agent.config.get("paused"):
                return {"ok": False, "message": "DeskBuddy is gepauzeerd op de pc."}
            if "screenshot" in (self.agent.config.get("disabled_actions") or []):
                return {"ok": False, "message": "Schermafbeeldingen staan uit op de pc."}
            self.agent.emit("log", text="Kijkt naar het scherm", level="run")
            jpeg = await loop.run_in_executor(None, grab_screen_jpeg)
            await ws.send(json.dumps({"realtimeInput": {"video": {"mimeType": "image/jpeg", "data": jpeg}}}))
            return {"ok": True, "result": "The current screenshot has been sent to you as an image. Look at it and "
                                          "answer the user's question about it briefly."}
        res = await self.agent.run_tool(self.client, "voice", name, args)
        text, _img = compact_result(res)
        try:
            return json.loads(text)
        except ValueError:
            return {"result": text}
