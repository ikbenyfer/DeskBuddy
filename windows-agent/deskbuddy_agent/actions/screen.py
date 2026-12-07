"""Screenshots."""
from __future__ import annotations

import base64
import datetime
import io
import os

from . import action, result
from .. import winapi


@action("screenshot", "Maak een screenshot van alle schermen en sla die op in Afbeeldingen\\DeskBuddy.",
        category="bureaublad")
def screenshot():
    from PIL import ImageGrab
    img = ImageGrab.grab(all_screens=True)
    folder = os.path.join(winapi.known_folder("pictures"), "DeskBuddy")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "screenshot_%s.png" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    img.save(path)
    thumb = img.copy()
    thumb.thumbnail((720, 720))
    buf = io.BytesIO()
    thumb.convert("RGB").save(buf, "JPEG", quality=70)
    ok = os.path.isfile(path)
    return result(ok, "Screenshot gemaakt en opgeslagen in Afbeeldingen, map DeskBuddy.",
                  {"path": path, "image_jpeg_b64": base64.b64encode(buf.getvalue()).decode("ascii")}, verified=ok)
