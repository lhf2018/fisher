from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class BrowserSnapshot:
    browser: str
    domain: str
    title: str
    observed_at: datetime


@dataclass
class FocusSample:
    sampled_at: datetime
    app_name: str
    window_title: str
    process_id: int
    domain: Optional[str] = None
    category: Optional[str] = None
