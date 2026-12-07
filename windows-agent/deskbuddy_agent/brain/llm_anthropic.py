"""Brein via Claude (officiële Anthropic Python SDK, tool use)."""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from . import BrainSession, Reply, Turn, detect_lang
from .llm_common import compact_result, remember_to_update, tool_specs, trim_history
from .prompts import split_mood, system_prompt

log = logging.getLogger("deskbuddy.brain.anthropic")

# Modellen die server-side refusal-fallbacks ondersteunen
FALLBACK_MODELS = ("claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5")
MAX_STEPS = 10


class AnthropicBrain:
    name = "anthropic"

    def __init__(self, cfg: Dict[str, Any]):
        import anthropic
        self.anthropic = anthropic
        self.client = anthropic.AsyncAnthropic(api_key=cfg["anthropic_api_key"], max_retries=2, timeout=90.0)
        self.model = cfg.get("anthropic_model") or "claude-opus-5-5"
        self.effort = cfg.get("anthropic_effort") or "low"
        self.disabled: List[str] = cfg.get("_disabled", [])
        self.pc_name = cfg.get("_pc_name", "pc")

    def _tools(self):
        return [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
                for t in tool_specs(self.disabled)]

    async def _create(self, system: str, messages: List[Any]):
        kwargs: Dict[str, Any] = dict(model=self.model, max_tokens=8000, system=system, tools=self._tools(),
                                      messages=messages, output_config={"effort": self.effort})
        if self.model in FALLBACK_MODELS:
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
            return await self.client.beta.messages.create(**kwargs)
        return await self.client.messages.create(**kwargs)

    async def handle(self, turn: Turn, session: BrainSession) -> Reply:
        A = self.anthropic
        lang = detect_lang(turn.text)
        system = system_prompt(turn.context or {}, self.pc_name)
        messages: List[Any] = list(session.history) + [{"role": "user", "content": turn.text}]
        memory_updates, image, done, any_fail = [], None, [], False
        final_text = ""
        try:
            for _step in range(MAX_STEPS):
                resp = await self._create(system, messages)
                if resp.stop_reason == "refusal":
                    final_text = "Sorry, daar kan ik je niet mee helpen."
                    break
                messages.append({"role": "assistant", "content": resp.content})
                texts = [b.text for b in resp.content if getattr(b, "type", "") == "text" and b.text.strip()]
                uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
                if resp.stop_reason != "tool_use" or not uses:
                    final_text = " ".join(texts)
                    break
                for t in texts:
                    clean, _ = split_mood(t, "thinking")
                    if clean:
                        await turn.say(clean)
                results = []
                for u in uses:
                    args = u.input if isinstance(u.input, dict) else {}
                    if u.name == "remember":
                        memory_updates.append(remember_to_update(args))
                        content = '{"ok": true, "message": "Opgeslagen in het geheugen."}'
                    else:
                        res = await turn.run_tool(u.name, args)
                        done.append({"action": u.name, "params": args, "ok": res.get("ok"), "message": res.get("message")})
                        any_fail = any_fail or not res.get("ok")
                        content, img = compact_result(res)
                        image = img or image
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": content})
                messages.append({"role": "user", "content": results})
            else:
                final_text = "Dat waren veel stappen; ik ben gestopt om veilig te blijven."
        except A.AuthenticationError:
            return Reply("Mijn AI-sleutel werkt niet. Controleer de API-key in de AI-instellingen.", "sad", lang=lang)
        except A.RateLimitError:
            return Reply("Mijn AI-brein is even overbelast. Probeer het zo nog eens.", "confused", lang=lang)
        except A.APIConnectionError:
            return Reply("Ik kan mijn AI-brein niet bereiken. Is er internet? Vaste opdrachten werken in de offline modus.",
                         "sad", lang=lang)
        except A.APIStatusError as e:
            log.warning("Anthropic API-fout: %s", e)
            return Reply("Mijn AI-brein gaf een foutmelding (%s)." % e.status_code, "confused", lang=lang)
        # Alleen complete beurten bewaren (beginnend met een tekstbericht van de gebruiker)
        session.history = trim_history(messages, lambda m: m.get("role") == "user" and isinstance(m.get("content"), str))
        text, mood = split_mood(final_text or "Klaar!", "confused" if any_fail else "happy")
        return Reply(text, mood, memory_updates, image, lang, done)
