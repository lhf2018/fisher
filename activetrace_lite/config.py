from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

APP_NAME = "ActiveTraceLite"
POLL_INTERVAL_SECONDS = 5
DEFAULT_RETENTION_DAYS = 30
DEFAULT_BRIDGE_PORT = 38941
DEFAULT_IDLE_THRESHOLD_SECONDS = 120
IDLE_THRESHOLD_OPTIONS = (60, 120, 300, 0)

LEGACY_CATEGORY_LABELS = {
    "Work": "工作",
    "Learning": "学习",
    "Entertainment": "娱乐",
    "Uncategorized": "未分类",
}

DEFAULT_CLASSIFICATION_RULES = {
    "工作": [
        "jira",
        "confluence",
        "notion.so",
        "slack.com",
        "teams.microsoft.com",
        "excel.exe",
        "word.exe",
        "powerpoint.exe",
        "code.exe",
    ],
    "学习": [
        "github.com",
        "stackoverflow.com",
        "developer.mozilla.org",
        "learn.microsoft.com",
        "anki.exe",
        "zotero.exe",
    ],
    "娱乐": [
        "youtube.com",
        "bilibili.com",
        "netflix.com",
        "twitch.tv",
        "steam.exe",
        "spotify.exe",
    ],
}


@dataclass
class AppPaths:
    data_dir: Path
    database_path: Path
    exports_dir: Path


def build_paths() -> AppPaths:
    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        data_dir = Path(local_app_data) / APP_NAME
    else:
        data_dir = Path.cwd() / ".activetrace_lite"

    exports_dir = data_dir / "exports"
    return AppPaths(
        data_dir=data_dir,
        database_path=data_dir / "activetrace_lite.db",
        exports_dir=exports_dir,
    )


def ensure_directories(paths: AppPaths) -> None:
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    paths.exports_dir.mkdir(parents=True, exist_ok=True)


def default_settings() -> Dict[str, object]:
    return {
        "poll_interval_seconds": POLL_INTERVAL_SECONDS,
        "retention_days": DEFAULT_RETENTION_DAYS,
        "bridge_port": DEFAULT_BRIDGE_PORT,
        "classification_rules": DEFAULT_CLASSIFICATION_RULES,
        "excluded_patterns": [],
        "idle_threshold_seconds": DEFAULT_IDLE_THRESHOLD_SECONDS,
        "bridge_token": "",
        "monitoring_enabled": True,
    }


def generate_bridge_token() -> str:
    return secrets.token_hex(8)


def localize_classification_rules(rules: Dict[str, List[str]]) -> Dict[str, List[str]]:
    localized = {}
    for category, patterns in rules.items():
        localized_category = LEGACY_CATEGORY_LABELS.get(category, category)
        localized[localized_category] = list(patterns)
    return localized


def rules_to_pretty_json(rules: Dict[str, List[str]]) -> str:
    return json.dumps(rules, indent=2, sort_keys=True, ensure_ascii=False)
