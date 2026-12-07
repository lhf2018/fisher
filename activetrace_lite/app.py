from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from typing import Any, Dict

from PySide6.QtCore import QObject, QLockFile, QTimer, Signal
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

from .analytics import (
    average_score,
    build_achievements,
    build_app_rankings,
    build_daily_series,
    build_hourly_series,
    build_interruption_sources,
    build_score_breakdown,
    build_summary,
    format_duration,
    peak_hour_label,
)
from .browser_bridge import BrowserBridgeServer, BrowserStateCache
from .config import (
    DEFAULT_BRIDGE_PORT,
    DEFAULT_IDLE_THRESHOLD_SECONDS,
    build_paths,
    ensure_directories,
    generate_bridge_token,
    localize_classification_rules,
)
from .database import Database, to_timestamp
from .idle import get_idle_seconds, is_session_locked
from .reports import export_daily_report
from .ui import ConsentDialog, DashboardWindow, build_app_icon
from .window_tracker import ForegroundWindowTracker

LOGGER = logging.getLogger("activetrace_lite")


def setup_logging(data_dir) -> None:
    try:
        handler = RotatingFileHandler(
            str(data_dir / "app.log"),
            maxBytes=1024 * 1024,
            backupCount=2,
            encoding="utf-8",
        )
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


class SingleInstanceGuard:
    def __init__(self, lock_path: str) -> None:
        self._lock = QLockFile(lock_path)
        # Keep Qt's default staleness window so a crashed instance cannot block
        # every future start with a lock file nobody owns.
        self._lock.setStaleLockTime(30000)

    def acquire(self) -> bool:
        return self._lock.tryLock(0)

    def release(self) -> None:
        if self._lock.isLocked():
            self._lock.unlock()


class MonitorController(QObject):
    dashboard_updated = Signal(object)
    monitoring_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self._own_process_ids = {os.getpid()}
        self.paths = build_paths()
        ensure_directories(self.paths)

        self.database = Database(self.paths.database_path)
        self.database.initialize()
        self.settings = self.database.load_settings()
        localized_rules = localize_classification_rules(dict(self.settings["classification_rules"]))
        if localized_rules != self.settings["classification_rules"]:
            self.database.set_setting("classification_rules", localized_rules)
            self.settings = self.database.load_settings()

        self.browser_cache = BrowserStateCache()
        self.bridge_token = str(self.settings.get("bridge_token") or "")
        if not self.bridge_token:
            self.bridge_token = generate_bridge_token()
            self.database.set_setting("bridge_token", self.bridge_token)
            self.settings["bridge_token"] = self.bridge_token
        self.bridge = BrowserBridgeServer(
            host="127.0.0.1",
            port=int(self.settings.get("bridge_port", DEFAULT_BRIDGE_PORT)),
            cache=self.browser_cache,
            database=self.database,
            token=self.bridge_token,
            exclusion_provider=self._excluded_patterns,
        )
        self.tracker = ForegroundWindowTracker(
            self.database,
            self.browser_cache,
            excluded_process_ids=self._own_process_ids,
        )
        self.monitoring_enabled = bool(self.settings.get("monitoring_enabled", True))
        self.latest_sample = None
        self._day_summary_cache: Dict[date, dict] = {}
        self._idle = False
        self._locked = False

        self.sample_timer = QTimer(self)
        self.sample_timer.timeout.connect(self.capture_sample)
        self.cleanup_timer = QTimer(self)
        self.cleanup_timer.timeout.connect(self.cleanup_old_data)

    def start(self) -> None:
        self.bridge.start()
        interval_ms = int(self.settings["poll_interval_seconds"]) * 1000
        self.sample_timer.start(interval_ms)
        self.cleanup_timer.start(60 * 60 * 1000)
        self.cleanup_old_data()
        self.capture_sample()
        self.emit_dashboard_update()

    def shutdown(self) -> None:
        self.sample_timer.stop()
        self.cleanup_timer.stop()
        self.bridge.stop()
        self.database.close()

    def _excluded_patterns(self) -> list:
        return [str(value) for value in self.settings.get("excluded_patterns", []) if str(value).strip()]

    def capture_sample(self) -> None:
        if not self.monitoring_enabled:
            return
        self._locked = is_session_locked()
        if self._locked:
            return
        threshold = int(self.settings.get("idle_threshold_seconds", DEFAULT_IDLE_THRESHOLD_SECONDS) or 0)
        self._idle = threshold > 0 and get_idle_seconds() >= threshold
        if self._idle:
            return
        try:
            sample = self.tracker.capture(
                self.settings["classification_rules"],
                self._excluded_patterns(),
            )
        except Exception:  # noqa: BLE001
            LOGGER.exception("capture_sample failed")
            return
        if sample is None:
            return
        payload = {
            "sampled_at": to_timestamp(sample.sampled_at),
            "app_name": sample.app_name,
            "window_title": sample.window_title,
            "process_id": sample.process_id,
            "domain": sample.domain,
            "category": sample.category,
        }
        self.latest_sample = payload
        self.emit_dashboard_update()

    def _summary_for_date(self, report_date: date, rows=None) -> dict:
        interval = int(self.settings["poll_interval_seconds"])
        if report_date == date.today():
            if rows is None:
                rows = self.database.fetch_today_focus_samples()
            return build_summary(self._filter_internal_rows(rows), report_date, interval)
        cached = self._day_summary_cache.get(report_date)
        if cached is not None:
            return cached
        start = datetime.combine(report_date, datetime.min.time())
        end = start + timedelta(days=1)
        cached = build_summary(
            self._filter_internal_rows(self.database.fetch_focus_samples(start, end)),
            report_date,
            interval,
        )
        self._day_summary_cache[report_date] = cached
        return cached

    def get_today_summary(self) -> dict:
        return self._summary_for_date(date.today())

    def get_week_summaries(self) -> list:
        return [
            self._summary_for_date(date.today() - timedelta(days=day_offset))
            for day_offset in range(6, -1, -1)
        ]

    def build_dashboard_payload(self) -> dict:
        today_rows = self._filter_internal_rows(self.database.fetch_today_focus_samples())
        today_summary = build_summary(
            today_rows,
            date.today(),
            interval_seconds=int(self.settings["poll_interval_seconds"]),
        )
        weekly_summaries = self.get_week_summaries()
        hourly_series = build_hourly_series(
            today_rows,
            interval_seconds=int(self.settings["poll_interval_seconds"]),
        )
        longest_session_seconds = (
            today_summary["longest_sessions"][0]["duration_seconds"]
            if today_summary["longest_sessions"]
            else 0
        )

        if not self.monitoring_enabled:
            status = "paused"
        elif self.bridge.last_error:
            status = "error"
        elif self._locked:
            status = "locked"
        elif self._idle:
            status = "idle"
        else:
            status = "active"

        last_extension_event = self.bridge.last_event_at or self.database.latest_browser_event_at()
        score_breakdown = build_score_breakdown(today_summary["score_series"])

        return {
            "status": status,
            "monitoring_enabled": self.monitoring_enabled,
            "latest_sample": self.latest_sample,
            "today_sample_count": len(today_rows),
            "today_summary": today_summary,
            "weekly_series": build_daily_series(weekly_summaries),
            "hourly_series": hourly_series,
            "peak_hour_label": peak_hour_label(hourly_series),
            "app_rankings": build_app_rankings(
                today_rows,
                interval_seconds=int(self.settings["poll_interval_seconds"]),
            ),
            "interruptions": build_interruption_sources(
                today_rows,
                interval_seconds=int(self.settings["poll_interval_seconds"]),
            ),
            "extension_last_event_at": last_extension_event,
            "achievements": build_achievements(today_summary, weekly_summaries),
            "current_score": score_breakdown["score"],
            "score_breakdown": score_breakdown,
            "average_score": average_score(today_summary["score_series"]),
            "longest_session_seconds": longest_session_seconds,
            "weekly_total_seconds": sum(day["total_seconds"] for day in weekly_summaries),
            "bridge_error": self.bridge.last_error,
            "settings": {
                "retention_days": int(self.settings["retention_days"]),
                "classification_rules": dict(self.settings["classification_rules"]),
                "excluded_patterns": self._excluded_patterns(),
                "idle_threshold_seconds": int(
                    self.settings.get("idle_threshold_seconds", DEFAULT_IDLE_THRESHOLD_SECONDS) or 0
                ),
                "bridge_token": self.bridge_token,
                "monitoring_enabled": bool(self.settings["monitoring_enabled"]),
            },
        }

    def emit_dashboard_update(self) -> None:
        self.dashboard_updated.emit(self.build_dashboard_payload())

    def save_settings(self, prefs: Dict[str, Any]) -> None:
        retention_days = int(prefs.get("retention_days", self.settings["retention_days"]))
        classification_rules = dict(prefs.get("classification_rules", self.settings["classification_rules"]))
        self.database.set_setting("retention_days", retention_days)
        self.database.set_setting("classification_rules", classification_rules)
        if "excluded_patterns" in prefs:
            patterns = [str(value).strip() for value in prefs["excluded_patterns"] if str(value).strip()]
            self.database.set_setting("excluded_patterns", patterns)
        if "idle_threshold_seconds" in prefs:
            self.database.set_setting("idle_threshold_seconds", int(prefs["idle_threshold_seconds"]))
        self.settings = self.database.load_settings()
        self._day_summary_cache.clear()
        self.cleanup_old_data()
        self.emit_dashboard_update()

    def export_markdown(self) -> str:
        path = export_daily_report(self.database, self.paths.exports_dir, date.today(), "md")
        return str(path)

    def export_html(self) -> str:
        path = export_daily_report(self.database, self.paths.exports_dir, date.today(), "html")
        return str(path)

    def toggle_monitoring(self) -> bool:
        self.monitoring_enabled = not self.monitoring_enabled
        self.database.set_setting("monitoring_enabled", self.monitoring_enabled)
        self.monitoring_changed.emit(self.monitoring_enabled)
        self.emit_dashboard_update()
        return self.monitoring_enabled

    def delete_all_data(self) -> None:
        self.database.delete_all_data()
        self.latest_sample = None
        self.bridge.last_event_at = None
        self._day_summary_cache.clear()
        self.emit_dashboard_update()

    def cleanup_old_data(self) -> None:
        self.database.cleanup_old_data(int(self.settings["retention_days"]))

    def has_consent(self) -> bool:
        return self.database.has_consent()

    def record_consent(self) -> None:
        self.database.record_consent(datetime.now())

    def _is_internal_row(self, row: dict) -> bool:
        app_name = str(row["app_name"]).lower()
        window_title = str(row["window_title"]).strip()
        process_id = int(row["process_id"])
        if process_id in self._own_process_ids:
            return True
        if app_name == "lockapp.exe":
            return True
        return app_name in {"pythonw.exe", "python.exe"} and window_title == "ActiveTrace Lite"

    def _filter_internal_rows(self, rows) -> list:
        return [row for row in rows if not self._is_internal_row(row)]


class TrayShell(QObject):
    def __init__(self, app: QApplication, controller: MonitorController) -> None:
        super().__init__()
        self.app = app
        self.controller = controller
        self._last_payload = None
        self.dashboard = DashboardWindow(
            settings=controller.settings,
            on_save_settings=controller.save_settings,
            on_export_markdown=controller.export_markdown,
            on_export_html=controller.export_html,
            on_toggle_monitoring=controller.toggle_monitoring,
            on_delete_data=controller.delete_all_data,
        )
        self.controller.dashboard_updated.connect(self.dashboard.update_dashboard)
        self.controller.dashboard_updated.connect(self._handle_payload_updated)
        self.controller.monitoring_changed.connect(self._handle_monitoring_changed)

        self.tray = QSystemTrayIcon(self)
        icon = app.windowIcon()
        if icon.isNull():
            icon = app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray.setIcon(icon)
        self.tray.setToolTip("ActiveTrace Lite")
        self.tray.setContextMenu(self._build_menu())
        self.tray.activated.connect(self._handle_tray_activated)
        self.tray.show()

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        self.status_info_action = QAction("状态：等待采样", menu)
        self.status_info_action.setEnabled(False)
        self.time_info_action = QAction("今日时长：00分 00秒", menu)
        self.time_info_action.setEnabled(False)
        self.app_info_action = QAction("当前应用：暂无", menu)
        self.app_info_action.setEnabled(False)
        open_action = QAction("打开面板", menu)
        self.pause_action = QAction("暂停统计", menu)
        export_md_action = QAction("导出 Markdown 报告", menu)
        export_html_action = QAction("导出 HTML 报告", menu)
        quit_action = QAction("退出", menu)

        open_action.triggered.connect(self.show_dashboard)
        self.pause_action.triggered.connect(self._toggle_monitoring)
        export_md_action.triggered.connect(self._export_markdown)
        export_html_action.triggered.connect(self._export_html)
        quit_action.triggered.connect(self.quit)

        menu.addAction(self.status_info_action)
        menu.addAction(self.time_info_action)
        menu.addAction(self.app_info_action)
        menu.addSeparator()
        menu.addAction(open_action)
        menu.addAction(self.pause_action)
        menu.addSeparator()
        menu.addAction(export_md_action)
        menu.addAction(export_html_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        return menu

    def show_dashboard(self) -> None:
        self.dashboard.show()
        self.dashboard.raise_()
        self.dashboard.activateWindow()

    def _handle_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_dashboard()

    def _handle_payload_updated(self, payload: dict) -> None:
        self._last_payload = payload
        latest_sample = payload.get("latest_sample") or {}
        status_map = {
            "active": "统计中",
            "paused": "已暂停",
            "error": "已降级",
            "idle": "空闲",
            "locked": "已锁屏",
        }
        status_text = status_map.get(payload.get("status"), "统计中")
        total_seconds = int(payload.get("today_summary", {}).get("total_seconds", 0))
        current_app = latest_sample.get("app_name") or "暂无"
        self.status_info_action.setText("状态：{0}".format(status_text))
        self.time_info_action.setText("今日时长：{0}".format(format_duration(total_seconds)))
        self.app_info_action.setText("当前应用：{0}".format(self._truncate(current_app, 28)))

        tooltip_parts = [
            "ActiveTrace Lite",
            "状态：{0}".format(status_text),
            "今日：{0}".format(format_duration(total_seconds)),
            "应用：{0}".format(current_app),
        ]
        self.tray.setToolTip(" | ".join(tooltip_parts))

    def _truncate(self, value: str, limit: int) -> str:
        if len(value) <= limit:
            return value
        return value[: limit - 1] + "…"

    def _toggle_monitoring(self) -> None:
        self.controller.toggle_monitoring()

    def _export_markdown(self) -> None:
        path = self.controller.export_markdown()
        self.tray.showMessage("ActiveTrace Lite", "Markdown 报告已导出到 {0}".format(path))

    def _export_html(self) -> None:
        path = self.controller.export_html()
        self.tray.showMessage("ActiveTrace Lite", "HTML 报告已导出到 {0}".format(path))

    def _handle_monitoring_changed(self, enabled: bool) -> None:
        status = "正在统计" if enabled else "已暂停统计"
        self.pause_action.setText("暂停统计" if enabled else "恢复统计")
        self.tray.showMessage("ActiveTrace Lite", status)

    def quit(self) -> None:
        self.controller.shutdown()
        self.app.quit()


def main() -> int:
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(build_app_icon())
    font = QFont()
    if hasattr(font, "setFamilies"):
        font.setFamilies(
            [
                "Segoe UI Variable",
                "Segoe UI",
                "Microsoft YaHei UI",
                "Microsoft YaHei",
                "PingFang SC",
            ]
        )
        app.setFont(font)

    paths = build_paths()
    ensure_directories(paths)
    setup_logging(paths.data_dir)
    LOGGER.info("ActiveTrace Lite starting")
    instance_guard = SingleInstanceGuard(str(paths.data_dir / "app.lock"))
    if not instance_guard.acquire():
        return 0
    app.aboutToQuit.connect(instance_guard.release)

    controller = MonitorController()
    start_minimized = os.getenv("ACTIVETRACE_START_MINIMIZED") == "1"
    should_show_dashboard = (not start_minimized) or (not QSystemTrayIcon.isSystemTrayAvailable())
    if not controller.has_consent():
        consent = ConsentDialog()
        if consent.exec() != ConsentDialog.DialogCode.Accepted:
            controller.shutdown()
            instance_guard.release()
            return 1
        controller.record_consent()
        should_show_dashboard = True

    shell = TrayShell(app, controller)
    controller.start()
    controller.emit_dashboard_update()
    if should_show_dashboard:
        shell.show_dashboard()
    exit_code = app.exec()
    LOGGER.info("ActiveTrace Lite stopped with code %s", exit_code)
    instance_guard.release()
    return exit_code
