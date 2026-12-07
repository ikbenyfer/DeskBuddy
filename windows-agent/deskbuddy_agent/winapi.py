"""Kleine ctypes-wrappers rond de Windows-API (geen pywin32 nodig)."""
from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes
from typing import Dict, List, Optional, Tuple

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    dwmapi = ctypes.WinDLL("dwmapi")
    ole32 = ctypes.WinDLL("ole32")

    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]

SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9
SW_SHOW = 5
WM_CLOSE = 0x0010
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
GW_OWNER = 4
DWMWA_CLOAKED = 14
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001

VK = {
    "VOLUME_MUTE": 0xAD, "VOLUME_DOWN": 0xAE, "VOLUME_UP": 0xAF,
    "MEDIA_NEXT": 0xB0, "MEDIA_PREV": 0xB1, "MEDIA_STOP": 0xB2, "MEDIA_PLAY_PAUSE": 0xB3,
    "LWIN": 0x5B, "MENU": 0x12, "TAB": 0x09, "D": 0x44, "M": 0x4D, "F11": 0x7A, "SHIFT": 0x10,
    "LEFT": 0x25, "RIGHT": 0x27,
}


def press_keys(*names: str) -> None:
    """Drukt een toetscombinatie in (bv. 'LWIN', 'D') en laat ze in omgekeerde volgorde los."""
    codes = [VK[n] if isinstance(n, str) else n for n in names]
    for c in codes:
        user32.keybd_event(c, 0, KEYEVENTF_EXTENDEDKEY, 0)
    time.sleep(0.03)
    for c in reversed(codes):
        user32.keybd_event(c, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)


def window_title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_pid(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _is_cloaked(hwnd) -> bool:
    cloaked = ctypes.c_int(0)
    try:
        dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    except OSError:
        return False
    return cloaked.value != 0


def list_windows() -> List[Dict]:
    """Zichtbare, 'echte' top-level vensters (zoals in Alt+Tab)."""
    out: List[Dict] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = window_title(hwnd)
        if not title:
            return True
        if user32.GetWindow(hwnd, GW_OWNER):
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        if _is_cloaked(hwnd):
            return True
        if title in ("Program Manager", "Windows Input Experience"):
            return True
        out.append({"hwnd": int(hwnd), "title": title, "pid": window_pid(hwnd),
                    "minimized": bool(user32.IsIconic(hwnd)), "maximized": bool(user32.IsZoomed(hwnd))})
        return True

    user32.EnumWindows(proto(cb), 0)
    return out


def focus_window(hwnd: int) -> bool:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Alt-truc: Windows staat SetForegroundWindow alleen toe na recente invoer.
    user32.keybd_event(VK["MENU"], 0, KEYEVENTF_EXTENDEDKEY, 0)
    user32.keybd_event(VK["MENU"], 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
    ok = bool(user32.SetForegroundWindow(hwnd))
    return ok


def foreground_window() -> int:
    return int(user32.GetForegroundWindow() or 0)


def window_rect(hwnd: int) -> Tuple[int, int, int, int]:
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def list_monitors() -> List[Dict]:
    mons: List[Dict] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, hdc, lprect, lparam):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        w = mi.rcWork
        m = mi.rcMonitor
        mons.append({"handle": int(hmon), "work": (w.left, w.top, w.right, w.bottom),
                     "rect": (m.left, m.top, m.right, m.bottom), "primary": bool(mi.dwFlags & 1)})
        return True

    user32.EnumDisplayMonitors(None, None, proto(cb), 0)
    return mons


def monitor_of_window(hwnd: int) -> int:
    return int(user32.MonitorFromWindow(hwnd, 2) or 0)


# ---- Known folders ------------------------------------------------------
class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", wintypes.BYTE * 8)]

    def __init__(self, s: str):
        super().__init__()
        import uuid
        u = uuid.UUID(s)
        self.Data1, self.Data2, self.Data3 = u.fields[0], u.fields[1], u.fields[2]
        for i, b in enumerate(u.bytes[8:]):
            self.Data4[i] = b if b < 128 else b - 256


KNOWN_FOLDERS = {
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "music": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}


def known_folder(name: str) -> str:
    home = os.path.expanduser("~")
    if name == "home":
        return home
    fallback = {"desktop": "Desktop", "downloads": "Downloads", "documents": "Documents",
                "pictures": "Pictures", "music": "Music", "videos": "Videos"}
    if IS_WINDOWS and name in KNOWN_FOLDERS:
        p = ctypes.c_wchar_p()
        guid = GUID(KNOWN_FOLDERS[name])
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(p)) == 0:
            path = p.value
            ole32.CoTaskMemFree(p)
            if path:
                return path
    return os.path.join(home, fallback.get(name, ""))


# ---- Prullenbak -----------------------------------------------------------
class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def recycle(path: str) -> bool:
    FO_DELETE = 3
    FOF_ALLOWUNDO, FOF_NOCONFIRMATION, FOF_SILENT, FOF_NOERRORUI = 0x40, 0x10, 0x4, 0x400
    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = os.path.abspath(path) + "\0"
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
    return shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not os.path.exists(path)


def lock_workstation() -> bool:
    return bool(user32.LockWorkStation())


def suspend() -> bool:
    powrprof = ctypes.WinDLL("powrprof")
    return bool(powrprof.SetSuspendState(False, False, False))


def message_box_async(title: str, text: str) -> None:
    import threading
    MB_ICONINFORMATION, MB_TOPMOST, MB_SETFOREGROUND = 0x40, 0x40000, 0x10000
    threading.Thread(target=lambda: user32.MessageBoxW(None, text, title, MB_ICONINFORMATION | MB_TOPMOST | MB_SETFOREGROUND),
                     daemon=True).start()
