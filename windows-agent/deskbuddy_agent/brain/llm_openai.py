"""Brein via een OpenAI-compatibel endpoint (Ollama, LM Studio, OpenAI, Groq, ...)."""
from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.request
from typing import Any, Dict, List

from . import BrainSession, Reply, Turn, detect_lang
from .llm_common import compact_result, remember_to_update, tool_specs, trim_history
from .prompts import split_mood, system_prompt

log = logging.getLogger("deskbuddy.brain.openai")


class OpenAIBrain:
    name = "openai"

    def __init__(self, cfg: Dict[str, Any]):
        self.base = cfg["openai_base_url"].rstrip("/")
        self.key = cfg.get("openai_api_key") or ""
        self.model = cfg.get("openai_model") or "llama3.1"
        self.disabled = cfg.get("_disabled", [])
        self.pc_name = cfg.get("_pc_name", "pc")

    def _post(self, body: Dict[str, Any]) -> Dict[str, Any]:
        req = urllib.request.Request(self.base + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": "Bearer " + self.key} if self.key else {})})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))

    async def handle(self, turn: Turn, session: BrainSession) -> Reply:
        lang = detect_lang(turn.text)
        tools = [{"type": "function", "function": t} for t in tool_specs(self.disabled)]
        messages: List[Dict[str, Any]] = list(session.history) + [{"role": "user", "content": turn.text}]
        system = {"role": "system", "content": system_prompt(turn.context or {}, self.pc_name)}
        memory_updates, image, done, any_fail, final = [], None, [], False, ""
        loop = asyncio.get_running_loop()
        try:
            for _ in range(10):
                data = await loop.run_in_executor(None, self._post, {"model": self.model, "messages": [system] + messages,
                                                                    "tools": tools, "temperature": 0.4})
                msg = data["choices"][0]["message"]
                calls = msg.get("tool_calls") or []
                messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
                if not calls:
                    final = msg.get("content") or ""
                    break
                if msg.get("content"):
                    t, _ = split_mood(msg["content"], "thinking")
                    if t:
                        await turn.say(t)
                for c in calls:
                    fn = c.get("function", {})
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except ValueError:
                        args = {}
                    if fn.get("name") == "remember":
                        memory_updates.append(remember_to_update(args))
                        content = '{"ok": true}'
                    else:
                        res = await turn.run_tool(fn.get("name", ""), args if isinstance(args, dict) else {})
                        done.append({"action": fn.get("name"), "params": args, "ok": res.get("ok"), "message": res.get("message")})
                        any_fail = any_fail or not res.get("ok")
                        content, img = compact_result(res)
                        image = img or image
                    messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": content})
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            log.warning("OpenAI-compatibel endpoint faalde: %s", e)
            return Reply("Ik kan het AI-model op %s niet bereiken." % self.base, "sad", lang=lang)
        session.history = trim_history(messages, lambda m: m.get("role") == "user")
        text, mood = split_mood(final or "Klaar!", "confused" if any_fail else "happy")
        return Reply(text, mood, memory_updates, image, lang, done)
