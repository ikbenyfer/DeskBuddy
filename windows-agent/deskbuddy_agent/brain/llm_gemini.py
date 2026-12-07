"""Brein via Google Gemini: Live API (WebSocket, bijv. Gemini 3.x Flash Live) of gewone generateContent.

Modellen met "live" in de naam gaan via de Live API (BidiGenerateContent). De Live-modellen zijn
spraakmodellen; als tekst-uitvoer niet wordt ondersteund vragen we audio + transcriptie en gebruiken
we alleen de transcriptie (de telefoon spreekt zelf). Andere modellen gaan via REST.
"""
from __future__ import annotations

import asyncio
import json
import logging
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from . import BrainSession, Reply, Turn, detect_lang
from .llm_common import compact_result, remember_to_update, tool_specs, trim_history
from .prompts import split_mood, system_prompt

log = logging.getLogger("deskbuddy.brain.gemini")

API = "https://generativelanguage.googleapis.com/v1beta"
LIVE_WS = ("wss://generativelanguage.googleapis.com/ws/"
           "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")
DEFAULT_MODEL = "gemini-3.1-flash-live-preview"

_SCHEMA_KEYS = {"type", "description", "properties", "required", "enum", "items", "minimum", "maximum", "format", "nullable"}


class GeminiError(Exception):
    pass


def clean_schema(s: Any) -> Any:
    """Gemini accepteert een subset van JSON-schema."""
    if not isinstance(s, dict):
        return s
    out = {}
    for k, v in s.items():
        if k not in _SCHEMA_KEYS:
            continue
        if k == "properties":
            out[k] = {pk: clean_schema(pv) for pk, pv in v.items()}
        elif k == "items":
            out[k] = clean_schema(v)
        elif k == "enum":
            out[k] = [str(x) for x in v]
        else:
            out[k] = v
    if out.get("type") == "object" and not out.get("properties"):
        out.pop("required", None)
        out["properties"] = {}
    return out


def function_declarations(disabled: List[str]) -> List[Dict[str, Any]]:
    decls = []
    for t in tool_specs(disabled):
        params = clean_schema(t.get("parameters") or {"type": "object", "properties": {}})
        d = {"name": t["name"], "description": t["description"]}
        if params.get("properties"):
            d["parameters"] = params
        decls.append(d)
    return decls


def _http_json(url: str, body: Optional[Dict[str, Any]] = None, timeout: int = 90) -> Dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            msg = ""
        raise GeminiError("HTTP %s %s" % (e.code, msg)) from e


def list_models(key: str) -> List[Dict[str, Any]]:
    """Alle modellen die deze API-key mag gebruiken, met of ze Live (bidi) of tekst ondersteunen."""
    out, token = [], ""
    for _ in range(10):
        url = API + "/models?pageSize=200&key=" + urllib.parse.quote(key) + ("&pageToken=" + token if token else "")
        data = _http_json(url, timeout=20)
        for m in data.get("models", []):
            methods = m.get("supportedGenerationMethods", [])
            live = "bidiGenerateContent" in methods
            text = "generateContent" in methods
            if live or text:
                out.append({"name": m["name"].split("/", 1)[-1], "label": m.get("displayName", ""),
                            "live": live, "text": text})
        token = data.get("nextPageToken", "")
        if not token:
            break
    out.sort(key=lambda m: (not m["live"], m["name"]))
    return out


class GeminiBrain:
    name = "gemini"
    _modality: Dict[str, str] = {}   # per model: "TEXT" of "AUDIO" (onthouden wat werkt)

    def __init__(self, cfg: Dict[str, Any]):
        self.key = (cfg.get("gemini_api_key") or "").strip()
        self.model = (cfg.get("gemini_model") or DEFAULT_MODEL).strip().removeprefix("models/")
        self.disabled = cfg.get("_disabled", [])
        self.pc_name = cfg.get("_pc_name", "pc")

    @property
    def live(self) -> bool:
        return "live" in self.model

    # ------------------------------------------------------------------ gedeeld
    async def _run_calls(self, turn: Turn, calls: List[Dict[str, Any]], st: Dict[str, Any]) -> List[Dict[str, Any]]:
        responses = []
        for c in calls:
            name, args = c.get("name", ""), c.get("args") or {}
            if name == "remember":
                st["memory"].append(remember_to_update(args))
                resp: Dict[str, Any] = {"ok": True}
            else:
                res = await turn.run_tool(name, args if isinstance(args, dict) else {})
                st["done"].append({"action": name, "params": args, "ok": res.get("ok"), "message": res.get("message")})
                st["fail"] = st["fail"] or not res.get("ok")
                text, img = compact_result(res)
                st["image"] = img or st["image"]
                resp = json.loads(text) if text.startswith("{") and text.endswith("}") else {"result": text}
            r = {"name": name, "response": resp}
            if c.get("id"):
                r["id"] = c["id"]
            responses.append(r)
        return responses

    async def handle(self, turn: Turn, session: BrainSession) -> Reply:
        lang = detect_lang(turn.text)
        st: Dict[str, Any] = {"memory": [], "done": [], "fail": False, "image": None}
        system = system_prompt(turn.context or {}, self.pc_name)
        history: List[Dict[str, Any]] = list(session.history)
        try:
            if self.live:
                final = await self._handle_live(turn, system, history, st)
            else:
                final = await self._handle_rest(turn, system, history, st)
        except GeminiError as e:
            log.warning("Gemini faalde: %s", e)
            m = str(e)
            if "API key" in m or "403" in m or "401" in m or ("400" in m and "key" in m.lower()):
                return Reply("Mijn Gemini-sleutel werkt niet. Controleer de API-key in de AI-instellingen.", "sad", lang=lang)
            if "429" in m or "quota" in m.lower():
                return Reply("Gemini zegt dat het limiet bereikt is. Probeer het zo nog eens.", "sad", lang=lang)
            if "404" in m or "not found" in m.lower():
                return Reply("Het Gemini-model '%s' bestaat niet of is niet beschikbaar voor jouw sleutel." % self.model, "confused", lang=lang)
            return Reply("Gemini gaf een fout: %s" % m[:160], "sad", lang=lang)
        except (OSError, asyncio.TimeoutError) as e:
            log.warning("Gemini onbereikbaar: %s", e)
            return Reply("Ik kan Gemini niet bereiken. Is de pc online?", "sad", lang=lang)
        history += [{"role": "user", "parts": [{"text": turn.text}]},
                    {"role": "model", "parts": [{"text": final or "Klaar."}]}]
        session.history = trim_history(history, lambda m: m.get("role") == "user")
        text, mood = split_mood(final or "Klaar!", "confused" if st["fail"] else "happy")
        return Reply(text, mood, st["memory"], st["image"], lang, st["done"])

    # ------------------------------------------------------------------ REST
    async def _handle_rest(self, turn: Turn, system: str, history: List[Dict[str, Any]], st: Dict[str, Any]) -> str:
        contents = history + [{"role": "user", "parts": [{"text": turn.text}]}]
        body_base = {"systemInstruction": {"parts": [{"text": system}]},
                     "tools": [{"functionDeclarations": function_declarations(self.disabled)}],
                     "generationConfig": {"temperature": 0.5}}
        url = "%s/models/%s:generateContent?key=%s" % (API, self.model, urllib.parse.quote(self.key))
        loop = asyncio.get_running_loop()
        for _ in range(10):
            data = await loop.run_in_executor(None, _http_json, url, {**body_base, "contents": contents})
            cands = data.get("candidates") or []
            if not cands:
                reason = (data.get("promptFeedback") or {}).get("blockReason", "")
                return "Daar kan ik je niet mee helpen." if reason else ""
            parts = (cands[0].get("content") or {}).get("parts") or []
            contents.append({"role": "model", "parts": parts})
            calls = [p["functionCall"] for p in parts if "functionCall" in p]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            if not calls:
                return text
            if text.strip():
                t, _ = split_mood(text, "thinking")
                if t:
                    await turn.say(t)
            resps = await self._run_calls(turn, calls, st)
            contents.append({"role": "user", "parts": [{"functionResponse": r} for r in resps]})
        return "Ik ben gestopt na te veel stappen."

    # ------------------------------------------------------------------ Live API
    async def _handle_live(self, turn: Turn, system: str, history: List[Dict[str, Any]], st: Dict[str, Any]) -> str:
        first = self._modality.get(self.model, "TEXT")
        order = [first] + [m for m in ("TEXT", "AUDIO") if m != first]
        last_err: Optional[Exception] = None
        for modality in order:
            try:
                text = await asyncio.wait_for(self._live_session(turn, system, history, st, modality), timeout=150)
                self._modality[self.model] = modality
                return text
            except _ModalityRejected as e:
                last_err = e
                log.info("Live-model %s accepteert %s niet (%s), probeer andere modus", self.model, modality, e)
                continue
        raise GeminiError(str(last_err) if last_err else "Live-sessie mislukt")

    async def _live_session(self, turn: Turn, system: str, history: List[Dict[str, Any]], st: Dict[str, Any],
                            modality: str) -> str:
        from websockets.asyncio.client import connect
        from websockets.exceptions import ConnectionClosed

        setup: Dict[str, Any] = {
            "model": "models/" + self.model,
            "generationConfig": {"responseModalities": [modality]},
            "systemInstruction": {"parts": [{"text": system}]},
            "tools": [{"functionDeclarations": function_declarations(self.disabled)}],
        }
        if modality == "AUDIO":
            setup["outputAudioTranscription"] = {}
        url = LIVE_WS + "?key=" + urllib.parse.quote(self.key)
        text_parts: List[str] = []
        transcript: List[str] = []
        acted = False
        try:
            kw = {"ssl": ssl.create_default_context()} if url.startswith("wss:") else {}
            async with connect(url, max_size=16 << 20, open_timeout=20, **kw) as ws:
                await ws.send(json.dumps({"setup": setup}))
                msg = await self._recv(ws)
                if "setupComplete" not in msg:
                    raise GeminiError("Onverwacht antwoord op setup: %s" % str(msg)[:200])
                if history:
                    await ws.send(json.dumps({"clientContent": {"turns": history, "turnComplete": False}}))
                # Gemini 3.x Live: gesprekstekst gaat via realtimeInput.
                await ws.send(json.dumps({"realtimeInput": {"text": turn.text}}))
                while True:
                    msg = await self._recv(ws)
                    if "toolCall" in msg:
                        calls = msg["toolCall"].get("functionCalls") or []
                        spoken = "".join(text_parts + transcript).strip()
                        if spoken and not acted:
                            t, _ = split_mood(spoken, "thinking")
                            if t:
                                await turn.say(t)
                        text_parts.clear(); transcript.clear()
                        acted = True
                        resps = await self._run_calls(turn, calls, st)
                        await ws.send(json.dumps({"toolResponse": {"functionResponses": resps}}))
                        continue
                    sc = msg.get("serverContent")
                    if sc:
                        for p in (sc.get("modelTurn") or {}).get("parts") or []:
                            if p.get("text") and not p.get("thought"):
                                text_parts.append(p["text"])
                        tr = (sc.get("outputTranscription") or {}).get("text")
                        if tr:
                            transcript.append(tr)
                        if sc.get("turnComplete"):
                            break
                    if "goAway" in msg:
                        break
        except ConnectionClosed as e:
            reason = (e.rcvd.reason if e.rcvd else "") or str(e)
            low = reason.lower()
            if "modalit" in low or ("response" in low and ("text" in low or "audio" in low)):
                raise _ModalityRejected(reason) from e
            if text_parts or transcript:
                pass  # verbinding sloot na een antwoord: gebruik wat we hebben
            else:
                raise GeminiError(reason or "Live-verbinding gesloten") from e
        except OSError as e:
            if "401" in str(e) or "403" in str(e):
                raise GeminiError("API key ongeldig (%s)" % e) from e
            raise
        return ("".join(text_parts) if text_parts else "".join(transcript)).strip()

    @staticmethod
    async def _recv(ws) -> Dict[str, Any]:
        raw = await asyncio.wait_for(ws.recv(), timeout=90)
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode("utf-8")
        data = json.loads(raw)
        if "error" in data:
            raise GeminiError(str(data["error"])[:300])
        return data


class _ModalityRejected(Exception):
    pass


def test_key(key: str, model: str) -> Tuple[bool, str]:
    """Snelle controle voor de instellingen: bestaat de sleutel en het model?"""
    try:
        models = list_models(key)
    except GeminiError as e:
        return False, "Sleutel werkt niet: %s" % e
    except OSError as e:
        return False, "Geen verbinding met Google: %s" % e
    names = {m["name"] for m in models}
    if model in names:
        kind = "Live" if any(m["name"] == model and m["live"] for m in models) else "tekst"
        return True, "Sleutel werkt. Model %s is beschikbaar (%s)." % (model, kind)
    live = [m["name"] for m in models if m["live"]]
    return False, "Sleutel werkt, maar model %s staat niet in je lijst.%s" % (
        model, (" Live-modellen: " + ", ".join(live[:6])) if live else "")
