from __future__ import annotations

from typing import Dict, Iterable, List, Optional


def normalize_patterns(values: Iterable[str]) -> List[str]:
    return [value.strip().lower() for value in values if value and value.strip()]


def classify_domain(domain: Optional[str], rules: Dict[str, List[str]]) -> Optional[str]:
    if not domain:
        return None

    normalized_domain = domain.lower()
    for category, patterns in rules.items():
        for pattern in normalize_patterns(patterns):
            if pattern in normalized_domain:
                return category
    return "未分类"
