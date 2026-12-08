"""Verbinden via de USB-kabel in plaats van wifi.

Zodra een Android-tablet met USB-foutopsporing aan de pc hangt, zet de agent met
`adb reverse tcp:<poort> tcp:<poort>` een tunnel op. De app probeert eerst 127.0.0.1 (de kabel)
en daarna het wifi-adres. Dezelfde TLS-pin en token gelden, dus via de kabel is het net zo veilig.

Nodig: adb (Android platform-tools). Gevonden via config "adb_path", PATH, de Android SDK
of een map "platform-tools" in de gebruikersmap.
"""
from __future__ import annotations

import glob
import logging
import os
import shutil
import subprocess
import threading
from typing import Callable, Dict, List, Optional

log = logging.getLogger("deskbuddy.usb")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # geen zwart venster bij elke adb-aanroep


def find_adb(configured: str = "") -> Optional[str]:
    if configured and os.path.isfile(configured):
        return configured
    found = shutil.which("adb")
    if found:
        return found
    home = os.path.expanduser("~")
    places = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk", "platform-tools", "adb.exe"),
              os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Android", "android-sdk", "platform-tools", "adb.exe"),
              os.path.join(home, "platform-tools", "adb.exe")]
    places += sorted(glob.glob(os.path.join(home, "*", "platform-tools", "adb.exe")))
    places += sorted(glob.glob(os.path.join(home, "Downloads", "*", "platform-tools", "adb.exe")))
    return next((p for p in places if p and os.path.isfile(p)), None)


def parse_devices(out: str) -> List[str]:
    """Serienummers van apparaten die klaar zijn (status 'device')."""
    serials = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            serials.append(parts[0])
    return serials


class UsbTunnel:
    def __init__(self, port: int, get_cfg: Callable[[str, object], object], emit: Callable[..., None],
                 runner: Callable[[List[str]], str] = None, interval: float = 4.0):
        self.port = port
        self.get_cfg = get_cfg
        self.emit = emit
        self.interval = interval
        self.run = runner or self._run
        self.tunnels: Dict[str, bool] = {}   # serial -> tunnel staat
        self.adb: Optional[str] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _run(self, args: List[str]) -> str:
        r = subprocess.run([self.adb] + args, capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW)
        return (r.stdout or "") + (r.stderr or "")

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, daemon=True, name="usb-tunnel")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001 - adb weg, time-out, ...
                log.debug("USB-controle mislukt: %s", e)
            self._stop.wait(self.interval)

    def tick(self) -> None:
        if not self.get_cfg("usb_cable", True):
            return
        if self.adb is None and self.run == self._run:
            self.adb = find_adb(str(self.get_cfg("adb_path", "") or ""))
            if not self.adb:
                self.interval = 30.0   # geen adb: zelden opnieuw zoeken
                return
            log.info("adb gevonden: %s", self.adb)
            self.interval = 4.0
        serials = parse_devices(self.run(["devices"]))
        for gone in [s for s in self.tunnels if s not in serials]:
            del self.tunnels[gone]
            self.emit("log", text="Tablet losgekoppeld van de USB-kabel", level="info")
        want = "tcp:%d" % self.port
        for s in serials:
            listed = self.run(["-s", s, "reverse", "--list"])
            if want in listed:
                self.tunnels[s] = True
                continue
            out = self.run(["-s", s, "reverse", want, want])
            if "error" in out.lower():
                log.info("adb reverse mislukt voor %s: %s", s, out.strip()[:120])
                continue
            self.tunnels[s] = True
            self.emit("log", text="Tablet via USB-kabel verbonden (tunnel op poort %d)" % self.port, level="ok")
