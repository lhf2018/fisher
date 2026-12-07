from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Optional

DESKTOP_SWITCHDESKTOP = 0x0100
DESKTOP_READOBJECTS = 0x0001


class LastInputInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


def _load_libraries():
    if sys.platform != "win32":
        return None, None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LastInputInfo)]
    user32.GetLastInputInfo.restype = wintypes.BOOL
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    user32.CloseDesktop.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    return user32, kernel32


_user32, _kernel32 = _load_libraries()


def get_idle_seconds() -> int:
    """Seconds since the last keyboard/mouse input, 0 when unavailable."""
    if _user32 is None or _kernel32 is None:
        return 0
    info = LastInputInfo()
    info.cbSize = ctypes.sizeof(LastInputInfo)
    if not _user32.GetLastInputInfo(ctypes.byref(info)):
        return 0
    tick_count = int(_kernel32.GetTickCount64()) & 0xFFFFFFFF
    elapsed_ms = tick_count - int(info.dwTime)
    if elapsed_ms < 0:
        elapsed_ms += 1 << 32
    return max(0, elapsed_ms // 1000)


def is_session_locked() -> bool:
    """True when the secure desktop (lock screen / UAC) owns the input desktop."""
    if _user32 is None:
        return False
    handle = _user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP | DESKTOP_READOBJECTS)
    if handle:
        _user32.CloseDesktop(handle)
        return False
    # Fallback: OpenInputDesktop can be denied by policy. Treat only a missing
    # foreground window or a title-less secure window as locked so tracking can
    # resume instead of stalling forever.
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return True
    return _user32.GetWindowTextLengthW(hwnd) == 0


def is_idle(threshold_seconds: int) -> bool:
    if threshold_seconds <= 0:
        return False
    return get_idle_seconds() >= int(threshold_seconds)
