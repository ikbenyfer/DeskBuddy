"""USB-kabel: de agent zet met adb reverse een tunnel op zodra een tablet aangesloten is."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deskbuddy_agent import usb  # noqa: E402


def test_parse_devices():
    out = "List of devices attached\n330037c3e1a8b5db\tdevice\nabc\tunauthorized\n\n"
    assert usb.parse_devices(out) == ["330037c3e1a8b5db"]


def test_tunnel_is_set_up_once_and_forgotten_when_unplugged():
    calls, devices, reversed_ = [], ["List of devices attached\nTAB1\tdevice\n"], set()

    def runner(args):
        calls.append(args)
        if args == ["devices"]:
            return devices[0]
        if args[2:] == ["reverse", "--list"]:
            return "".join("%s tcp:47811 tcp:47811\n" % s for s in reversed_)
        if args[2] == "reverse":
            reversed_.add(args[1])
            return ""
        return ""
    logs = []
    t = usb.UsbTunnel(47811, lambda k, d=None: d, lambda kind, **kw: logs.append(kw["text"]), runner=runner)
    t.tick()
    assert ["-s", "TAB1", "reverse", "tcp:47811", "tcp:47811"] in calls and t.tunnels == {"TAB1": True}
    n = len(calls)
    t.tick()   # staat al: niet opnieuw instellen
    assert not any(c[2:3] == ["reverse"] and len(c) == 5 for c in calls[n:])
    devices[0] = "List of devices attached\n"
    t.tick()
    assert t.tunnels == {} and any("losgekoppeld" in x for x in logs)


def test_switched_off_in_settings():
    calls = []
    t = usb.UsbTunnel(47811, lambda k, d=None: False if k == "usb_cable" else d, lambda *a, **k: None,
                      runner=lambda a: calls.append(a) or "")
    t.tick()
    assert calls == []
