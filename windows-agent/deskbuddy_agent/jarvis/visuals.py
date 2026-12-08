"""Plaatjes voor de tablet: foto's en uitlegplaatjes (Wikipedia / Wikimedia Commons) en kaarten (OpenStreetMap).

Alles wordt op de pc opgehaald en verkleind tot een JPEG, zodat de tablet alleen hoeft te tonen.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import math
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .. import VERSION

UA = {"User-Agent": "DeskBuddy/%s (personal desk assistant; https://github.com/ikbenyfer)" % VERSION}
MAX_SIDE = 960
MIN_SCORE = 8   # plaatjescontrole: minimaal 8 van 10, anders liever niets laten zien
log = logging.getLogger("deskbuddy.visuals")


class VisualError(Exception):
    pass


def _get(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _json(url: str) -> Dict[str, Any]:
    return json.loads(_get(url).decode("utf-8"))


def to_jpeg_b64(data: bytes, max_side: int = MAX_SIDE) -> Tuple[str, int, int]:
    from PIL import Image
    img = Image.open(io.BytesIO(data))
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))  # transparante diagrammen op wit
        bg.paste(img, mask=img.split()[-1])
        img = bg
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("ascii"), img.width, img.height


# ---------------------------------------------------------------- foto's en uitlegplaatjes
def _wiki(lang: str, query: str, n: int = 3) -> List[Dict[str, str]]:
    url = ("https://%s.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=5&gsrsearch=%s"
           "&prop=pageimages|extracts&exintro=1&explaintext=1&exsentences=2&piprop=thumbnail&pithumbsize=%d"
           % (lang, urllib.parse.quote(query), MAX_SIDE))
    pages = sorted((_json(url).get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        src = (p.get("thumbnail") or {}).get("source")
        if src:
            out.append({"url": src, "title": p.get("title", ""), "text": (p.get("extract") or "").strip(),
                        "credit": "Wikipedia (%s)" % lang})
        if len(out) >= n:
            break
    return out


def _commons(query: str, n: int = 5) -> List[Dict[str, str]]:
    url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6"
           "&gsrlimit=12&gsrsearch=%s&prop=imageinfo&iiprop=url|mime&iiurlwidth=%d"
           % (urllib.parse.quote(query), MAX_SIDE))
    pages = sorted((_json(url).get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        src = info.get("thumburl") or info.get("url")
        title = p.get("title", "").removeprefix("File:").rsplit(".", 1)[0].replace("_", " ")
        if re.search(r"[-_ (](?!en\b|nl\b)[a-z]{2}\)?$", title):
            continue  # versie in een andere taal (bv. "...-vi")
        if src and info.get("mime", "").startswith("image/"):
            out.append({"url": src, "title": title, "text": "", "credit": "Wikimedia Commons"})
        if len(out) >= n:
            break
    return out


def _openverse(query: str, n: int = 8) -> List[Dict[str, str]]:
    """Openverse (openverse.org): honderden miljoenen vrije foto's (o.a. Flickr), zonder sleutel of account."""
    url = "https://api.openverse.org/v1/images/?page_size=%d&mature=false&q=%s" % (n + 4, urllib.parse.quote_plus(query))
    out = []
    for r in _json(url).get("results") or []:
        src = r.get("url") or r.get("thumbnail")
        if not src or r.get("mature"):
            continue
        by = (r.get("creator") or "").strip()
        out.append({"url": src, "alt": r.get("thumbnail") or "", "title": (r.get("title") or query).strip(),
                    "text": "", "credit": "Openverse" + (" · %s" % by[:30] if by else "")})
        if len(out) >= n:
            break
    return out


def candidates(query: str, kind: str = "photo", query_nl: str = "") -> List[Dict[str, str]]:
    """Verzamelt mogelijke plaatjes uit Openverse, Wikipedia (nl/en) en Wikimedia Commons (alles zonder sleutel)."""
    from concurrent.futures import ThreadPoolExecutor
    jobs = [lambda: _openverse(query + (" diagram" if kind == "diagram" else ""))]
    if query_nl:
        jobs.append(lambda: _wiki("nl", query_nl))
    jobs.append(lambda: _wiki("en", query))
    jobs.append(lambda: _commons(query + (" diagram" if kind == "diagram" else "")))
    if kind == "diagram":
        jobs.append(lambda: _commons(query))

    def safe(fn):
        try:
            return fn()
        except Exception:  # noqa: BLE001
            return []
    with ThreadPoolExecutor(max_workers=5) as ex:
        groups = list(ex.map(safe, jobs))
    # Om en om uit elke bron, zodat elke bron een kans krijgt binnen het maximum.
    seen, out = set(), []
    for i in range(max((len(g) for g in groups), default=0)):
        for g in groups:
            if i < len(g):
                key = g[i]["url"].split("?")[0]
                if key not in seen:
                    seen.add(key)
                    out.append(g[i])
    return out[:14]


def _download_all(cands: List[Dict[str, str]]) -> List[Tuple[Dict[str, str], bytes]]:
    from concurrent.futures import ThreadPoolExecutor

    def dl(c):
        for u in (c["url"], c.get("alt")):
            if u:
                try:
                    data = _get(u, timeout=8)
                    to_jpeg_b64(data, max_side=32)   # alleen plaatjes die we echt kunnen openen
                    return c, data
                except Exception:  # noqa: BLE001 - traag, kapot of geen bitmap (bv. svg)
                    pass
        return c, b""
    with ThreadPoolExecutor(max_workers=max(1, len(cands))) as ex:   # alles tegelijk: hooguit ~8 s
        return [(c, b) for c, b in ex.map(dl, cands) if b]


CHECK_MODELS = ["gemini-2.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-2.5-flash"]
_check_blocked: Dict[str, float] = {}


def check_pictures(key: str, request: str, images: List[bytes], titles: List[str]) -> Optional[int]:
    """Laat een goedkoop Gemini-model met beeldherkenning kijken welk plaatje echt past.

    Geeft de index, -1 als geen enkel plaatje past, of None als controleren niet lukt (bv. limiet op).
    Alle plaatjes gaan klein (384 px) in één aanroep, dat kost weinig.
    """
    import time
    from ..brain.llm_gemini import API, GeminiError, _http_json
    if not key or not images:
        return None
    parts: List[Dict[str, Any]] = [{"text": (
        "The user asked to see a picture of: \"%s\".\n"
        "Below are %d candidate images, numbered 0 to %d (with their file titles).\n"
        "Be STRICT. For EVERY image, first write in a few words what the main subject of the picture really is "
        "(ignore the title if the picture shows something else), then give a score from 0 to 10:\n"
        "10 = the main subject is exactly what was asked, with all requested details visible.\n"
        "5 = related, a different specific thing, the asked thing is only a side element, or a detail is missing.\n"
        "0 = something else.\n"
        "Examples: for 'fries with onions', a stew with fries scores 4 and plain fries score 3; "
        "for 'a map of the VOC trade routes' (many routes), a map of one explorer's voyage scores 4.\n"
        "Answer only JSON: {\"images\": [{\"sees\": \"<max 8 words>\", \"score\": <0-10>}, ... one per image in order]}"
        % (request, len(images), len(images) - 1))}]
    for i, (img, title) in enumerate(zip(images, titles)):
        b64, _, _ = to_jpeg_b64(img, max_side=384)
        parts.append({"text": "Image %d (title: %s):" % (i, title[:80])})
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": b64}})
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    for m in CHECK_MODELS:
        if _check_blocked.get(m, 0) > time.time():
            continue
        try:
            d = _http_json("%s/models/%s:generateContent?key=%s" % (API, m, urllib.parse.quote(key)), body, timeout=40)
        except GeminiError as e:
            if any(x in str(e) for x in ("429", "404")) or "quota" in str(e).lower():
                _check_blocked[m] = time.time() + 900
            continue   # ander model proberen
        except OSError:
            continue
        txt = "".join(p.get("text", "") for p in
                      (((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []))
        scores = [float(x) for x in re.findall(r'"score"\s*:\s*(-?\d+(?:\.\d+)?)', txt)][:len(images)]
        sees = re.findall(r'"sees"\s*:\s*"([^"]*)"', txt)
        log.info("Plaatjescontrole (%s) voor '%s': %s", m, request[:60],
                 "; ".join("%d=%g %s" % (i, sc, sees[i] if i < len(sees) else "") for i, sc in enumerate(scores)))
        if len(scores) < len(images):
            continue   # onvolledig antwoord: ander model proberen
        best = max(range(len(scores)), key=lambda i: (scores[i], -i))
        return best if scores[best] >= MIN_SCORE else -1
    return None


def _word_score(request: str, title: str) -> int:
    words = {w for w in re.findall(r"[a-zÀ-ɏ]{3,}", request.lower())}
    t = title.lower()
    return sum(1 for w in words if w in t)


def picture(query: str, kind: str = "photo", query_nl: str = "", key: str = "", request: str = "") -> Dict[str, Any]:
    """Zoekt een plaatje dat echt klopt: meerdere kandidaten ophalen en laten controleren.

    kind = photo (iets laten zien) of diagram (uitleg/schema).
    """
    cands = candidates(query, kind, query_nl)
    got = _download_all(cands)
    if not got:
        raise VisualError("Geen plaatje gevonden voor '%s'" % query)
    request = request or query
    verdict = check_pictures(key, request, [b for _, b in got], [c["title"] for c, _ in got])
    if verdict == -1:
        raise VisualError("NO_MATCH: none of the %d pictures found really shows '%s' (titles: %s)"
                          % (len(got), request, "; ".join(c["title"] for c, _ in got[:6])))
    if verdict is None:
        # Controleren lukte niet (limiet): kies het plaatje waarvan de titel het best past.
        verdict = max(range(len(got)), key=lambda i: (_word_score(request + " " + query, got[i][0]["title"]), -i))
        checked = False
    else:
        checked = True
    c, data = got[verdict]
    b64, w, h = to_jpeg_b64(data)
    return {"image": b64, "w": w, "h": h, "title": c["title"], "text": c["text"][:240], "credit": c["credit"],
            "checked": checked}


# ---------------------------------------------------------------- kaart (OpenStreetMap-tegels)
def _tile_xy(lat: float, lon: float, z: int) -> Tuple[float, float]:
    lat = max(-85.0, min(85.0, lat))
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def osm_map(lat: float, lon: float, zoom: int = 12, w_tiles: int = 4, h_tiles: int = 3) -> Dict[str, Any]:
    from PIL import Image
    z = max(2, min(17, int(zoom)))
    fx, fy = _tile_xy(lat, lon, z)
    n = 2 ** z
    x0 = int(math.floor(fx - w_tiles / 2))
    y0 = max(0, min(n - h_tiles, int(math.floor(fy - h_tiles / 2))))
    canvas = Image.new("RGB", (w_tiles * 256, h_tiles * 256), (20, 20, 20))
    for dx in range(w_tiles):
        for dy in range(h_tiles):
            tx, ty = (x0 + dx) % n, y0 + dy
            data = _get("https://tile.openstreetmap.org/%d/%d/%d.png" % (z, tx, ty), timeout=15)
            canvas.paste(Image.open(io.BytesIO(data)).convert("RGB"), (dx * 256, dy * 256))
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    b64, w, h = to_jpeg_b64(buf.getvalue(), max_side=1024)
    mx = (fx - x0) / w_tiles
    my = (fy - y0) / h_tiles
    return {"image": b64, "w": w, "h": h, "marker": [round(mx, 4), round(my, 4)], "credit": "© OpenStreetMap"}


# ---------------------------------------------------------------- zelf laten tekenen (Gemini / Nano Banana)
IMAGE_MODELS = ["gemini-3.1-flash-image", "gemini-2.5-flash-image", "gemini-3.1-flash-lite-image"]
_image_blocked_until = 0.0


class QuotaError(VisualError):
    pass


def generate_image(key: str, prompt: str, model: str = "") -> Dict[str, Any]:
    """Laat Gemini een plaatje maken. Op een gratis sleutel geeft Google hier vaak 429 (geen beeld-quotum)."""
    import time
    global _image_blocked_until
    from ..brain.llm_gemini import API, GeminiError, _http_json
    if time.time() < _image_blocked_until:
        raise QuotaError("Beeldgeneratie zit (nog) op het limiet van deze Gemini-sleutel.")
    style = ("Clear, simple, friendly illustration for a tablet screen. Dark background, bright colours, "
             "large shapes, at most a few short labels. Subject: ")
    last = ""
    for m in ([model] if model else []) + [x for x in IMAGE_MODELS if x != model]:
        url = "%s/models/%s:generateContent?key=%s" % (API, m, urllib.parse.quote(key))
        try:
            d = _http_json(url, {"contents": [{"role": "user", "parts": [{"text": style + prompt}]}],
                                 "generationConfig": {"responseModalities": ["IMAGE"]}}, timeout=90)
        except GeminiError as e:
            last = str(e)
            if "429" in last or "quota" in last.lower():
                continue
            if "404" in last or "not found" in last.lower():
                continue
            raise VisualError(last) from e
        parts = ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        for p in parts:
            data = (p.get("inlineData") or {}).get("data")
            if data:
                b64, w, h = to_jpeg_b64(base64.b64decode(data))
                return {"image": b64, "w": w, "h": h, "credit": "Gemini (%s)" % m}
        last = "geen plaatje in het antwoord"
    if "429" in last or "quota" in last.lower():
        _image_blocked_until = time.time() + 600
        raise QuotaError("Beeldgeneratie: de Gemini-sleutel heeft geen beeld-quotum (gratis sleutel?). " + last[:80])
    raise VisualError("Beeldgeneratie mislukt: %s" % last[:150])
