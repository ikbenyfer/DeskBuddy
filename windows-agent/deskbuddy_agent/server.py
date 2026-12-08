"""WebSocket-server (TLS), koppelen, authenticatie, opdrachten en statusupdates."""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import queue
import socket
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import psutil

from . import DISCOVERY_PORT, PROTOCOL_VERSION, VERSION, actions
from .actions import ActionError, confirmation_needed, run_action, validate_params
from .actions.apps import INDEX
from .brain import BrainSession, Reply, Turn, make_provider
from .config import Config
from .monitor import MONITOR
from .security import PairingCode, ensure_certificate, hash_token, new_token, ssl_context

log = logging.getLogger("deskbuddy.server")


def _com_init():
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:  # noqa: BLE001
        pass


def local_ips() -> List[str]:
    ips: List[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    stats = psutil.net_if_stats()
    for name, addrs in psutil.net_if_addrs().items():
        if name in stats and not stats[name].isup:
            continue
        low = name.lower()
        if any(v in low for v in ("vmware", "virtualbox", "vethernet", "loopback", "wsl", "hyper-v")):
            continue
        for a in addrs:
            if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254.")) and a.address not in ips:
                ips.append(a.address)
    return ips or ["127.0.0.1"]


class Client:
    def __init__(self, ws, addr: str):
        self.ws = ws
        self.addr = addr
        self.device_id = ""
        self.name = ""
        self.authed = False
        self.send_lock = asyncio.Lock()
        self.tasks: set = set()
        self.confirms: Dict[str, asyncio.Future] = {}
        self.session = BrainSession()
        self.connected_at = time.time()
        self.voice = None  # jarvis.live.VoiceSession zolang de tablet in stemmodus is

    async def send(self, msg: Dict[str, Any]) -> None:
        async with self.send_lock:
            try:
                await self.ws.send(json.dumps(msg, ensure_ascii=False))
            except Exception:  # noqa: BLE001 - verbinding weg
                pass

    async def send_bytes(self, data: bytes) -> None:
        async with self.send_lock:
            try:
                await self.ws.send(data)
            except Exception:  # noqa: BLE001
                pass


class Agent:
    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        self.pairing = PairingCode()
        self.cert, self.key, self.fingerprint = ensure_certificate()
        self.clients: List[Client] = []
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=4, initializer=_com_init,
                                                              thread_name_prefix="action")
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self._stop: Optional[asyncio.Event] = None
        self.port = int(self.config.get("port") or 47811)
        self.running = False
        self.start_error = ""
        actions.load_all()

    # ---------- GUI/log ----------
    def emit(self, kind: str, **data) -> None:
        data["time"] = time.strftime("%H:%M:%S")
        self.events.put((kind, data))
        if kind == "log":
            log.info("%s", data.get("text"))

    def clients_info(self) -> List[Dict[str, Any]]:
        return [{"device_id": c.device_id, "name": c.name, "addr": c.addr} for c in self.clients if c.authed]

    def pair_payload(self) -> str:
        from urllib.parse import quote
        return "deskbuddy://pair?h=%s&p=%d&c=%s&fp=%s&n=%s&id=%s" % (
            ",".join(local_ips()), self.port, self.pairing.code, self.fingerprint,
            quote(self.config.get("pc_name")), self.config.get("pc_id"))

    # ---------- thread-safe bediening vanuit GUI ----------
    def call(self, coro_fn, *args):
        if self.loop:
            return asyncio.run_coroutine_threadsafe(coro_fn(*args), self.loop)
        return None

    async def stop_all(self) -> None:
        for c in list(self.clients):
            await self._stop_client(c, notify=True)

    async def unpair(self, device_id: str) -> None:
        devices = dict(self.config.get("devices") or {})
        devices.pop(device_id, None)
        self.config.set("devices", devices)
        for c in list(self.clients):
            if c.device_id == device_id:
                await c.send({"type": "unpaired"})
                await c.ws.close()
        self.emit("devices")

    def shutdown(self) -> None:
        if self.loop and self._stop:
            self.loop.call_soon_threadsafe(self._stop.set)

    # ---------- server ----------
    async def main(self) -> None:
        from websockets.asyncio.server import serve
        self.loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        self.loop.run_in_executor(None, INDEX.refresh)
        transport = None
        try:
            transport, _ = await self.loop.create_datagram_endpoint(lambda: Discovery(self),
                                                                    local_addr=("0.0.0.0", DISCOVERY_PORT),
                                                                    allow_broadcast=True)
        except OSError as e:
            log.warning("Discovery-poort bezet: %s", e)
        try:
            async with serve(self.handler, "0.0.0.0", self.port, ssl=ssl_context(self.cert, self.key),
                             max_size=1 << 20, ping_interval=15, ping_timeout=20):
                self.running = True
                self.emit("log", text="Server gestart op poort %d (TLS)" % self.port, level="info")
                self.emit("server", running=True)
                status_task = asyncio.ensure_future(self.status_loop())
                from .usb import UsbTunnel
                usb = UsbTunnel(self.port, self.config.get, self.emit)
                usb.start()
                await self._stop.wait()
                usb.stop()
                status_task.cancel()
        except OSError as e:
            self.start_error = "Poort %d is al in gebruik (draait DeskBuddy al?)" % self.port
            self.emit("server", running=False, error=self.start_error)
            log.error("Server kon niet starten: %s", e)
        finally:
            self.running = False
            if transport:
                transport.close()

    async def status_loop(self) -> None:
        while True:
            snap = MONITOR.snapshot()
            snap["paused"] = bool(self.config.get("paused"))
            self.emit("status", **snap)
            msg = {"type": "status", "status": snap}
            for c in list(self.clients):
                if c.authed:
                    await c.send(msg)
            await asyncio.sleep(3)

    async def handler(self, ws) -> None:
        addr = "%s" % (ws.remote_address[0] if ws.remote_address else "?")
        client = Client(ws, addr)
        self.clients.append(client)
        try:
            await client.send({"type": "hello", "pc_name": self.config.get("pc_name"), "pc_id": self.config.get("pc_id"),
                               "version": VERSION, "protocol": PROTOCOL_VERSION})
            try:
                first = await asyncio.wait_for(ws.recv(), timeout=30)
            except asyncio.TimeoutError:
                return
            if not await self.authenticate(client, first):
                return
            await self.on_authed(client)
            async for raw in ws:
                await self.dispatch(client, raw)
        except Exception as e:  # noqa: BLE001
            log.debug("Verbinding %s gesloten: %s", addr, e)
        finally:
            if client.voice:
                await client.voice.stop()
                client.voice = None
            await self._stop_client(client, notify=False)
            if client in self.clients:
                self.clients.remove(client)
            if client.authed:
                self.emit("log", text="%s heeft de verbinding verbroken" % (client.name or addr), level="info")
                self.emit("devices")

    async def authenticate(self, client: Client, raw) -> bool:
        try:
            msg = json.loads(raw)
        except (TypeError, ValueError):
            return False
        devices = dict(self.config.get("devices") or {})
        t = msg.get("type")
        if t == "pair":
            ok, err = self.pairing.verify(str(msg.get("code", "")))
            if not ok:
                self.emit("log", text="Mislukte koppelpoging vanaf %s" % client.addr, level="warn")
                await client.send({"type": "auth_fail", "reason": err})
                return False
            device_id = str(msg.get("device_id") or uuid.uuid4().hex)[:64]
            token = new_token()
            devices[device_id] = {"name": str(msg.get("device_name") or "Android")[:60], "token_hash": hash_token(token),
                                  "paired_at": time.strftime("%Y-%m-%d %H:%M"), "last_seen": time.strftime("%Y-%m-%d %H:%M")}
            self.config.set("devices", devices)
            client.device_id, client.name = device_id, devices[device_id]["name"]
            await client.send({"type": "paired", "device_id": device_id, "token": token,
                               "pc_id": self.config.get("pc_id"), "pc_name": self.config.get("pc_name"),
                               "fingerprint": self.fingerprint})
            self.emit("log", text="Nieuw apparaat gekoppeld: %s" % client.name, level="ok")
            self.emit("pair_rotated")
        elif t == "auth":
            dev = devices.get(str(msg.get("device_id")))
            import hmac
            if not dev or not hmac.compare_digest(dev.get("token_hash", ""), hash_token(str(msg.get("token", "")))):
                await client.send({"type": "auth_fail", "reason": "Dit apparaat is niet (meer) gekoppeld.", "unpaired": True})
                self.emit("log", text="Geweigerd: onbekend apparaat vanaf %s" % client.addr, level="warn")
                return False
            dev["last_seen"] = time.strftime("%Y-%m-%d %H:%M")
            self.config.set("devices", devices)
            client.device_id, client.name = str(msg.get("device_id")), dev.get("name", "Android")
        else:
            await client.send({"type": "auth_fail", "reason": "Eerst koppelen of inloggen."})
            return False
        client.authed = True
        return True

    async def on_authed(self, client: Client) -> None:
        disabled = self.config.get("disabled_actions") or []
        await client.send({"type": "auth_ok", "pc_name": self.config.get("pc_name"), "pc_id": self.config.get("pc_id"),
                           "version": VERSION, "paused": bool(self.config.get("paused")),
                           "ai_provider": self.config.ai().get("provider"),
                           "voice": bool(self.config.ai().get("gemini_api_key")),
                           "actions": [a.describe() for a in actions.REGISTRY.values() if a.name not in disabled],
                           "status": MONITOR.snapshot()})
        self.emit("log", text="%s verbonden (%s)" % (client.name, client.addr), level="ok")
        self.emit("devices")

    async def dispatch(self, client: Client, raw) -> None:
        if isinstance(raw, (bytes, bytearray)):
            if client.voice:  # microfoongeluid van de tablet (PCM16, 16 kHz, mono)
                client.voice.feed_audio(bytes(raw))
            return
        try:
            msg = json.loads(raw)
        except (TypeError, ValueError):
            return
        t = msg.get("type")
        rid = msg.get("id")
        if t == "ping":
            await client.send({"type": "pong", "id": rid, "t": msg.get("t")})
        elif t == "chat":
            self._spawn(client, self.handle_chat(client, rid, str(msg.get("text", ""))[:2000], msg.get("context") or {}))
        elif t == "action":
            self._spawn(client, self.handle_action(client, rid, str(msg.get("action", "")), msg.get("params") or {}))
        elif t == "confirm":
            fut = client.confirms.pop(str(msg.get("confirm_id")), None)
            if fut and not fut.done():
                fut.set_result(bool(msg.get("accept")))
        elif t == "stop":
            await self._stop_client(client, notify=False)
            self.emit("log", text="Noodstop vanaf %s" % client.name, level="warn")
            await client.send({"type": "stopped", "id": rid})
        elif t == "voice_start":
            await self.start_voice(client)
        elif t == "voice_stop":
            if client.voice:
                await client.voice.stop()
                client.voice = None
            await client.send({"type": "voice_state", "state": "off", "message": ""})
        elif t == "voice_text":
            if client.voice:
                await client.voice.send_text(str(msg.get("text", ""))[:2000])
        elif t == "reset_conversation":
            client.session.reset()
            await client.send({"type": "ok", "id": rid})
        elif t == "get_ai_config":
            await client.send({"type": "ai_config", "id": rid, "config": self.public_ai_config()})
        elif t == "set_ai_config":
            vals = {k: v for k, v in (msg.get("config") or {}).items() if not (k.endswith("api_key") and not v)}
            if vals.get("provider") not in (None, "offline", "anthropic", "gemini", "openai"):
                vals.pop("provider")
            self.config.update_ai(vals)
            for c in self.clients:
                c.session.reset()
            self.emit("log", text="AI-instellingen gewijzigd door %s" % client.name, level="info")
            self.emit("ai_changed")
            await self.restart_voice()
            await client.send({"type": "ai_config", "id": rid, "config": self.public_ai_config()})
        elif t == "list_ai_models":
            res = await self.loop.run_in_executor(None, self.ai_models, msg.get("provider") or "gemini")
            await client.send({"type": "ai_models", "id": rid, **res})
        elif t == "test_ai":
            ok, text = await self.loop.run_in_executor(None, self.test_ai)
            await client.send({"type": "ai_test", "id": rid, "ok": ok, "message": text})
        elif t == "get_status":
            await client.send({"type": "status", "id": rid, "status": MONITOR.snapshot()})
        elif t == "get_apps":
            await client.send({"type": "apps", "id": rid, "apps": INDEX.names()})
        elif t == "test":
            t0 = time.time()
            res = await self.loop.run_in_executor(self.executor, run_action, "get_time", {})
            await client.send({"type": "test_result", "id": rid, "ok": bool(res.get("ok")),
                               "ms": round((time.time() - t0) * 1000), "message": res.get("message")})

    async def start_voice(self, client: Client) -> None:
        from .jarvis.live import VoiceSession
        if self.config.get("paused"):
            await client.send({"type": "voice_state", "state": "error", "message": "DeskBuddy is gepauzeerd op de pc."})
            return
        if client.voice and client.voice.task and not client.voice.task.done():
            await client.send({"type": "voice_state", "state": client.voice.state or "connecting", "message": ""})
            return
        client.voice = VoiceSession(self, client)
        client.voice.start()

    async def restart_voice(self) -> None:
        """Na gewijzigde AI-instellingen: lopende stemgesprekken opnieuw opbouwen met de nieuwe sleutel/model."""
        for c in list(self.clients):
            if c.voice:
                await c.voice.stop()
                c.voice = None
                await self.start_voice(c)

    def ai_models(self, provider: str) -> Dict[str, Any]:
        """Modellen die bij de opgeslagen sleutel horen (voor de keuzelijst in de app/GUI)."""
        cfg = self.config.ai()
        try:
            if provider == "gemini":
                from .brain.llm_gemini import list_models
                if not cfg.get("gemini_api_key"):
                    return {"ok": False, "models": [], "message": "Vul eerst een Gemini API-key in."}
                return {"ok": True, "models": list_models(cfg["gemini_api_key"])}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "models": [], "message": str(e)[:200]}
        return {"ok": False, "models": [], "message": "Niet ondersteund voor %s" % provider}

    def test_ai(self) -> Tuple[bool, str]:
        cfg = self.config.ai()
        p = cfg.get("provider")
        if p == "gemini":
            if not cfg.get("gemini_api_key"):
                return False, "Geen Gemini API-key ingevuld."
            from .brain.llm_gemini import test_key
            return test_key(cfg["gemini_api_key"], cfg.get("gemini_model") or "")
        if p == "anthropic":
            return (bool(cfg.get("anthropic_api_key")), "Claude-sleutel ingevuld." if cfg.get("anthropic_api_key") else "Geen Claude API-key ingevuld.")
        if p == "openai":
            import urllib.request
            try:
                urllib.request.urlopen(cfg["openai_base_url"].rstrip("/") + "/models", timeout=5).close()
                return True, "Model-server bereikbaar."
            except Exception as e:  # noqa: BLE001
                return False, "Model-server niet bereikbaar: %s" % e
        return True, "Offline brein: geen sleutel nodig."

    def public_ai_config(self) -> Dict[str, Any]:
        cfg = self.config.ai()
        for k in ("anthropic_api_key", "gemini_api_key", "openai_api_key"):
            cfg["has_" + k] = bool(cfg.get(k))
            cfg[k] = ""
        return cfg

    def _spawn(self, client: Client, coro) -> None:
        task = asyncio.ensure_future(coro)
        client.tasks.add(task)
        task.add_done_callback(client.tasks.discard)

    async def _stop_client(self, client: Client, notify: bool) -> None:
        for fut in list(client.confirms.values()):
            if not fut.done():
                fut.set_result(False)
        client.confirms.clear()
        for t in list(client.tasks):
            t.cancel()
        if notify:
            await client.send({"type": "stopped"})

    # ---------- uitvoeren ----------
    async def run_tool(self, client: Client, rid, name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if self.config.get("paused"):
            return {"ok": False, "message": "DeskBuddy is gepauzeerd op de pc; ik voer nu niets uit."}
        act = actions.REGISTRY.get(name)
        if act is None or name in (self.config.get("disabled_actions") or []):
            self.emit("log", text="Geweigerd (niet toegestaan): %s" % name, level="warn")
            return {"ok": False, "message": "Die actie staat niet op de lijst met toegestane acties."}
        try:
            clean = validate_params(act, params if isinstance(params, dict) else {})
        except ActionError as e:
            return {"ok": False, "message": str(e)}
        question = confirmation_needed(act, clean)
        if question:
            cid = uuid.uuid4().hex
            fut = self.loop.create_future()
            client.confirms[cid] = fut
            await client.send({"type": "confirm_required", "id": rid, "confirm_id": cid, "question": question,
                               "action": name, "params": clean})
            self.emit("log", text="Wacht op bevestiging: %s" % question, level="info")
            try:
                accepted = await asyncio.wait_for(fut, timeout=90)
            except asyncio.TimeoutError:
                accepted = False
            finally:
                client.confirms.pop(cid, None)
            if not accepted:
                self.emit("log", text="Niet bevestigd: %s" % name, level="info")
                return {"ok": False, "cancelled": True, "message": "Oké, dat heb ik niet gedaan."}
        self.emit("log", text="Uitvoeren: %s %s" % (name, json.dumps(clean, ensure_ascii=False) if clean else ""), level="run")
        await client.send({"type": "action_started", "id": rid, "action": name, "params": clean})
        res = await self.loop.run_in_executor(self.executor, run_action, name, clean)
        self.emit("log", text="%s %s: %s" % ("✓" if res.get("ok") else "✗", name, res.get("message", "")),
                  level="ok" if res.get("ok") else "fail")
        await client.send({"type": "action_done", "id": rid, "action": name, "ok": bool(res.get("ok")),
                           "message": res.get("message", ""), "verified": res.get("verified")})
        return res

    async def handle_action(self, client: Client, rid, name: str, params: Dict[str, Any]) -> None:
        self.emit("log", text="Opdracht van %s: actie %s" % (client.name, name), level="cmd")
        try:
            res = await self.run_tool(client, rid, name, params)
        except asyncio.CancelledError:
            await client.send({"type": "result", "id": rid, "ok": False, "message": "Gestopt."})
            raise
        data = res.get("data") or {}
        out = {"type": "result", "id": rid, "ok": bool(res.get("ok")), "message": res.get("message", ""),
               "verified": res.get("verified")}
        if isinstance(data, dict) and data.get("image_jpeg_b64"):
            out["image_b64"] = data["image_jpeg_b64"]
        await client.send(out)

    async def handle_chat(self, client: Client, rid, text: str, context: Dict[str, Any]) -> None:
        self.emit("log", text="%s: \"%s\"" % (client.name, text), level="cmd")
        if self.config.get("paused"):
            await client.send({"type": "reply", "id": rid, **Reply("Ik ben op dit moment gepauzeerd op je pc.", "sleepy").to_dict()})
            return
        ai_cfg = self.config.ai()
        ai_cfg["_disabled"] = self.config.get("disabled_actions") or []
        ai_cfg["_pc_name"] = self.config.get("pc_name")
        provider_key = json.dumps([ai_cfg.get("provider"), ai_cfg.get("anthropic_model"), ai_cfg.get("gemini_model"), ai_cfg.get("openai_model")])
        if client.session.provider_key != provider_key:
            client.session.reset()
            client.session.provider_key = provider_key
        try:
            brain = make_provider(ai_cfg)
        except Exception as e:  # noqa: BLE001 - bv. ontbrekende SDK
            log.warning("AI-provider niet beschikbaar, val terug op offline: %s", e)
            from .brain.rules import RuleBrain
            brain = RuleBrain()

        async def say(t: str):
            await client.send({"type": "say", "id": rid, "text": t})

        async def tool(name: str, params: Dict[str, Any]):
            return await self.run_tool(client, rid, name, params)

        await client.send({"type": "thinking", "id": rid, "provider": getattr(brain, "name", "offline")})
        try:
            reply = await brain.handle(Turn(text, context, tool, say), client.session)
        except asyncio.CancelledError:
            await client.send({"type": "reply", "id": rid, "say": "Oké, ik stop.", "mood": "surprised", "stopped": True})
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("Brein-fout")
            reply = Reply("Oeps, er ging iets mis in mijn brein: %s" % e, "confused")
        self.emit("log", text="DeskBuddy: %s" % reply.say, level="reply")
        await client.send({"type": "reply", "id": rid, **reply.to_dict()})


class Discovery(asyncio.DatagramProtocol):
    def __init__(self, agent: Agent):
        self.agent = agent
        self.transport = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if data.strip() == b"DESKBUDDY_DISCOVER":
            reply = json.dumps({"deskbuddy": 1, "pc_name": self.agent.config.get("pc_name"),
                                "pc_id": self.agent.config.get("pc_id"), "port": self.agent.port,
                                "fp": self.agent.fingerprint, "version": VERSION}).encode()
            self.transport.sendto(reply, addr)
