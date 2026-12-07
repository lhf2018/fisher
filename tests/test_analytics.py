from datetime import date, datetime, timedelta

from activetrace_lite.analytics import (
    build_hourly_series,
    build_interruption_sources,
    build_score_breakdown,
    build_score_series,
    build_summary,
    format_duration,
    sessionize_samples,
)

BASE = datetime(2026, 12, 7, 9, 0, 0)


def sample(offset_seconds: int, app: str = "Code.exe", title: str = "main.py", domain=None, category="工作") -> dict:
    return {
        "sampled_at": BASE + timedelta(seconds=offset_seconds),
        "app_name": app,
        "window_title": title,
        "process_id": 1,
        "domain": domain,
        "category": category,
    }


def series(offsets, **kwargs) -> list:
    return [sample(offset, **kwargs) for offset in offsets]


def test_sessionize_merges_consecutive_identical_samples() -> None:
    rows = series([0, 5, 10])
    sessions = sessionize_samples(rows)
    assert len(sessions) == 1
    assert sessions[0]["duration_seconds"] == 15
    assert sessions[0]["samples"] == 3


def test_sessionize_breaks_on_signature_change() -> None:
    rows = series([0, 5, 10]) + series([15, 20], app="chrome.exe", title="YouTube", domain="youtube.com", category="娱乐")
    sessions = sessionize_samples(rows)
    assert len(sessions) == 2
    assert sessions[0]["duration_seconds"] == 15
    assert sessions[1]["duration_seconds"] == 10


def test_sessionize_breaks_on_long_gap() -> None:
    rows = series([0, 5]) + series([120, 125])
    sessions = sessionize_samples(rows)
    assert len(sessions) == 2
    assert sessions[0]["duration_seconds"] == 10


def test_hourly_series_splits_across_hours() -> None:
    start = datetime(2026, 12, 7, 9, 55, 0)
    rows = [
        {
            "sampled_at": start + timedelta(seconds=offset),
            "app_name": "Code.exe",
            "window_title": "main.py",
            "process_id": 1,
            "domain": None,
            "category": "工作",
        }
        for offset in range(0, 305, 5)
    ]
    buckets = build_hourly_series(rows)
    assert buckets[9]["seconds"] == 300
    assert buckets[10]["seconds"] == 5


def test_score_series_stays_in_range() -> None:
    rows = series(range(0, 3600, 5))
    scores = build_score_series(rows, 5)
    assert scores
    for entry in scores:
        assert 0 <= entry["score"] <= 100
        assert 0.0 <= entry["coverage_ratio"] <= 1.0


def test_interruption_sources_rank_focus_breaks() -> None:
    focus = series(range(0, 360, 5))
    youtube = series(range(360, 400, 5), app="chrome.exe", title="YouTube", domain="youtube.com", category="娱乐")
    chat = series(range(400, 430, 5), app="WeChat.exe", title="微信", domain=None, category="未分类")
    rows = focus + youtube + chat
    interruptions = build_interruption_sources(rows)
    names = [item["name"] for item in interruptions]
    assert "youtube.com" in names
    assert all(item["count"] >= 1 for item in interruptions)
    assert interruptions[0]["focused_seconds"] >= 300


def test_interruption_ignores_short_sessions() -> None:
    focus = series([0, 5, 10])
    youtube = series([15], app="chrome.exe", title="YouTube", domain="youtube.com", category="娱乐")
    assert build_interruption_sources(focus + youtube) == []


def test_summary_handles_empty_input() -> None:
    summary = build_summary([], date(2026, 12, 7))
    assert summary["total_seconds"] == 0
    assert summary["score_series"] == []
    assert summary["sessions"] == []


def test_score_breakdown_empty() -> None:
    breakdown = build_score_breakdown([])
    assert breakdown["score"] == 0
    assert breakdown["factors"] == []
    assert breakdown["improvement"] is None


def test_score_breakdown_full_block_reaches_full_marks() -> None:
    rows = series(range(0, 600, 5))
    breakdown = build_score_breakdown(build_score_series(rows, 5))
    assert breakdown["score"] == 100
    assert breakdown["level"] == "极佳"
    assert breakdown["improvement"] is None
    assert breakdown["formula"] == "70 + 20 + 10 = 100"
    assert [item["label"] for item in breakdown["factors"]] == ["有效记录", "最长连续", "窗口切换"]


def test_score_breakdown_points_at_weakest_factor() -> None:
    rows = series(range(0, 480, 5)) + series([660], app="chrome.exe", title="page")
    breakdown = build_score_breakdown(build_score_series(rows, 5))
    assert breakdown["partial"] is False
    assert breakdown["score"] < 100
    improvement = breakdown["improvement"]
    assert improvement is not None
    assert improvement["label"] == "有效记录"
    assert improvement["gain"] > 0
    assert "分钟没有记录" in improvement["note"]


def test_score_breakdown_prefers_last_complete_block() -> None:
    rows = series(range(0, 480, 5)) + series([660], app="chrome.exe", title="page")
    score_series = build_score_series(rows, 5)
    assert score_series[0]["is_partial"] is False
    assert score_series[-1]["is_partial"] is True
    breakdown = build_score_breakdown(score_series)
    assert breakdown["bucket_label"].startswith("09:00")
    assert breakdown["partial"] is False


def test_score_breakdown_uses_partial_block_when_no_complete_block() -> None:
    rows = series(range(0, 240, 5))
    score_series = build_score_series(rows, 5)
    assert score_series[-1]["is_partial"] is True
    breakdown = build_score_breakdown(score_series)
    assert breakdown["partial"] is True
    assert breakdown["score"] >= 0


def test_switch_score_penalises_frequent_switches() -> None:
    steady = build_score_series(series(range(0, 120, 5)), 5)[0]
    alternating = []
    for index, offset in enumerate(range(0, 120, 5)):
        app = "Code.exe" if index % 2 == 0 else "chrome.exe"
        alternating.append(sample(offset, app=app, title="page"))
    churn = build_score_series(alternating, 5)[0]
    assert steady["switch_score"] == 10
    assert churn["switch_score"] < steady["switch_score"]


def test_format_duration() -> None:
    assert format_duration(0) == "0分 00秒"
    assert format_duration(90) == "1分 30秒"
    assert format_duration(3661) == "1小时 01分"
