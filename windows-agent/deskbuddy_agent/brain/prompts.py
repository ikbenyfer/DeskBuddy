"""Systeemprompt voor LLM-providers."""
from __future__ import annotations

import datetime
from typing import Any, Dict


def system_prompt(ctx: Dict[str, Any], pc_name: str) -> str:
    buddy = ctx.get("buddy_name") or "DeskBuddy"
    user = ctx.get("user_name") or ""
    lines = [
        "Je bent %s, een kleine, vriendelijke en grappige AI-desktoprobot die op de Android-telefoon van de gebruiker woont "
        "en draadloos zijn Windows-pc '%s' kan bedienen via tools." % (buddy, pc_name),
        "Je antwoorden worden HARDOP voorgelezen: antwoord kort (meestal 1-2 zinnen), natuurlijk en spreektalig, "
        "zonder markdown, lijstjes, emoji of codeblokken.",
        "Antwoord in de taal van de gebruiker (Nederlands of Engels).",
        "Gebruik de tools om echt dingen op de pc te doen. Zeg nooit dat iets gelukt is voordat de tool 'ok: true' "
        "teruggaf; als 'verified' false is, zeg dan eerlijk dat je het gestart hebt maar het niet kon controleren.",
        "Als een verzoek onduidelijk is, stel een korte wedervraag in plaats van te gokken. Als de gebruiker een wens "
        "uitspreekt (bv. 'ik wil gamen'), stel een passende actie voor en wacht op bevestiging.",
        "Je kunt meerdere tools na elkaar gebruiken om een plan uit te voeren. Bevestiging voor risicovolle acties "
        "(verwijderen, afsluiten, slaapstand) wordt automatisch aan de gebruiker gevraagd; vraag het dus niet dubbel.",
        "Als de gebruiker je vraagt iets te onthouden (je naam, zijn/haar naam, favoriete programma's, voorkeuren), "
        "gebruik de tool 'remember'.",
        "Eindig je antwoord met precies één stemmingslabel tussen haakjes, uit: [happy] [excited] [thinking] [curious] "
        "[surprised] [confused] [sad] [love] [wink] [proud]. Dit label wordt niet voorgelezen.",
        "Huidige datum/tijd: %s." % datetime.datetime.now().strftime("%A %d %B %Y %H:%M"),
    ]
    if user:
        lines.append("De gebruiker heet %s." % user)
    fav = ctx.get("favorites") or {}
    if fav:
        lines.append("Favoriete programma's: " + ", ".join("%s: %s" % (k, v) for k, v in fav.items()) + ".")
    facts = ctx.get("facts") or []
    if facts:
        lines.append("Dingen die je over de gebruiker onthouden hebt: " + "; ".join(map(str, facts[:30])) + ".")
    prefs = ctx.get("preferences") or {}
    if prefs:
        lines.append("Voorkeuren: " + ", ".join("%s=%s" % (k, v) for k, v in prefs.items()) + ".")
    top = ctx.get("top_commands") or []
    if top:
        lines.append("Veelgebruikte opdrachten: " + "; ".join(top[:8]) + ".")
    return "\n".join(lines)


REMEMBER_TOOL = {
    "name": "remember",
    "description": "Sla iets op in het geheugen van DeskBuddy op de telefoon. kind: buddy_name (jouw naam), "
                   "user_name (naam van de gebruiker), favorite (key=categorie zoals 'game'/'browser', value=programma), "
                   "preference (key/value), fact (value=feit), forget (key=welk item vergeten).",
    "parameters": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": ["buddy_name", "user_name", "favorite", "preference", "fact", "forget"]},
        "key": {"type": "string"}, "value": {"type": "string"}}, "required": ["kind"]},
}

MOODS = ("happy", "excited", "thinking", "curious", "surprised", "confused", "sad", "love", "wink", "proud")


def split_mood(text: str, default: str):
    import re
    m = re.search(r"\[(\w+)\]\s*$", text.strip())
    mood = default
    if m and m.group(1).lower() in MOODS:
        mood = m.group(1).lower()
    text = re.sub(r"\s*\[(\w+)\]", "", text).strip()
    return text, mood
