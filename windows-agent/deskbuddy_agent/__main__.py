"""Start de DeskBuddy-agent: python -m deskbuddy_agent [--headless] [--minimized]."""
from __future__ import annotations

import argparse
import asyncio
import logging
import logging.handlers
import os
import sys
import threading

from .config import Config, data_dir


def setup_logging(verbose: bool) -> None:
    handlers = [logging.handlers.RotatingFileHandler(os.path.join(data_dir(), "agent.log"), maxBytes=1_000_000,
                                                     backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)


def single_instance() -> bool:
    if sys.platform != "win32":
        return True
    import ctypes
    ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\DeskBuddyAgentMutex")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def selftest(report: str) -> int:
    """Controleert dat de (bevroren) exe alles kan laden zonder echt te starten."""
    import json
    out: dict = {}
    try:
        from . import VERSION
        from .actions import REGISTRY, load_all
        from .brain import make_provider
        from .monitor import MONITOR
        from .security import ensure_certificate
        from .server import Agent  # noqa: F401
        from . import gui  # noqa: F401
        import pystray  # noqa: F401
        from pycaw.pycaw import AudioUtilities  # noqa: F401
        load_all()
        _c, _k, fp = ensure_certificate()
        out = {
            "version": VERSION, "actions": len(REGISTRY), "fingerprint": fp,
            "provider": type(make_provider({"provider": "offline"})).__name__,
            "cpu": MONITOR.snapshot().get("cpu"), "ok": True,
        }
    except Exception as e:  # noqa: BLE001
        import traceback
        out = {"ok": False, "error": repr(e), "trace": traceback.format_exc()}
    with open(report, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return 0 if out.get("ok") else 1


def main() -> None:
    ap = argparse.ArgumentParser(prog="DeskBuddyAgent")
    ap.add_argument("--headless", action="store_true", help="zonder venster (console)")
    ap.add_argument("--minimized", action="store_true", help="start geminimaliseerd in het systeemvak")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--print-pairing", action="store_true", help="toon koppelcode in de console")
    ap.add_argument("--selftest", metavar="RAPPORT", help="laad alle modules, schrijf een rapport en stop (voor CI)")
    args, _ = ap.parse_known_args()
    setup_logging(args.verbose)
    if args.selftest:
        sys.exit(selftest(args.selftest))
    if not single_instance():
        if not args.headless:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "DeskBuddy Agent draait al (kijk in het systeemvak).", "DeskBuddy", 0x40)
        return

    from .server import Agent
    config = Config()
    agent = Agent(config)
    try:
        from . import autostart
        if config.get("autostart") and not autostart.is_enabled():
            autostart.set_enabled(True)
        else:
            autostart.sync_path()
    except Exception:  # noqa: BLE001
        pass

    if args.headless:
        if args.print_pairing:
            print("Koppelcode:", agent.pairing.code, "| fingerprint:", agent.fingerprint, flush=True)
            print("QR:", agent.pair_payload(), flush=True)
        try:
            asyncio.run(agent.main())
        except KeyboardInterrupt:
            pass
        return

    thread = threading.Thread(target=lambda: asyncio.run(agent.main()), daemon=True, name="agent-loop")
    thread.start()
    from .gui import AgentWindow
    AgentWindow(agent, start_hidden=args.minimized or bool(config.get("start_minimized"))).run()
    agent.shutdown()
    thread.join(timeout=3)
    os._exit(0)


if __name__ == "__main__":
    main()
