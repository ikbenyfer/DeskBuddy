"""Het 'brein' van DeskBuddy: begrijpt taal, plant acties en voert ze via de allowlist uit.

Providers:
  offline   - regelgebaseerde Nederlandse/Engelse parser (geen internet nodig)
  anthropic - Claude via de officiële Anthropic Python SDK (tool use)
  openai    - elk OpenAI-compatibel endpoint (Ollama, LM Studio, OpenAI, ...)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

log = logging.getLogger("deskbuddy.brain")

# tool_runner(name, params) -> result dict ; say(text) -> stuurt tussentijdse tekst naar de telefoon
ToolRunner = Callable[[str, Dict[str, Any]], Awaitable[Dict[str, Any]]]
SayFn = Callable[[str], Awaitable[None]]


@dataclass
class Turn:
    text: str
    context: Dict[str, Any]          # geheugen van de telefoon: buddy_name, user_name, favorites, facts, prefs
    run_tool: ToolRunner
    say: SayFn


@dataclass
class Reply:
    say: str
    mood: str = "happy"              # zie Android Expression-namen
    memory_updates: List[Dict[str, Any]] = field(default_factory=list)
    image_b64: Optional[str] = None
    lang: str = "nl"
    actions: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = {"say": self.say, "mood": self.mood, "memory_updates": self.memory_updates,
             "lang": self.lang, "actions": self.actions}
        if self.image_b64:
            d["image_b64"] = self.image_b64
        return d


class BrainSession:
    """Gespreksstatus per verbonden apparaat."""

    def __init__(self):
        self.history: List[Any] = []          # provider-specifieke berichten
        self.pending: Optional[Dict[str, Any]] = None  # voorstel dat op 'ja' wacht (offline)
        self.last_results: List[str] = []
        self.provider_key = ""

    def reset(self):
        self.history.clear()
        self.pending = None


def detect_lang(text: str) -> str:
    import re
    words = re.findall(r"[a-z']+", text.lower())
    en = {"the", "my", "please", "what", "how", "can", "you", "to", "set", "turn", "make", "close",
          "i", "want", "much", "are", "on", "of", "and", "it", "this", "that", "with", "for", "do", "lock",
          "file", "folder", "called", "named", "hello", "hi", "thanks", "yes", "no", "an"}
    nl = {"de", "het", "mijn", "een", "wat", "hoe", "zet", "maak", "je", "op", "naar", "ik", "wil", "hoeveel",
          "sluit", "is", "van", "en", "dit", "dat", "met", "voor", "doe", "zachter", "harder", "vergrendel",
          "bestand", "map", "genaamd", "hallo", "hoi", "bedankt", "ja", "nee", "alsjeblieft", "graag", "jij", "u"}
    s_en = sum(1 for w in words if w in en and w not in nl)
    s_nl = sum(1 for w in words if w in nl and w not in en)
    return "en" if s_en > s_nl else "nl"


def make_provider(ai_cfg: Dict[str, Any]):
    p = ai_cfg.get("provider", "offline")
    if p == "anthropic" and ai_cfg.get("anthropic_api_key"):
        from .llm_anthropic import AnthropicBrain
        return AnthropicBrain(ai_cfg)
    if p == "gemini" and ai_cfg.get("gemini_api_key"):
        from .llm_gemini import GeminiBrain
        return GeminiBrain(ai_cfg)
    if p == "openai" and ai_cfg.get("openai_base_url"):
        from .llm_openai import OpenAIBrain
        return OpenAIBrain(ai_cfg)
    from .rules import RuleBrain
    return RuleBrain()
