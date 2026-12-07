from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from html import escape
from typing import Dict, Iterable, List, Optional, Tuple

from .config import POLL_INTERVAL_SECONDS
from .database import from_timestamp

WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
FOCUS_CATEGORIES = {"工作", "学习"}
CATEGORY_LABELS = {
    "Work": "工作",
    "Learning": "学习",
    "Entertainment": "娱乐",
    "Uncategorized": "未分类",
    "General": "常规",
}


def localize_category(category: Optional[str]) -> Optional[str]:
    if not category:
        return category
    return CATEGORY_LABELS.get(category, category)


def is_internal_sample(row: dict) -> bool:
    app_name = str(row["app_name"]).lower()
    window_title = str(row["window_title"]).strip()
    return app_name in {"pythonw.exe", "python.exe"} and window_title == "ActiveTrace Lite"


def parse_rows(rows: Iterable[dict]) -> List[dict]:
    parsed = []
    for row in rows:
        if is_internal_sample(row):
            continue
        sampled_at = row["sampled_at"]
        if not isinstance(sampled_at, datetime):
            sampled_at = from_timestamp(sampled_at)
        parsed.append(
            {
                "sampled_at": sampled_at,
                "app_name": row["app_name"],
                "window_title": row["window_title"],
                "process_id": row["process_id"],
                "domain": row["domain"],
                "category": row["category"],
            }
        )
    return parsed


def _signature(row: dict) -> Tuple[str, str, Optional[str]]:
    return row["app_name"], row["window_title"], row["domain"]


def _effective_sample_seconds(
    current_row: dict,
    next_row: Optional[dict],
    interval_seconds: int,
    gap_limit: timedelta,
) -> int:
    if next_row is None:
        return interval_seconds

    gap_seconds = int((next_row["sampled_at"] - current_row["sampled_at"]).total_seconds())
    if gap_seconds <= 0:
        return 0
    if gap_seconds > int(gap_limit.total_seconds()):
        return interval_seconds
    return gap_seconds


def sessionize_samples(rows: Iterable[dict], interval_seconds: int = POLL_INTERVAL_SECONDS) -> List[dict]:
    parsed = parse_rows(rows)
    if not parsed:
        return []

    sessions = []
    current = None
    gap_limit = timedelta(seconds=interval_seconds * 2)
    for index, row in enumerate(parsed):
        next_row = parsed[index + 1] if index + 1 < len(parsed) else None
        span_seconds = _effective_sample_seconds(row, next_row, interval_seconds, gap_limit)
        span_end = row["sampled_at"] + timedelta(seconds=span_seconds)

        if current is None:
            current = {
                "app_name": row["app_name"],
                "window_title": row["window_title"],
                "domain": row["domain"],
                "category": row["category"],
                "start": row["sampled_at"],
                "end": span_end,
                "samples": 0,
                "duration_seconds": 0,
            }

        elif _signature(row) != (
            current["app_name"],
            current["window_title"],
            current["domain"],
        ) or (row["sampled_at"] - current["end"]) > gap_limit:
            sessions.append(_finalize_session(current))
            current = {
                "app_name": row["app_name"],
                "window_title": row["window_title"],
                "domain": row["domain"],
                "category": row["category"],
                "start": row["sampled_at"],
                "end": span_end,
                "samples": 0,
                "duration_seconds": 0,
            }

        current["end"] = max(current["end"], span_end)
        current["samples"] += 1
        current["duration_seconds"] += span_seconds

    sessions.append(_finalize_session(current))
    return sessions


def _finalize_session(session: dict) -> dict:
    session["duration_seconds"] = max(0, int(session.get("duration_seconds", 0)))
    return session


def _count_switches(rows: List[dict]) -> int:
    if len(rows) < 2:
        return 0
    switches = 0
    previous = rows[0]
    for row in rows[1:]:
        if _signature(previous) != _signature(row):
            switches += 1
        previous = row
    return switches


def _bucket_start(sample_time: datetime) -> datetime:
    minute = (sample_time.minute // 10) * 10
    return sample_time.replace(minute=minute, second=0, microsecond=0)


def build_summary(rows: Iterable[dict], summary_date: date, interval_seconds: int = POLL_INTERVAL_SECONDS) -> dict:
    parsed_rows = parse_rows(rows)
    sessions = sessionize_samples(rows, interval_seconds=interval_seconds)

    app_totals = defaultdict(int)
    category_totals = defaultdict(int)
    for session in sessions:
        app_totals[session["app_name"]] += session["duration_seconds"]
        if session["category"]:
            category_totals[localize_category(session["category"])] += session["duration_seconds"]

    switch_count = _count_switches(parsed_rows)
    total_seconds = sum(app_totals.values())
    top_apps = sorted(app_totals.items(), key=lambda item: item[1], reverse=True)[:5]
    longest_sessions = sorted(
        sessions,
        key=lambda session: session["duration_seconds"],
        reverse=True,
    )[:5]

    score_series = build_score_series(parsed_rows, interval_seconds)

    return {
        "date": summary_date,
        "total_seconds": total_seconds,
        "switch_count": switch_count,
        "top_apps": top_apps,
        "category_totals": dict(sorted(category_totals.items(), key=lambda item: item[1], reverse=True)),
        "longest_sessions": longest_sessions,
        "score_series": score_series,
        "sessions": sessions,
    }


def build_hourly_series(rows: Iterable[dict], interval_seconds: int = POLL_INTERVAL_SECONDS) -> List[dict]:
    parsed_rows = parse_rows(rows)
    sessions = sessionize_samples(rows, interval_seconds=interval_seconds)
    buckets = [
        {
            "hour": hour,
            "label": "{0:02d}:00".format(hour),
            "seconds": 0,
            "samples": 0,
            "switches": 0,
        }
        for hour in range(24)
    ]

    for row in parsed_rows:
        buckets[row["sampled_at"].hour]["samples"] += 1

    for session in sessions:
        cursor = session["start"]
        end = session["end"]
        while cursor < end:
            next_hour = (cursor.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
            segment_end = min(end, next_hour)
            buckets[cursor.hour]["seconds"] += int((segment_end - cursor).total_seconds())
            cursor = segment_end

    for previous, current in zip(parsed_rows, parsed_rows[1:]):
        if current["sampled_at"].hour == previous["sampled_at"].hour and _signature(previous) != _signature(current):
            buckets[current["sampled_at"].hour]["switches"] += 1

    return buckets


def build_daily_series(day_summaries: Iterable[dict]) -> List[dict]:
    result = []
    for summary in day_summaries:
        result.append(
            {
                "date": summary["date"],
                "label": WEEKDAY_LABELS[summary["date"].weekday()],
                "seconds": summary["total_seconds"],
                "score": average_score(summary["score_series"]),
            }
        )
    return result


def build_app_rankings(
    rows: Iterable[dict],
    interval_seconds: int = POLL_INTERVAL_SECONDS,
    limit: int = 5,
) -> List[dict]:
    parsed_rows = parse_rows(rows)
    sessions = sessionize_samples(rows, interval_seconds=interval_seconds)

    durations = defaultdict(int)
    switch_counts = defaultdict(int)
    last_seen_titles = {}
    for session in sessions:
        durations[session["app_name"]] += session["duration_seconds"]
        last_seen_titles[session["app_name"]] = session["window_title"]

    for previous, current in zip(parsed_rows, parsed_rows[1:]):
        if _signature(previous) != _signature(current):
            switch_counts[current["app_name"]] += 1

    ranked = []
    for app_name, seconds in sorted(durations.items(), key=lambda item: item[1], reverse=True)[:limit]:
        ranked.append(
            {
                "app_name": app_name,
                "seconds": seconds,
                "switches": switch_counts.get(app_name, 0),
                "context": last_seen_titles.get(app_name, ""),
            }
        )
    return ranked


def build_interruption_sources(
    rows: Iterable[dict],
    interval_seconds: int = POLL_INTERVAL_SECONDS,
    limit: int = 5,
    minimum_focus_seconds: int = 300,
) -> List[dict]:
    """Rank what pulled attention away from a sustained work/study session."""
    sessions = sessionize_samples(rows, interval_seconds=interval_seconds)
    sources: Dict[str, dict] = {}
    for previous, current in zip(sessions, sessions[1:]):
        previous_category = localize_category(previous["category"])
        current_category = localize_category(current["category"])
        if previous_category not in FOCUS_CATEGORIES:
            continue
        if previous["duration_seconds"] < minimum_focus_seconds:
            continue
        if _signature(previous) == _signature(current):
            continue
        if current_category in FOCUS_CATEGORIES:
            continue
        key = current["domain"] or current["app_name"]
        entry = sources.setdefault(
            key,
            {
                "name": key,
                "app_name": current["app_name"],
                "context": current["domain"] or current["window_title"],
                "count": 0,
                "focused_seconds": 0,
            },
        )
        entry["count"] += 1
        entry["focused_seconds"] += int(previous["duration_seconds"])

    ranked = sorted(
        sources.values(),
        key=lambda item: (item["count"], item["focused_seconds"]),
        reverse=True,
    )
    return ranked[:limit]


def average_score(score_series: Iterable[dict]) -> int:
    scores = [entry["score"] for entry in score_series]
    if not scores:
        return 0
    return int(round(sum(scores) / float(len(scores))))


def peak_hour_label(hourly_series: Iterable[dict]) -> Optional[str]:
    non_zero = [entry for entry in hourly_series if entry["seconds"] > 0]
    if not non_zero:
        return None
    peak = max(non_zero, key=lambda entry: entry["seconds"])
    return "{0:02d}:00-{1:02d}:00 高效时段".format(peak["hour"], (peak["hour"] + 1) % 24)


def _category_seconds(category_totals: Dict[str, int], category: str) -> int:
    localized = localize_category(category) or category
    return int(category_totals.get(localized, category_totals.get(category, 0)))


def _clamp_ratio(current: float, target: float) -> float:
    if target <= 0:
        return 0.0
    return max(0.0, min(1.0, current / float(target)))


def _duration_progress(current_seconds: int, target_seconds: int) -> Tuple[float, str]:
    return (
        _clamp_ratio(current_seconds, target_seconds),
        "{0} / {1}".format(format_duration(current_seconds), format_duration(target_seconds)),
    )


def _count_progress(current: int, target: int, unit: str) -> Tuple[float, str]:
    return (
        _clamp_ratio(current, target),
        "{0} / {1} {2}".format(int(current), int(target), unit),
    )


def _score_progress(current: int, target: int) -> Tuple[float, str]:
    return (
        _clamp_ratio(current, target),
        "{0} / {1} 分".format(int(current), int(target)),
    )


def _share_progress(current_ratio: float, target_ratio: float) -> Tuple[float, str]:
    current_percent = int(round(current_ratio * 100))
    target_percent = int(round(target_ratio * 100))
    return (
        _clamp_ratio(current_ratio, target_ratio),
        "{0}% / {1}%".format(current_percent, target_percent),
    )


def _inverse_count_progress(current: int, target: int) -> Tuple[float, str]:
    if current <= 0:
        ratio = 1.0
    else:
        ratio = min(1.0, target / float(current))
    return ratio, "{0} / ≤{1} 次".format(int(current), int(target))


def _short_minutes(seconds: int) -> str:
    minutes = int(round(max(0, seconds) / 60.0))
    if minutes <= 0:
        return "0 分钟"
    return "{0} 分钟".format(minutes)


def build_score_breakdown(score_series: Iterable[dict]) -> dict:
    score_series = list(score_series)
    if not score_series:
        return {
            "score": 0,
            "level": "--",
            "bucket_label": "",
            "formula": "",
            "factors": [],
            "improvement": None,
            "partial": False,
        }

    complete_entries = [entry for entry in score_series if not entry.get("is_partial", False)]
    entry = complete_entries[-1] if complete_entries else score_series[-1]
    coverage_ratio = float(entry.get("coverage_ratio", 0.0))
    streak_seconds = int(entry.get("streak_seconds", 0))
    switches = int(entry.get("switches", 0))
    coverage_minutes = min(10, max(0, int(round(coverage_ratio * 10))))
    streak_minutes = int(round(max(0, streak_seconds) / 60.0))
    coverage_score = int(entry.get("coverage_score", 0))
    streak_score = int(entry.get("streak_score", 0))
    switch_score = int(entry.get("switch_score", 0))
    score = int(entry.get("score", 0))

    if score >= 90:
        level = "极佳"
    elif score >= 75:
        level = "较高"
    elif score >= 55:
        level = "一般"
    else:
        level = "偏低"

    bucket_start = entry.get("bucket_start")
    if isinstance(bucket_start, datetime):
        bucket_end = bucket_start + timedelta(minutes=10)
        bucket_label = "{0} - {1}".format(bucket_start.strftime("%H:%M"), bucket_end.strftime("%H:%M"))
    else:
        bucket_label = "最近 10 分钟"

    factors = [
        {
            "label": "有效记录",
            "value": "{0}/10 分钟".format(coverage_minutes),
            "score": coverage_score,
            "max_score": 70,
            "progress_ratio": min(1.0, coverage_score / 70.0),
        },
        {
            "label": "最长连续",
            "value": _short_minutes(streak_seconds),
            "score": streak_score,
            "max_score": 20,
            "progress_ratio": min(1.0, streak_score / 20.0),
        },
        {
            "label": "窗口切换",
            "value": "{0} 次".format(switches),
            "score": switch_score,
            "max_score": 10,
            "progress_ratio": min(1.0, switch_score / 10.0),
        },
    ]

    candidates = [
        (
            "有效记录",
            "coverage",
            max(0, 70 - coverage_score),
            "有 {0} 分钟没有记录".format(max(0, 10 - coverage_minutes)),
        ),
        (
            "最长连续",
            "streak",
            max(0, 20 - streak_score),
            "还差 {0} 分钟".format(max(0, 10 - streak_minutes)),
        ),
        (
            "窗口切换",
            "switch",
            max(0, 10 - switch_score),
            "切换了 {0} 次".format(switches),
        ),
    ]
    label, _, gain, note = max(candidates, key=lambda item: item[2])
    improvement = None
    if gain > 0:
        improvement = {
            "label": label,
            "gain": int(gain),
            "note": note,
        }

    return {
        "score": score,
        "level": level,
        "bucket_label": bucket_label,
        "formula": "{0} + {1} + {2} = {3}".format(coverage_score, streak_score, switch_score, score),
        "factors": factors,
        "improvement": improvement,
        "partial": bool(entry.get("is_partial", False)),
    }


def build_achievements(today_summary: dict, weekly_summaries: Iterable[dict]) -> List[dict]:
    weekly_summaries = list(weekly_summaries)
    today_sessions = today_summary.get("sessions", [])
    today_score_series = today_summary.get("score_series", [])
    today_category_totals = today_summary.get("category_totals", {})
    today_total_seconds = int(today_summary.get("total_seconds", 0))
    today_switch_count = int(today_summary.get("switch_count", 0))
    today_average_score = average_score(today_score_series)
    longest_session = max((session["duration_seconds"] for session in today_sessions), default=0)
    max_bucket_score = max((entry["score"] for entry in today_score_series), default=0)
    top_app_seconds = today_summary["top_apps"][0][1] if today_summary.get("top_apps") else 0
    top_app_share = (top_app_seconds / float(today_total_seconds)) if today_total_seconds else 0.0
    active_days = sum(1 for summary in weekly_summaries if int(summary.get("total_seconds", 0)) >= 60 * 60)
    weekly_total_seconds = sum(int(summary.get("total_seconds", 0)) for summary in weekly_summaries)
    weekly_average_score = 0
    if weekly_summaries:
        weekly_average_score = int(
            round(
                sum(average_score(summary.get("score_series", [])) for summary in weekly_summaries)
                / float(len(weekly_summaries))
            )
        )
    unique_apps = len({session["app_name"] for session in today_sessions if session.get("app_name")})
    morning_best_seconds = max(
        (
            session["duration_seconds"]
            for session in today_sessions
            if session["start"].hour < 9
        ),
        default=0,
    )
    morning_focus = any(
        session["start"].hour < 9 and session["duration_seconds"] >= 30 * 60
        for session in today_sessions
    )
    work_seconds = _category_seconds(today_category_totals, "工作")
    learning_seconds = _category_seconds(today_category_totals, "学习")
    entertainment_seconds = _category_seconds(today_category_totals, "娱乐")
    tracked_focus_seconds = work_seconds + learning_seconds + entertainment_seconds
    work_share = (work_seconds / float(today_total_seconds)) if today_total_seconds else 0.0
    learning_share = (learning_seconds / float(today_total_seconds)) if today_total_seconds else 0.0
    entertainment_share = (
        entertainment_seconds / float(tracked_focus_seconds)
        if tracked_focus_seconds
        else 0.0
    )

    achievements = []

    def add_achievement(
        title: str,
        description: str,
        unlocked: bool,
        accent: str,
        group: str,
        progress_ratio: float,
        progress_text: str,
    ) -> None:
        achievements.append(
            {
                "title": title,
                "description": description,
                "unlocked": unlocked,
                "accent": accent,
                "group": group,
                "progress_ratio": max(0.0, min(1.0, progress_ratio)),
                "progress_text": progress_text,
                "order": len(achievements),
            }
        )

    for threshold, title, description in [
        (30 * 60, "记录已开始", "当天累计记录达到 30 分钟以上。"),
        (60 * 60, "专注一小时", "当天累计记录达到 1 小时以上。"),
        (2 * 60 * 60, "双倍投入", "当天累计记录达到 2 小时以上。"),
        (3 * 60 * 60, "三小时推进", "当天累计记录达到 3 小时以上。"),
        (4 * 60 * 60, "半天状态", "当天累计记录达到 4 小时以上。"),
        (6 * 60 * 60, "高能工作日", "当天累计记录达到 6 小时以上。"),
        (8 * 60 * 60, "全天续航", "当天累计记录达到 8 小时以上。"),
        (10 * 60 * 60, "超长在线", "当天累计记录达到 10 小时以上。"),
    ]:
        progress_ratio, progress_text = _duration_progress(today_total_seconds, threshold)
        add_achievement(
            title,
            description,
            today_total_seconds >= threshold,
            "#7C6CF6",
            "时长",
            progress_ratio,
            progress_text,
        )

    for threshold, title, description in [
        (15 * 60, "15 分钟热身", "单次连续专注达到 15 分钟以上。"),
        (25 * 60, "番茄入门", "单次连续专注达到 25 分钟以上。"),
        (30 * 60, "半小时定力", "单次连续专注达到 30 分钟以上。"),
        (45 * 60, "45 分钟定锚", "单次连续专注达到 45 分钟以上。"),
        (60 * 60, "一小时沉浸", "单次连续专注达到 1 小时以上。"),
        (90 * 60, "90 分钟深潜", "单次连续专注达到 90 分钟以上。"),
        (2 * 60 * 60, "深度专注 2 小时", "单次连续专注达到 2 小时以上。"),
        (3 * 60 * 60, "三小时长跑", "单次连续专注达到 3 小时以上。"),
    ]:
        progress_ratio, progress_text = _duration_progress(longest_session, threshold)
        add_achievement(
            title,
            description,
            longest_session >= threshold,
            "#2DD4BF",
            "专注",
            progress_ratio,
            progress_text,
        )

    for threshold, title, description in [
        (40, "状态回温", "当天平均活跃度达到 40 分以上。"),
        (50, "节奏在线", "当天平均活跃度达到 50 分以上。"),
        (60, "稳定发挥", "当天平均活跃度达到 60 分以上。"),
        (70, "高效日常", "当天平均活跃度达到 70 分以上。"),
        (80, "专注高手", "当天平均活跃度达到 80 分以上。"),
        (90, "巅峰表现", "当天平均活跃度达到 90 分以上。"),
    ]:
        progress_ratio, progress_text = _score_progress(today_average_score, threshold)
        add_achievement(
            title,
            description,
            today_average_score >= threshold,
            "#4ADE80",
            "评分",
            progress_ratio,
            progress_text,
        )
    golden_ratio, golden_text = _score_progress(max_bucket_score, 95)
    add_achievement(
        "黄金十分钟",
        "任意一个 10 分钟区块活跃度达到 95 分以上。",
        max_bucket_score >= 95,
        "#4ADE80",
        "评分",
        golden_ratio,
        golden_text,
    )

    for required_seconds, limit, title, description in [
        (60 * 60, 30, "平滑切换", "当天记录达到 1 小时，且窗口切换不超过 30 次。"),
        (2 * 60 * 60, 20, "切换克制", "当天记录达到 2 小时，且窗口切换不超过 20 次。"),
        (2 * 60 * 60, 10, "单线推进", "当天记录达到 2 小时，且窗口切换不超过 10 次。"),
        (60 * 60, 5, "极简上下文", "当天记录达到 1 小时，且窗口切换不超过 5 次。"),
    ]:
        time_ratio = _clamp_ratio(today_total_seconds, required_seconds)
        switch_ratio = _inverse_count_progress(today_switch_count, limit)[0]
        progress_ratio = min(time_ratio, switch_ratio)
        progress_text = "{0} / ≤{1} 次".format(int(today_switch_count), int(limit))
        add_achievement(
            title,
            description,
            today_total_seconds >= required_seconds and today_switch_count <= limit,
            "#F59E0B",
            "切换",
            progress_ratio,
            progress_text,
        )

    for threshold, title, description in [
        (40, "多线调度", "当天发生 40 次以上窗口切换。"),
        (80, "窗口指挥官", "当天发生 80 次以上窗口切换。"),
    ]:
        progress_ratio, progress_text = _count_progress(today_switch_count, threshold, "次")
        add_achievement(
            title,
            description,
            today_switch_count >= threshold,
            "#F59E0B",
            "切换",
            progress_ratio,
            progress_text,
        )

    for threshold, title, description in [
        (1, "本周开张", "本周至少有 1 天记录超过 1 小时。"),
        (3, "三日连线", "本周至少有 3 天记录超过 1 小时。"),
        (5, "稳定输出", "本周至少有 5 天记录超过 1 小时。"),
        (7, "全勤模式", "本周 7 天都有超过 1 小时的记录。"),
    ]:
        progress_ratio, progress_text = _count_progress(active_days, threshold, "天")
        add_achievement(
            title,
            description,
            active_days >= threshold,
            "#F43F5E",
            "周度",
            progress_ratio,
            progress_text,
        )

    for threshold, title, description in [
        (5 * 60 * 60, "五小时周", "本周累计记录达到 5 小时以上。"),
        (10 * 60 * 60, "十小时周", "本周累计记录达到 10 小时以上。"),
        (20 * 60 * 60, "二十小时周", "本周累计记录达到 20 小时以上。"),
        (35 * 60 * 60, "三十五小时周", "本周累计记录达到 35 小时以上。"),
    ]:
        progress_ratio, progress_text = _duration_progress(weekly_total_seconds, threshold)
        add_achievement(
            title,
            description,
            weekly_total_seconds >= threshold,
            "#F43F5E",
            "周度",
            progress_ratio,
            progress_text,
        )

    for threshold, title, description in [
        (70, "高分周", "本周平均活跃度达到 70 分以上。"),
        (80, "冲刺周", "本周平均活跃度达到 80 分以上。"),
    ]:
        progress_ratio, progress_text = _score_progress(weekly_average_score, threshold)
        add_achievement(
            title,
            description,
            weekly_average_score >= threshold,
            "#F43F5E",
            "周度",
            progress_ratio,
            progress_text,
        )

    for seconds_value, threshold, title, description in [
        (work_seconds, 60 * 60, "工作推进", "当天“工作”分类累计达到 1 小时以上。"),
        (learning_seconds, 60 * 60, "学习进阶", "当天“学习”分类累计达到 1 小时以上。"),
    ]:
        progress_ratio, progress_text = _duration_progress(seconds_value, threshold)
        add_achievement(
            title,
            description,
            seconds_value >= threshold,
            "#38BDF8",
            "分类",
            progress_ratio,
            progress_text,
        )

    dual_ratio = min(_clamp_ratio(work_seconds, 45 * 60), _clamp_ratio(learning_seconds, 45 * 60))
    dual_text = "工作 {0} / 学习 {1}".format(format_duration(work_seconds), format_duration(learning_seconds))
    add_achievement(
        "双线成长",
        "当天“工作”和“学习”分类都达到 45 分钟以上。",
        work_seconds >= 45 * 60 and learning_seconds >= 45 * 60,
        "#38BDF8",
        "分类",
        dual_ratio,
        dual_text,
    )

    work_share_ratio, work_share_text = _share_progress(work_share, 0.5)
    add_achievement(
        "工作主场",
        "当天总记录超过 2 小时，且“工作”占比达到 50% 以上。",
        today_total_seconds >= 2 * 60 * 60 and work_share >= 0.5,
        "#38BDF8",
        "分类",
        min(_clamp_ratio(today_total_seconds, 2 * 60 * 60), work_share_ratio),
        work_share_text,
    )

    learning_share_ratio, learning_share_text = _share_progress(learning_share, 0.5)
    add_achievement(
        "学习主场",
        "当天总记录超过 2 小时，且“学习”占比达到 50% 以上。",
        today_total_seconds >= 2 * 60 * 60 and learning_share >= 0.5,
        "#38BDF8",
        "分类",
        min(_clamp_ratio(today_total_seconds, 2 * 60 * 60), learning_share_ratio),
        learning_share_text,
    )

    entertainment_ratio = 0.0
    if tracked_focus_seconds > 0:
        entertainment_ratio = 1.0 if entertainment_share <= 0.2 else max(0.0, 1.0 - ((entertainment_share - 0.2) / 0.8))
    entertainment_progress = min(_clamp_ratio(tracked_focus_seconds, 60 * 60), entertainment_ratio)
    entertainment_text = "{0}% / ≤20%".format(int(round(entertainment_share * 100)))
    add_achievement(
        "娱乐节制",
        "已分类时段累计超过 1 小时，且“娱乐”占比不超过 20%。",
        tracked_focus_seconds >= 60 * 60 and entertainment_share <= 0.2,
        "#38BDF8",
        "分类",
        entertainment_progress,
        entertainment_text,
    )

    morning_ratio, morning_text = _duration_progress(morning_best_seconds, 30 * 60)
    add_achievement(
        "早起打卡",
        "09:00 前完成至少 30 分钟的连续专注时段。",
        morning_focus,
        "#38BDF8",
        "分类",
        morning_ratio,
        morning_text,
    )

    top_app_ratio, top_app_text = _duration_progress(top_app_seconds, 3 * 60 * 60)
    add_achievement(
        "应用掌控者",
        "某个应用在当天累计使用达到 3 小时以上。",
        top_app_seconds >= 3 * 60 * 60,
        "#A78BFA",
        "应用",
        top_app_ratio,
        top_app_text,
    )

    top_share_ratio, top_share_text = _share_progress(top_app_share, 0.6)
    add_achievement(
        "单核推进",
        "当天总记录超过 4 小时，且单个应用占比达到 60% 以上。",
        today_total_seconds >= 4 * 60 * 60 and top_app_share >= 0.6,
        "#A78BFA",
        "应用",
        min(_clamp_ratio(today_total_seconds, 4 * 60 * 60), top_share_ratio),
        top_share_text,
    )

    for threshold, title, description in [
        (5, "多栈切换", "当天实际使用的应用数量达到 5 个以上。"),
        (8, "工具收藏家", "当天实际使用的应用数量达到 8 个以上。"),
    ]:
        progress_ratio, progress_text = _count_progress(unique_apps, threshold, "个")
        add_achievement(
            title,
            description,
            unique_apps >= threshold,
            "#A78BFA",
            "应用",
            progress_ratio,
            progress_text,
        )

    achievements.sort(key=lambda item: (not item["unlocked"], -item["progress_ratio"], item["order"]))
    for item in achievements:
        item.pop("order", None)
    return achievements


def build_score_series(rows: List[dict], interval_seconds: int) -> List[dict]:
    sessions = sessionize_samples(rows, interval_seconds=interval_seconds)
    if not sessions:
        return []

    bucket_seconds = defaultdict(int)
    bucket_segments = defaultdict(list)
    for session in sessions:
        cursor = session["start"]
        end = session["end"]
        while cursor < end:
            bucket_start = _bucket_start(cursor)
            bucket_end = bucket_start + timedelta(minutes=10)
            segment_end = min(end, bucket_end)
            segment_seconds = int((segment_end - cursor).total_seconds())
            bucket_seconds[bucket_start] += segment_seconds
            bucket_segments[bucket_start].append(
                {
                    "signature": (session["app_name"], session["window_title"], session["domain"]),
                    "seconds": segment_seconds,
                }
            )
            cursor = segment_end

    data_end = max(session["end"] for session in sessions)
    result = []
    for bucket_start in sorted(bucket_segments):
        segments = bucket_segments[bucket_start]
        bucket_total_seconds = bucket_seconds[bucket_start]
        bucket_end = bucket_start + timedelta(minutes=10)
        is_partial = bucket_end > data_end and bucket_total_seconds < 600
        coverage_ratio = min(1.0, bucket_total_seconds / 600.0)
        switches = 0
        for previous, current in zip(segments, segments[1:]):
            if previous["signature"] != current["signature"]:
                switches += 1
        longest_streak_seconds = max((segment["seconds"] for segment in segments), default=0)

        coverage_score = round(coverage_ratio * 70)
        streak_score = round(min(20.0, (longest_streak_seconds / 600.0) * 20.0))
        if switches <= 1:
            switch_score = 10
        elif switches <= 4:
            switch_score = 8
        elif switches <= 8:
            switch_score = 5
        else:
            switch_score = max(0, 5 - (switches - 8))

        result.append(
            {
                "bucket_start": bucket_start,
                "score": int(min(100, coverage_score + streak_score + switch_score)),
                "coverage_ratio": coverage_ratio,
                "coverage_score": int(coverage_score),
                "streak_score": int(streak_score),
                "switch_score": int(switch_score),
                "switches": switches,
                "streak_seconds": int(longest_streak_seconds),
                "samples": int(round(bucket_total_seconds / float(interval_seconds))),
                "is_partial": bool(is_partial),
            }
        )
    return result


def _longest_streak(rows: List[dict]) -> int:
    if not rows:
        return 0
    longest = 1
    current = 1
    previous = rows[0]
    for row in rows[1:]:
        if _signature(previous) == _signature(row):
            current += 1
        else:
            longest = max(longest, current)
            current = 1
        previous = row
    return max(longest, current)


def format_duration(seconds: int) -> str:
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return "{0}小时 {1:02d}分".format(hours, minutes)
    return "{0}分 {1:02d}秒".format(minutes, seconds)


def render_markdown(summary: dict) -> str:
    lines = [
        "# ActiveTrace Lite Daily Report",
        "",
        "Date: {0}".format(summary["date"].isoformat()),
        "Tracked Time: {0}".format(format_duration(summary["total_seconds"])),
        "Window Switches: {0}".format(summary["switch_count"]),
        "",
        "## Top Applications",
        "",
        "| Application | Time |",
        "| --- | --- |",
    ]
    for app_name, seconds in summary["top_apps"]:
        lines.append("| {0} | {1} |".format(app_name, format_duration(seconds)))

    lines.extend(["", "## Category Share", ""])
    if summary["category_totals"]:
        lines.append("| Category | Time |")
        lines.append("| --- | --- |")
        for category, seconds in summary["category_totals"].items():
            lines.append("| {0} | {1} |".format(category, format_duration(seconds)))
    else:
        lines.append("No categorized browser activity was recorded.")

    lines.extend(["", "## Longest Focus Sessions", ""])
    if summary["longest_sessions"]:
        lines.append("| Application | Context | Duration |")
        lines.append("| --- | --- | --- |")
        for session in summary["longest_sessions"]:
            context = session["domain"] or session["window_title"]
            lines.append(
                "| {0} | {1} | {2} |".format(
                    session["app_name"],
                    context.replace("|", "/"),
                    format_duration(session["duration_seconds"]),
                )
            )
    else:
        lines.append("No focus sessions recorded.")

    lines.extend(["", "## 10-Minute Attention Score", ""])
    if summary["score_series"]:
        lines.append("| Time | Score | Switches |")
        lines.append("| --- | --- | --- |")
        for entry in summary["score_series"]:
            lines.append(
                "| {0} | {1} | {2} |".format(
                    entry["bucket_start"].strftime("%H:%M"),
                    entry["score"],
                    entry["switches"],
                )
            )
    else:
        lines.append("No scoring data available.")

    return "\n".join(lines) + "\n"


def render_html(summary: dict) -> str:
    score_chart = _build_svg_line_chart(summary["score_series"])
    pie_style, legend_items = _build_category_pie(summary["category_totals"])

    top_apps_html = "".join(
        "<tr><td>{0}</td><td>{1}</td></tr>".format(escape(app), escape(format_duration(seconds)))
        for app, seconds in summary["top_apps"]
    )
    if not top_apps_html:
        top_apps_html = '<tr><td colspan="2">No app usage recorded.</td></tr>'

    sessions_html = "".join(
        "<tr><td>{0}</td><td>{1}</td><td>{2}</td></tr>".format(
            escape(session["app_name"]),
            escape(session["domain"] or session["window_title"]),
            escape(format_duration(session["duration_seconds"])),
        )
        for session in summary["longest_sessions"]
    )
    if not sessions_html:
        sessions_html = '<tr><td colspan="3">No focus sessions recorded.</td></tr>'

    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>ActiveTrace Lite Report</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f5f1e8;
      --card: #fffdf8;
      --ink: #2a241c;
      --muted: #776d60;
      --accent: #15616d;
      --border: #d9d0c4;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", sans-serif;
      background: radial-gradient(circle at top left, #fffdf8 0%, var(--bg) 55%);
      color: var(--ink);
    }}
    .page {{
      max-width: 1100px;
      margin: 0 auto;
      padding: 32px;
    }}
    .header {{
      margin-bottom: 24px;
    }}
    .header h1 {{
      margin: 0 0 8px;
      font-size: 32px;
    }}
    .meta {{
      color: var(--muted);
      display: flex;
      gap: 20px;
      flex-wrap: wrap;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 16px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 20px;
      box-shadow: 0 10px 30px rgba(42, 36, 28, 0.05);
    }}
    h2 {{
      margin-top: 0;
      font-size: 18px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
    }}
    th, td {{
      text-align: left;
      padding: 8px 0;
      border-bottom: 1px solid var(--border);
    }}
    .pie {{
      width: 180px;
      height: 180px;
      border-radius: 50%;
      margin: 12px auto 20px;
      background: {pie_style};
    }}
    .legend {{
      display: grid;
      gap: 8px;
    }}
    .legend-item {{
      display: flex;
      align-items: center;
      gap: 8px;
      color: var(--muted);
    }}
    .swatch {{
      width: 12px;
      height: 12px;
      border-radius: 999px;
      flex: 0 0 auto;
    }}
    .empty {{
      color: var(--muted);
      font-style: italic;
    }}
    .score-chart {{
      width: 100%;
      overflow: hidden;
    }}
  </style>
</head>
<body>
  <div class="page">
    <div class="header">
      <h1>ActiveTrace Lite Report</h1>
      <div class="meta">
        <span>Date: {date}</span>
        <span>Tracked Time: {tracked_time}</span>
        <span>Window Switches: {switch_count}</span>
      </div>
    </div>
    <div class="grid">
      <section class="card">
        <h2>Top Applications</h2>
        <table>
          <thead><tr><th>Application</th><th>Time</th></tr></thead>
          <tbody>{top_apps_html}</tbody>
        </table>
      </section>
      <section class="card">
        <h2>Category Share</h2>
        <div class="pie"></div>
        <div class="legend">{legend_items}</div>
      </section>
      <section class="card" style="grid-column: 1 / -1;">
        <h2>10-Minute Attention Score</h2>
        <div class="score-chart">{score_chart}</div>
      </section>
      <section class="card" style="grid-column: 1 / -1;">
        <h2>Longest Focus Sessions</h2>
        <table>
          <thead><tr><th>Application</th><th>Context</th><th>Duration</th></tr></thead>
          <tbody>{sessions_html}</tbody>
        </table>
      </section>
    </div>
  </div>
</body>
</html>
""".format(
        pie_style=pie_style,
        date=escape(summary["date"].isoformat()),
        tracked_time=escape(format_duration(summary["total_seconds"])),
        switch_count=escape(str(summary["switch_count"])),
        top_apps_html=top_apps_html,
        legend_items=legend_items,
        score_chart=score_chart,
        sessions_html=sessions_html,
    )


def _build_svg_line_chart(score_series: List[dict]) -> str:
    if not score_series:
        return '<p class="empty">No scoring data available.</p>'

    width = 900.0
    height = 240.0
    padding = 24.0
    points = []
    labels = []
    step = (width - padding * 2) / max(1, len(score_series) - 1)
    for index, entry in enumerate(score_series):
        x = padding + (index * step)
        y = height - padding - ((entry["score"] / 100.0) * (height - padding * 2))
        points.append("{0:.2f},{1:.2f}".format(x, y))
        labels.append(
            '<text x="{0:.2f}" y="{1}" font-size="10" text-anchor="middle" fill="#776d60">{2}</text>'.format(
                x,
                height - 6,
                entry["bucket_start"].strftime("%H:%M"),
            )
        )

    horizontal_rules = []
    for value in (0, 25, 50, 75, 100):
        y = height - padding - ((value / 100.0) * (height - padding * 2))
        horizontal_rules.append(
            '<line x1="{0}" y1="{1:.2f}" x2="{2}" y2="{1:.2f}" stroke="#d9d0c4" stroke-dasharray="4 4" />'.format(
                padding,
                y,
                width - padding,
            )
        )
        horizontal_rules.append(
            '<text x="2" y="{0:.2f}" font-size="10" fill="#776d60">{1}</text>'.format(y + 4, value)
        )

    return """
<svg viewBox="0 0 {width} {height}" role="img" aria-label="Attention score curve">
  {rules}
  <polyline fill="none" stroke="#15616d" stroke-width="4" points="{points}" />
  {labels}
</svg>
""".format(
        width=int(width),
        height=int(height),
        rules="".join(horizontal_rules),
        points=" ".join(points),
        labels="".join(labels),
    )


def _build_category_pie(category_totals: Dict[str, int]) -> Tuple[str, str]:
    if not category_totals:
        return "#ede6dc", '<p class="empty">No categorized browser activity yet.</p>'

    colors = ["#15616d", "#ff7d00", "#588157", "#9a031e", "#6c5ce7", "#bc6c25"]
    total = float(sum(category_totals.values()))
    segments = []
    legend_items = []
    offset = 0.0
    for index, (category, seconds) in enumerate(category_totals.items()):
        fraction = seconds / total if total else 0.0
        end = offset + (fraction * 100.0)
        color = colors[index % len(colors)]
        segments.append("{0} {1:.2f}% {2:.2f}%".format(color, offset, end))
        legend_items.append(
            '<div class="legend-item"><span class="swatch" style="background:{0};"></span><span>{1}: {2}</span></div>'.format(
                color,
                escape(category),
                escape(format_duration(seconds)),
            )
        )
        offset = end
    return "conic-gradient({0})".format(", ".join(segments)), "".join(legend_items)
