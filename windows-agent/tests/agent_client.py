"""Commandline-testclient: koppelt met de agent en stuurt opdrachten, net als de Android-app.

Gebruik:  python tests/agent_client.py --host 127.0.0.1 --code 123456 "open kladblok" "sluit kladblok"
"""
import argparse
import asyncio
import hashlib
import json
import os
import ssl
import sys
import uuid

STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".client_state.json")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=47811)
    ap.add_argument("--code", help="koppelcode (eerste keer)")
    ap.add_argument("--auto-confirm", choices=["yes", "no"], default="no")
    ap.add_argument("--action", help="directe actie als JSON: {\"action\":..., \"params\":{...}}")
    ap.add_argument("texts", nargs="*")
    a = ap.parse_args()
    from websockets.asyncio.client import connect
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # we pinnen zelf de vingerafdruk
    state = json.load(open(STATE)) if os.path.exists(STATE) and not a.code else {}
    async with connect("wss://%s:%d" % (a.host, a.port), ssl=ctx, max_size=4 << 20) as ws:
        der = ws.transport.get_extra_info("ssl_object").getpeercert(binary_form=True)
        fp = hashlib.sha256(der).hexdigest().upper()
        hello = json.loads(await ws.recv())
        print("hello:", hello["pc_name"], hello["version"], "fp", fp[:16])
        if state.get("fp") and state["fp"] != fp:
            sys.exit("Certificaat-vingerafdruk komt niet overeen!")
        if a.code:
            await ws.send(json.dumps({"type": "pair", "code": a.code, "device_id": uuid.uuid4().hex, "device_name": "Testclient"}))
        else:
            await ws.send(json.dumps({"type": "auth", "device_id": state["device_id"], "token": state["token"]}))
        msg = json.loads(await ws.recv())
        print("<-", msg["type"], msg.get("reason", ""))
        if msg["type"] == "paired":
            json.dump({"device_id": msg["device_id"], "token": msg["token"], "fp": fp}, open(STATE, "w"))
        elif msg["type"] != "auth_ok":
            sys.exit(1)
        if msg["type"] == "auth_ok":
            print("   acties:", len(msg["actions"]))
        else:
            print("<-", json.loads(await ws.recv())["type"])
        queue = list(a.texts)
        if a.action:
            spec = json.loads(a.action)
            await ws.send(json.dumps({"type": "action", "id": "a1", **spec}))
            queue.insert(0, None)
        rid = 0
        while queue:
            item = queue.pop(0)
            if item is not None:
                rid += 1
                print("\n->", item)
                await ws.send(json.dumps({"type": "chat", "id": str(rid), "text": item,
                                          "context": {"buddy_name": "DeskBuddy", "user_name": "Tester"}}))
            while True:
                m = json.loads(await ws.recv())
                t = m["type"]
                if t == "status":
                    continue
                if t == "confirm_required":
                    print("   ?", m["question"], "->", a.auto_confirm)
                    await ws.send(json.dumps({"type": "confirm", "confirm_id": m["confirm_id"], "accept": a.auto_confirm == "yes"}))
                    continue
                if "image_b64" in m:
                    m["image_b64"] = "<%d bytes>" % len(m["image_b64"])
                print("  ", t, json.dumps({k: v for k, v in m.items() if k not in ("type", "id")}, ensure_ascii=False)[:300])
                if t in ("reply", "result"):
                    break


if __name__ == "__main__":
    asyncio.run(main())
