"""Realtime stemgesprek met Gemini Live, naar het voorbeeld van JarvisLive in Mark-XLVI (main.py).

Verschil met Mark-XLVI: microfoon en luidspreker zitten niet op de pc maar op de tablet.
De tablet stuurt ruwe PCM16 (16 kHz mono) als binaire WebSocket-frames; wij sturen Gemini's
audio (PCM16, 24 kHz mono) als binaire frames terug. Alle pc-acties lopen via de bestaande
allowlist van DeskBuddy (met bevestiging op de tablet), nooit via vrije shell-commando's.
"""
from __future__ import annotations

import asyncio
import base64
import functools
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
# Als het limiet van een model op is, gaan we naar het volgende (eenvoudigere) model.
VOICE_FALLBACKS = [
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-latest",
    "gemini-2.5-flash-native-audio-preview-12-2025",
    "gemini-2.5-flash-native-audio-preview-09-2025",
]
_voice_blocked: Dict[str, float] = {}   # model -> tot wanneer overslaan (limiet op)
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
        "name": "show_on_tablet",
        "description": "Shows a small card on the tablet screen next to your face, in your pixel style. Use it for "
                       "short info the user wants to see: a list, a recipe step, a score, a number, a translation. "
                       "Weather, time, timers and search results are shown automatically; do not call this for those.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string", "description": "Short title (max 30 chars)"},
            "text": {"type": "string", "description": "Body text, max ~6 short lines, use newlines"},
            "icon": {"type": "string", "enum": ["info", "star", "heart", "music", "check", "clock", "sun", "cloud", "rain", "game"]},
            "mood": {"type": "string", "enum": ["happy", "excited", "love", "proud", "curious", "surprised", "sad", "confused", "wink"],
                     "description": "Optional facial expression for the robot while showing the card"},
        }, "required": ["title", "text"]},
    },
    {
        "name": "show_globe",
        "description": "Shows a rotating 3D globe on the tablet that turns to a place and marks it. Use when the user "
                       "asks where a country, continent, sea or far-away city is.",
        "parameters": {"type": "object", "properties": {
            "lat": {"type": "number", "description": "Latitude of the place"},
            "lon": {"type": "number", "description": "Longitude of the place"},
            "label": {"type": "string", "description": "Name to show, in the user's language"},
            "fact": {"type": "string", "description": "Optional one-line fact to show"},
        }, "required": ["lat", "lon", "label"]},
    },
    {
        "name": "show_map",
        "description": "Shows a street map (OpenStreetMap) of a place on the tablet with a marker. Use for cities, "
                       "addresses, buildings, routes nearby: anything where a detailed map helps.",
        "parameters": {"type": "object", "properties": {
            "lat": {"type": "number"}, "lon": {"type": "number"},
            "zoom": {"type": "integer", "description": "5 = country, 8 = region, 12 = city, 15 = neighbourhood, 17 = street"},
            "label": {"type": "string"},
        }, "required": ["lat", "lon", "label"]},
    },
    {
        "name": "show_picture",
        "description": "Shows a real picture on the tablet (Openverse photos, Wikipedia, Wikimedia Commons; checked by looking). Use kind=photo to show what "
                       "something looks like (animal, building, person, object) and kind=diagram for an explanation "
                       "image (how something works, anatomy, cycles, physics). Use it often when explaining things.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Search words in English, e.g. 'water cycle'"},
            "query_nl": {"type": "string", "description": "The same subject as a Dutch Wikipedia title, e.g. 'Waterkringloop'"},
            "kind": {"type": "string", "enum": ["photo", "diagram"]},
            "caption": {"type": "string", "description": "Short caption in the user's language"},
            "request": {"type": "string", "description": "What the user literally asked to see, in their own words "
                                                          "(with all details, e.g. 'patat met uitjes')"},
        }, "required": ["query", "kind", "request"]},
    },
    {
        "name": "generate_image",
        "description": "Lets Gemini draw a NEW picture (costs extra credits). ONLY use when the user explicitly asks "
                       "to draw, generate or make up a picture (\"teken\", \"genereer\", \"verzin een plaatje\"). "
                       "For 'show me a picture of X' ALWAYS use show_picture instead (free web search).",
        "parameters": {"type": "object", "properties": {
            "prompt": {"type": "string", "description": "Detailed description of the picture, in English"},
            "caption": {"type": "string", "description": "Short caption in the user's language"},
            "fallback_query": {"type": "string", "description": "English search words for a real picture if drawing fails"},
        }, "required": ["prompt"]},
    },
    {
        "name": "show_diagram",
        "description": "Draws a simple explanation scheme on the tablet in your pixel style: 2-6 short steps as a flow "
                       "or a cycle. Use for processes, recipes, how-to steps, cause and effect.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"},
            "steps": {"type": "array", "items": {"type": "string"}, "description": "2-6 very short steps (max 4 words each)"},
            "layout": {"type": "string", "enum": ["flow", "cycle"]},
        }, "required": ["title", "steps"]},
    },
    {
        "name": "watch_screen",
        "description": "Starts or stops WATCHING ALONG with the PC screen live. While on, you receive a fresh image "
                       "of the screen about every second whenever it changes, so you always see the current screen. "
                       "Use on=true when the user says 'kijk mee', 'meekijken', 'kijk naar mijn scherm terwijl ik...' "
                       "or wants help with something they are doing. Use on=false when they say stop or are done.",
        "parameters": {"type": "object", "properties": {"on": {"type": "boolean"}}, "required": ["on"]},
    },
    {
        "name": "look_at_screen",
        "description": "Takes a screenshot of the PC screen and shows it to you, so you can see and describe "
                       "what is on the screen or help with it.",
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string", "description": "What the user wants to know about the screen"}}},
    },
]


def make_card(name: str, args: Dict[str, Any], res: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Info-kaartje voor de tablet (pixelstijl) bij bepaalde tools."""
    data = res.get("data") if isinstance(res.get("data"), dict) else {}
    ok = bool(res.get("ok"))
    if name == "weather" and ok:
        cur = data.get("current") or {}
        days = data.get("days") or []
        return {"kind": "weather", "title": data.get("place", ""), "text": data.get("desc", ""),
                "temp": cur.get("temperature_2m"), "code": cur.get("weather_code"), "wind": cur.get("wind_speed_10m"),
                "min": days[0]["min"] if days else None, "max": days[0]["max"] if days else None,
                "rain": days[0]["rain"] if days else None, "days": days[:4]}
    if name == "get_time" and ok:
        return {"kind": "time", "title": "", "text": res.get("message", "")}
    if name == "set_timer" and ok:
        return {"kind": "timer", "title": str(args.get("label") or "Timer")[:30],
                "seconds": int(float(args.get("minutes", 0)) * 60), "text": res.get("message", "")}
    if name in ("set_volume", "change_volume", "mute") and ok:
        pct = args.get("percent")
        return {"kind": "volume", "title": "Volume", "percent": pct, "text": res.get("message", ""),
                "muted": bool(args.get("mute")) if name == "mute" else False}
    if name == "set_brightness" and ok:
        return {"kind": "volume", "title": "Helderheid", "percent": args.get("percent"), "text": res.get("message", ""), "icon": "sun"}
    if name in ("get_pc_status", "get_storage") and ok:
        return {"kind": "text", "icon": "info", "title": "Pc", "text": res.get("message", "")[:300]}
    return None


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


def search_answer(key: str, query: str) -> Dict[str, str]:
    """Webzoeken: Gemini + Google, met terugval op DuckDuckGo en Wikipedia (zie search.py)."""
    from .search import search
    return search(key, query)


WATCH_FPS = 1.0          # meekijken: hooguit zoveel beelden per seconde (aanbevolen voor Gemini Live)
WATCH_MAX_S = 15 * 60    # meekijken stopt vanzelf na een kwartier (scheelt quotum)
WATCH_CHANGE = 1.2       # gemiddeld grijswaarde-verschil waarboven het scherm "veranderd" is


def grab_screen_frame(max_side: int = 1024, quality: int = 60):
    """Schermbeeld als (jpeg-base64, kleine vingerafdruk om veranderingen te zien)."""
    from PIL import ImageGrab
    img = ImageGrab.grab()
    sig = img.resize((64, 36)).convert("L").tobytes()
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode("ascii"), sig


def frame_changed(a: Optional[bytes], b: bytes) -> bool:
    if a is None or len(a) != len(b):
        return True
    return sum(abs(x - y) for x, y in zip(a, b)) / len(b) > WATCH_CHANGE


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
        self.preferred = voice_model(self.cfg)
        self.model = self._pick_model()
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
        self.watch_task: Optional[asyncio.Task] = None

    # ------------------------------------------------------------------ bediening
    def start(self) -> None:
        if self.task is None or self.task.done():
            self.closed = False
            self.task = asyncio.ensure_future(self._run())

    async def stop(self) -> None:
        self.closed = True
        await self._set_watch(False, quiet=True)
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

    async def _visual(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        from . import visuals
        loop = asyncio.get_running_loop()
        label = str(args.get("label") or args.get("caption") or args.get("title") or "")[:60]
        try:
            if name == "show_globe":
                await self._card({"kind": "globe", "lat": float(args["lat"]), "lon": float(args["lon"]),
                                  "title": label, "text": str(args.get("fact") or "")[:140]})
                return {"ok": True, "result": "The globe is shown on the tablet."}
            if name == "show_diagram":
                steps = [str(x)[:40] for x in (args.get("steps") or [])][:6]
                if len(steps) < 2:
                    return {"ok": False, "message": "Give at least 2 steps."}
                await self._card({"kind": "diagram", "title": label, "steps": steps,
                                  "layout": "cycle" if args.get("layout") == "cycle" else "flow"})
                return {"ok": True, "result": "The diagram is shown on the tablet."}
            if name == "generate_image":
                prompt = str(args.get("prompt", ""))[:1000]
                self.agent.emit("log", text="Plaatje tekenen: %s" % prompt[:80], level="run")
                await self._state("thinking")
                model = str(self.cfg.get("image_model") or "")
                try:
                    res = await loop.run_in_executor(None, visuals.generate_image, self.key, prompt, model)
                    await self._card({"kind": "image", "title": label, "text": "", **res})
                    return {"ok": True, "result": "The drawing is shown on the tablet."}
                except visuals.VisualError as e:
                    q = str(args.get("fallback_query") or prompt)[:120]
                    try:
                        res = await loop.run_in_executor(None, functools.partial(
                            visuals.picture, q, "photo", "", key=self.key, request=self._asked(prompt)))
                    except visuals.VisualError:
                        return {"ok": False, "message": str(e)}
                    await self._card({"kind": "image", "title": label or res["title"], "text": "", "image": res["image"],
                                      "w": res["w"], "h": res["h"], "credit": res["credit"]})
                    return {"ok": True, "result": "Drawing was not possible (%s). A real picture of '%s' is shown "
                                                  "instead; tell the user briefly." % (str(e)[:120], res["title"])}
            self.agent.emit("log", text="Plaatje zoeken: %s" % (args.get("query") or label), level="run")
            if name == "show_map":
                lat, lon = float(args["lat"]), float(args["lon"])
                res = await loop.run_in_executor(None, visuals.osm_map, lat, lon, int(args.get("zoom") or 12))
                await self._card({"kind": "image", "title": label, "text": "", **res})
                return {"ok": True, "result": "The map is shown on the tablet."}
            await self._state("thinking")
            query = str(args.get("query", ""))
            request = self._asked(str(args.get("request") or args.get("caption") or query))
            try:
                res = await loop.run_in_executor(None, functools.partial(
                    visuals.picture, query, str(args.get("kind") or "photo"), str(args.get("query_nl") or ""),
                    key=self.key, request=request))
            except visuals.VisualError as e:
                if not str(e).startswith("NO_MATCH"):
                    raise
                self.agent.emit("log", text="Geen passend plaatje gevonden voor: %s" % request[:80], level="warn")
                return {"ok": False, "message": str(e)[:300] + ". Nothing was shown. You may try show_picture ONCE more "
                        "with other, more specific English search words. Otherwise tell the user honestly that you "
                        "could not find a fitting picture, and offer to draw one (generate_image) if they want."}
            caption = str(args.get("caption") or "") or res["title"]
            credit = res["credit"] + (" · gecontroleerd" if res.get("checked") else "")
            await self._card({"kind": "image", "title": caption[:60], "text": "", "image": res["image"],
                              "w": res["w"], "h": res["h"], "credit": credit})
            note = "" if res.get("checked") else " (Not verified by looking; describe it carefully.)"
            return {"ok": True, "result": "Shown on the tablet: %s. %s%s" % (res["title"], res.get("text", ""), note)}
        except (KeyError, ValueError, TypeError) as e:
            return {"ok": False, "message": "Bad parameters: %s" % e}
        except Exception as e:  # noqa: BLE001 - netwerk, geen plaatje gevonden
            log.warning("Visual %s mislukt: %s", name, e)
            return {"ok": False, "message": "Could not show it: %s" % str(e)[:150]}

    async def _set_watch(self, on: bool, quiet: bool = False) -> None:
        """Meekijken aan/uit: stuurt live schermbeelden naar Gemini zolang het aan staat."""
        running = self.watch_task is not None and not self.watch_task.done()
        if on and not running:
            self.watch_task = asyncio.ensure_future(self._watch_loop())
            self.agent.emit("log", text="Kijkt live mee met het scherm", level="run")
        elif not on and running:
            self.watch_task.cancel()
            self.watch_task = None
            self.agent.emit("log", text="Meekijken gestopt", level="info")
        elif not on:
            self.watch_task = None
        if not quiet and not self.closed:
            try:
                await self.client.send({"type": "voice_watch", "on": bool(on)})
            except Exception:  # noqa: BLE001
                pass

    async def _watch_loop(self) -> None:
        from websockets.exceptions import ConnectionClosed
        loop = asyncio.get_running_loop()
        last: Optional[bytes] = None
        last_sent = 0.0
        started = time.time()
        try:
            while not self.closed and time.time() - started < WATCH_MAX_S:
                t0 = time.time()
                cfg = self.agent.config
                if cfg.get("paused") or "screenshot" in (cfg.get("disabled_actions") or []):
                    break
                ws = self.ws
                if ws is not None:
                    jpeg, sig = await loop.run_in_executor(None, grab_screen_frame)
                    # Alleen bij verandering sturen; elke 20 s toch één, zodat Gemini zeker het actuele beeld heeft.
                    if frame_changed(last, sig) or t0 - last_sent > 20:
                        try:
                            await ws.send(json.dumps({"realtimeInput": {"video": {"mimeType": "image/jpeg", "data": jpeg}}}))
                            last, last_sent = sig, t0
                        except ConnectionClosed:
                            last = None   # na herverbinden meteen een nieuw beeld
                else:
                    last = None
                await asyncio.sleep(max(0.05, 1.0 / WATCH_FPS - (time.time() - t0)))
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log.warning("Meekijken gestopt: %s", e)
        if not self.closed:
            self.agent.emit("log", text="Meekijken gestopt", level="info")
            try:
                await self.client.send({"type": "voice_watch", "on": False})
            except Exception:  # noqa: BLE001
                pass

    def _asked(self, fallback: str) -> str:
        """Wat de gebruiker in deze beurt echt zei (het transcript), anders wat het model doorgaf."""
        said = "".join(self.in_buf).strip()
        if said and fallback and fallback.lower() not in said.lower():
            return "%s (search intent: %s)" % (said[:200], fallback[:120])
        return (said or fallback)[:300]

    async def _card(self, card: Dict[str, Any]) -> None:
        await self.client.send({"type": "voice_card", "card": card})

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

    def _chain(self) -> List[str]:
        return [self.preferred] + [m for m in VOICE_FALLBACKS if m != self.preferred]

    def _pick_model(self) -> str:
        now = time.time()
        for m in self._chain():
            if _voice_blocked.get(m, 0) <= now:
                return m
        return self.preferred

    def _fallback(self, why: str) -> bool:
        """Zet het huidige model even opzij en kies het volgende. False als er geen meer over is."""
        _voice_blocked[self.model] = time.time() + 3600
        nxt = self._pick_model()
        if _voice_blocked.get(nxt, 0) > time.time() or nxt == self.model:
            return False
        old, self.model = self.model, nxt
        self.resume_handle = None  # een sessie van een ander model kan niet hervat worden
        self.agent.emit("log", text="%s: %s → val terug op %s" % (why, old, nxt), level="warn")
        asyncio.ensure_future(self._state("connecting", "Limiet bereikt, ik schakel over naar een eenvoudiger model…"))
        return True

    def _fatal(self, reason: str) -> bool:
        low = reason.lower()
        msg = ""
        if "quota" in low or "429" in low or "resource_exhausted" in low:
            if self._fallback("Limiet op"):
                return False
        elif "not found" in low or "404" in low or ("model" in low and "support" in low):
            if self._fallback("Model niet beschikbaar"):
                return False
        if "api key" in low or "api_key" in low or "permission" in low or "401" in low or "403" in low:
            msg = "De Gemini API-key werkt niet. Controleer hem in de AI-instellingen op de pc."
        elif "not found" in low or "404" in low or ("model" in low and "support" in low):
            msg = "Het model %s ondersteunt geen live spraak met jouw sleutel. Kies een Live-model op de pc." % self.model
        elif "quota" in low or "429" in low or "resource_exhausted" in low:
            msg = "Het Gemini-limiet is voor alle spraakmodellen bereikt. Probeer het later opnieuw."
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
                found = await loop.run_in_executor(None, search_answer, self.key, q)
                text, ok = found["text"], True
                self.agent.emit("log", text="✓ Gezocht via %s" % found["source"], level="ok")
            except Exception as e:  # noqa: BLE001
                text, ok = "Zoeken mislukte: %s" % e, False
                self.agent.emit("log", text="✗ %s" % text, level="fail")
            await self.client.send({"type": "action_done", "id": "voice", "action": "web_search", "ok": ok, "message": q})
            if ok:
                short = re.sub(r"[*#`]+", "", text).strip()
                if short.startswith("Search results ("):
                    short = "\n".join(line.split(": ", 1)[-1] for line in short.splitlines()[1:3])
                await self._card({"kind": "text", "icon": "info", "title": q[:40],
                                  "text": short[:260] + ("…" if len(short) > 260 else "")})
            return {"ok": ok, "result": text}
        if name in ("show_globe", "show_map", "show_picture", "show_diagram", "generate_image"):
            return await self._visual(name, args)
        if name == "show_on_tablet":
            await self._card({"kind": "text", "icon": str(args.get("icon") or "info"), "title": str(args.get("title", ""))[:40],
                              "text": str(args.get("text", ""))[:400], "mood": str(args.get("mood") or "")})
            return {"ok": True, "result": "Shown on the tablet."}
        if name in ("look_at_screen", "watch_screen"):
            if self.agent.config.get("paused"):
                return {"ok": False, "message": "DeskBuddy is gepauzeerd op de pc."}
            if "screenshot" in (self.agent.config.get("disabled_actions") or []):
                return {"ok": False, "message": "Schermafbeeldingen staan uit op de pc."}
        if name == "watch_screen":
            on = args.get("on", True) not in (False, "false", 0)
            await self._set_watch(on)
            if on:
                return {"ok": True, "result": "You are now watching the PC screen live. Images arrive automatically "
                                              "about every second when something changes. ALWAYS answer from the newest "
                                              "image. Tell the user briefly that you are watching along."}
            return {"ok": True, "result": "Stopped watching the screen."}
        if name == "look_at_screen":
            self.agent.emit("log", text="Kijkt naar het scherm", level="run")
            jpeg, _ = await loop.run_in_executor(None, grab_screen_frame, 1280, 70)
            await ws.send(json.dumps({"realtimeInput": {"video": {"mimeType": "image/jpeg", "data": jpeg}}}))
            return {"ok": True, "result": "The current screenshot has been sent to you as an image. Look at it and "
                                          "answer the user's question about it briefly."}
        res = await self.agent.run_tool(self.client, "voice", name, args)
        card = make_card(name, args, res)
        if card:
            await self._card(card)
        text, _img = compact_result(res)
        try:
            return json.loads(text)
        except ValueError:
            return {"result": text}
