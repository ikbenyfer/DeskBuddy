r"""Automatisch starten met Windows (HKCU\...\Run), werkt ook voor de portable exe."""
from __future__ import annotations

import os
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "DeskBuddyAgent"


def command() -> str:
    if getattr(sys, "frozen", False):
        return '"%s" --minimized' % sys.executable
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    exe = pyw if os.path.isfile(pyw) else sys.executable
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return '"%s" -c "import sys; sys.path.insert(0, r\'%s\'); from deskbuddy_agent.__main__ import main; main()" --minimized' % (exe, root)


def is_enabled() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            val, _ = winreg.QueryValueEx(k, NAME)
            return bool(val)
    except OSError:
        return False


def set_enabled(on: bool) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(k, NAME)
            except OSError:
                pass


def sync_path() -> None:
    """Als de portable exe verplaatst is, het autostart-pad bijwerken."""
    if is_enabled():
        set_enabled(True)
