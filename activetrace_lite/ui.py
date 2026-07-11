from __future__ import annotations

import json
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .analytics import format_duration
from .classifier import classify_domain
from .config import rules_to_pretty_json

BACKGROUND = "#0B0E14"
CARD = "rgba(255,255,255,0.05)"
CARD_BORDER = "rgba(255,255,255,0.10)"
TEXT_PRIMARY = "#F0F4FF"
TEXT_SECONDARY = "#8892B0"
ACCENT_PRIMARY = "#6C5CE7"
ACCENT_SECONDARY = "#00CEC9"
SUCCESS = "#4ADE80"
WARNING = "#F59E0B"
ERROR = "#F87171"


def compact_duration(seconds: int) -> str:
    seconds = int(seconds)
    if seconds >= 3600:
        return "{0}小时".format(round(seconds / 3600.0, 1)).replace(".0小时", "小时")
    if seconds >= 60:
        return "{0}分".format(round(seconds / 60.0))
    return "{0}秒".format(seconds)


def app_stem(app_name: str) -> str:
    value = (app_name or "").strip()
    if value.lower().endswith(".exe"):
        value = value[:-4]
    return value


def raw_process_name(app_name: str) -> str:
    value = (app_name or "").strip()
    return value or "unknown"


def display_app_name(app_name: str) -> str:
    aliases = {
        "chrome": "Chrome",
        "msedge": "Edge",
        "firefox": "Firefox",
        "code": "VS Code",
        "devenv": "Visual Studio",
        "pycharm64": "PyCharm",
        "pycharm": "PyCharm",
        "python": "Python",
        "pythonw": "Python",
        "wechat": "WeChat",
        "explorer": "资源管理器",
        "notepad": "记事本",
        "slack": "Slack",
        "teams": "Teams",
    }
    stem = app_stem(app_name)
    if not stem:
        return "未知应用"
    return aliases.get(stem.lower(), stem)


def display_app_name_with_process(app_name: str) -> str:
    friendly = display_app_name(app_name)
    raw_name = raw_process_name(app_name)
    if raw_name == "unknown":
        return friendly
    stem = app_stem(raw_name)
    if friendly.casefold() == raw_name.casefold():
        return raw_name
    if friendly.casefold() == stem.casefold():
        return f"{friendly} ({raw_name})" if friendly != stem else raw_name
    return f"{friendly} ({raw_name})"


def app_badge_text(app_name: str) -> str:
    aliases = {
        "chrome": "CH",
        "msedge": "ED",
        "firefox": "FF",
        "code": "VS",
        "devenv": "VS",
        "pycharm64": "PC",
        "pycharm": "PC",
        "python": "PY",
        "pythonw": "PY",
        "wechat": "WX",
        "explorer": "EX",
        "notepad": "NP",
        "slack": "SK",
        "teams": "TM",
    }
    stem = app_stem(app_name)
    if not stem:
        return "--"
    lowered = stem.lower()
    if lowered in aliases:
        return aliases[lowered]
    letters = "".join(ch for ch in stem if ch.isalnum())
    if not letters:
        return "--"
    if len(letters) == 1:
        return letters.upper()
    return letters[:2].upper()


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        child_layout = item.layout()
        if widget is not None:
            widget.deleteLater()
        elif child_layout is not None:
            clear_layout(child_layout)


def make_card(title: str, subtitle: str = "") -> QFrame:
    card = QFrame()
    card.setObjectName("glassCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(24, 22, 24, 22)
    layout.setSpacing(16)

    header = QWidget()
    header_layout = QVBoxLayout(header)
    header_layout.setContentsMargins(0, 0, 0, 0)
    header_layout.setSpacing(2)
    title_label = QLabel(title)
    title_label.setObjectName("sectionTitle")
    header_layout.addWidget(title_label)
    if subtitle:
        subtitle_label = QLabel(subtitle)
        subtitle_label.setObjectName("cardSubtitle")
        subtitle_label.setWordWrap(True)
        header_layout.addWidget(subtitle_label)
    layout.addWidget(header)
    return card


def category_accent(category: str) -> str:
    accents = {
        "工作": "#6C5CE7",
        "学习": "#00CEC9",
        "娱乐": "#F87171",
        "未分类": "#64748B",
    }
    return accents.get(category, "#4ADE80")


class MarqueeLabel(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._text = ""
        self._offset = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(35)
        self.setMinimumHeight(32)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def setMarqueeText(self, text: str) -> None:
        text = text or "等待检测活动窗口"
        if text != self._text:
            self._text = text
            self._offset = 0.0
            self.update()

    def _tick(self) -> None:
        metrics = self.fontMetrics()
        text_width = metrics.horizontalAdvance(self._text)
        if text_width <= self.width() - 8:
            return
        span = metrics.horizontalAdvance(self._text + "     ")
        if span <= 0:
            return
        self._offset = (self._offset + 1.25) % span
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont(self.font())
        font.setPointSize(18)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(TEXT_PRIMARY))
        rect = self.rect().adjusted(0, 0, -2, 0)
        metrics = painter.fontMetrics()
        if metrics.horizontalAdvance(self._text) <= rect.width():
            painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
            return

        text = self._text + "     "
        span = metrics.horizontalAdvance(text)
        baseline = int(rect.center().y() + (metrics.ascent() - metrics.descent()) / 2)
        x = -self._offset
        while x < rect.width():
            painter.drawText(int(x), baseline, text)
            x += span


class StatusDot(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._status = "active"
        self.setFixedSize(18, 18)

    def set_status(self, status: str) -> None:
        self._status = status
        self.update()

    def _color(self) -> QColor:
        if self._status == "paused":
            return QColor(WARNING)
        if self._status == "error":
            return QColor(ERROR)
        return QColor(SUCCESS)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self._color()
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QColor(color)
        glow.setAlpha(80)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(1, 1, 16, 16))
        painter.setBrush(color)
        painter.drawEllipse(QRectF(4, 4, 10, 10))


class AppBadgeWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pulse = 0.0
        self._flip = 0.0
        self._current_initial = "--"
        self._pending_initial = "--"
        self._pulse_animation = QPropertyAnimation(self, b"pulse", self)
        self._pulse_animation.setStartValue(0.0)
        self._pulse_animation.setEndValue(1.0)
        self._pulse_animation.setDuration(2200)
        self._pulse_animation.setLoopCount(-1)
        self._pulse_animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._pulse_animation.start()
        self._flip_animation = QPropertyAnimation(self, b"flip", self)
        self._flip_animation.setStartValue(0.0)
        self._flip_animation.setEndValue(1.0)
        self._flip_animation.setDuration(320)
        self._flip_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._flip_animation.finished.connect(self._apply_pending_initial)
        self.setFixedSize(86, 86)

    def set_app_name(self, app_name: str) -> None:
        initial = app_badge_text(app_name)
        if initial == self._current_initial:
            return
        self._pending_initial = initial
        self._flip_animation.stop()
        self._flip_animation.start()

    def _apply_pending_initial(self) -> None:
        self._current_initial = self._pending_initial
        self._flip = 0.0
        self.update()

    def get_pulse(self) -> float:
        return self._pulse

    def set_pulse(self, value: float) -> None:
        self._pulse = value
        self.update()

    def get_flip(self) -> float:
        return self._flip

    def set_flip(self, value: float) -> None:
        self._flip = value
        self.update()

    pulse = Property(float, get_pulse, set_pulse)
    flip = Property(float, get_flip, set_flip)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        glow = QLinearGradient(0, 0, self.width(), self.height())
        glow.setColorAt(0.0, QColor(108, 92, 231, int(50 + self._pulse * 40)))
        glow.setColorAt(1.0, QColor(0, 206, 201, int(70 + self._pulse * 50)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(2, 2, self.width() - 4, self.height() - 4))

        painter.setBrush(QColor(14, 18, 28))
        painter.drawEllipse(QRectF(11, 11, self.width() - 22, self.height() - 22))

        display_initial = self._current_initial if self._flip < 0.5 else self._pending_initial
        font = QFont(self.font())
        font.setPointSize(19 if len(display_initial) > 1 else 25)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.save()
        painter.translate(self.rect().center())
        scale_x = 0.25 + 0.75 * abs(1.0 - (2.0 * self._flip))
        painter.scale(scale_x, 1.0)
        painter.setPen(QColor(TEXT_PRIMARY))
        rect = QRectF(-24, -24, 48, 48)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, display_initial)
        painter.restore()


class ScoreRingWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._score = 0.0
        self._animation = QPropertyAnimation(self, b"scoreValue", self)
        self._animation.setDuration(420)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setFixedSize(144, 144)

    def set_diameter(self, diameter: int) -> None:
        diameter = max(96, int(diameter))
        if self.width() == diameter and self.height() == diameter:
            return
        self.setFixedSize(diameter, diameter)

    def set_score(self, score: int) -> None:
        score = max(0, min(100, int(score)))
        if score == int(self._score):
            return
        self._animation.stop()
        self._animation.setStartValue(self._score)
        self._animation.setEndValue(float(score))
        self._animation.start()

    def get_score_value(self) -> float:
        return self._score

    def set_score_value(self, value: float) -> None:
        self._score = value
        self.update()

    scoreValue = Property(float, get_score_value, set_score_value)

    def _score_color(self) -> QColor:
        if self._score >= 75:
            return QColor(SUCCESS)
        if self._score >= 45:
            return QColor(ACCENT_SECONDARY)
        if self._score >= 25:
            return QColor(WARNING)
        return QColor(ERROR)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(12, 12, self.width() - 24, self.height() - 24)

        painter.setPen(QPen(QColor(255, 255, 255, 22), 12))
        painter.drawArc(rect, 0, 360 * 16)

        color = self._score_color()
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(108, 92, 231))
        gradient.setColorAt(1.0, color)
        pen = QPen(gradient, 12)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        span_angle = int(-360 * 16 * (self._score / 100.0))
        painter.drawArc(rect, 90 * 16, span_angle)

        painter.setPen(QColor(TEXT_PRIMARY))
        value_font = QFont(self.font())
        value_font.setPointSize(22 if self.width() < 120 else 24)
        value_font.setWeight(QFont.Weight.Bold)
        painter.setFont(value_font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(int(round(self._score))))


class BarChartWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._series = []
        self._reveal = 1.0
        self._animation = QPropertyAnimation(self, b"reveal", self)
        self._animation.setDuration(500)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMinimumHeight(250)
        self.setMouseTracking(True)

    def set_series(self, series: List[dict]) -> None:
        self._series = list(series)
        self._animation.stop()
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.start()
        self.update()

    def get_reveal(self) -> float:
        return self._reveal

    def set_reveal(self, value: float) -> None:
        self._reveal = value
        self.update()

    reveal = Property(float, get_reveal, set_reveal)

    def mouseMoveEvent(self, event) -> None:
        if not self._series:
            return
        chart = self.rect().adjusted(24, 18, -24, -40)
        if chart.width() <= 0:
            return
        slot = chart.width() / float(len(self._series))
        index = int((event.position().x() - chart.left()) / slot)
        index = max(0, min(len(self._series) - 1, index))
        item = self._series[index]
        QToolTip.showText(
            event.globalPosition().toPoint(),
            "{0}: {1}".format(item["label"], format_duration(item["seconds"])),
            self,
        )

    def leaveEvent(self, event) -> None:
        del event
        QToolTip.hideText()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        chart = self.rect().adjusted(24, 18, -24, -42)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for step in range(4):
            y = chart.bottom() - (step / 3.0) * chart.height()
            painter.drawLine(chart.left(), int(y), chart.right(), int(y))

        if not self._series:
            painter.setPen(QColor(TEXT_SECONDARY))
            painter.drawText(chart, Qt.AlignmentFlag.AlignCenter, "暂无周数据")
            return

        max_seconds = max(max(item["seconds"], 1) for item in self._series)
        slot = chart.width() / float(len(self._series))
        bar_width = min(42.0, slot * 0.62)

        for index, item in enumerate(self._series):
            x = chart.left() + (index * slot) + (slot - bar_width) / 2.0
            normalized = item["seconds"] / float(max_seconds)
            height = max(10.0, normalized * chart.height() * self._reveal) if item["seconds"] else 8.0
            y = chart.bottom() - height

            gradient = QLinearGradient(x, y, x, chart.bottom())
            gradient.setColorAt(0.0, QColor(108, 92, 231, 240))
            gradient.setColorAt(1.0, QColor(0, 206, 201, 180))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
            painter.drawRoundedRect(QRectF(x, y, bar_width, height), 12, 12)

            painter.setPen(QColor(TEXT_PRIMARY))
            value_rect = QRectF(x - 10, y - 22, bar_width + 20, 18)
            painter.drawText(value_rect, Qt.AlignmentFlag.AlignCenter, compact_duration(item["seconds"]))

            painter.setPen(QColor(TEXT_SECONDARY))
            label_rect = QRectF(x - 10, chart.bottom() + 8, bar_width + 20, 18)
            painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, item["label"])


class LineChartWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._series = []
        self._reveal = 1.0
        self._animation = QPropertyAnimation(self, b"reveal", self)
        self._animation.setDuration(520)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMinimumHeight(250)
        self.setMouseTracking(True)

    def set_series(self, series: List[dict]) -> None:
        self._series = list(series)
        self._animation.stop()
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.start()
        self.update()

    def get_reveal(self) -> float:
        return self._reveal

    def set_reveal(self, value: float) -> None:
        self._reveal = value
        self.update()

    reveal = Property(float, get_reveal, set_reveal)

    def mouseMoveEvent(self, event) -> None:
        if not self._series:
            return
        chart = self.rect().adjusted(24, 18, -24, -60)
        if chart.width() <= 0:
            return
        slot = chart.width() / float(max(1, len(self._series) - 1))
        index = int(round((event.position().x() - chart.left()) / slot))
        index = max(0, min(len(self._series) - 1, index))
        item = self._series[index]
        text = "{0}: 已记录 {1}".format(item["label"], format_duration(item["seconds"]))
        if item["switches"]:
            text += "\n切换 {0} 次".format(item["switches"])
        QToolTip.showText(event.globalPosition().toPoint(), text, self)

    def leaveEvent(self, event) -> None:
        del event
        QToolTip.hideText()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        chart = self.rect().adjusted(24, 18, -24, -60)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for step in range(5):
            y = chart.bottom() - (step / 4.0) * chart.height()
            painter.drawLine(chart.left(), int(y), chart.right(), int(y))

        if not self._series:
            painter.setPen(QColor(TEXT_SECONDARY))
            painter.drawText(chart, Qt.AlignmentFlag.AlignCenter, "暂无今日曲线数据")
            return

        max_seconds = max(max(item["seconds"], 1) for item in self._series)
        path = QPainterPath()
        area = QPainterPath()
        points = []
        slot = chart.width() / float(max(1, len(self._series) - 1))
        for index, item in enumerate(self._series):
            x = chart.left() + (index * slot)
            y = chart.bottom() - ((item["seconds"] / float(max_seconds)) * chart.height() * self._reveal)
            points.append((x, y, item))

        if points:
            path.moveTo(points[0][0], points[0][1])
            area.moveTo(points[0][0], chart.bottom())
            area.lineTo(points[0][0], points[0][1])
            for x, y, _ in points[1:]:
                path.lineTo(x, y)
                area.lineTo(x, y)
            area.lineTo(points[-1][0], chart.bottom())
            area.closeSubpath()

        fill = QLinearGradient(chart.left(), chart.top(), chart.left(), chart.bottom())
        fill.setColorAt(0.0, QColor(0, 206, 201, 110))
        fill.setColorAt(1.0, QColor(108, 92, 231, 20))
        painter.fillPath(area, fill)
        painter.setPen(QPen(QColor(0, 206, 201), 3))
        painter.drawPath(path)

        peak = max(points, key=lambda item: item[2]["seconds"]) if points else None
        for index, (x, y, item) in enumerate(points):
            if index % 3 == 0 or index == len(points) - 1:
                painter.setPen(QColor(TEXT_SECONDARY))
                painter.drawText(
                    QRectF(x - 24, chart.bottom() + 12, 48, 20),
                    Qt.AlignmentFlag.AlignCenter,
                    item["label"][:2],
                )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 206, 201) if peak and peak[2] == item else QColor(108, 92, 231))
            painter.drawEllipse(QRectF(x - 4, y - 4, 8, 8))

        if peak:
            painter.setPen(QColor(TEXT_PRIMARY))
            peak_label_rect = QRectF(peak[0] - 50, peak[1] - 26, 100, 18)
            painter.drawText(peak_label_rect, Qt.AlignmentFlag.AlignCenter, compact_duration(peak[2]["seconds"]))


class MetricCard(QFrame):
    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("metricCard")
        self.setMinimumHeight(118)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("eyebrowLabel")
        self.value_label = QLabel("--")
        self.value_label.setObjectName("metricValue")
        self.value_label.setMinimumHeight(34)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.detail_label = QLabel("")
        self.detail_label.setObjectName("metricDetail")
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.detail_label)
        layout.addStretch(1)

    def set_value(self, text: str) -> None:
        self.value_label.setText(text)

    def set_detail(self, text: str, tooltip: str = "") -> None:
        self.detail_label.setText(text)
        self.detail_label.setToolTip(tooltip)


class AppUsageRow(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("listCard")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(14)

        self.badge = QLabel("A")
        self.badge.setObjectName("miniBadge")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setFixedSize(36, 36)

        text_column = QWidget()
        text_layout = QVBoxLayout(text_column)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(4)
        self.app_label = QLabel("暂无活动")
        self.app_label.setObjectName("rowTitle")
        self.app_label.setWordWrap(True)
        self.meta_label = QLabel("进程：unknown")
        self.meta_label.setObjectName("mutedLabel")
        self.meta_label.setWordWrap(True)
        text_layout.addWidget(self.app_label)
        text_layout.addWidget(self.meta_label)

        progress_column = QWidget()
        progress_layout = QVBoxLayout(progress_column)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.setSpacing(6)
        self.duration_label = QLabel("--")
        self.duration_label.setObjectName("rowValue")
        self.duration_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        progress_layout.addWidget(self.duration_label)
        progress_layout.addWidget(self.progress)

        self.hot_label = QLabel("")
        self.hot_label.setObjectName("hotBadge")
        self.hot_label.setFixedWidth(28)
        self.hot_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self.badge)
        layout.addWidget(text_column, 2)
        layout.addWidget(progress_column, 3)
        layout.addWidget(self.hot_label)

    def set_data(self, item: dict, max_seconds: int, hot: bool) -> None:
        process_name = raw_process_name(item["app_name"])
        self.badge.setText(app_badge_text(item["app_name"]))
        self.app_label.setText(display_app_name(item["app_name"]))
        self.meta_label.setText("进程：{0}".format(process_name))
        self.setToolTip(
            "累计使用时长：{0}\n最近窗口：{1}\n进程名：{2}".format(
                format_duration(item["seconds"]),
                item.get("context") or "暂无",
                process_name,
            )
        )
        self.duration_label.setText(format_duration(item["seconds"]))
        ratio = 0 if max_seconds <= 0 else int((item["seconds"] / float(max_seconds)) * 1000)
        self.progress.setValue(ratio)
        self.hot_label.setText("最热" if hot else "")


class SessionRow(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("listCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)
        self.top_line = QLabel("--")
        self.top_line.setObjectName("rowTitle")
        self.detail_line = QLabel("--")
        self.detail_line.setObjectName("mutedLabel")
        self.detail_line.setWordWrap(True)
        layout.addWidget(self.top_line)
        layout.addWidget(self.detail_line)

    def set_data(self, item: dict) -> None:
        line = "{0} - {1}  {2}".format(
            item["start"].strftime("%H:%M"),
            item["end"].strftime("%H:%M"),
            compact_duration(item["duration_seconds"]),
        )
        self.top_line.setText("{0}  |  {1}".format(line, item["category"]))
        self.detail_line.setText(item["context"])


class AchievementCard(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("achievementCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(8)
        self.status_label = QLabel("未解锁")
        self.status_label.setObjectName("eyebrowLabel")
        self.group_label = QLabel("时长")
        self.group_label.setObjectName("achievementGroup")
        meta_row.addWidget(self.status_label)
        meta_row.addStretch(1)
        meta_row.addWidget(self.group_label)
        layout.addLayout(meta_row)

        self.title_label = QLabel("成就")
        self.title_label.setObjectName("rowTitle")
        self.desc_label = QLabel("--")
        self.desc_label.setWordWrap(True)
        self.desc_label.setObjectName("mutedLabel")
        layout.addWidget(self.title_label)
        layout.addWidget(self.desc_label)

        self.progress_label = QLabel("--")
        self.progress_label.setObjectName("achievementProgressLabel")
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress)
        layout.addStretch(1)

    def set_data(self, item: dict) -> None:
        unlocked = bool(item["unlocked"])
        progress_ratio = float(item.get("progress_ratio", 0.0))
        if unlocked:
            status_text = "已解锁"
        elif progress_ratio >= 0.75:
            status_text = "即将解锁"
        else:
            status_text = "进行中"
        self.status_label.setText(status_text)
        self.title_label.setText(item["title"])
        self.desc_label.setText(item["description"])
        accent = item.get("accent", ACCENT_PRIMARY)
        self.group_label.setText(item.get("group", ""))
        self.group_label.setStyleSheet(
            "QLabel#achievementGroup {{"
            "background: {0};"
            "border-radius: 10px;"
            "padding: 3px 10px;"
            "color: #F0F4FF;"
            "}}".format(QColor(accent).name())
        )
        self.progress_label.setText(item.get("progress_text", ""))
        self.progress.setValue(int(progress_ratio * 1000))
        self.progress.setStyleSheet(
            "QProgressBar {{"
            "background: rgba(255,255,255,0.06);"
            "border: none;"
            "border-radius: 4px;"
            "}}"
            "QProgressBar::chunk {{"
            "background: "
            + accent
            + ";"
            "border-radius: 4px;"
            "}}"
        )
        if unlocked:
            style = (
                "QFrame#achievementCard {"
                "background: rgba(255,255,255,0.08);"
                "border: 1px solid "
                + accent
                + ";"
                "border-radius: 18px;"
                "}"
            )
        else:
            style = (
                "QFrame#achievementCard {"
                "background: rgba(255,255,255,0.03);"
                "border: 1px solid rgba(255,255,255,0.08);"
                "border-radius: 18px;"
                "}"
            )
        self.setStyleSheet(style)


class DaySummaryRow(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("listCard")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        self.day_label = QLabel("周一")
        self.day_label.setObjectName("rowTitle")
        self.time_label = QLabel("--")
        self.time_label.setObjectName("rowValue")
        self.score_label = QLabel("评分 --")
        self.score_label.setObjectName("mutedLabel")
        layout.addWidget(self.day_label, 1)
        layout.addWidget(self.score_label, 1)
        layout.addWidget(self.time_label, 1, Qt.AlignmentFlag.AlignRight)

    def set_data(self, item: dict) -> None:
        self.day_label.setText("{0} {1}".format(item["label"], item["date"].strftime("%m/%d")))
        self.score_label.setText("评分 {0}".format(item["score"]))
        self.time_label.setText(format_duration(item["seconds"]))


class InsightProgressRow(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("listCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        self.title_label = QLabel("--")
        self.title_label.setObjectName("rowTitle")
        self.value_label = QLabel("--")
        self.value_label.setObjectName("rowValue")
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.value_label)
        layout.addLayout(header)

        self.detail_label = QLabel("--")
        self.detail_label.setObjectName("mutedLabel")
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.detail_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        layout.addWidget(self.progress)

    def set_data(self, item: dict) -> None:
        self.title_label.setText(item.get("label", "--"))
        score = int(item.get("score", 0))
        max_score = int(item.get("max_score", 0))
        self.value_label.setText("{0}/{1}".format(score, max_score))
        self.detail_label.setText("{0} · {1}".format(item.get("value", "--"), item.get("detail", "")))
        self.progress.setValue(int(float(item.get("progress_ratio", 0.0)) * 1000))


class RuleCategoryEditor(QFrame):
    def __init__(self, category: str, accent: str, on_changed: Callable[[], None], parent=None) -> None:
        super().__init__(parent)
        self.category = category
        self.accent = accent
        self._on_changed = on_changed
        self._patterns = []

        self.setObjectName("ruleCard")
        self.setStyleSheet(
            "QFrame#ruleCard {{"
            "background: rgba(255,255,255,0.035);"
            "border: 1px solid rgba(255,255,255,0.08);"
            "border-left: 4px solid {0};"
            "border-radius: 18px;"
            "}}".format(accent)
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        self.title_label = QLabel(category)
        self.title_label.setObjectName("rowTitle")
        self.count_label = QLabel("0 条规则")
        self.count_label.setObjectName("mutedLabel")
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.count_label)
        layout.addLayout(header)

        self.chips_grid = QGridLayout()
        self.chips_grid.setHorizontalSpacing(8)
        self.chips_grid.setVerticalSpacing(8)
        layout.addLayout(self.chips_grid)

        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(8)
        self.input = QLineEdit()
        self.input.setPlaceholderText("输入域名关键词，例如 github.com")
        self.input.returnPressed.connect(self.add_from_input)
        self.add_button = QPushButton("添加")
        self.add_button.setObjectName("secondaryButton")
        self.add_button.clicked.connect(self.add_from_input)
        input_row.addWidget(self.input, 1)
        input_row.addWidget(self.add_button)
        layout.addLayout(input_row)

    def set_patterns(self, patterns: List[str], emit_change: bool = False) -> None:
        deduped = []
        seen = set()
        for value in patterns:
            normalized = str(value).strip()
            if not normalized:
                continue
            lowered = normalized.lower()
            if lowered in seen:
                continue
            seen.add(lowered)
            deduped.append(normalized)
        self._patterns = deduped
        self._refresh_chips()
        if emit_change:
            self._on_changed()

    def get_patterns(self) -> List[str]:
        return list(self._patterns)

    def add_from_input(self) -> None:
        value = self.input.text().strip()
        if not value:
            return
        self.input.clear()
        self.add_pattern(value)

    def add_pattern(self, value: str) -> None:
        candidate = value.strip()
        if not candidate:
            return
        lowered = candidate.lower()
        if lowered in {item.lower() for item in self._patterns}:
            return
        self._patterns.append(candidate)
        self._refresh_chips()
        self._on_changed()

    def remove_pattern(self, value: str) -> None:
        self._patterns = [item for item in self._patterns if item.lower() != value.lower()]
        self._refresh_chips()
        self._on_changed()

    def _refresh_chips(self) -> None:
        clear_layout(self.chips_grid)
        if not self._patterns:
            empty = QLabel("暂无关键词")
            empty.setObjectName("mutedLabel")
            self.chips_grid.addWidget(empty, 0, 0)
        else:
            for index, value in enumerate(self._patterns):
                chip = QFrame()
                chip.setObjectName("tokenChip")
                chip_layout = QHBoxLayout(chip)
                chip_layout.setContentsMargins(10, 6, 6, 6)
                chip_layout.setSpacing(6)
                label = QLabel(value)
                label.setObjectName("tokenText")
                remove_button = QToolButton()
                remove_button.setObjectName("tokenRemove")
                remove_button.setText("×")
                remove_button.clicked.connect(lambda checked=False, current=value: self.remove_pattern(current))
                chip_layout.addWidget(label)
                chip_layout.addWidget(remove_button)
                self.chips_grid.addWidget(chip, index // 3, index % 3)
        self.count_label.setText("{0} 条规则".format(len(self._patterns)))


class NotificationToast(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("toastCard")
        self.setWindowFlag(Qt.WindowType.SubWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        self.label = QLabel("")
        self.label.setObjectName("toastText")
        layout.addWidget(self.label)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, parent_rect) -> None:
        self.label.setText(text)
        self.adjustSize()
        self.move(parent_rect.right() - self.width() - 24, parent_rect.top() + 24)
        self.show()
        self.raise_()
        self.timer.start(3000)


def build_stylesheet() -> str:
    return """
    QMainWindow, QWidget#rootWindow {
        background: #0B0E14;
        color: #F0F4FF;
        font-family: "Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC";
    }
    QWidget#contentShell {
        background: transparent;
    }
    QFrame#sidebar {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 28px;
    }
    QLabel#brandCode {
        color: #00CEC9;
        font-size: 12px;
        letter-spacing: 2px;
    }
    QLabel#brandTitle {
        font-size: 22px;
        font-weight: 700;
    }
    QPushButton[nav="true"] {
        background: transparent;
        color: #8892B0;
        border: 1px solid transparent;
        border-radius: 18px;
        padding: 14px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 600;
    }
    QPushButton[nav="true"]:hover {
        background: rgba(255,255,255,0.05);
        color: #F0F4FF;
    }
    QPushButton[nav="true"]:checked {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(108,92,231,0.72), stop:1 rgba(0,206,201,0.48));
        color: #F0F4FF;
        border: 1px solid rgba(255,255,255,0.12);
    }
    QLabel#pageTitle {
        font-size: 30px;
        font-weight: 700;
    }
    QLabel#pageSubtitle,
    QLabel#mutedLabel,
    QLabel#cardSubtitle {
        color: #8892B0;
        font-size: 12px;
    }
    QLabel#cardSubtitle {
        padding-top: 1px;
        padding-bottom: 3px;
    }
    QLabel#sectionTitle {
        font-size: 17px;
        font-weight: 650;
    }
    QLabel#eyebrowLabel {
        color: #8892B0;
        text-transform: uppercase;
        letter-spacing: 1px;
        font-size: 11px;
        font-weight: 600;
    }
    QFrame#glassCard {
        background: rgba(255,255,255,0.05);
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 24px;
    }
    QFrame#metricCard {
        background: rgba(255,255,255,0.035);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 18px;
    }
    QLabel#metricValue {
        font-size: 24px;
        font-weight: 700;
    }
    QLabel#metricDetail {
        color: #8892B0;
        font-size: 12px;
        line-height: 1.3em;
    }
    QLabel#rowTitle {
        font-size: 13px;
        font-weight: 650;
    }
    QLabel#rowValue {
        font-size: 13px;
        font-weight: 650;
    }
    QLabel#achievementGroup {
        font-size: 11px;
        font-weight: 700;
    }
    QLabel#achievementProgressLabel {
        color: #8892B0;
        font-size: 12px;
    }
    QFrame#listCard {
        background: rgba(255,255,255,0.03);
        border: 1px solid rgba(255,255,255,0.06);
        border-radius: 18px;
    }
    QLabel#miniBadge {
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(108,92,231,0.9),stop:1 rgba(0,206,201,0.9));
        color: #F0F4FF;
        border-radius: 18px;
        font-size: 14px;
        font-weight: 700;
    }
    QLabel#hotBadge {
        color: #F59E0B;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1px;
    }
    QPushButton {
        background: rgba(255,255,255,0.06);
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 16px;
        padding: 10px 16px;
        color: #F0F4FF;
        font-weight: 600;
    }
    QPushButton:hover {
        background: rgba(255,255,255,0.10);
    }
    QPushButton#primaryButton {
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(108,92,231,0.95),stop:1 rgba(0,206,201,0.85));
        border: 1px solid rgba(255,255,255,0.16);
    }
    QPushButton#dangerButton {
        background: rgba(248,113,113,0.12);
        border: 1px solid rgba(248,113,113,0.34);
    }
    QPushButton#secondaryButton {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.10);
        padding: 8px 14px;
    }
    QPushButton[settingChoice="true"] {
        min-height: 72px;
        text-align: left;
        padding: 14px 16px;
        background: rgba(255,255,255,0.035);
        border: 1px solid rgba(255,255,255,0.08);
    }
    QPushButton[settingChoice="true"]:checked {
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(108,92,231,0.40),stop:1 rgba(0,206,201,0.26));
        border: 1px solid rgba(255,255,255,0.18);
    }
    QPushButton[chartTab="true"] {
        min-width: 112px;
    }
    QPushButton[chartTab="true"]:checked {
        background: rgba(255,255,255,0.12);
        border: 1px solid rgba(255,255,255,0.14);
    }
    QPlainTextEdit, QComboBox, QScrollArea {
        background: rgba(255,255,255,0.03);
        border: 1px solid rgba(255,255,255,0.09);
        border-radius: 16px;
        color: #F0F4FF;
    }
    QLineEdit {
        background: rgba(255,255,255,0.03);
        border: 1px solid rgba(255,255,255,0.09);
        border-radius: 14px;
        color: #F0F4FF;
        padding: 10px 12px;
    }
    QPlainTextEdit {
        padding: 12px;
        selection-background-color: rgba(108,92,231,0.55);
    }
    QComboBox {
        padding: 8px 12px;
        min-height: 18px;
    }
    QComboBox QAbstractItemView {
        background: #101623;
        color: #F0F4FF;
        border: 1px solid rgba(255,255,255,0.10);
        selection-background-color: rgba(108,92,231,0.55);
    }
    QProgressBar {
        background: rgba(255,255,255,0.06);
        border: none;
        border-radius: 5px;
    }
    QProgressBar::chunk {
        background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 rgba(108,92,231,0.95),stop:1 rgba(0,206,201,0.85));
        border-radius: 5px;
    }
    QScrollArea {
        border: none;
        background: transparent;
    }
    QScrollArea#pageScroll {
        border: none;
        background: transparent;
    }
    QWidget#pageCanvas {
        background: transparent;
    }
    QFrame#tokenChip {
        background: rgba(255,255,255,0.05);
        border: 1px solid rgba(255,255,255,0.09);
        border-radius: 14px;
    }
    QLabel#tokenText {
        font-size: 12px;
        font-weight: 600;
    }
    QToolButton#tokenRemove {
        background: rgba(255,255,255,0.06);
        border: none;
        border-radius: 9px;
        color: #F0F4FF;
        min-width: 18px;
        max-width: 18px;
        min-height: 18px;
        max-height: 18px;
    }
    QToolButton#tokenRemove:hover {
        background: rgba(248,113,113,0.28);
    }
    QFrame#toastCard {
        background: rgba(16,22,35,0.96);
        border: 1px solid rgba(74,222,128,0.28);
        border-radius: 14px;
    }
    QLabel#toastText {
        color: #F0F4FF;
        font-size: 12px;
        font-weight: 600;
    }
    QMessageBox {
        background: #101623;
    }
    """


class ConsentDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ActiveTrace Lite 使用说明")
        self.setModal(True)
        self.resize(540, 320)
        self.setStyleSheet(build_stylesheet())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 24)
        layout.setSpacing(18)

        eyebrow = QLabel("仅限本人使用")
        eyebrow.setObjectName("eyebrowLabel")
        layout.addWidget(eyebrow)

        title = QLabel("个人效率数据仅保存在本地。")
        title.setObjectName("pageTitle")
        title.setWordWrap(True)
        layout.addWidget(title)

        intro = QLabel(
            "ActiveTrace Lite 会监控前台应用、汇总本地活跃时长，并在你自行安装浏览器扩展后接收网页域名。"
            "它不会记录按键、密码或任何隐藏浏览器数据。"
        )
        intro.setObjectName("mutedLabel")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.confirm_box = QCheckBox("我确认仅会在自己的设备上使用本应用。")
        self.confirm_box.stateChanged.connect(self._update_accept_state)
        layout.addWidget(self.confirm_box)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.accept_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.accept_button.setText("同意并继续")
        self.accept_button.setEnabled(False)
        self.accept_button.setObjectName("primaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addStretch(1)
        layout.addWidget(buttons)

    def _update_accept_state(self) -> None:
        self.accept_button.setEnabled(self.confirm_box.isChecked())


class DashboardWindow(QMainWindow):
    def __init__(
        self,
        settings: Dict[str, object],
        on_save_settings: Callable[[int, Dict[str, list]], None],
        on_export_markdown: Callable[[], str],
        on_export_html: Callable[[], str],
        on_toggle_monitoring: Callable[[], bool],
        on_delete_data: Callable[[], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._on_save_settings = on_save_settings
        self._on_export_markdown = on_export_markdown
        self._on_export_html = on_export_html
        self._on_toggle_monitoring = on_toggle_monitoring
        self._on_delete_data = on_delete_data
        self._last_saved_rules = dict(settings["classification_rules"])
        self._last_saved_retention = int(settings["retention_days"])
        self._settings_dirty = False
        self._force_settings_sync = True
        self._unlocked_achievements = set()
        self._achievement_items = []
        self._achievement_filter = "all"
        self._rule_editors = {}
        self._visual_rule_sync = False
        self._advanced_json_visible = False

        self.setWindowTitle("ActiveTrace Lite")
        self.resize(1440, 920)
        self.setMinimumSize(1024, 720)
        self.setStyleSheet(build_stylesheet())

        root = QWidget()
        root.setObjectName("rootWindow")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(18, 18, 18, 18)
        shell.setSpacing(18)

        shell.addWidget(self._build_sidebar(), 0)
        shell.addWidget(self._build_content_shell(), 1)

        self.toast = NotificationToast(root)

        self._set_retention_combo_value(self.quick_retention_combo, self._last_saved_retention)
        self._set_retention_combo_value(self.retention_combo, self._last_saved_retention)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        self.sidebar = sidebar
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(180)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 22, 18, 22)
        layout.setSpacing(12)

        brand_code = QLabel("ATL")
        brand_code.setObjectName("brandCode")
        brand_title = QLabel("ActiveTrace Lite")
        brand_title.setObjectName("brandTitle")
        brand_subtitle = QLabel("本地个人活跃度分析")
        brand_subtitle.setObjectName("mutedLabel")
        brand_subtitle.setWordWrap(True)
        layout.addWidget(brand_code)
        layout.addWidget(brand_title)
        layout.addWidget(brand_subtitle)
        layout.addSpacing(12)

        self.nav_buttons = []
        self.page_titles = {
            "dashboard": ("总览", "实时查看专注状态、应用使用和导出操作。"),
            "daily": ("今日", "查看今天的活跃曲线、评分区块和专注时段。"),
            "weekly": ("本周", "查看最近七天趋势、总时长和评分稳定性。"),
            "achievements": ("成就", "根据近期专注模式自动解锁里程碑。"),
            "settings": ("设置", "管理分类规则、保留周期和本地数据。"),
        }
        for index, (key, code, label) in enumerate(
            [
                ("dashboard", "总", "总览"),
                ("daily", "日", "今日"),
                ("weekly", "周", "本周"),
                ("achievements", "成", "成就"),
                ("settings", "设", "设置"),
            ]
        ):
            button = QPushButton("{0}\n{1}".format(code, label))
            button.setProperty("nav", True)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, page_index=index: self.switch_page(page_index))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(62)
            layout.addWidget(button)
            self.nav_buttons.append(button)

        layout.addStretch(1)
        privacy = QLabel("仅本地存储，不记录按键。浏览器域名需通过你自行安装的扩展提供。")
        privacy.setObjectName("mutedLabel")
        privacy.setWordWrap(True)
        layout.addWidget(privacy)
        return sidebar

    def _build_content_shell(self) -> QWidget:
        content = QWidget()
        content.setObjectName("contentShell")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        header = QWidget()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(10, 0, 10, 0)
        header_layout.setSpacing(4)
        self.page_title_label = QLabel("总览")
        self.page_title_label.setObjectName("pageTitle")
        self.page_subtitle_label = QLabel("")
        self.page_subtitle_label.setObjectName("pageSubtitle")
        self.page_subtitle_label.setWordWrap(True)
        header_layout.addWidget(self.page_title_label)
        header_layout.addWidget(self.page_subtitle_label)
        layout.addWidget(header)

        self.page_stack = QStackedWidget()
        self.page_stack.addWidget(self._build_scroll_page(self._build_dashboard_page()))
        self.page_stack.addWidget(self._build_scroll_page(self._build_daily_page()))
        self.page_stack.addWidget(self._build_scroll_page(self._build_weekly_page()))
        self.page_stack.addWidget(self._build_scroll_page(self._build_achievements_page()))
        self.page_stack.addWidget(self._build_scroll_page(self._build_settings_page()))
        layout.addWidget(self.page_stack, 1)

        self.switch_page(0)
        return content

    def _build_scroll_page(self, page: QWidget) -> QScrollArea:
        page.setObjectName("pageCanvas")
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setWidget(page)
        return scroll

    def _build_dashboard_page(self) -> QWidget:
        page = QWidget()
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        hero = QFrame()
        hero.setObjectName("glassCard")
        self.hero_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, hero)
        self.hero_layout.setContentsMargins(24, 24, 24, 24)
        self.hero_layout.setSpacing(20)

        left = QWidget()
        self.hero_active_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, left)
        self.hero_active_layout.setContentsMargins(0, 0, 0, 0)
        self.hero_active_layout.setSpacing(18)
        self.active_app_badge = AppBadgeWidget()
        self.hero_active_layout.addWidget(self.active_app_badge, 0, Qt.AlignmentFlag.AlignTop)

        active_text = QWidget()
        active_text_layout = QVBoxLayout(active_text)
        active_text_layout.setContentsMargins(0, 0, 0, 0)
        active_text_layout.setSpacing(6)
        hero_eyebrow = QLabel("当前活跃")
        hero_eyebrow.setObjectName("eyebrowLabel")
        self.window_title_label = MarqueeLabel()
        self.current_context_label = QLabel("等待首个采样")
        self.current_context_label.setObjectName("mutedLabel")
        self.current_context_label.setWordWrap(True)
        active_text_layout.addWidget(hero_eyebrow)
        active_text_layout.addWidget(self.window_title_label)
        active_text_layout.addWidget(self.current_context_label)
        self.hero_active_layout.addWidget(active_text, 1)
        self.hero_layout.addWidget(left, 2)

        self.total_time_metric = MetricCard("今日总时长")
        self.focus_streak_metric = MetricCard("最长专注")
        self.average_score_metric = MetricCard("平均评分")
        metric_column = QGridLayout()
        metric_column.setSpacing(12)
        metric_column.addWidget(self.total_time_metric, 0, 0)
        metric_column.addWidget(self.focus_streak_metric, 0, 1)
        metric_column.addWidget(self.average_score_metric, 1, 0, 1, 2)
        metric_holder = QWidget()
        metric_holder.setLayout(metric_column)
        self.hero_layout.addWidget(metric_holder, 2)

        right = QWidget()
        self.hero_status_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, right)
        self.hero_status_layout.setContentsMargins(0, 0, 0, 0)
        self.hero_status_layout.setSpacing(18)

        status_text = QWidget()
        self.hero_status_text_layout = QVBoxLayout(status_text)
        self.hero_status_text_layout.setContentsMargins(0, 0, 0, 0)
        self.hero_status_text_layout.setSpacing(12)

        status_header = QWidget()
        status_layout = QHBoxLayout(status_header)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(8)
        self.status_dot = StatusDot()
        self.status_text_label = QLabel("正在统计")
        self.status_text_label.setObjectName("rowTitle")
        status_layout.addWidget(self.status_dot)
        status_layout.addWidget(self.status_text_label)
        status_layout.addStretch(1)
        self.hero_status_text_layout.addWidget(status_header)

        self.status_detail_label = QLabel("浏览器伴侣与本地追踪已就绪。")
        self.status_detail_label.setObjectName("mutedLabel")
        self.status_detail_label.setWordWrap(True)
        self.status_detail_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.hero_status_text_layout.addWidget(self.status_detail_label)
        self.hero_score_reason_label = QLabel("活跃度解释会在采样后出现。")
        self.hero_score_reason_label.setObjectName("rowTitle")
        self.hero_score_reason_label.setWordWrap(True)
        self.hero_status_text_layout.addWidget(self.hero_score_reason_label)
        self.hero_status_text_layout.addStretch(1)
        self.hero_status_layout.addWidget(status_text, 1)

        ring_holder = QWidget()
        ring_layout = QVBoxLayout(ring_holder)
        ring_layout.setContentsMargins(0, 0, 0, 0)
        ring_layout.setSpacing(8)
        self.score_ring = ScoreRingWidget()
        ring_layout.addWidget(self.score_ring, 0, Qt.AlignmentFlag.AlignCenter)
        self.score_ring_caption = QLabel("当前活跃度")
        self.score_ring_caption.setObjectName("mutedLabel")
        self.score_ring_caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        ring_layout.addWidget(self.score_ring_caption)
        self.hero_status_layout.addWidget(ring_holder, 0, Qt.AlignmentFlag.AlignTop)
        self.hero_layout.addWidget(right, 1)

        layout.addWidget(hero)

        chart_card = make_card("活跃时间线", "可切换最近 7 天与今日曲线视图。")
        chart_layout = chart_card.layout()
        chart_header = QWidget()
        self.chart_header_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, chart_header)
        self.chart_header_layout.setContentsMargins(0, 0, 0, 0)
        self.chart_header_layout.setSpacing(10)
        self.daily_chart_button = QPushButton("最近 7 天")
        self.hourly_chart_button = QPushButton("今日曲线")
        for button in (self.daily_chart_button, self.hourly_chart_button):
            button.setProperty("chartTab", True)
            button.setCheckable(True)
        self.daily_chart_button.clicked.connect(lambda: self._switch_chart(0))
        self.hourly_chart_button.clicked.connect(lambda: self._switch_chart(1))
        self.chart_header_layout.addWidget(self.daily_chart_button)
        self.chart_header_layout.addWidget(self.hourly_chart_button)
        chart_layout.addWidget(chart_header)

        self.chart_stack = QStackedWidget()
        self.weekly_bar_chart = BarChartWidget()
        self.hourly_line_chart = LineChartWidget()
        self.chart_stack.addWidget(self.weekly_bar_chart)
        self.chart_stack.addWidget(self.hourly_line_chart)
        chart_layout.addWidget(self.chart_stack)
        self.peak_hour_hint = QLabel("采样更多后会显示高效时段。")
        self.peak_hour_hint.setObjectName("mutedLabel")
        chart_layout.addWidget(self.peak_hour_hint)
        layout.addWidget(chart_card)

        self.dashboard_bottom_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.dashboard_bottom_layout.setSpacing(16)

        apps_card = make_card("Top 5 活跃应用", "按当天累计使用时长排序，帮助你看清时间主要花在了哪些应用上。")
        apps_layout = apps_card.layout()
        self.apps_list_layout = QVBoxLayout()
        self.apps_list_layout.setSpacing(10)
        apps_layout.addLayout(self.apps_list_layout)
        self.dashboard_bottom_layout.addWidget(apps_card, 3)

        right_card = make_card("专注时段", "最近专注区块与成就预览。")
        right_layout = right_card.layout()
        self.sessions_layout = QVBoxLayout()
        self.sessions_layout.setSpacing(10)
        right_layout.addLayout(self.sessions_layout)
        achievement_header = QLabel("成就预览")
        achievement_header.setObjectName("sectionTitle")
        right_layout.addWidget(achievement_header)
        self.achievement_preview_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.achievement_preview_layout.setSpacing(10)
        right_layout.addLayout(self.achievement_preview_layout)
        self.dashboard_bottom_layout.addWidget(right_card, 2)
        layout.addLayout(self.dashboard_bottom_layout)

        actions_card = make_card("快捷操作", "导出报告、调整保留周期或暂停统计。")
        actions_layout = actions_card.layout()
        self.quick_actions_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.quick_actions_layout.setSpacing(12)
        self.export_md_button = QPushButton("导出 Markdown")
        self.export_md_button.setObjectName("primaryButton")
        self.export_html_button = QPushButton("导出 HTML")
        self.pause_button = QPushButton("暂停统计")
        self.quick_retention_combo = self._build_retention_combo()
        self.quick_retention_combo.currentIndexChanged.connect(self.apply_quick_retention)
        retention_label = QLabel("保留周期")
        retention_label.setObjectName("mutedLabel")
        self.quick_actions_layout.addWidget(self.export_md_button)
        self.quick_actions_layout.addWidget(self.export_html_button)
        self.quick_actions_layout.addWidget(retention_label)
        self.quick_actions_layout.addWidget(self.quick_retention_combo)
        self.quick_actions_layout.addStretch(1)
        self.quick_actions_layout.addWidget(self.pause_button)
        self.export_md_button.clicked.connect(self.export_markdown)
        self.export_html_button.clicked.connect(self.export_html)
        self.pause_button.clicked.connect(self.toggle_monitoring)
        actions_layout.addLayout(self.quick_actions_layout)
        layout.addWidget(actions_card)
        layout.addStretch(1)

        self._switch_chart(0)
        return page

    def _build_daily_page(self) -> QWidget:
        page = QWidget()
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        self.daily_metrics_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.daily_metrics_layout.setSpacing(16)
        self.daily_total_metric = MetricCard("今日累计时长")
        self.daily_switch_metric = MetricCard("主力应用累计时长")
        self.daily_longest_metric = MetricCard("最长连续专注")
        self.daily_metrics_layout.addWidget(self.daily_total_metric)
        self.daily_metrics_layout.addWidget(self.daily_switch_metric)
        self.daily_metrics_layout.addWidget(self.daily_longest_metric)
        layout.addLayout(self.daily_metrics_layout)

        hourly_card = make_card("今日时段曲线", "按全天 24 个时段展示今天的活跃量变化。")
        hourly_card.layout().addWidget(self._wrap_scrollable_chart(self._create_daily_hourly_chart()))
        layout.addWidget(hourly_card)

        self.daily_summary_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.daily_summary_layout.setSpacing(16)

        breakdown_card = make_card("活跃度拆解", "当前评分由覆盖率、连续专注和窗口切换共同决定。")
        self.score_breakdown_layout = QVBoxLayout()
        self.score_breakdown_layout.setSpacing(10)
        breakdown_card.layout().addLayout(self.score_breakdown_layout)
        self.daily_summary_layout.addWidget(breakdown_card, 2)

        score_card = make_card("最近评分区块", "最近 10 分钟活跃评分。")
        self.score_chip_layout = QVBoxLayout()
        self.score_chip_layout.setSpacing(10)
        score_card.layout().addLayout(self.score_chip_layout)
        self.daily_summary_layout.addWidget(score_card, 2)

        sessions_card = make_card("最近专注区块", "展示今天最近 3 次专注时段。")
        self.daily_session_layout = QVBoxLayout()
        self.daily_session_layout.setSpacing(10)
        sessions_card.layout().addLayout(self.daily_session_layout)
        self.daily_summary_layout.addWidget(sessions_card, 3)

        layout.addLayout(self.daily_summary_layout)
        layout.addStretch(1)
        return page

    def _create_daily_hourly_chart(self) -> QWidget:
        self.daily_hourly_chart = LineChartWidget()
        self.daily_peak_hint = QLabel("暂无高效时段。")
        self.daily_peak_hint.setObjectName("mutedLabel")
        wrapper = QWidget()
        wrapper_layout = QVBoxLayout(wrapper)
        wrapper_layout.setContentsMargins(0, 0, 0, 0)
        wrapper_layout.setSpacing(10)
        wrapper_layout.addWidget(self.daily_hourly_chart)
        wrapper_layout.addWidget(self.daily_peak_hint)
        return wrapper

    def _build_weekly_page(self) -> QWidget:
        page = QWidget()
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        self.week_metrics_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.week_metrics_layout.setSpacing(16)
        self.week_total_metric = MetricCard("近 7 天总时长")
        self.week_avg_metric = MetricCard("日均评分")
        self.week_best_day_metric = MetricCard("最佳一天")
        self.week_metrics_layout.addWidget(self.week_total_metric)
        self.week_metrics_layout.addWidget(self.week_avg_metric)
        self.week_metrics_layout.addWidget(self.week_best_day_metric)
        layout.addLayout(self.week_metrics_layout)

        chart_card = make_card("七日趋势", "展示最近七天的活跃记录总量。")
        self.weekly_summary_chart = BarChartWidget()
        chart_card.layout().addWidget(self.weekly_summary_chart)
        layout.addWidget(chart_card)

        breakdown_card = make_card("每日明细", "按天查看时长与评分。")
        self.week_row_layout = QVBoxLayout()
        self.week_row_layout.setSpacing(10)
        breakdown_card.layout().addLayout(self.week_row_layout)
        layout.addWidget(breakdown_card)
        layout.addStretch(1)
        return page

    def _build_achievements_page(self) -> QWidget:
        page = QWidget()
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        hero = make_card("进度亮点", "成就会根据近期专注与稳定性自动解锁。")
        hero_layout = hero.layout()
        self.achievement_metrics_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.achievement_metrics_layout.setSpacing(16)
        self.achievement_count_metric = MetricCard("已解锁")
        self.achievement_score_metric = MetricCard("平均评分")
        self.achievement_hours_metric = MetricCard("本周记录")
        self.achievement_metrics_layout.addWidget(self.achievement_count_metric)
        self.achievement_metrics_layout.addWidget(self.achievement_score_metric)
        self.achievement_metrics_layout.addWidget(self.achievement_hours_metric)
        hero_layout.addLayout(self.achievement_metrics_layout)
        self.next_achievement_title_label = QLabel("下一枚成就将在有进度后显示。")
        self.next_achievement_title_label.setObjectName("rowTitle")
        self.next_achievement_detail_label = QLabel("优先显示最接近解锁的目标。")
        self.next_achievement_detail_label.setObjectName("mutedLabel")
        self.next_achievement_detail_label.setWordWrap(True)
        hero_layout.addWidget(self.next_achievement_title_label)
        hero_layout.addWidget(self.next_achievement_detail_label)
        layout.addWidget(hero)

        cards_card = make_card("成就墙", "未解锁目标会保留，方便继续冲刺。")
        self.achievement_filter_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.achievement_filter_layout.setSpacing(10)
        self.achievement_filter_buttons = {}
        for key, label in (("all", "全部"), ("unlocked", "已解锁"), ("near", "即将解锁")):
            button = QPushButton(label)
            button.setProperty("chartTab", True)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, current=key: self._set_achievement_filter(current))
            self.achievement_filter_layout.addWidget(button)
            self.achievement_filter_buttons[key] = button
        self.achievement_filter_layout.addStretch(1)
        cards_card.layout().addLayout(self.achievement_filter_layout)
        self.achievement_grid = QGridLayout()
        self.achievement_grid.setSpacing(12)
        cards_card.layout().addLayout(self.achievement_grid)
        layout.addWidget(cards_card)
        layout.addStretch(1)
        self._set_achievement_filter("all")
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        summary_card = make_card("设置总览", "快速查看当前状态、保留策略和规则规模。")
        self.settings_summary_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.settings_summary_layout.setSpacing(16)
        self.settings_status_metric = MetricCard("当前状态")
        self.settings_retention_metric = MetricCard("保留时长")
        self.settings_rules_metric = MetricCard("规则规模")
        self.settings_summary_layout.addWidget(self.settings_status_metric)
        self.settings_summary_layout.addWidget(self.settings_retention_metric)
        self.settings_summary_layout.addWidget(self.settings_rules_metric)
        summary_card.layout().addLayout(self.settings_summary_layout)

        retention_card = make_card("数据保留周期", "常用策略做成可选卡片，超期记录会自动清理。")
        retention_layout = retention_card.layout()
        self.retention_button_group = QButtonGroup(self)
        self.retention_button_group.setExclusive(True)
        self.retention_option_buttons = {}
        presets_grid = QGridLayout()
        presets_grid.setHorizontalSpacing(12)
        presets_grid.setVerticalSpacing(12)
        retention_presets = [
            (7, "短期调试", "适合快速试用"),
            (30, "标准 30 天", "推荐默认值"),
            (90, "季度回顾", "保留近一季"),
            (180, "半年视角", "更长趋势分析"),
            (365, "全年记录", "适合年度复盘"),
        ]
        for index, (days, title, desc) in enumerate(retention_presets):
            button = QPushButton("{0} 天\n{1}".format(days, title))
            button.setProperty("settingChoice", True)
            button.setCheckable(True)
            button.setToolTip(desc)
            button.clicked.connect(lambda checked=False, current=days: self._handle_retention_preset(current))
            self.retention_button_group.addButton(button)
            self.retention_option_buttons[days] = button
            presets_grid.addWidget(button, index // 3, index % 3)
        retention_layout.addLayout(presets_grid)

        retention_more_row = QHBoxLayout()
        retention_more_row.setContentsMargins(0, 0, 0, 0)
        retention_more_row.setSpacing(10)
        more_label = QLabel("更多选项")
        more_label.setObjectName("mutedLabel")
        self.retention_combo = self._build_retention_combo()
        self.retention_combo.currentIndexChanged.connect(self._handle_retention_combo_changed)
        retention_more_row.addWidget(more_label)
        retention_more_row.addWidget(self.retention_combo, 0)
        retention_more_row.addStretch(1)
        retention_layout.addLayout(retention_more_row)

        rules_card = make_card("网站分类规则", "按分类维护匹配关键词。点击右上角可删除单个标签。")
        self.rule_editors_layout = QVBoxLayout()
        self.rule_editors_layout.setSpacing(12)
        rules_card.layout().addLayout(self.rule_editors_layout)

        tester_card = make_card("规则测试器", "输入域名，立即预览当前可视化规则会将它归到哪一类。")
        tester_layout = tester_card.layout()
        self.rule_tester_input_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.rule_tester_input_layout.setContentsMargins(0, 0, 0, 0)
        self.rule_tester_input_layout.setSpacing(10)
        self.rule_tester_input = QLineEdit()
        self.rule_tester_input.setPlaceholderText("例如 jira.company.com 或 github.com")
        self.rule_tester_input.textChanged.connect(lambda _text: self._run_rule_tester())
        self.rule_tester_run_button = QPushButton("测试")
        self.rule_tester_run_button.setObjectName("secondaryButton")
        self.rule_tester_run_button.clicked.connect(self._run_rule_tester)
        self.rule_tester_input_layout.addWidget(self.rule_tester_input, 1)
        self.rule_tester_input_layout.addWidget(self.rule_tester_run_button)
        tester_layout.addLayout(self.rule_tester_input_layout)

        self.rule_tester_result_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.rule_tester_result_layout.setSpacing(12)
        self.rule_tester_category_metric = MetricCard("分类结果")
        self.rule_tester_match_metric = MetricCard("命中关键词")
        self.rule_tester_state_metric = MetricCard("测试状态")
        self.rule_tester_result_layout.addWidget(self.rule_tester_category_metric)
        self.rule_tester_result_layout.addWidget(self.rule_tester_match_metric)
        self.rule_tester_result_layout.addWidget(self.rule_tester_state_metric)
        tester_layout.addLayout(self.rule_tester_result_layout)
        self.rule_tester_detail_label = QLabel("规则测试器会直接读取当前面板里的分类关键词。")
        self.rule_tester_detail_label.setObjectName("mutedLabel")
        self.rule_tester_detail_label.setWordWrap(True)
        tester_layout.addWidget(self.rule_tester_detail_label)

        advanced_card = make_card("高级 JSON", "需要更复杂的规则结构时，可在这里手动编辑并应用。")
        advanced_layout = advanced_card.layout()
        self.advanced_actions_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.advanced_actions_layout.setContentsMargins(0, 0, 0, 0)
        self.advanced_actions_layout.setSpacing(10)
        self.toggle_advanced_button = QPushButton("展开高级模式")
        self.toggle_advanced_button.setObjectName("secondaryButton")
        self.toggle_advanced_button.clicked.connect(self._toggle_advanced_json)
        self.apply_json_button = QPushButton("应用 JSON 到面板")
        self.apply_json_button.setObjectName("secondaryButton")
        self.apply_json_button.clicked.connect(self._apply_json_to_visual)
        self.refresh_json_button = QPushButton("从面板刷新 JSON")
        self.refresh_json_button.setObjectName("secondaryButton")
        self.refresh_json_button.clicked.connect(lambda: self._refresh_rules_json_preview(force=True))
        self.advanced_actions_layout.addWidget(self.toggle_advanced_button)
        self.advanced_actions_layout.addWidget(self.apply_json_button)
        self.advanced_actions_layout.addWidget(self.refresh_json_button)
        self.advanced_actions_layout.addStretch(1)
        advanced_layout.addLayout(self.advanced_actions_layout)

        self.rules_edit = QPlainTextEdit()
        self.rules_edit.setPlaceholderText('{"工作": ["jira"], "学习": ["github.com"]}')
        self.rules_edit.setMinimumHeight(220)
        self.rules_edit.hide()
        advanced_layout.addWidget(self.rules_edit)

        settings_card = make_card("操作", "保存当前配置，或删除本地数据重新开始。")
        self.settings_button_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.settings_button_layout.setSpacing(12)
        self.save_button = QPushButton("保存设置")
        self.save_button.setObjectName("primaryButton")
        self.delete_button = QPushButton("删除全部数据")
        self.delete_button.setObjectName("dangerButton")
        self.save_button.clicked.connect(self.save_settings_from_editor)
        self.delete_button.clicked.connect(self.delete_data)
        self.settings_button_layout.addWidget(self.save_button)
        self.settings_button_layout.addWidget(self.delete_button)
        self.settings_button_layout.addStretch(1)
        settings_card.layout().addLayout(self.settings_button_layout)

        notice = make_card("隐私说明", "本应用仅面向本人自我追踪。")
        notice.layout().addWidget(
            QLabel(
                "前台应用名称、窗口标题以及可选浏览器域名都会保存在本地 SQLite 中。"
                "本应用不会记录按键内容，浏览器上下文也只接受你自行安装的扩展提供的数据。"
            )
        )
        notice.layout().itemAt(notice.layout().count() - 1).widget().setObjectName("mutedLabel")
        notice.layout().itemAt(notice.layout().count() - 1).widget().setWordWrap(True)
        layout.addWidget(summary_card)
        layout.addWidget(retention_card)
        layout.addWidget(rules_card)
        layout.addWidget(tester_card)
        layout.addWidget(advanced_card)
        layout.addWidget(settings_card)
        layout.addWidget(notice)
        layout.addStretch(1)

        self._set_selected_retention_days(self._last_saved_retention)
        self._rebuild_rule_editors(self._last_saved_rules)
        self._refresh_rules_json_preview(force=True)
        self._run_rule_tester()
        return page

    def _build_retention_combo(self) -> QComboBox:
        combo = QComboBox()
        for value in (7, 30, 90, 180, 365):
            combo.addItem("{0} 天".format(value), value)
        return combo

    def _set_retention_combo_value(self, combo: QComboBox, retention_days: int) -> None:
        index = combo.findData(retention_days)
        if index < 0:
            combo.addItem("{0} 天".format(retention_days), retention_days)
            index = combo.findData(retention_days)
        combo.blockSignals(True)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)

    def _set_selected_retention_days(self, retention_days: int) -> None:
        self._set_retention_combo_value(self.retention_combo, retention_days)
        for value, button in self.retention_option_buttons.items():
            button.blockSignals(True)
            button.setChecked(value == retention_days)
            button.blockSignals(False)

    def _handle_retention_preset(self, retention_days: int) -> None:
        self._set_selected_retention_days(retention_days)
        self._mark_settings_dirty()

    def _handle_retention_combo_changed(self) -> None:
        retention_days = self._selected_retention_days(self.retention_combo)
        for value, button in self.retention_option_buttons.items():
            button.blockSignals(True)
            button.setChecked(value == retention_days)
            button.blockSignals(False)
        self._mark_settings_dirty()

    def _sorted_rule_categories(self, rules: Dict[str, List[str]]) -> List[str]:
        preferred = ["工作", "学习", "娱乐"]
        ordered = list(preferred)
        for category in sorted(rules):
            if category not in ordered:
                ordered.append(category)
        return ordered

    def _rebuild_rule_editors(self, rules: Dict[str, List[str]]) -> None:
        self._visual_rule_sync = True
        self._rule_editors = {}
        clear_layout(self.rule_editors_layout)
        ordered_categories = self._sorted_rule_categories(rules)
        for category in ordered_categories:
            editor = RuleCategoryEditor(
                category=category,
                accent=category_accent(category),
                on_changed=self._handle_visual_rule_changed,
            )
            editor.set_patterns(rules.get(category, []))
            self._rule_editors[category] = editor
            self.rule_editors_layout.addWidget(editor)
        self.rule_editors_layout.addStretch(1)
        self._visual_rule_sync = False

    def _collect_visual_rules(self) -> Dict[str, List[str]]:
        result = {}
        for category in self._sorted_rule_categories(self._rule_editors):
            editor = self._rule_editors[category]
            patterns = editor.get_patterns()
            if patterns:
                result[category] = patterns
        return result

    def _handle_visual_rule_changed(self) -> None:
        if self._visual_rule_sync:
            return
        self._mark_settings_dirty()
        self._refresh_rules_json_preview(force=True)
        self._run_rule_tester()

    def _refresh_rules_json_preview(self, force: bool = False) -> None:
        rules = self._collect_visual_rules()
        payload = rules_to_pretty_json(rules)
        if not force and self._advanced_json_visible:
            return
        self.rules_edit.blockSignals(True)
        self.rules_edit.setPlainText(payload)
        self.rules_edit.blockSignals(False)

    def _toggle_advanced_json(self) -> None:
        self._advanced_json_visible = not self._advanced_json_visible
        self.rules_edit.setVisible(self._advanced_json_visible)
        self.toggle_advanced_button.setText("收起高级模式" if self._advanced_json_visible else "展开高级模式")
        if self._advanced_json_visible:
            self._refresh_rules_json_preview(force=True)

    def _apply_json_to_visual(self) -> None:
        try:
            rules = json.loads(self.rules_edit.toPlainText())
            if not isinstance(rules, dict):
                raise ValueError("规则 JSON 必须是一个对象。")
            normalized = {}
            for category, patterns in rules.items():
                if not isinstance(category, str) or not isinstance(patterns, list):
                    raise ValueError("每个分类都必须映射到一个字符串列表。")
                normalized[category] = [str(value) for value in patterns if str(value).strip()]
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "JSON 无效", str(exc))
            return
        self._rebuild_rule_editors(normalized)
        self._refresh_rules_json_preview(force=True)
        self._mark_settings_dirty()
        self._run_rule_tester()

    def _find_rule_match(self, domain: str, rules: Dict[str, List[str]]) -> Tuple[str, Optional[str]]:
        normalized_domain = (domain or "").strip().lower()
        if not normalized_domain:
            return "--", None
        category = classify_domain(normalized_domain, rules)
        if category in (None, "未分类"):
            return "未分类", None
        for current_category in self._sorted_rule_categories(rules):
            for pattern in rules.get(current_category, []):
                candidate = str(pattern).strip().lower()
                if candidate and candidate in normalized_domain:
                    return current_category, pattern
        return category, None

    def _run_rule_tester(self) -> None:
        if not hasattr(self, "rule_tester_input"):
            return
        domain = self.rule_tester_input.text().strip()
        if not domain:
            self.rule_tester_category_metric.set_value("--")
            self.rule_tester_match_metric.set_value("--")
            self.rule_tester_state_metric.set_value("等待输入")
            self.rule_tester_detail_label.setText("规则测试器会直接读取当前面板里的分类关键词。")
            return
        rules = self._collect_visual_rules()
        category, matched_pattern = self._find_rule_match(domain, rules)
        self.rule_tester_category_metric.set_value(category)
        self.rule_tester_match_metric.set_value(matched_pattern or "未命中")
        state = "已命中" if matched_pattern else "默认结果"
        self.rule_tester_state_metric.set_value(state)
        if matched_pattern:
            self.rule_tester_detail_label.setText(
                "域名 {0} 已命中“{1}”分类中的关键词 {2}。".format(domain, category, matched_pattern)
            )
        else:
            self.rule_tester_detail_label.setText(
                "域名 {0} 当前不会命中任何关键词，将显示为“{1}”。".format(domain, category)
            )

    def _wrap_scrollable_chart(self, widget: QWidget) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(widget)
        return scroll

    def _switch_chart(self, index: int) -> None:
        self.chart_stack.setCurrentIndex(index)
        self.daily_chart_button.setChecked(index == 0)
        self.hourly_chart_button.setChecked(index == 1)

    def switch_page(self, index: int) -> None:
        self.page_stack.setCurrentIndex(index)
        for button_index, button in enumerate(self.nav_buttons):
            button.setChecked(button_index == index)
        key = ["dashboard", "daily", "weekly", "achievements", "settings"][index]
        title, subtitle = self.page_titles[key]
        self.page_title_label.setText(title)
        self.page_subtitle_label.setText(subtitle)

    def _mark_settings_dirty(self) -> None:
        self._settings_dirty = True

    def _selected_retention_days(self, combo: QComboBox) -> int:
        value = combo.currentData()
        return int(value if value is not None else 30)

    def apply_quick_retention(self) -> None:
        retention_days = self._selected_retention_days(self.quick_retention_combo)
        self._set_selected_retention_days(retention_days)
        self._force_settings_sync = True
        self._on_save_settings(retention_days, dict(self._last_saved_rules))

    def save_settings_from_editor(self) -> None:
        try:
            retention_days = self._selected_retention_days(self.retention_combo)
            normalized = self._collect_visual_rules()
            self._force_settings_sync = True
            self._on_save_settings(retention_days, normalized)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "设置无效", str(exc))
            return
        QMessageBox.information(self, "已保存", "偏好设置已更新。")

    def toggle_monitoring(self) -> None:
        self._on_toggle_monitoring()

    def export_markdown(self) -> None:
        path = self._on_export_markdown()
        QMessageBox.information(self, "已导出报告", path)

    def export_html(self) -> None:
        path = self._on_export_html()
        QMessageBox.information(self, "已导出报告", path)

    def delete_data(self) -> None:
        result = QMessageBox.question(
            self,
            "删除数据",
            "确认删除本地保存的全部活跃度数据吗？",
        )
        if result != QMessageBox.StandardButton.Yes:
            return
        self._on_delete_data()
        QMessageBox.information(self, "已删除", "本地活跃度数据已全部删除。")

    def update_dashboard(self, payload: dict) -> None:
        today_summary = payload["today_summary"]
        latest_sample = payload["latest_sample"] or {}
        monitoring_enabled = payload["monitoring_enabled"]
        score_breakdown = payload["score_breakdown"]

        self.active_app_badge.set_app_name(latest_sample.get("app_name", "-"))
        self.window_title_label.setMarqueeText(latest_sample.get("window_title", "等待活动"))
        context_parts = []
        if latest_sample.get("domain"):
            context_parts.append(latest_sample["domain"])
        if latest_sample.get("category"):
            context_parts.append(latest_sample["category"])
        if latest_sample.get("sampled_at"):
            context_parts.append("最近 {0}".format(latest_sample["sampled_at"][-8:]))
        self.current_context_label.setText("  |  ".join(context_parts) if context_parts else "暂无活动记录")

        status_text = {
            "active": "正在统计",
            "paused": "已暂停统计",
            "error": "统计已降级",
        }.get(payload["status"], "正在统计")
        self.status_text_label.setText(status_text)
        self.status_dot.set_status(payload["status"])
        if payload["bridge_error"]:
            self.status_detail_label.setText("浏览器桥接已降级")
            self.status_detail_label.setToolTip(payload["bridge_error"])
        elif monitoring_enabled:
            self.status_detail_label.setText("本地采样与扩展桥接正常")
            self.status_detail_label.setToolTip("")
        else:
            self.status_detail_label.setText("统计已暂停")
            self.status_detail_label.setToolTip("")
        self.hero_score_reason_label.setText(score_breakdown["headline"])
        self.hero_score_reason_label.setToolTip(score_breakdown.get("detail", ""))

        self.score_ring.set_score(payload["current_score"])
        self.total_time_metric.set_value(format_duration(today_summary["total_seconds"]) if today_summary["total_seconds"] else "00分 00秒")
        self.focus_streak_metric.set_value(compact_duration(payload["longest_session_seconds"]) if payload["longest_session_seconds"] else "--")
        self.average_score_metric.set_value("{0}/100".format(payload["average_score"]))

        self.weekly_bar_chart.set_series(payload["weekly_series"])
        self.hourly_line_chart.set_series(payload["hourly_series"])
        self.peak_hour_hint.setText(payload["peak_hour_label"] or "采样更多后会显示高效时段。")

        self._populate_app_rankings(payload["app_rankings"])
        self._populate_sessions(self.sessions_layout, payload["recent_sessions"], "暂无专注时段。")
        self._populate_achievement_preview(payload["achievements"])

        self.pause_button.setText("暂停统计" if monitoring_enabled else "恢复统计")

        today_total_seconds = int(today_summary.get("total_seconds", 0))
        sample_count = int(payload.get("today_sample_count", 0))
        primary_app = payload["app_rankings"][0] if payload["app_rankings"] else None
        longest_session = today_summary["longest_sessions"][0] if today_summary["longest_sessions"] else None

        self.daily_total_metric.set_value(format_duration(today_total_seconds) if today_total_seconds else "00分 00秒")
        if sample_count:
            self.daily_total_metric.set_detail("已记录 {0} 条前台样本".format(sample_count))
        else:
            self.daily_total_metric.set_detail("今天还没有前台样本。")

        primary_app_seconds = int(primary_app.get("seconds", 0)) if primary_app else 0
        self.daily_switch_metric.set_value(format_duration(primary_app_seconds) if primary_app_seconds else "--")
        if primary_app:
            primary_name = display_app_name_with_process(primary_app["app_name"])
            primary_context = primary_app.get("context") or "最近窗口暂无标题"
            self.daily_switch_metric.set_detail(primary_name, primary_context)
        else:
            self.daily_switch_metric.set_detail("暂无主力应用")

        self.daily_longest_metric.set_value(
            compact_duration(payload["longest_session_seconds"]) if payload["longest_session_seconds"] else "--"
        )
        if longest_session:
            self.daily_longest_metric.set_detail(
                "{0} - {1} · {2}".format(
                    longest_session["start"].strftime("%H:%M"),
                    longest_session["end"].strftime("%H:%M"),
                    display_app_name_with_process(longest_session["app_name"]),
                )
            )
        else:
            self.daily_longest_metric.set_detail("暂无连续专注记录")
        self.daily_hourly_chart.set_series(payload["hourly_series"])
        self.daily_peak_hint.setText(payload["peak_hour_label"] or "暂无高效时段。")
        self._populate_score_breakdown(score_breakdown)
        self._populate_score_chips(today_summary["score_series"])
        self._populate_sessions(self.daily_session_layout, payload["recent_sessions"], "暂无专注时段。")

        self.week_total_metric.set_value(format_duration(payload["weekly_total_seconds"]) if payload["weekly_total_seconds"] else "00分 00秒")
        weekly_average = 0
        if payload["weekly_series"]:
            weekly_average = round(sum(item["score"] for item in payload["weekly_series"]) / float(len(payload["weekly_series"])))
        self.week_avg_metric.set_value("{0}/100".format(int(weekly_average)))
        best_day = max(payload["weekly_series"], key=lambda item: item["seconds"], default=None)
        self.week_best_day_metric.set_value(best_day["label"] if best_day and best_day["seconds"] else "--")
        self.weekly_summary_chart.set_series(payload["weekly_series"])
        self._populate_week_rows(payload["weekly_series"])

        unlocked_count = sum(1 for item in payload["achievements"] if item["unlocked"])
        self.achievement_count_metric.set_value("{0}/{1}".format(unlocked_count, len(payload["achievements"])))
        self.achievement_score_metric.set_value("{0}/100".format(payload["average_score"]))
        self.achievement_hours_metric.set_value(format_duration(payload["weekly_total_seconds"]) if payload["weekly_total_seconds"] else "00分 00秒")
        self._achievement_items = list(payload["achievements"])
        self._refresh_achievement_sections()

        settings = payload["settings"]
        total_rules = sum(len(patterns) for patterns in settings["classification_rules"].values())
        self.settings_status_metric.set_value(status_text)
        self.settings_retention_metric.set_value("{0} 天".format(settings["retention_days"]))
        self.settings_rules_metric.set_value("{0} 条".format(total_rules))

        self._sync_settings_from_payload(settings)
        self._show_new_achievement_toast(payload["achievements"])

    def _populate_app_rankings(self, rankings: List[dict]) -> None:
        clear_layout(self.apps_list_layout)
        if not rankings:
            empty = QLabel("暂无已记录应用。")
            empty.setObjectName("mutedLabel")
            self.apps_list_layout.addWidget(empty)
            return
        sorted_rankings = sorted(rankings, key=lambda item: int(item.get("seconds", 0)), reverse=True)
        max_seconds = max(item["seconds"] for item in sorted_rankings)
        for index, item in enumerate(sorted_rankings):
            row = AppUsageRow()
            row.set_data(item, max_seconds=max_seconds, hot=index == 0)
            self.apps_list_layout.addWidget(row)
        self.apps_list_layout.addStretch(1)

    def _populate_sessions(self, layout, sessions: List[dict], empty_text: str) -> None:
        clear_layout(layout)
        if not sessions:
            label = QLabel(empty_text)
            label.setObjectName("mutedLabel")
            layout.addWidget(label)
            return
        for item in sessions:
            row = SessionRow()
            row.set_data(item)
            layout.addWidget(row)
        layout.addStretch(1)

    def _populate_achievement_preview(self, achievements: List[dict]) -> None:
        clear_layout(self.achievement_preview_layout)
        if not achievements:
            label = QLabel("暂无成就数据。")
            label.setObjectName("mutedLabel")
            self.achievement_preview_layout.addWidget(label)
            return
        for item in achievements[:3]:
            card = AchievementCard()
            card.set_data(item)
            self.achievement_preview_layout.addWidget(card)

    def _populate_score_breakdown(self, breakdown: dict) -> None:
        clear_layout(self.score_breakdown_layout)
        headline = QLabel(breakdown.get("headline", "暂无活跃度评分。"))
        headline.setObjectName("rowTitle")
        headline.setWordWrap(True)
        detail = QLabel(breakdown.get("detail", ""))
        detail.setObjectName("mutedLabel")
        detail.setWordWrap(True)
        self.score_breakdown_layout.addWidget(headline)
        self.score_breakdown_layout.addWidget(detail)
        factors = breakdown.get("factors", [])
        if not factors:
            empty = QLabel("至少需要一个完整区块才会显示拆解。")
            empty.setObjectName("mutedLabel")
            self.score_breakdown_layout.addWidget(empty)
            return
        for item in factors:
            row = InsightProgressRow()
            row.set_data(item)
            self.score_breakdown_layout.addWidget(row)
        self.score_breakdown_layout.addStretch(1)

    def _populate_score_chips(self, score_series: List[dict]) -> None:
        clear_layout(self.score_chip_layout)
        if not score_series:
            label = QLabel("暂无评分区块。")
            label.setObjectName("mutedLabel")
            self.score_chip_layout.addWidget(label)
            return
        for entry in score_series[-6:]:
            chip = QFrame()
            chip.setObjectName("listCard")
            chip_layout = QHBoxLayout(chip)
            chip_layout.setContentsMargins(16, 12, 16, 12)
            chip_layout.setSpacing(12)
            time_label = QLabel(entry["bucket_start"].strftime("%H:%M"))
            time_label.setObjectName("rowTitle")
            score_label = QLabel("评分 {0}".format(entry["score"]))
            score_label.setObjectName("rowValue")
            meta_label = QLabel("切换 {0} 次".format(entry["switches"]))
            meta_label.setObjectName("mutedLabel")
            chip_layout.addWidget(time_label)
            chip_layout.addStretch(1)
            chip_layout.addWidget(meta_label)
            chip_layout.addWidget(score_label)
            self.score_chip_layout.addWidget(chip)
        self.score_chip_layout.addStretch(1)

    def _populate_week_rows(self, weekly_series: List[dict]) -> None:
        clear_layout(self.week_row_layout)
        if not weekly_series:
            label = QLabel("暂无周数据。")
            label.setObjectName("mutedLabel")
            self.week_row_layout.addWidget(label)
            return
        for item in weekly_series:
            row = DaySummaryRow()
            row.set_data(item)
            self.week_row_layout.addWidget(row)
        self.week_row_layout.addStretch(1)

    def _populate_achievement_grid(self, achievements: List[dict]) -> None:
        clear_layout(self.achievement_grid)
        if not achievements:
            label = QLabel("暂无成就配置。")
            label.setObjectName("mutedLabel")
            self.achievement_grid.addWidget(label, 0, 0)
            return
        for index, item in enumerate(achievements):
            card = AchievementCard()
            card.set_data(item)
            self.achievement_grid.addWidget(card, index // 2, index % 2)

    def _set_achievement_filter(self, filter_key: str) -> None:
        self._achievement_filter = filter_key
        for key, button in self.achievement_filter_buttons.items():
            button.blockSignals(True)
            button.setChecked(key == filter_key)
            button.blockSignals(False)
        self._refresh_achievement_sections()

    def _visible_achievements(self) -> List[dict]:
        if self._achievement_filter == "unlocked":
            return [item for item in self._achievement_items if item["unlocked"]]
        if self._achievement_filter == "near":
            near = [item for item in self._achievement_items if (not item["unlocked"]) and item.get("progress_ratio", 0.0) >= 0.66]
            if near:
                return near
            return [item for item in self._achievement_items if not item["unlocked"]][:8]
        return list(self._achievement_items)

    def _refresh_achievement_sections(self) -> None:
        visible = self._visible_achievements()
        self._populate_achievement_grid(visible)
        locked = [item for item in self._achievement_items if not item["unlocked"]]
        if locked:
            next_item = max(locked, key=lambda item: item.get("progress_ratio", 0.0))
            self.next_achievement_title_label.setText(
                "下一枚：{0}（{1}）".format(next_item["title"], next_item.get("group", ""))
            )
            self.next_achievement_detail_label.setText(
                "{0} · 当前进度 {1}".format(next_item["description"], next_item.get("progress_text", "--"))
            )
        else:
            self.next_achievement_title_label.setText("本轮成就已全部解锁。")
            self.next_achievement_detail_label.setText("继续记录后可再扩展更高阶目标。")

    def _sync_settings_from_payload(self, settings: dict) -> None:
        self._last_saved_rules = dict(settings["classification_rules"])
        self._last_saved_retention = int(settings["retention_days"])

        if self._force_settings_sync or not self._settings_dirty:
            self._set_selected_retention_days(self._last_saved_retention)
            self._set_retention_combo_value(self.quick_retention_combo, self._last_saved_retention)
            self._rebuild_rule_editors(self._last_saved_rules)
            self._refresh_rules_json_preview(force=True)
            self._settings_dirty = False
            self._force_settings_sync = False
        self._run_rule_tester()

    def _show_new_achievement_toast(self, achievements: List[dict]) -> None:
        unlocked = {item["title"] for item in achievements if item["unlocked"]}
        new_titles = sorted(unlocked - self._unlocked_achievements)
        self._unlocked_achievements = unlocked
        if not new_titles:
            return
        self.toast.show_message("成就解锁：{0}".format(new_titles[0]), self.centralWidget().rect())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_responsive_layouts()
        if self.toast.isVisible():
            self.toast.show_message(self.toast.label.text(), self.centralWidget().rect())

    def _update_responsive_layouts(self) -> None:
        content_width = self.page_stack.width() if hasattr(self, "page_stack") else self.width()
        hero_medium = content_width < 1420
        medium = content_width < 1260
        narrow = content_width < 1120
        compact = content_width < 960

        if hasattr(self, "sidebar"):
            self.sidebar.setFixedWidth(156 if compact else 168 if medium else 180)

        if hasattr(self, "hero_layout"):
            self.hero_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if hero_medium else QBoxLayout.Direction.LeftToRight
            )
            self.score_ring.set_diameter(100 if compact else 116 if hero_medium else 136)

        if hasattr(self, "hero_active_layout"):
            self.hero_active_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
            )

        if hasattr(self, "hero_status_layout"):
            self.hero_status_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
            )

        if hasattr(self, "chart_header_layout"):
            self.chart_header_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
            )
            self.chart_header_layout.setAlignment(
                Qt.AlignmentFlag.AlignLeft if compact else Qt.AlignmentFlag.AlignRight
            )

        for attr in ("dashboard_bottom_layout", "daily_summary_layout"):
            layout = getattr(self, attr, None)
            if layout is not None:
                layout.setDirection(
                    QBoxLayout.Direction.TopToBottom if medium else QBoxLayout.Direction.LeftToRight
                )

        for attr in (
            "daily_metrics_layout",
            "week_metrics_layout",
            "achievement_metrics_layout",
            "achievement_filter_layout",
            "settings_summary_layout",
            "rule_tester_input_layout",
            "rule_tester_result_layout",
            "advanced_actions_layout",
            "settings_button_layout",
        ):
            layout = getattr(self, attr, None)
            if layout is not None:
                layout.setDirection(
                    QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
                )

        if hasattr(self, "quick_actions_layout"):
            self.quick_actions_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
            )

        if hasattr(self, "achievement_preview_layout"):
            self.achievement_preview_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
            )
