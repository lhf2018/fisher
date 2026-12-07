from __future__ import annotations

from typing import Dict, Iterable, List, Optional


def normalize_patterns(values: Iterable[str]) -> List[str]:
    return [value.strip().lower() for value in values if value and value.strip()]


def _matches(pattern: str, haystacks: Iterable[Optional[str]]) -> bool:
    if not pattern:
        return False
    for value in haystacks:
        if value and pattern in str(value).lower():
            return True
    return False


def classify_activity(
    app_name: Optional[str],
    window_title: Optional[str],
    domain: Optional[str],
    rules: Dict[str, List[str]],
) -> Optional[str]:
    """Classify a sample by matching rules against process, title and domain."""
    haystacks = [app_name, window_title, domain]
    for category, patterns in rules.items():
        for pattern in normalize_patterns(patterns):
            if _matches(pattern, haystacks):
                return category
    if app_name or domain or window_title:
        return "未分类"
    return None


def classify_domain(domain: Optional[str], rules: Dict[str, List[str]]) -> Optional[str]:
    return classify_activity(None, None, domain, rules)


def matches_exclusion(
    app_name: Optional[str],
    window_title: Optional[str],
    domain: Optional[str],
    patterns: Iterable[str],
) -> bool:
    haystacks = [app_name, window_title, domain]
    return any(_matches(pattern, haystacks) for pattern in normalize_patterns(patterns))
