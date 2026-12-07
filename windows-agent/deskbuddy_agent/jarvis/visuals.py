"""Plaatjes voor de tablet: foto's en uitlegplaatjes (Wikipedia / Wikimedia Commons) en kaarten (OpenStreetMap).

Alles wordt op de pc opgehaald en verkleind tot een JPEG, zodat de tablet alleen hoeft te tonen.
"""
from __future__ import annotations

import base64
import io
import json
import math
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .. import VERSION

UA = {"User-Agent": "DeskBuddy/%s (personal desk assistant; https://github.com/ikbenyfer)" % VERSION}
MAX_SIDE = 960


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
def _wiki(lang: str, query: str) -> Optional[Dict[str, str]]:
    url = ("https://%s.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=4&gsrsearch=%s"
           "&prop=pageimages|extracts&exintro=1&explaintext=1&exsentences=2&piprop=thumbnail&pithumbsize=%d"
           % (lang, urllib.parse.quote(query), MAX_SIDE))
    pages = sorted((_json(url).get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        src = (p.get("thumbnail") or {}).get("source")
        if src:
            return {"url": src, "title": p.get("title", ""), "text": (p.get("extract") or "").strip(),
                    "credit": "Wikipedia (%s)" % lang}
    return None


def _commons(query: str) -> Optional[Dict[str, str]]:
    url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6"
           "&gsrlimit=6&gsrsearch=%s&prop=imageinfo&iiprop=url|mime&iiurlwidth=%d"
           % (urllib.parse.quote(query), MAX_SIDE))
    pages = sorted((_json(url).get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        src = info.get("thumburl") or info.get("url")
        title = p.get("title", "").removeprefix("File:").rsplit(".", 1)[0].replace("_", " ")
        if re.search(r"[-_ (](?!en\b|nl\b)[a-z]{2}\)?$", title):
            continue  # versie in een andere taal (bv. "...-vi")
        if src and info.get("mime", "").startswith("image/"):
            return {"url": src, "title": title, "text": "", "credit": "Wikimedia Commons"}
    return None


def picture(query: str, kind: str = "photo", query_nl: str = "") -> Dict[str, Any]:
    """Zoekt een passend plaatje. kind = photo (iets laten zien) of diagram (uitleg/schema)."""
    attempts: List[Any] = []
    if kind == "diagram":
        # Het hoofdplaatje van het Wikipedia-artikel is meestal het duidelijkste uitlegplaatje.
        if query_nl:
            attempts.append(lambda: _wiki("nl", query_nl))
        attempts += [lambda: _wiki("en", query), lambda: _commons(query + " diagram"), lambda: _commons(query)]
    else:
        if query_nl:
            attempts.append(lambda: _wiki("nl", query_nl))
        attempts += [lambda: _wiki("en", query), lambda: _commons(query)]
    last = None
    for fn in attempts:
        try:
            hit = fn()
        except Exception as e:  # noqa: BLE001
            last = e
            continue
        if not hit:
            continue
        try:
            b64, w, h = to_jpeg_b64(_get(hit["url"], timeout=20))
        except Exception as e:  # noqa: BLE001
            last = e
            continue
        return {"image": b64, "w": w, "h": h, "title": hit["title"], "text": hit["text"][:240], "credit": hit["credit"]}
    raise VisualError("Geen plaatje gevonden voor '%s'%s" % (query, " (%s)" % last if last else ""))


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
