from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime
from typing import Dict, Optional, Set

import psutil

from .classifier import classify_domain
from .models import FocusSample

user32 = ctypes.WinDLL("user32", use_last_error=True)

BROWSER_PROCESSES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe"}


def get_foreground_window() -> int:
    return int(user32.GetForegroundWindow())


def get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length == 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def get_process_id(hwnd: int) -> int:
    process_id = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
    return int(process_id.value)


def get_process_name(process_id: int) -> str:
    try:
        return psutil.Process(process_id).name()
    except Exception:  # noqa: BLE001
        return "unknown.exe"


class ForegroundWindowTracker:
    def __init__(self, database, browser_cache, excluded_process_ids: Optional[Set[int]] = None) -> None:
        self.database = database
        self.browser_cache = browser_cache
        self.excluded_process_ids = set(excluded_process_ids or [])

    def capture(self, rules: Dict[str, list]) -> Optional[FocusSample]:
        hwnd = get_foreground_window()
        if hwnd == 0:
            return None

        title = get_window_title(hwnd).strip()
        process_id = get_process_id(hwnd)
        if process_id in self.excluded_process_ids:
            return None
        app_name = get_process_name(process_id)

        domain = None
        category = None
        if app_name.lower() in BROWSER_PROCESSES:
            snapshot = self.browser_cache.get_recent(max_age_seconds=20, title_hint=title)
            if snapshot is not None:
                domain = snapshot.domain
                category = classify_domain(domain, rules)

        sample = FocusSample(
            sampled_at=datetime.now(),
            app_name=app_name,
            window_title=title or "(No title)",
            process_id=process_id,
            domain=domain,
            category=category,
        )
        self.database.insert_focus_sample(sample)
        return sample
