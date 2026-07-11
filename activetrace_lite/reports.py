from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Tuple

from .analytics import build_summary, render_html, render_markdown


def export_daily_report(database, exports_dir: Path, report_date: date, fmt: str) -> Path:
    start = datetime.combine(report_date, datetime.min.time())
    end = start + timedelta(days=1)
    rows = database.fetch_focus_samples(start, end)
    summary = build_summary(rows, report_date)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    suffix = "html" if fmt == "html" else "md"
    output_path = exports_dir / "report-{0}-{1}.{2}".format(report_date.isoformat(), timestamp, suffix)
    if fmt == "html":
        output_path.write_text(render_html(summary), encoding="utf-8")
    else:
        output_path.write_text(render_markdown(summary), encoding="utf-8")
    return output_path
