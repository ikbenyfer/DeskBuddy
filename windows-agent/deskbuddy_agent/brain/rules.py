"""Offline brein: herkent vaste opdrachten in het Nederlands en Engels zonder internet of AI-model."""
from __future__ import annotations

import random
import re
from typing import Any, Dict, List, Optional, Tuple

from . import BrainSession, Reply, Turn, detect_lang

Plan = Tuple[str, Dict[str, Any]]

WAKE = re.compile(r"^(hey|hee|hé|hoi|oké|ok|okay)?\s*,?\s*(desk\s?buddy|desk\s?body|deskbody|desk buddie|dex buddy)\s*[,.!]?\s*", re.I)
POLITE = re.compile(r"\b(kun je|kan je|kunt u|wil je|zou je|wil jij|kan jij|alsjeblieft|alstublieft|aub|please|"
                    r"can you|could you|would you|for me|voor mij|even|eens|nu)\b", re.I)
YES = re.compile(r"^(ja+|jawel|jazeker|yes|yeah|yep|sure|ok|oke|oké|okay|doe maar|graag|prima|goed|is goed|"
                 r"top|zeker|natuurlijk|please do|go ahead|do it|ja graag|ja hoor|yes please)\b", re.I)
NO = re.compile(r"^(nee+|neen|no|nope|niet|laat maar|cancel|annuleer|stop maar|hoeft niet|nah|liever niet)\b", re.I)

LOC_WORDS = {
    "bureaublad": "desktop", "desktop": "desktop", "downloads": "downloads", "download": "downloads",
    "documenten": "documents", "documents": "documents", "mijn documenten": "documents",
    "afbeeldingen": "pictures", "foto's": "pictures", "fotos": "pictures", "pictures": "pictures", "photos": "pictures",
    "muziek": "music", "music": "music", "video's": "videos", "videos": "videos", "thuismap": "home",
}
SETTINGS_WORDS = {"bluetooth": "bluetooth", "wifi": "wifi", "wi-fi": "wifi", "beeldscherm": "display", "scherm": "display",
                  "display": "display", "geluid": "sound", "sound": "sound", "update": "update", "updates": "update",
                  "apps": "apps", "energie": "power", "power": "power", "achtergrond": "personalization",
                  "opslag": "storage", "storage": "storage", "meldingen": "notifications", "notifications": "notifications"}
NUMWORDS = {"een": 1, "één": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6, "zeven": 7, "acht": 8, "negen": 9,
            "tien": 10, "vijftien": 15, "twintig": 20, "dertig": 30, "veertig": 40, "vijftig": 50, "zestig": 60,
            "zeventig": 70, "tachtig": 80, "negentig": 90, "honderd": 100, "half": 50, "helft": 50,
            "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100}
JOKES = [
    "Waarom ging de computer naar de dokter? Hij had een virus. Gelukkig heb ik alleen maar bugs.",
    "Ik zou een grap over UDP vertellen, maar ik weet niet of je hem krijgt.",
    "Wat zegt een robot op een feestje? Ik ben helemaal opgeladen!",
    "Mijn favoriete muziek? Heavy metal natuurlijk. Ik ben er tenslotte van gemaakt.",
    "Er zijn tien soorten mensen: zij die binair snappen en zij die dat niet doen.",
]
INTENT_SUGGEST = [
    (re.compile(r"\b(gamen|gamen|game|gaming|spelletje|spel spelen|games spelen|wil spelen|play (some )?games?|want to game)\b"),
     "game", "Steam", "Leuk! Zal ik {app} openen?"),
    (re.compile(r"\b(muziek luisteren|muziek|music|liedje|nummertje)\b"), "music", "Spotify", "Goed idee! Zal ik {app} starten?"),
    (re.compile(r"\b(internetten|browsen|surfen|browse|het internet op)\b"), "browser", "Chrome", "Zal ik {app} voor je openen?"),
    (re.compile(r"\b(programmeren|coderen|coding|code schrijven)\b"), "code", "Visual Studio Code", "Lekker bezig! Zal ik {app} openen?"),
    (re.compile(r"\b(chatten met vrienden|discord)\b"), "chat", "Discord", "Zal ik {app} openen?"),
    (re.compile(r"\b(film kijken|serie kijken|netflix|youtube kijken|video kijken)\b"), "video", "YouTube", "Zal ik {app} openen?"),
]


def _num(s: str) -> Optional[int]:
    s = s.strip().lower()
    if s.isdigit():
        return int(s)
    return NUMWORDS.get(s)


def _clean_name(s: str) -> str:
    s = re.sub(r"^(de|het|een|mijn|the|my|a|an)\s+", "", s.strip(" .,!?\"'"), flags=re.I)
    s = re.sub(r"\s+(af|op|aan|voor mij|alsjeblieft|please|now|nu|even|maar|weer)$", "", s, flags=re.I)
    return s.strip(" .,!?\"'")


_NAME_RX = re.compile(r"(?:genaamd|met de naam|die heet|dat heet|called|named|heet|naam)\s+(.+?)"
                      r"(?:\s+(?:op|in|on|to)\s+(?:mijn|het|de|my|the)?\s*(?:bureaublad|desktop|downloads?|documenten|"
                      r"documents|afbeeldingen|pictures|muziek|music|video's|videos))?$", re.I)


def _extract_name(text: str) -> str:
    m = _NAME_RX.search(text.strip(" .!?"))
    return _clean_name(m.group(1)) if m else ""


def _loc(text: str) -> str:
    for w, loc in LOC_WORDS.items():
        if re.search(r"\b%s\b" % re.escape(w), text):
            return loc
    return "desktop"


class RuleBrain:
    name = "offline"

    async def handle(self, turn: Turn, session: BrainSession) -> Reply:
        raw = turn.text.strip()
        text = WAKE.sub("", raw).strip()
        lang = detect_lang(text)
        low = text.lower().strip(" .!?")
        ctx = turn.context or {}
        buddy = ctx.get("buddy_name") or "DeskBuddy"
        user = ctx.get("user_name") or ""

        if not low:
            return Reply("Ja? Ik luister!" if lang == "nl" else "Yes? I'm listening!", "curious", lang=lang)

        # --- Antwoord op een openstaand voorstel ---
        if session.pending:
            pend = session.pending
            if YES.match(low):
                session.pending = None
                if pend.get("type") == "ask_name":
                    pass
                else:
                    return await self._execute(turn, session, pend["plans"], pend.get("intro"), lang)
            elif NO.match(low):
                session.pending = None
                return Reply("Oké, dan doe ik niets." if lang == "nl" else "Okay, I won't.", "happy", lang=lang)
            elif pend.get("type") == "ask_name":
                session.pending = None
                field = pend.get("field", "name")
                value = _clean_name(text)
                plan = (pend["action"], dict(pend["params"], **{field: value.title() if field == "city" else value}))
                return await self._execute(turn, session, [plan], None, lang)
            else:
                session.pending = None

        # --- Geheugen ---
        mem = self._memory(low, text)
        if mem:
            return mem

        # --- Chit-chat ---
        chat = self._chat(low, lang, buddy, user)
        if chat:
            return chat

        # --- Wensen -> voorstel ---
        for rx, kind, default_app, q in INTENT_SUGGEST:
            if rx.search(low) and not re.match(r"^(open|start|launch|run|zet|speel)\b", low):
                app = (ctx.get("favorites") or {}).get(kind) or default_app
                plan = ("open_website", {"url": "youtube.com"}) if app.lower() == "youtube" else ("open_app", {"name": app})
                session.pending = {"plans": [plan], "intro": None}
                return Reply(q.format(app=app), "excited", lang=lang)

        # --- Opdrachten (ook meerdere achter elkaar) ---
        plans = self._parse_multi(low, text, session)
        if isinstance(plans, Reply):
            return plans
        if plans:
            intro = self._intro(plans, lang)
            return await self._execute(turn, session, plans, intro, lang)

        return Reply(random.choice([
            "Hmm, dat begreep ik niet helemaal. Kun je het anders zeggen?",
            "Sorry, daar snap ik niks van. Probeer bijvoorbeeld: open Steam, of: zet het volume op 50 procent.",
        ]) if lang == "nl" else "Sorry, I didn't quite get that. Could you rephrase it?", "confused", lang=lang)

    # ------------------------------------------------------------------
    def _memory(self, low: str, text: str) -> Optional[Reply]:
        m = re.search(r"(?:noem jezelf|je heet (?:voortaan|vanaf nu)?|jouw naam is|your name is|call yourself|"
                      r"ik noem je|i'll call you)\s+(.+)", low)
        if m:
            name = _clean_name(text[m.start(1):]).title()
            return Reply("Ooh, %s! Wat een mooie naam. Die onthoud ik." % name, "love",
                         [{"kind": "buddy_name", "value": name}])
        m = re.search(r"(?:^ik heet|mijn naam is|noem mij|noem me|my name is|call me)\s+(.+)", low)
        if m:
            name = _clean_name(text[m.start(1):]).title()
            return Reply("Leuk je te ontmoeten, %s! Ik onthoud je naam." % name, "happy",
                         [{"kind": "user_name", "value": name}])
        m = re.search(r"mijn favoriete (game|spel|browser|muziek ?app|muziekprogramma|programma) is\s+(.+)", low)
        if m:
            kind = {"spel": "game", "game": "game", "browser": "browser"}.get(m.group(1), "music" if "muziek" in m.group(1) else "app")
            val = _clean_name(text[m.start(2):])
            return Reply("Genoteerd: je favoriete %s is %s." % (m.group(1), val), "happy",
                         [{"kind": "favorite", "key": kind, "value": val}])
        m = re.search(r"^(?:onthoud(?: dat)?|remember(?: that)?)\s+(.+)", low)
        if m:
            fact = text[m.start(1):].strip(" .")
            return Reply("Oké, dat onthoud ik.", "happy", [{"kind": "fact", "value": fact}])
        return None

    def _chat(self, low: str, lang: str, buddy: str, user: str) -> Optional[Reply]:
        nl = lang == "nl"
        if re.fullmatch(r"(hoi|hallo|hey|hee|hi|hello|yo|goedemorgen|goedemiddag|goedenavond|good morning|hey there)( \w+)?", low):
            hello = random.choice(["Hoi%s! Wat kan ik voor je doen?", "Hallo%s! Klaar voor actie.", "Hey%s! Fijn je te zien."])
            return Reply((hello % ((" " + user) if user else "")) if nl else "Hi%s! What can I do for you?" % ((" " + user) if user else ""),
                         "excited", lang=lang)
        if re.search(r"\b(hoe gaat het|how are you|alles goed)\b", low):
            return Reply("Mij gaat het top, al mijn circuits zoemen! En met jou?" if nl
                         else "I'm great, all circuits buzzing! How about you?", "happy", lang=lang)
        if re.search(r"\b(hoe heet je|wie ben jij|wat is je naam|what's your name|who are you)\b", low):
            return Reply("Ik ben %s, jouw persoonlijke desktoprobot!" % buddy if nl
                         else "I'm %s, your personal desk robot!" % buddy, "proud", lang=lang)
        if re.search(r"\b(wat kun je|help|wat kan je|what can you do)\b", low):
            return Reply("Ik kan programma's openen en sluiten, het volume regelen, mappen en bestanden maken en zoeken, "
                         "vensters beheren, screenshots maken en vertellen hoe het met je pc gaat. Zeg maar wat je wilt!",
                         "proud", lang=lang)
        if re.search(r"\b(dank je|dankjewel|bedankt|thanks|thank you|merci|top gedaan|goed gedaan)\b", low):
            return Reply(random.choice(["Graag gedaan!", "Altijd!", "Daar ben ik voor!"]) if nl else "You're welcome!",
                         "love", lang=lang)
        if re.search(r"\b(grap|mop|grapje|joke)\b", low):
            return Reply(random.choice(JOKES), "wink", lang=lang)
        if re.search(r"\b(welterusten|slaap lekker|good night|ga slapen)\b", low):
            return Reply("Welterusten! Roep me maar als je me nodig hebt.", "sleepy", lang=lang)
        return None

    # ------------------------------------------------------------------
    def _parse_multi(self, low: str, text: str, session: BrainSession):
        parts = re.split(r"\s*(?:,\s*)?\b(?:en dan|en daarna|daarna|vervolgens|and then|then)\b\s*", low)
        if len(parts) == 1 and " en " in low:
            cand = re.split(r"\s+en\s+", low)
            sub = [self._parse_one(c, c, session) for c in cand]
            if all(isinstance(s, tuple) for s in sub):
                return sub
            # "open steam en chrome"
            m = re.match(r"^(open|start|sluit|close)\s+(.+)$", low)
            if m:
                verb = m.group(1)
                names = re.split(r"\s+en\s+|,\s*", m.group(2))
                sub = [self._parse_one("%s %s" % (verb, n), "%s %s" % (verb, n), session) for n in names]
                if all(isinstance(s, tuple) for s in sub):
                    return sub
        plans = []
        offset = 0
        for p in parts:
            idx = low.find(p, offset)
            orig = text[idx:idx + len(p)] if idx >= 0 else p
            offset = max(offset, idx + len(p))
            r = self._parse_one(p, orig, session)
            if isinstance(r, Reply):
                return r
            if r is None:
                return None if not plans else plans
            plans.append(r)
        return plans

    def _parse_one(self, low: str, text: str, session: BrainSession):
        low = POLITE.sub(" ", low)
        low = re.sub(r"\s+", " ", low).strip(" .,!?")
        text = POLITE.sub(" ", text)
        text = re.sub(r"\s+", " ", text).strip(" .,!?")
        L = lambda rx: re.search(rx, low)  # noqa: E731

        # Afsluiten annuleren eerst
        if L(r"(annuleer|stop|cancel).*(afsluiten|shutdown|herstart|restart|uitzetten)"):
            return ("cancel_shutdown", {})
        # Extra's: thema, scherm, bureaublad, games, YouTube, weer, klembord, typen, sneltoetsen, herinneringen
        m = L(r"\b(donkere|lichte|dark|light) (modus|mode|thema)\b(?:\s+(aan|uit|on|off))?")
        if m:
            dark = m.group(1) in ("donkere", "dark")
            if m.group(3) in ("uit", "off"):
                dark = not dark
            return ("dark_mode", {"on": dark})
        if L(r"\b((zet )?(het |mijn |de )?(beeld)?scherm uit|screen off|turn off (the )?(screen|display))\b"):
            return ("screen_off", {})
        if L(r"\b(ruim (mijn |het |de )?bureaublad op|bureaublad opruimen|organi[sz]e (my |the )?desktop)\b"):
            return ("organize_desktop", {})
        if L(r"\b(welke (steam ?)?games|mijn (steam ?)?games|steam games|what games)\b"):
            return ("list_steam_games", {})
        m = L(r"^(?:speel|play|zet)\s+(.+?)\s+(?:af\s+)?(?:op|on)\s+youtube(?:\s+af)?$")
        if m:
            return ("youtube_play", {"query": m.group(1)})
        m = L(r"\b(?:weer|weerbericht|weather|temperatuur buiten)\b(?:.*?\b(?:in|voor|for|at)\s+([a-z' \-]+))?$")
        if m and not L(r"\b(weer aan|weer uit|weer open|nu weer|weer terug)\b"):
            city = (m.group(1) or "").strip()
            if city:
                return ("weather", {"city": city.title()})
            session.pending = {"type": "ask_name", "action": "weather", "params": {}, "field": "city"}
            return Reply("Voor welke plaats wil je het weer weten?", "curious")
        if L(r"\b(wat staat er op (mijn |het )?klembord|what'?s on (my |the )?clipboard|lees (het |mijn )?klembord)\b"):
            return ("clipboard_get", {})
        m = re.search(r"^(?:zet|kopieer|copy|put)\s+(.+?)\s+(?:op|naar|to|on)\s+(?:het |mijn |the |my )?(?:klembord|clipboard)$", text, re.I)
        if m:
            return ("clipboard_set", {"text": m.group(1)})
        m = re.search(r"^(?:typ|type|tik)\s+(.+?)(\s+(?:en druk op enter|and press enter|enter))?$", text, re.I)
        if m:
            return ("type_text", {"text": m.group(1), "press_enter": bool(m.group(2))})
        m = L(r"(?:herinner me|remind me)\s+(?:om|at)\s+(\d{1,2}(?:[:.u]\d{2})?)\s*(?:uur)?\s*(?:aan|om|dat|to|that)?\s*(.*)")
        if m:
            return ("remind_at", {"time": m.group(1).replace(".", ":").replace("u", ":"), "text": m.group(2) or "Herinnering!"})
        for rx, sc in ((r"^(kopieer|kopiëren|copy)( dat| het| dit)?$", "copy"), (r"^(plak|plakken|paste)( het| dat)?$", "paste"),
                       (r"^(knip|knippen|cut)$", "cut"), (r"^(ongedaan maken|maak ongedaan|undo)$", "undo"),
                       (r"^(alles selecteren|selecteer alles|select all)$", "select_all"), (r"^(opslaan|sla op|save)( het)?$", "save"),
                       (r"\b(nieuw tabblad|new tab)\b", "new_tab"), (r"\b(sluit (het |dit )?tabblad|close (the )?tab)\b", "close_tab"),
                       (r"\b(volgende tabblad|next tab)\b", "next_tab"), (r"\b(vorige tabblad|previous tab)\b", "prev_tab"),
                       (r"\b(ververs|vernieuw (de |deze )?pagina|herlaad|refresh|reload)\b", "refresh"),
                       (r"\b(inzoomen|zoom in)\b", "zoom_in"), (r"\b(uitzoomen|zoom out)\b", "zoom_out"),
                       (r"\b(scroll|scrol)( naar)? (beneden|omlaag|down)\b", "scroll_down"),
                       (r"\b(scroll|scrol)( naar)? (boven|omhoog|up)\b", "scroll_up"),
                       (r"\b(ga terug|vorige pagina|go back)\b", "back"),
                       (r"\b(venster|window).*\b(links|left)\b", "snap_left"), (r"\b(venster|window).*\b(rechts|right)\b", "snap_right"),
                       (r"\b(pauzeer|pauze|hervat) (de |het )?(video|filmpje)\b", "play_pause_video")):
            if L(rx):
                return ("press_shortcut", {"shortcut": sc})
        # Volume
        m = L(r"(?:volume|geluid).*?(?:op|naar|to|at)\s+(\w+)\s*(?:procent|%|percent)?") or \
            L(r"(?:zet|set).*?(?:volume|geluid)\D*(\d+)")
        if m and _num(m.group(1)) is not None:
            return ("set_volume", {"percent": _num(m.group(1))})
        m = L(r"(\d+)\s*(?:procent|%|percent)?\s*(zachter|harder|luider|lager|hoger|omlaag|omhoog|quieter|louder|down|up)")
        if m:
            d = int(m.group(1))
            return ("change_volume", {"delta": d if m.group(2) in ("harder", "luider", "hoger", "omhoog", "louder", "up") else -d})
        if L(r"\b(zachter|stiller|volume (omlaag|lager|zachter|naar beneden)|turn (it |the volume )?down|quieter|lower the volume|volume down)\b"):
            return ("change_volume", {"delta": -10})
        if L(r"\b(harder|luider|volume (omhoog|hoger|harder)|turn (it |the volume )?up|louder|volume up)\b"):
            return ("change_volume", {"delta": 10})
        if L(r"\b(unmute|geluid (weer )?aan|dempen uit|demping uit)\b"):
            return ("mute", {"mute": False})
        if L(r"\b(mute|demp|dempen|geluid uit)\b"):
            return ("mute", {"mute": True})
        # Media
        if L(r"\b(volgende (nummer|liedje|track)|next (song|track)|skip)\b"):
            return ("media", {"command": "next"})
        if L(r"\b(vorige (nummer|liedje|track)|previous (song|track))\b"):
            return ("media", {"command": "previous"})
        if L(r"^(pauze|pauzeer|pause|hervat|resume|speel af|afspelen|play music|muziek (pauzeren|afspelen|hervatten))\b"):
            return ("media", {"command": "play_pause"})
        # Systeem
        if L(r"\b(vergrendel|lock)\b"):
            return ("lock_pc", {})
        if L(r"\b(slaapstand|sluimerstand|sleep mode|go to sleep|put .* to sleep|laat .* slapen)\b"):
            return ("sleep_pc", {})
        if L(r"\b(herstart|opnieuw opstarten|restart|reboot)\b"):
            return ("shutdown_pc", {"mode": "restart"})
        if L(r"\b(sluit (de |mijn )?(pc|computer|windows) af|(pc|computer) uit(zetten)?|zet (de |mijn )?(pc|computer) uit|shut ?down|turn off (the |my )?(pc|computer))\b"):
            return ("shutdown_pc", {"mode": "shutdown"})
        # Screenshot
        if L(r"\b(screenshot|schermafbeelding|screen ?shot|schermopname|schermafdruk|printscreen)\b"):
            return ("screenshot", {})
        # Vensters
        if L(r"\b(minimaliseer alle|alle vensters minimali|alles minimali|minimi[sz]e (all|everything))\b"):
            return ("minimize_all", {})
        if L(r"\b(wissel|switch|alt ?tab).*(venster|window)|^(wissel|switch)( van)? ?(venster|window)?$|\balt ?tab\b"):
            return ("switch_window", {})
        m = L(r"(?:verplaats|zet|move|schuif)\s+(.+?)\s+(?:naar|to|op)\s+(?:mijn |de |het |the |my )?(?:tweede|andere|ander|second|other|next|volgende|2e)\s*(?:monitor|scherm|beeldscherm|screen|display)")
        if m:
            name = _clean_name(m.group(1))
            name = "" if name in ("dit venster", "venster", "this window", "het venster", "window", "deze", "dit") else name
            return ("move_window_to_monitor", {"name": name})
        m = L(r"(?:zet|maak)\s+(.+?)\s+(?:op )?(?:volledig scherm|fullscreen|full screen)") or L(r"^(.+?)\s+(?:op )?(?:volledig scherm|fullscreen)$")
        if m:
            return ("window_state", {"name": _clean_name(m.group(1)), "state": "fullscreen"})
        m = L(r"\b(?:maximaliseer|maximi[sz]e|maak)\s+(.+?)(?:\s+groot)?$")
        if m and ("maximali" in low or "maximi" in low or low.endswith("groot")):
            return ("window_state", {"name": _clean_name(m.group(1)), "state": "maximize"})
        m = L(r"\b(?:minimaliseer|minimi[sz]e)\s+(.+)$")
        if m:
            return ("window_state", {"name": _clean_name(m.group(1)), "state": "minimize"})
        # Mappen & bestanden
        m = L(r"\b(?:maak|creëer|create|make|nieuwe)\b.*\b(?:map|folder)\b")
        if m:
            loc = _loc(low)
            name = _extract_name(text)
            if name:
                return ("create_folder", {"name": name, "location": loc})
            session.pending = {"type": "ask_name", "action": "create_folder", "params": {"location": loc}}
            return Reply("Hoe moet de nieuwe map heten?", "curious")
        m = L(r"\b(?:maak|create|make)\b.*\b(?:tekstbestand|text ?file|txt|notitie|kladblokbestand|bestand)\b")
        if m:
            loc = _loc(low)
            name = _extract_name(text)
            if name:
                return ("create_text_file", {"name": name, "location": loc})
            session.pending = {"type": "ask_name", "action": "create_text_file", "params": {"location": loc}}
            return Reply("Hoe moet het tekstbestand heten?", "curious")
        m = L(r"\b(?:zoek|vind|find|search|look for)\b(?: naar| for)?(?: een| a)?\s*(?:bestand|file|map|folder|document)\s*(?:genaamd|met de naam|die heet|dat heet|called|named|met)?\s*(.+)")
        if m:
            return ("search_files", {"query": _clean_name(m.group(1))})
        if session.last_results and L(r"^(open|start)\s+(het|die|dat|de eerste|het eerste|it|that|the first one|deze)(\s+(bestand|map|resultaat|one|file))?$"):
            return ("open_file", {"path": session.last_results[0]})
        if L(r"(open|toon|laat).*(bureaublad|desktop)|show (the |my )?desktop|naar (het |mijn )?bureaublad"):
            return ("show_desktop", {})
        m = L(r"^(?:open|toon|ga naar|show|go to)\s+(?:mijn |de |my |the )?(downloads?|documenten|documents|afbeeldingen|foto's|fotos|pictures|photos|muziek|music|video's|videos|thuismap)(?:\s*map|\s*folder)?$")
        if m:
            return ("open_folder", {"location": LOC_WORDS[m.group(1)]})
        # Web
        m = L(r"(?:zoek|search)\s+(?:op\s+)?(?:youtube\s+(?:naar|for)\s+|naar\s+)?(.+?)\s+op youtube$") or \
            L(r"^(?:zoek op youtube(?: naar)?|youtube|search youtube for)\s+(.+)$")
        if m:
            return ("web_search", {"query": m.group(1), "site": "youtube"})
        m = L(r"^(?:zoek op (?:internet|google)(?: naar)?|google|search (?:the web|google|online) for|zoek online(?: naar)?)\s+(.+)$") or \
            L(r"^zoek (?:naar )?(.+?) (?:op internet|op google|online)$")
        if m:
            return ("web_search", {"query": m.group(1), "site": "google"})
        m = L(r"^(?:open|ga naar|go to|navigeer naar)\s+(?:de website\s+)?([a-z0-9\-]+\.(?:com|nl|be|org|net|io|tv|eu|de|app|dev)(?:/\S*)?)$")
        if m:
            return ("open_website", {"url": m.group(1)})
        if L(r"^(open )?youtube$"):
            return ("open_website", {"url": "youtube.com"})
        # Informatie
        if L(r"\b(ram|geheugen|werkgeheugen|memory)\b"):
            return ("get_pc_status", {"focus": "ram"})
        if L(r"\b(opslag|opslagruimte|schijfruimte|schijf|ruimte over|ruimte vrij|storage|disk space|harde schijf|vrije ruimte)\b"):
            return ("get_storage", {})
        if L(r"\b(cpu|processor)\b"):
            return ("get_pc_status", {"focus": "cpu"})
        if L(r"\b(temperatuur|temperature|hoe warm|hoe heet is)\b"):
            return ("get_pc_status", {"focus": "temp"})
        if L(r"\b(welke (programma's|programmas|apps)|wat draait er|what'?s running|running (programs|apps)|open vensters|wat staat er open)\b"):
            return ("list_running_programs", {})
        if L(r"\b(hoe laat|what time|welke dag|datum|what day|de tijd)\b"):
            return ("get_time", {})
        if L(r"\b(status|hoe gaat het met (mijn|de) (pc|computer)|pc ?status)\b"):
            return ("get_pc_status", {})
        # Timer / herinnering
        m = L(r"(?:herinner me|remind me)\s+(?:over|in)\s+(\w+)\s+(minuten|minuut|minutes?|seconden|seconds?|uur|hours?)\s*(?:aan|om|dat|to|that)?\s*(.*)")
        if m and _num(m.group(1)):
            n = _num(m.group(1))
            mins = n / 60 if m.group(2).startswith("sec") else n * 60 if m.group(2) in ("uur", "hour", "hours") else n
            return ("set_timer", {"minutes": mins, "label": "Herinnering: " + (m.group(3) or "tijd is om!")})
        m = L(r"(?:timer|wekker).*?(\w+)\s+(minuten|minuut|minutes?|seconden|seconds?)") or L(r"(\w+)\s+(minuten|minuut|minutes?|seconden|seconds?)\s+timer")
        if m and _num(m.group(1)):
            n = _num(m.group(1))
            return ("set_timer", {"minutes": n / 60 if m.group(2).startswith("sec") else n})
        # Instellingen
        if L(r"\b(instellingen|settings)\b"):
            for w, page in SETTINGS_WORDS.items():
                if re.search(r"\b%s\b" % re.escape(w), low):
                    return ("open_settings", {"page": page})
            return ("open_app", {"name": "instellingen"})
        # Melding op pc
        m = L(r"^(?:laat|zet|toon|show)\s+(?:een )?(?:bericht|melding|message)\s+(?:op (?:mijn |de )?(?:pc|scherm)\s+)?(?:zien\s+)?(?:met|met de tekst|that says|saying|:)\s+(.+)$")
        if m:
            return ("show_message", {"text": m.group(1)})
        # Programma's sluiten / openen
        m = L(r"^(?:sluit|close|quit|beëindig|stop|exit|kill)\s+(.+?)(?:\s+af)?$")
        if m and m.group(1) not in ("alles", "het", "dat", "maar"):
            name = _clean_name(m.group(1))
            if re.search(r"\b(alle vensters|alles)\b", name):
                return ("minimize_all", {})
            return ("close_app", {"name": name})
        m = L(r"^(?:open|start|launch|run|opstarten|speel|play)\s+(.+?)(?:\s+(?:op|on)\s+(?:mijn |de |my |the )?(?:pc|computer))?(?:\s+op)?$") or \
            L(r"^(.+?)\s+(?:openen|starten|opstarten)$")
        if m:
            name = _clean_name(m.group(1))
            if name:
                return ("open_app", {"name": name})
        return None

    # ------------------------------------------------------------------
    def _intro(self, plans: List[Plan], lang: str) -> Optional[str]:
        name, params = plans[0]
        if name == "open_app":
            app = params["name"]
            app = app[:1].upper() + app[1:]
            return random.choice(["Komt eraan! Ik open %s op je pc.", "Oké, %s wordt geopend.", "Doe ik! %s gaat open."]) % app
        if name == "close_app":
            return "Oké, ik sluit %s." % params["name"]
        if name == "search_files":
            return "Even zoeken..."
        if len(plans) > 1:
            return "Komt eraan, ik doe %d dingen achter elkaar." % len(plans)
        return None

    async def _execute(self, turn: Turn, session: BrainSession, plans: List[Plan], intro: Optional[str], lang: str) -> Reply:
        if intro:
            await turn.say(intro)
        msgs, image, all_ok, any_ok, done = [], None, True, False, []
        for name, params in plans:
            focus = params.pop("focus", None) if name == "get_pc_status" else None
            res = await turn.run_tool(name, params)
            done.append({"action": name, "params": params, "ok": res.get("ok"), "message": res.get("message")})
            msg = res.get("message", "")
            data = res.get("data") or {}
            if focus and res.get("ok") and "ram" in data:
                if focus == "ram":
                    msg = "Je gebruikt %.1f van de %.0f gigabyte werkgeheugen, dat is %d procent." % (
                        data["ram_used_gb"], data["ram_total_gb"], round(data["ram"]))
                elif focus == "cpu":
                    msg = "De processor wordt nu voor %d procent gebruikt." % round(data["cpu"])
                elif focus == "temp":
                    msg = ("De temperatuur is %.0f graden." % data["temp"]) if data.get("temp") is not None else \
                        "Ik kan de temperatuur op deze pc helaas niet uitlezen."
            if name == "search_files":
                session.last_results = [r["path"] for r in data.get("results", [])]
                if session.last_results:
                    msg += " Zeg 'open het' om het te openen."
            if name == "close_app" and not res.get("ok") and data.get("still_running"):
                session.pending = {"plans": [("force_close_app", {"name": params["name"]})], "intro": None}
            if name == "open_app" and not res.get("ok") and data.get("candidates"):
                session.pending = {"plans": [("open_app", {"name": data["candidates"][0]})], "intro": None}
            if data.get("image_jpeg_b64"):
                image = data["image_jpeg_b64"]
            msgs.append(msg)
            all_ok = all_ok and bool(res.get("ok"))
            any_ok = any_ok or bool(res.get("ok"))
            if res.get("cancelled"):
                cancelled = True
                break
        else:
            cancelled = False
        say = " ".join(m for m in msgs if m)
        mood = "happy" if all_ok or cancelled else ("confused" if any_ok else "surprised")
        if any(d.get("message", "").endswith("?") for d in done):
            mood = "curious"
        return Reply(say or "Klaar!", mood, image_b64=image, lang=lang, actions=done)
