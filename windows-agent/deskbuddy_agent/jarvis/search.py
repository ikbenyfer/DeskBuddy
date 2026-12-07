"""Webzoeken voor de stemmodus, met terugval zodat het ook werkt als de Gemini-sleutel op het limiet zit.

1. Gemini met Google Search-grounding (zoals Mark-XLVI), meerdere modellen achter elkaar
   (op een gratis sleutel heeft elk model een eigen daglimiet).
2. DuckDuckGo (zonder sleutel), zoals de terugval in Mark-XLVI.
3. Wikipedia (zonder sleutel).
"""
from __future__ import annotations

import html
import json
import logging
import re
import time
import urllib.parse
import urllib.request
from typing import Dict, List

log = logging.getLogger("deskbuddy.search")

SEARCH_MODELS = ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest",
                 "gemini-flash-latest", "gemini-3-flash-preview"]
_blocked: Dict[str, float] = {}   # model -> tot wanneer overslaan (na 429)
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0 Safari/537.36")


def _gemini(key: str, query: str) -> str:
    from ..brain.llm_gemini import API, GeminiError, _http_json
    last = ""
    for m in SEARCH_MODELS:
        if _blocked.get(m, 0) > time.time():
            continue
        url = "%s/models/%s:generateContent?key=%s" % (API, m, urllib.parse.quote(key))
        try:
            prompt = ("Search the web and answer briefly in Dutch (max 4 short sentences, no markdown). "
                      "Question: " + query)
            data = _http_json(url, {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                                    "tools": [{"google_search": {}}]}, timeout=40)
        except GeminiError as e:
            last = str(e)
            if "429" in last or "quota" in last.lower() or "404" in last or "not found" in last.lower():
                _blocked[m] = time.time() + 900
                continue
            raise
        parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts).strip()
        if text:
            return text
    raise RuntimeError("Gemini-zoeken niet beschikbaar (%s)" % (last[:80] or "alle modellen op het limiet"))


def _strip(s: str) -> str:
    return html.unescape(re.sub(r"<.*?>", "", s)).strip()


def duckduckgo(query: str, n: int = 6) -> List[Dict[str, str]]:
    url = "https://html.duckduckgo.com/html/?kl=nl-nl&q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA, "Accept-Language": "nl,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=15) as r:
        page = r.read().decode("utf-8", "replace")
    titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', page, re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    out = []
    for t, s in zip(titles, snippets):
        t, s = _strip(t), _strip(s)
        if t and s:
            out.append({"title": t, "snippet": s})
        if len(out) >= n:
            break
    return out


def wikipedia(query: str) -> List[Dict[str, str]]:
    out = []
    for lang in ("nl", "en"):
        url = ("https://%s.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=2"
               "&gsrsearch=%s&prop=extracts&exintro=1&explaintext=1&exsentences=3" % (lang, urllib.parse.quote(query)))
        req = urllib.request.Request(url, headers={"User-Agent": "DeskBuddy (personal desk assistant)"})
        with urllib.request.urlopen(req, timeout=15) as r:
            pages = (json.loads(r.read().decode("utf-8")).get("query") or {}).get("pages", {}).values()
        for p in sorted(pages, key=lambda p: p.get("index", 9)):
            if p.get("extract"):
                out.append({"title": p.get("title", ""), "snippet": p["extract"].strip()[:500]})
        if out:
            break
    return out


def search(key: str, query: str, prefer_free: bool = True) -> Dict[str, str]:
    """Geeft {"text": antwoord of resultaten, "source": ...}. Gooit alleen als alles faalt.

    Standaard eerst gratis zoeken (DuckDuckGo, Wikipedia); het spraakmodel vat de resultaten zelf samen,
    dus dat kost geen extra Gemini-aanroep. Pas als dat niets oplevert: Gemini met Google-zoeken (kost quotum).
    """
    errors = []

    def free():
        for name, fn in (("DuckDuckGo", duckduckgo), ("Wikipedia", wikipedia)):
            try:
                hits = fn(query)
            except Exception as e:  # noqa: BLE001
                errors.append("%s: %s" % (name, str(e)[:80]))
                continue
            if hits:
                text = "\n".join("- %s: %s" % (h["title"], h["snippet"]) for h in hits)
                return {"text": "Search results (%s):\n%s" % (name, text), "source": name}
        return None

    def paid():
        if not key:
            return None
        try:
            return {"text": _gemini(key, query)[:3000], "source": "Google (Gemini)"}
        except Exception as e:  # noqa: BLE001
            errors.append(str(e)[:100])
            log.info("Gemini-zoeken mislukt: %s", e)
            return None

    for step in ((free, paid) if prefer_free else (paid, free)):
        r = step()
        if r:
            return r
    raise RuntimeError("Zoeken mislukt: " + "; ".join(errors))
