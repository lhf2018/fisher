from __future__ import annotations

import json
import sys
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtCore import QPointF
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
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
from .config import rules_to_pretty_json

BACKGROUND = "#08090E"
CARD = "rgba(255,255,255,0.045)"
CARD_BORDER = "rgba(255,255,255,0.075)"
TEXT_PRIMARY = "#ECEEF6"
TEXT_SECONDARY = "#8B90A3"
ACCENT_PRIMARY = "#7C6CF6"
ACCENT_SECONDARY = "#2DD4BF"
SUCCESS = "#34D399"
WARNING = "#F5A524"
ERROR = "#F16A6A"


def build_app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(4, 4, 60, 60)
    gradient.setColorAt(0.0, QColor(ACCENT_PRIMARY))
    gradient.setColorAt(1.0, QColor(ACCENT_SECONDARY))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(QRectF(3, 3, 58, 58), 16, 16)
    font = QFont()
    font.setPixelSize(30)
    font.setWeight(QFont.Weight.Bold)
    painter.setFont(font)
    painter.setPen(QColor("#0A0B11"))
    painter.drawText(QRectF(3, 3, 58, 58), Qt.AlignmentFlag.AlignCenter, "A")
    painter.end()
    return QIcon(pixmap)


class AuroraRoot(QWidget):
    """Root canvas that paints the ambient background gradients."""

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())

        base = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        base.setColorAt(0.0, QColor("#0B0C13"))
        base.setColorAt(0.55, QColor("#08090F"))
        base.setColorAt(1.0, QColor("#07080C"))
        painter.fillRect(rect, base)

        primary_glow = QRadialGradient(
            QPointF(rect.width() * 0.16, -rect.height() * 0.08), rect.width() * 0.72
        )
        primary_glow.setColorAt(0.0, QColor(124, 108, 246, 34))
        primary_glow.setColorAt(0.45, QColor(124, 108, 246, 12))
        primary_glow.setColorAt(1.0, QColor(124, 108, 246, 0))
        painter.fillRect(rect, primary_glow)

        secondary_glow = QRadialGradient(
            QPointF(rect.width() * 0.95, rect.height() * 1.05), rect.width() * 0.62
        )
        secondary_glow.setColorAt(0.0, QColor(45, 212, 191, 22))
        secondary_glow.setColorAt(0.5, QColor(45, 212, 191, 7))
        secondary_glow.setColorAt(1.0, QColor(45, 212, 191, 0))
        painter.fillRect(rect, secondary_glow)


class GlassFrame(QFrame):
    """Rounded surface with a soft gradient fill and hairline border."""

    def __init__(
        self,
        parent=None,
        radius: float = 20.0,
        tint: Optional[str] = None,
        intensity: float = 1.0,
    ) -> None:
        super().__init__(parent)
        self._radius = float(radius)
        self._tint = QColor(tint) if tint else None
        self._intensity = float(intensity)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)

        fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        fill.setColorAt(0.0, QColor(255, 255, 255, int(20 * self._intensity)))
        fill.setColorAt(0.5, QColor(255, 255, 255, int(12 * self._intensity)))
        fill.setColorAt(1.0, QColor(255, 255, 255, int(7 * self._intensity)))
        painter.fillPath(path, fill)

        if self._tint is not None:
            tint = QLinearGradient(rect.topLeft(), rect.bottomRight())
            top = QColor(self._tint)
            top.setAlpha(int(48 * self._intensity))
            middle = QColor(self._tint)
            middle.setAlpha(int(16 * self._intensity))
            bottom = QColor(self._tint)
            bottom.setAlpha(int(7 * self._intensity))
            tint.setColorAt(0.0, top)
            tint.setColorAt(0.55, middle)
            tint.setColorAt(1.0, bottom)
            painter.fillPath(path, tint)

        border = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        border.setColorAt(0.0, QColor(255, 255, 255, 54))
        border.setColorAt(0.4, QColor(255, 255, 255, 20))
        border.setColorAt(1.0, QColor(255, 255, 255, 9))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(border), 1.0))
        painter.drawPath(path)


class LogoMark(QWidget):
    """Small gradient app mark used in the sidebar header."""

    def __init__(self, size: int = 34, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._radius = size * 0.32

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor("#8B7CFF"))
        gradient.setColorAt(1.0, QColor("#2DD4BF"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, self._radius, self._radius)

        font = QFont(self.font())
        font.setPixelSize(int(self.width() * 0.48))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor("#0A0B11"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "A")


def apply_dark_title_bar(widget) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(widget.winId())
        enabled = ctypes.c_int(1)
        for attribute in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attribute),
                ctypes.byref(enabled),
                ctypes.sizeof(enabled),
            )
            if result == 0:
                break
    except Exception:  # noqa: BLE001
        return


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
    card = GlassFrame(radius=20)
    card.setObjectName("glassCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(14)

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
        "工作": "#7C6CF6",
        "学习": "#2DD4BF",
        "娱乐": "#F16A6A",
        "未分类": "#6B7280",
    }
    return accents.get(category, "#34D399")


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
        thickness = max(8.0, min(12.0, self.width() * 0.078))
        inset = thickness / 2.0 + 5.0
        rect = QRectF(inset, inset, self.width() - inset * 2, self.height() - inset * 2)

        painter.setPen(QPen(QColor(255, 255, 255, 18), thickness))
        painter.drawArc(rect, 0, 360 * 16)

        span_angle = int(-360 * 16 * (self._score / 100.0))
        color = self._score_color()

        halo = QColor(color)
        halo.setAlpha(58)
        halo_pen = QPen(halo, thickness + 9)
        halo_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(halo_pen)
        if span_angle:
            painter.drawArc(rect, 90 * 16, span_angle)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(ACCENT_PRIMARY))
        gradient.setColorAt(1.0, color)
        pen = QPen(gradient, thickness)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        if span_angle:
            painter.drawArc(rect, 90 * 16, span_angle)

        value_font = QFont(self.font())
        value_font.setPointSize(max(18, int(self.width() * 0.155)))
        value_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(value_font)
        painter.setPen(QColor(TEXT_PRIMARY))
        value_rect = QRectF(rect.left(), rect.top(), rect.width(), rect.height())
        painter.drawText(value_rect, Qt.AlignmentFlag.AlignCenter, str(int(round(self._score))))


class BarChartWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._series = []
        self._reveal = 1.0
        self._animation = QPropertyAnimation(self, b"reveal", self)
        self._animation.setDuration(500)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMinimumHeight(210)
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
        chart = self.rect().adjusted(24, 36, -24, -46)
        painter.setPen(QPen(QColor(255, 255, 255, 13), 1))
        for step in range(4):
            y = chart.bottom() - (step / 3.0) * chart.height()
            painter.drawLine(chart.left(), int(y), chart.right(), int(y))

        if not self._series:
            painter.setPen(QColor(TEXT_SECONDARY))
            painter.drawText(chart, Qt.AlignmentFlag.AlignCenter, "暂无周数据")
            return

        max_seconds = max(max(item["seconds"], 1) for item in self._series)
        slot = chart.width() / float(len(self._series))
        bar_width = min(58.0, slot * 0.58)

        for index, item in enumerate(self._series):
            x = chart.left() + (index * slot) + (slot - bar_width) / 2.0
            normalized = item["seconds"] / float(max_seconds)
            has_value = item["seconds"] > 0
            height = max(10.0, normalized * chart.height() * self._reveal) if has_value else 4.0
            y = chart.bottom() - height

            if has_value:
                gradient = QLinearGradient(x, y, x, chart.bottom())
                gradient.setColorAt(0.0, QColor(148, 134, 255, 255))
                gradient.setColorAt(0.55, QColor(124, 108, 246, 205))
                gradient.setColorAt(1.0, QColor(45, 212, 191, 120))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(gradient)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 30))
            radius = min(10.0, bar_width / 2.0)
            painter.drawRoundedRect(QRectF(x, y, bar_width, height), radius, radius)

            label_font = QFont(self.font())
            label_font.setPointSizeF(8.4)
            painter.setFont(label_font)
            if has_value:
                painter.setPen(QColor(TEXT_PRIMARY))
                value_rect = QRectF(x - 12, y - 24, bar_width + 24, 18)
                painter.drawText(
                    value_rect,
                    Qt.AlignmentFlag.AlignCenter,
                    compact_duration(item["seconds"]),
                )

            painter.setPen(QColor(TEXT_SECONDARY))
            label_rect = QRectF(x - 12, chart.bottom() + 9, bar_width + 24, 18)
            painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, item["label"])


class LineChartWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._series = []
        self._reveal = 1.0
        self._animation = QPropertyAnimation(self, b"reveal", self)
        self._animation.setDuration(520)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMinimumHeight(210)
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
        chart = self.rect().adjusted(24, 36, -24, -60)
        grid_pen = QPen(QColor(255, 255, 255, 12), 1)
        grid_pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(grid_pen)
        for step in range(5):
            y = chart.bottom() - (step / 4.0) * chart.height()
            painter.drawLine(chart.left(), int(y), chart.right(), int(y))

        if not self._series:
            painter.setPen(QColor(TEXT_SECONDARY))
            painter.drawText(chart, Qt.AlignmentFlag.AlignCenter, "暂无今日曲线数据")
            return

        max_seconds = max(max(item["seconds"], 1) for item in self._series)
        points = []
        slot = chart.width() / float(max(1, len(self._series) - 1))
        for index, item in enumerate(self._series):
            x = chart.left() + (index * slot)
            y = chart.bottom() - ((item["seconds"] / float(max_seconds)) * chart.height() * self._reveal)
            points.append((x, y, item))

        def build_smooth_path(pts):
            smooth = QPainterPath()
            smooth.moveTo(pts[0][0], pts[0][1])
            for i in range(len(pts) - 1):
                p0 = pts[max(0, i - 1)]
                p1 = pts[i]
                p2 = pts[i + 1]
                p3 = pts[min(len(pts) - 1, i + 2)]
                smooth.cubicTo(
                    p1[0] + (p2[0] - p0[0]) / 6.0,
                    p1[1] + (p2[1] - p0[1]) / 6.0,
                    p2[0] - (p3[0] - p1[0]) / 6.0,
                    p2[1] - (p3[1] - p1[1]) / 6.0,
                    p2[0],
                    p2[1],
                )
            return smooth

        path = build_smooth_path(points)
        area = QPainterPath(path)
        area.lineTo(points[-1][0], chart.bottom())
        area.lineTo(points[0][0], chart.bottom())
        area.closeSubpath()

        fill = QLinearGradient(chart.left(), chart.top(), chart.left(), chart.bottom())
        fill.setColorAt(0.0, QColor(45, 212, 191, 96))
        fill.setColorAt(0.55, QColor(124, 108, 246, 34))
        fill.setColorAt(1.0, QColor(124, 108, 246, 0))
        painter.fillPath(area, fill)

        line_pen = QPen(QColor(ACCENT_SECONDARY), 2.4)
        line_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        line_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(line_pen)
        painter.drawPath(path)

        peak = max(points, key=lambda item: item[2]["seconds"])
        if peak[2]["seconds"] > 0:
            guide_pen = QPen(QColor(255, 255, 255, 26), 1)
            guide_pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(guide_pen)
            painter.drawLine(int(peak[0]), chart.top(), int(peak[0]), chart.bottom())

        small_font = QFont(self.font())
        small_font.setPointSizeF(8.4)
        painter.setFont(small_font)
        for index, (x, y, item) in enumerate(points):
            if index % 3 == 0 or index == len(points) - 1:
                painter.setPen(QColor(TEXT_SECONDARY))
                painter.drawText(
                    QRectF(x - 24, chart.bottom() + 13, 48, 20),
                    Qt.AlignmentFlag.AlignCenter,
                    item["label"][:2],
                )

        for x, y, item in points:
            if item is peak[2]:
                halo = QColor(45, 212, 191)
                halo.setAlpha(46)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(halo)
                painter.drawEllipse(QRectF(x - 10, y - 10, 20, 20))
                painter.setBrush(QColor(ACCENT_SECONDARY))
                painter.drawEllipse(QRectF(x - 4.5, y - 4.5, 9, 9))
                painter.setBrush(QColor(255, 255, 255))
                painter.drawEllipse(QRectF(x - 1.8, y - 1.8, 3.6, 3.6))

        if peak[2]["seconds"] > 0:
            value_font = QFont(self.font())
            value_font.setPointSizeF(9.0)
            value_font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(value_font)
            painter.setPen(QColor(TEXT_PRIMARY))
            label_top = peak[1] - 28
            if label_top < chart.top() + 2:
                label_top = peak[1] + 14
            peak_label_rect = QRectF(peak[0] - 50, label_top, 100, 18)
            painter.drawText(peak_label_rect, Qt.AlignmentFlag.AlignCenter, compact_duration(peak[2]["seconds"]))


class MetricCard(GlassFrame):
    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent, radius=16, intensity=0.72)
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
        badge_color = QColor(accent)
        badge_color.setAlpha(46)
        self.group_label.setStyleSheet(
            "QLabel#achievementGroup {{"
            "background: rgba({0},{1},{2},{3});"
            "border: 1px solid rgba({0},{1},{2},90);"
            "border-radius: 7px;"
            "padding: 3px 9px;"
            "color: #E9EBF3;"
            "}}".format(badge_color.red(), badge_color.green(), badge_color.blue(), badge_color.alpha())
        )
        self.progress_label.setText(item.get("progress_text", ""))
        self.progress.setValue(int(progress_ratio * 1000))
        self.progress.setStyleSheet(
            "QProgressBar {{"
            "background: rgba(255,255,255,0.055);"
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
            highlight = QColor(accent)
            highlight.setAlpha(120)
            style = (
                "QFrame#achievementCard {{"
                "background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
                "stop:0 rgba(255,255,255,0.065), stop:1 rgba(255,255,255,0.025));"
                "border: 1px solid rgba({0},{1},{2},{3});"
                "border-radius: 14px;"
                "}}".format(highlight.red(), highlight.green(), highlight.blue(), highlight.alpha())
            )
        else:
            style = (
                "QFrame#achievementCard {"
                "background: rgba(255,255,255,0.024);"
                "border: 1px solid rgba(255,255,255,0.06);"
                "border-radius: 14px;"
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
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        self.title_label = QLabel("--")
        self.title_label.setObjectName("rowTitle")
        self.score_label = QLabel("--")
        self.score_label.setObjectName("rowValue")
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.score_label)
        layout.addLayout(header)

        self.value_label = QLabel("--")
        self.value_label.setObjectName("mutedLabel")
        layout.addWidget(self.value_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        layout.addWidget(self.progress)

    def set_data(self, item: dict) -> None:
        score = int(item.get("score", 0))
        max_score = int(item.get("max_score", 0))
        self.title_label.setText(str(item.get("label", "--")))
        self.score_label.setText("{0}/{1} 分".format(score, max_score))
        self.value_label.setText(str(item.get("value", "--")))
        self.progress.setValue(int(float(item.get("progress_ratio", 0.0)) * 1000))


class RuleCategoryEditor(QFrame):
    def __init__(
        self,
        category: str,
        accent: str,
        on_changed: Callable[[], None],
        parent=None,
        placeholder: str = "输入域名关键词，例如 github.com",
    ) -> None:
        super().__init__(parent)
        self.category = category
        self.accent = accent
        self._on_changed = on_changed
        self._patterns = []

        self.setObjectName("ruleCard")
        self.setStyleSheet(
            "QFrame#ruleCard {{"
            "background: rgba(255,255,255,0.028);"
            "border: 1px solid rgba(255,255,255,0.065);"
            "border-left: 3px solid {0};"
            "border-radius: 14px;"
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
        self.input.setPlaceholderText(placeholder)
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
    QMainWindow {
        background: #07080C;
        color: #ECEEF6;
        font-family: "Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC";
        font-size: 13px;
    }
    QWidget#rootWindow {
        background: transparent;
    }
    QWidget#contentShell {
        background: transparent;
    }
    QLabel#brandTitle {
        color: #F4F5FA;
        font-size: 15px;
        font-weight: 600;
    }
    QLabel#navCaption {
        color: #5E6377;
        font-size: 10px;
        font-weight: 700;
        padding-left: 6px;
    }
    QPushButton[nav="true"] {
        background: transparent;
        border: 1px solid transparent;
        border-radius: 11px;
        padding: 0 14px;
        text-align: left;
        color: #868CA1;
        font-size: 13px;
        font-weight: 600;
    }
    QPushButton[nav="true"]:hover {
        background: rgba(255,255,255,0.045);
        color: #E8EAF2;
    }
    QPushButton[nav="true"]:checked {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(124,108,246,0.22), stop:1 rgba(45,212,191,0.08));
        border: 1px solid rgba(124,108,246,0.34);
        border-left: 2px solid rgba(140,126,255,0.95);
        color: #FFFFFF;
    }
    QLabel#pageTitle {
        color: #F7F8FC;
        font-size: 28px;
        font-weight: 600;
    }
    QLabel#pageSubtitle,
    QLabel#mutedLabel,
    QLabel#cardSubtitle {
        color: #868CA1;
        font-size: 12px;
    }
    QLabel#cardSubtitle {
        padding-top: 1px;
        padding-bottom: 2px;
    }
    QLabel#sectionTitle {
        color: #F2F3F9;
        font-size: 15px;
        font-weight: 600;
    }
    QLabel#eyebrowLabel {
        color: #6C7186;
        font-size: 10px;
        font-weight: 700;
    }
    QLabel#metricValue {
        color: #F6F7FC;
        font-size: 24px;
        font-weight: 600;
    }
    QLabel#heroValue {
        color: #F6F7FC;
        font-size: 40px;
        font-weight: 600;
    }
    QLabel#metricDetail {
        color: #7C8296;
        font-size: 11px;
    }
    QLabel#rowTitle {
        color: #E9EBF3;
        font-size: 13px;
        font-weight: 600;
    }
    QLabel#rowValue {
        color: #F2F3F9;
        font-size: 13px;
        font-weight: 600;
    }
    QLabel#achievementGroup {
        color: #FFFFFF;
        font-size: 10px;
        font-weight: 700;
    }
    QLabel#achievementProgressLabel {
        color: #868CA1;
        font-size: 11px;
    }
    QFrame#listCard {
        background: rgba(255,255,255,0.026);
        border: 1px solid rgba(255,255,255,0.05);
        border-radius: 14px;
    }
    QLabel#miniBadge {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(124,108,246,0.92), stop:1 rgba(45,212,191,0.82));
        color: #FFFFFF;
        border: 1px solid rgba(255,255,255,0.12);
        border-radius: 12px;
        font-size: 12px;
        font-weight: 700;
    }
    QLabel#hotBadge {
        color: #F5A524;
        font-size: 9px;
        font-weight: 700;
    }
    QPushButton {
        background: rgba(255,255,255,0.055);
        border: 1px solid rgba(255,255,255,0.09);
        border-radius: 11px;
        padding: 9px 16px;
        color: #ECEEF6;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton:hover {
        background: rgba(255,255,255,0.085);
        border: 1px solid rgba(255,255,255,0.14);
    }
    QPushButton:pressed {
        background: rgba(255,255,255,0.04);
    }
    QPushButton:disabled {
        color: #4E5364;
        background: rgba(255,255,255,0.02);
        border: 1px solid rgba(255,255,255,0.05);
    }
    QPushButton#primaryButton {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #7C6CF6, stop:1 #5E8BF7);
        border: 1px solid rgba(255,255,255,0.16);
        color: #FFFFFF;
    }
    QPushButton#primaryButton:hover {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #8B7CFF, stop:1 #6E97FF);
    }
    QPushButton#primaryButton:pressed {
        background: #6A5BE0;
    }
    QPushButton#dangerButton {
        background: rgba(241,106,106,0.10);
        border: 1px solid rgba(241,106,106,0.30);
        color: #FFB4B4;
    }
    QPushButton#dangerButton:hover {
        background: rgba(241,106,106,0.18);
        border: 1px solid rgba(241,106,106,0.44);
    }
    QPushButton#secondaryButton {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.08);
        padding: 7px 13px;
    }
    QPushButton[settingChoice="true"] {
        min-height: 40px;
        text-align: left;
        padding: 10px 16px;
        border-radius: 14px;
    }
    QPushButton[settingChoice="true"]:checked {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(124,108,246,0.26), stop:1 rgba(45,212,191,0.10));
        border: 1px solid rgba(124,108,246,0.42);
    }
    QPushButton[chartTab="true"] {
        min-width: 92px;
        padding: 6px 14px;
        border-radius: 9px;
        font-size: 11px;
        color: #868CA1;
    }
    QPushButton[chartTab="true"]:checked {
        background: rgba(124,108,246,0.18);
        border: 1px solid rgba(124,108,246,0.40);
        color: #FFFFFF;
    }
    QPlainTextEdit, QComboBox, QLineEdit {
        background: rgba(255,255,255,0.032);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 10px;
        color: #ECEEF6;
        font-size: 12px;
        selection-background-color: rgba(124,108,246,0.45);
        selection-color: #FFFFFF;
    }
    QLineEdit {
        padding: 8px 12px;
    }
    QPlainTextEdit {
        padding: 12px;
    }
    QComboBox {
        padding: 7px 12px;
        min-height: 18px;
    }
    QComboBox:hover, QLineEdit:hover, QPlainTextEdit:hover {
        border: 1px solid rgba(255,255,255,0.14);
    }
    QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus {
        border: 1px solid rgba(124,108,246,0.55);
        background: rgba(255,255,255,0.045);
    }
    QComboBox::drop-down {
        border: none;
        width: 24px;
    }
    QComboBox QAbstractItemView {
        background: #12141C;
        color: #ECEEF6;
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 10px;
        padding: 6px;
        selection-background-color: rgba(124,108,246,0.35);
        outline: none;
    }
    QProgressBar {
        background: rgba(255,255,255,0.055);
        border: none;
        border-radius: 4px;
    }
    QProgressBar::chunk {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C6CF6, stop:1 #2DD4BF);
        border-radius: 4px;
    }
    QScrollArea, QScrollArea#pageScroll {
        border: none;
        background: transparent;
    }
    QWidget#pageCanvas {
        background: transparent;
    }
    QScrollBar:vertical {
        background: transparent;
        width: 10px;
        margin: 2px;
    }
    QScrollBar::handle:vertical {
        background: rgba(255,255,255,0.12);
        border-radius: 4px;
        min-height: 36px;
    }
    QScrollBar::handle:vertical:hover {
        background: rgba(255,255,255,0.22);
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0;
        background: transparent;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: transparent;
    }
    QScrollBar:horizontal {
        background: transparent;
        height: 10px;
        margin: 2px;
    }
    QScrollBar::handle:horizontal {
        background: rgba(255,255,255,0.12);
        border-radius: 4px;
        min-width: 36px;
    }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
        width: 0;
        background: transparent;
    }
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
        background: transparent;
    }
    QFrame#tokenChip {
        background: rgba(255,255,255,0.045);
        border: 1px solid rgba(255,255,255,0.07);
        border-radius: 10px;
    }
    QLabel#tokenText {
        color: #C9CDDB;
        font-size: 11px;
        font-weight: 600;
    }
    QToolButton#tokenRemove {
        background: rgba(255,255,255,0.05);
        border: none;
        border-radius: 7px;
        color: #A2A7B8;
        min-width: 17px;
        max-width: 17px;
        min-height: 17px;
        max-height: 17px;
        font-size: 12px;
    }
    QToolButton#tokenRemove:hover {
        background: rgba(241,106,106,0.24);
        color: #FFB4B4;
    }
    QFrame#vDivider {
        background: rgba(255,255,255,0.08);
        border: none;
    }
    QFrame#toastCard {
        background: #14161F;
        border: 1px solid rgba(52,211,153,0.28);
        border-radius: 12px;
    }
    QLabel#toastText {
        color: #ECEEF6;
        font-size: 12px;
        font-weight: 600;
    }
    QToolTip {
        background: #14161F;
        color: #ECEEF6;
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 8px;
        padding: 6px 9px;
        font-size: 11px;
    }
    QDialog {
        background: #0A0B11;
    }
    QMessageBox {
        background: #101219;
    }
    QMessageBox QLabel {
        color: #ECEEF6;
        font-size: 13px;
    }
    QCheckBox {
        color: #C9CDDB;
        font-size: 12px;
        spacing: 8px;
    }
    """


class ConsentDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ActiveTrace Lite 使用说明")
        self.setModal(True)
        self.resize(540, 320)
        self.setStyleSheet(build_stylesheet())
        self.setWindowIcon(build_app_icon())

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
            "仅在你的设备上记录前台应用、窗口标题和浏览器域名，不上传任何数据，也不记录按键。"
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
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_button is not None:
            cancel_button.setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addStretch(1)
        layout.addWidget(buttons)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_dark_title_bar(self)

    def _update_accept_state(self) -> None:
        self.accept_button.setEnabled(self.confirm_box.isChecked())


class DashboardWindow(QMainWindow):
    def __init__(
        self,
        settings: Dict[str, object],
        on_save_settings: Callable[[Dict[str, object]], None],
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
        self._last_saved_exclusions = list(settings.get("excluded_patterns", []) or [])
        self._last_saved_idle = int(settings.get("idle_threshold_seconds", 120) or 0)
        self._bridge_token = str(settings.get("bridge_token", "") or "")
        self._settings_dirty = False
        self._force_settings_sync = True
        self._unlocked_achievements = set()
        self._achievement_items = []
        self._achievement_filter = "all"
        self._rule_editors = {}
        self._visual_rule_sync = False
        self._advanced_json_visible = False

        self.setWindowTitle("ActiveTrace Lite")
        self.setMinimumSize(1024, 720)
        available = None
        screen = QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
        target_width, target_height = 1440, 920
        if available is not None:
            target_width = min(target_width, max(1024, available.width() - 32))
            target_height = min(target_height, max(720, available.height() - 32))
        self.resize(target_width, target_height)
        if available is not None:
            frame = self.frameGeometry()
            frame.moveCenter(available.center())
            self.move(frame.topLeft())
        self.setStyleSheet(build_stylesheet())

        root = AuroraRoot()
        root.setObjectName("rootWindow")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(18, 18, 18, 18)
        shell.setSpacing(18)

        shell.addWidget(self._build_sidebar(), 0)
        shell.addWidget(self._build_content_shell(), 1)

        self.toast = NotificationToast(root)
        self.setWindowIcon(build_app_icon())
        self._dark_title_bar_applied = False

        self._set_retention_combo_value(self.quick_retention_combo, self._last_saved_retention)
        self._set_retention_combo_value(self.retention_combo, self._last_saved_retention)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._dark_title_bar_applied:
            self._dark_title_bar_applied = True
            apply_dark_title_bar(self)

    def _build_sidebar(self) -> QWidget:
        sidebar = GlassFrame(radius=22, intensity=1.1)
        self.sidebar = sidebar
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(180)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 22, 18, 22)
        layout.setSpacing(12)

        layout.addWidget(LogoMark(36))
        layout.addSpacing(10)
        brand_title = QLabel("ActiveTrace Lite")
        brand_title.setObjectName("brandTitle")
        layout.addWidget(brand_title)
        layout.addSpacing(22)

        self.nav_buttons = []
        self.page_titles = {
            "dashboard": "总览",
            "daily": "今日",
            "weekly": "本周",
            "achievements": "成就",
            "settings": "设置",
        }
        for index, label in enumerate(["总览", "今日", "本周", "成就", "设置"]):
            button = QPushButton(label)
            button.setProperty("nav", True)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, page_index=index: self.switch_page(page_index))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(44)
            layout.addWidget(button)
            self.nav_buttons.append(button)

        layout.addStretch(1)
        privacy = QLabel("仅本地存储")
        privacy.setObjectName("mutedLabel")
        layout.addWidget(privacy)
        return sidebar

    def _build_content_shell(self) -> QWidget:
        content = QWidget()
        content.setObjectName("contentShell")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(10, 0, 10, 0)
        header_layout.setSpacing(12)
        self.page_title_label = QLabel("总览")
        self.page_title_label.setObjectName("pageTitle")
        self.global_status_label = QLabel("统计中")
        self.global_status_label.setObjectName("mutedLabel")
        header_layout.addWidget(self.page_title_label)
        header_layout.addStretch(1)
        header_layout.addWidget(self.global_status_label)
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
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(16)

        self.dashboard_top_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.dashboard_top_layout.setSpacing(16)

        duration_card = GlassFrame(radius=22, tint=ACCENT_PRIMARY, intensity=0.9)
        duration_card.setObjectName("heroCard")
        duration_layout = QVBoxLayout(duration_card)
        duration_layout.setContentsMargins(30, 26, 30, 26)
        duration_layout.setSpacing(8)
        duration_eyebrow = QLabel("今日总时长")
        duration_eyebrow.setObjectName("eyebrowLabel")
        self.total_time_label = QLabel("00分 00秒")
        self.total_time_label.setObjectName("heroValue")
        self.total_time_detail = QLabel("暂无记录")
        self.total_time_detail.setObjectName("mutedLabel")
        duration_layout.addWidget(duration_eyebrow)
        duration_layout.addWidget(self.total_time_label)
        duration_layout.addStretch(1)
        duration_layout.addWidget(self.total_time_detail)
        self.dashboard_top_layout.addWidget(duration_card, 3)

        score_card = GlassFrame(radius=22, tint=ACCENT_SECONDARY, intensity=0.55)
        score_card.setObjectName("glassCard")
        score_layout = QHBoxLayout(score_card)
        score_layout.setContentsMargins(24, 22, 24, 22)
        score_layout.setSpacing(22)
        self.score_ring = ScoreRingWidget()
        score_layout.addWidget(self.score_ring, 0, Qt.AlignmentFlag.AlignVCenter)

        score_text = QWidget()
        score_text_layout = QVBoxLayout(score_text)
        score_text_layout.setContentsMargins(0, 0, 0, 0)
        score_text_layout.setSpacing(8)
        score_eyebrow = QLabel("最近评分")
        score_eyebrow.setObjectName("eyebrowLabel")
        self.score_average_label = QLabel("平均 --/100")
        self.score_average_label.setObjectName("metricValue")
        score_text_layout.addWidget(score_eyebrow)
        score_text_layout.addWidget(self.score_average_label)
        score_text_layout.addStretch(1)
        score_layout.addWidget(score_text, 1)
        self.dashboard_top_layout.addWidget(score_card, 2)

        layout.addLayout(self.dashboard_top_layout)

        chart_card = make_card("活跃时间线")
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
        self.chart_stack.setMaximumHeight(240)
        chart_layout.addWidget(self.chart_stack)
        self.peak_hour_hint = QLabel("—")
        self.peak_hour_hint.setObjectName("mutedLabel")
        chart_layout.addWidget(self.peak_hour_hint)
        layout.addWidget(chart_card)

        apps_card = make_card("Top 5 活跃应用")
        self.apps_list_layout = QVBoxLayout()
        self.apps_list_layout.setSpacing(10)
        apps_card.layout().addLayout(self.apps_list_layout)
        layout.addWidget(apps_card)

        actions_card = make_card("快捷操作")
        actions_row = QHBoxLayout()
        actions_row.setSpacing(12)
        self.export_md_button = QPushButton("导出 Markdown")
        self.export_md_button.setObjectName("primaryButton")
        self.export_html_button = QPushButton("导出 HTML")
        retention_label = QLabel("保留周期")
        retention_label.setObjectName("mutedLabel")
        self.quick_retention_combo = self._build_retention_combo()
        self.quick_retention_combo.currentIndexChanged.connect(self.apply_quick_retention)
        self.pause_button = QPushButton("暂停统计")
        self.pause_button.setObjectName("secondaryButton")
        self.pause_button.clicked.connect(self.toggle_monitoring)
        actions_row.addWidget(self.export_md_button)
        actions_row.addWidget(self.export_html_button)
        actions_row.addStretch(1)
        divider = QFrame()
        divider.setObjectName("vDivider")
        divider.setFixedSize(1, 22)
        actions_row.addWidget(divider)
        actions_row.addWidget(retention_label)
        actions_row.addWidget(self.quick_retention_combo)
        actions_row.addWidget(self.pause_button)
        actions_card.layout().addLayout(actions_row)
        layout.addWidget(actions_card)

        self.export_md_button.clicked.connect(self.export_markdown)
        self.export_html_button.clicked.connect(self.export_html)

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

        hourly_card = make_card("今日时段曲线")
        hourly_card.layout().addWidget(self._wrap_scrollable_chart(self._create_daily_hourly_chart()))
        layout.addWidget(hourly_card)

        self.daily_summary_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.daily_summary_layout.setSpacing(16)

        breakdown_card = make_card("最近 10 分钟评分")
        self.score_breakdown_layout = QVBoxLayout()
        self.score_breakdown_layout.setSpacing(12)
        breakdown_card.layout().addLayout(self.score_breakdown_layout)
        self.daily_summary_layout.addWidget(breakdown_card, 3)

        interruptions_card = make_card("干扰来源")
        self.interruptions_layout = QVBoxLayout()
        self.interruptions_layout.setSpacing(10)
        interruptions_card.layout().addLayout(self.interruptions_layout)

        interruptions_container = QWidget()
        container_layout = QVBoxLayout(interruptions_container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)
        container_layout.addWidget(interruptions_card)
        container_layout.addStretch(1)
        self.daily_summary_layout.addWidget(interruptions_container, 2)

        layout.addLayout(self.daily_summary_layout)
        layout.addStretch(1)
        return page

    def _create_daily_hourly_chart(self) -> QWidget:
        self.daily_hourly_chart = LineChartWidget()
        self.daily_peak_hint = QLabel("—")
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

        chart_card = make_card("七日趋势")
        self.weekly_summary_chart = BarChartWidget()
        chart_card.layout().addWidget(self.weekly_summary_chart)
        layout.addWidget(chart_card)

        breakdown_card = make_card("每日明细")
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

        hero = make_card("进度亮点")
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
        self.next_achievement_detail_label = QLabel("")
        self.next_achievement_detail_label.setObjectName("mutedLabel")
        self.next_achievement_detail_label.setWordWrap(True)
        hero_layout.addWidget(self.next_achievement_title_label)
        hero_layout.addWidget(self.next_achievement_detail_label)
        layout.addWidget(hero)

        cards_card = make_card("成就墙")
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

        retention_card = make_card("数据保留周期")
        retention_layout = retention_card.layout()
        self.retention_button_group = QButtonGroup(self)
        self.retention_button_group.setExclusive(True)
        self.retention_option_buttons = {}
        presets_grid = QGridLayout()
        presets_grid.setHorizontalSpacing(12)
        presets_grid.setVerticalSpacing(12)
        for index, days in enumerate((7, 30, 90, 180, 365)):
            button = QPushButton("{0} 天".format(days))
            button.setProperty("settingChoice", True)
            button.setCheckable(True)
            button.setFixedHeight(56)
            button.clicked.connect(lambda checked=False, current=days: self._handle_retention_preset(current))
            self.retention_button_group.addButton(button)
            self.retention_option_buttons[days] = button
            presets_grid.addWidget(button, index // 3, index % 3)
        retention_layout.addLayout(presets_grid)

        retention_more_row = QHBoxLayout()
        retention_more_row.setContentsMargins(0, 0, 0, 0)
        retention_more_row.setSpacing(10)
        self.retention_combo = self._build_retention_combo()
        self.retention_combo.currentIndexChanged.connect(self._handle_retention_combo_changed)
        retention_more_row.addWidget(self.retention_combo, 0)
        retention_more_row.addStretch(1)
        retention_layout.addLayout(retention_more_row)

        rules_card = make_card("分类规则")
        self.rule_editors_layout = QVBoxLayout()
        self.rule_editors_layout.setSpacing(12)
        rules_card.layout().addLayout(self.rule_editors_layout)

        tester_card = make_card("规则测试器")
        tester_layout = tester_card.layout()
        self.rule_tester_input_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.rule_tester_input_layout.setContentsMargins(0, 0, 0, 0)
        self.rule_tester_input_layout.setSpacing(10)
        self.rule_tester_input = QLineEdit()
        self.rule_tester_input.setPlaceholderText("例如 jira.company.com 或 code.exe")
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
        self.rule_tester_detail_label = QLabel("")
        self.rule_tester_detail_label.setObjectName("mutedLabel")
        self.rule_tester_detail_label.setWordWrap(True)
        tester_layout.addWidget(self.rule_tester_detail_label)

        advanced_card = make_card("高级 JSON")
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

        collect_card = make_card("采集与连接")
        collect_layout = QVBoxLayout()
        collect_layout.setSpacing(12)

        idle_row = QHBoxLayout()
        idle_row.setSpacing(12)
        idle_label = QLabel("空闲判定")
        idle_label.setObjectName("rowTitle")
        self.idle_combo = QComboBox()
        for seconds, label in ((60, "1 分钟"), (120, "2 分钟"), (300, "5 分钟"), (0, "不检测")):
            self.idle_combo.addItem(label, seconds)
        self.idle_combo.currentIndexChanged.connect(self._mark_settings_dirty)
        idle_row.addWidget(idle_label)
        idle_row.addStretch(1)
        idle_row.addWidget(self.idle_combo)
        collect_layout.addLayout(idle_row)

        bridge_row = QHBoxLayout()
        bridge_row.setSpacing(12)
        bridge_label = QLabel("浏览器扩展")
        bridge_label.setObjectName("rowTitle")
        self.bridge_status_label = QLabel("未连接")
        self.bridge_status_label.setObjectName("mutedLabel")
        self.bridge_token_edit = QLineEdit()
        self.bridge_token_edit.setReadOnly(True)
        self.bridge_token_edit.setPlaceholderText("配对口令")
        self.copy_token_button = QPushButton("复制口令")
        self.copy_token_button.setObjectName("secondaryButton")
        self.copy_token_button.clicked.connect(self.copy_bridge_token)
        bridge_row.addWidget(bridge_label)
        bridge_row.addWidget(self.bridge_status_label)
        bridge_row.addWidget(self.bridge_token_edit, 1)
        bridge_row.addWidget(self.copy_token_button)
        collect_layout.addLayout(bridge_row)
        collect_card.layout().addLayout(collect_layout)

        exclusions_card = make_card("排除名单")
        self.exclusion_editor = RuleCategoryEditor(
            category="不记录",
            accent=ERROR,
            on_changed=self._handle_exclusion_changed,
            placeholder="输入应用、标题或域名，例如 1password.exe",
        )
        self.exclusion_editor.set_patterns(self._last_saved_exclusions)
        exclusions_card.layout().addWidget(self.exclusion_editor)

        settings_card = make_card("操作")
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

        layout.addWidget(collect_card)
        layout.addWidget(retention_card)
        layout.addWidget(rules_card)
        layout.addWidget(exclusions_card)
        layout.addWidget(tester_card)
        layout.addWidget(advanced_card)
        layout.addWidget(settings_card)
        layout.addStretch(1)

        self._set_selected_retention_days(self._last_saved_retention)
        self._set_idle_threshold(self._last_saved_idle)
        self._rebuild_rule_editors(self._last_saved_rules)
        self._refresh_rules_json_preview(force=True)
        self._run_rule_tester()
        return page

    def _handle_exclusion_changed(self) -> None:
        if self._visual_rule_sync:
            return
        self._mark_settings_dirty()

    def _collect_exclusions(self) -> List[str]:
        return self.exclusion_editor.get_patterns()

    def _selected_idle_threshold(self) -> int:
        value = self.idle_combo.currentData()
        return int(value if value is not None else 120)

    def _set_idle_threshold(self, seconds: int) -> None:
        index = self.idle_combo.findData(int(seconds))
        if index < 0:
            index = self.idle_combo.findData(120)
        self.idle_combo.blockSignals(True)
        self.idle_combo.setCurrentIndex(max(0, index))
        self.idle_combo.blockSignals(False)

    def copy_bridge_token(self) -> None:
        QApplication.clipboard().setText(self.bridge_token_edit.text())
        self.bridge_status_label.setText("口令已复制")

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
                placeholder="域名、进程名或标题关键词，例如 code.exe",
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

    def _find_rule_match(self, value: str, rules: Dict[str, List[str]]) -> Tuple[str, Optional[str]]:
        normalized_value = (value or "").strip().lower()
        if not normalized_value:
            return "--", None
        for current_category in self._sorted_rule_categories(rules):
            for pattern in rules.get(current_category, []):
                candidate = str(pattern).strip().lower()
                if candidate and candidate in normalized_value:
                    return current_category, pattern
        return "未分类", None

    def _run_rule_tester(self) -> None:
        if not hasattr(self, "rule_tester_input"):
            return
        value = self.rule_tester_input.text().strip()
        if not value:
            self.rule_tester_category_metric.set_value("--")
            self.rule_tester_match_metric.set_value("--")
            self.rule_tester_state_metric.set_value("等待输入")
            self.rule_tester_detail_label.setText("")
            return
        rules = self._collect_visual_rules()
        category, matched_pattern = self._find_rule_match(value, rules)
        self.rule_tester_category_metric.set_value(category)
        self.rule_tester_match_metric.set_value(matched_pattern or "未命中")
        state = "已命中" if matched_pattern else "默认结果"
        self.rule_tester_state_metric.set_value(state)
        if matched_pattern:
            self.rule_tester_detail_label.setText("命中“{0}” · {1}".format(category, matched_pattern))
        else:
            self.rule_tester_detail_label.setText("未命中，归为“{0}”".format(category))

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
        self.page_title_label.setText(self.page_titles[key])

    def _mark_settings_dirty(self) -> None:
        self._settings_dirty = True

    def _selected_retention_days(self, combo: QComboBox) -> int:
        value = combo.currentData()
        return int(value if value is not None else 30)

    def _current_preferences(self) -> Dict[str, object]:
        return {
            "retention_days": self._selected_retention_days(self.retention_combo),
            "classification_rules": self._collect_visual_rules(),
            "excluded_patterns": self._collect_exclusions(),
            "idle_threshold_seconds": self._selected_idle_threshold(),
        }

    def apply_quick_retention(self) -> None:
        retention_days = self._selected_retention_days(self.quick_retention_combo)
        self._set_selected_retention_days(retention_days)
        prefs = self._current_preferences()
        prefs["retention_days"] = retention_days
        self._force_settings_sync = True
        self._on_save_settings(prefs)

    def save_settings_from_editor(self) -> None:
        try:
            prefs = self._current_preferences()
            self._force_settings_sync = True
            self._on_save_settings(prefs)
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
        monitoring_enabled = payload["monitoring_enabled"]
        score_breakdown = payload["score_breakdown"]

        status_text = {
            "active": "正在统计",
            "paused": "已暂停统计",
            "error": "统计已降级",
            "idle": "空闲",
            "locked": "已锁屏",
        }.get(payload["status"], "正在统计")
        self.global_status_label.setText(status_text)

        self.score_ring.set_score(payload["current_score"])
        self.total_time_label.setText(
            format_duration(today_summary["total_seconds"]) if today_summary["total_seconds"] else "00分 00秒"
        )
        self.score_average_label.setText("平均 {0}/100".format(payload["average_score"]))

        self.weekly_bar_chart.set_series(payload["weekly_series"])
        self.hourly_line_chart.set_series(payload["hourly_series"])
        self.peak_hour_hint.setText(payload["peak_hour_label"] or "—")

        self._populate_app_rankings(payload["app_rankings"])

        self.pause_button.setText("暂停统计" if monitoring_enabled else "恢复统计")

        today_total_seconds = int(today_summary.get("total_seconds", 0))
        sample_count = int(payload.get("today_sample_count", 0))
        if sample_count:
            self.total_time_detail.setText("{0} 个样本".format(sample_count))
        else:
            self.total_time_detail.setText("暂无记录")
        primary_app = payload["app_rankings"][0] if payload["app_rankings"] else None
        longest_session = today_summary["longest_sessions"][0] if today_summary["longest_sessions"] else None

        self.daily_total_metric.set_value(format_duration(today_total_seconds) if today_total_seconds else "00分 00秒")
        if sample_count:
            self.daily_total_metric.set_detail("{0} 个样本".format(sample_count))
        else:
            self.daily_total_metric.set_detail("暂无记录")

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
        self.daily_peak_hint.setText(payload["peak_hour_label"] or "—")
        self._populate_score_breakdown(score_breakdown)
        self._populate_interruptions(payload.get("interruptions", []))
        self._update_bridge_status(payload.get("extension_last_event_at"))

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

        self._sync_settings_from_payload(payload["settings"])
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

    def _populate_interruptions(self, items: List[dict]) -> None:
        clear_layout(self.interruptions_layout)
        if not items:
            empty = QLabel("暂无中断记录。")
            empty.setObjectName("mutedLabel")
            self.interruptions_layout.addWidget(empty)
            return
        for item in items:
            row = QFrame()
            row.setObjectName("listCard")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 10, 14, 10)
            row_layout.setSpacing(10)
            app_name = str(item.get("app_name", ""))
            name = display_app_name(app_name) if item.get("name") in (None, "", app_name) else item["name"]
            name_label = QLabel(name)
            name_label.setObjectName("rowTitle")
            meta_label = QLabel(
                "{0} 次 · 影响 {1}".format(
                    int(item.get("count", 0)),
                    compact_duration(int(item.get("focused_seconds", 0))),
                )
            )
            meta_label.setObjectName("mutedLabel")
            row_layout.addWidget(name_label, 1)
            row_layout.addWidget(meta_label)
            if item.get("context"):
                row.setToolTip(str(item["context"]))
            self.interruptions_layout.addWidget(row)
        self.interruptions_layout.addStretch(1)

    def _update_bridge_status(self, last_event: Optional[datetime]) -> None:
        if last_event is None:
            self.bridge_status_label.setText("未连接")
            return
        age_seconds = (datetime.now() - last_event).total_seconds()
        if age_seconds <= 300:
            self.bridge_status_label.setText("已连接")
        else:
            self.bridge_status_label.setText("最近 {0}".format(last_event.strftime("%m-%d %H:%M")))

    def _populate_score_breakdown(self, breakdown: dict) -> None:
        clear_layout(self.score_breakdown_layout)
        factors = breakdown.get("factors", [])
        if not factors:
            empty = QLabel("记录满 10 分钟后显示")
            empty.setObjectName("mutedLabel")
            self.score_breakdown_layout.addWidget(empty)
            return

        header = QHBoxLayout()
        header.setSpacing(8)
        score_label = QLabel(str(int(breakdown.get("score", 0))))
        score_label.setObjectName("heroValue")
        score_max = QLabel("/100")
        score_max.setObjectName("mutedLabel")
        level_label = QLabel(str(breakdown.get("level", "")))
        level_label.setObjectName("rowTitle")
        time_label = QLabel(str(breakdown.get("bucket_label", "")))
        if breakdown.get("partial"):
            time_label.setText("{0} · 进行中".format(time_label.text()))
        time_label.setObjectName("mutedLabel")
        header.addWidget(score_label, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(score_max, 0, Qt.AlignmentFlag.AlignBottom)
        header.addSpacing(10)
        header.addWidget(level_label, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addStretch(1)
        header.addWidget(time_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self.score_breakdown_layout.addLayout(header)

        formula = QLabel(str(breakdown.get("formula", "")))
        formula.setObjectName("mutedLabel")
        self.score_breakdown_layout.addWidget(formula)

        improvement = breakdown.get("improvement")
        if improvement:
            hint = QFrame()
            hint.setObjectName("listCard")
            hint_layout = QHBoxLayout(hint)
            hint_layout.setContentsMargins(14, 10, 14, 10)
            hint_layout.setSpacing(8)
            prefix = QLabel("最值得改善")
            prefix.setObjectName("mutedLabel")
            text = QLabel(
                "{0} · {1} · +{2} 分".format(
                    improvement.get("label", ""),
                    improvement.get("note", ""),
                    int(improvement.get("gain", 0)),
                )
            )
            text.setObjectName("rowTitle")
            hint_layout.addWidget(prefix)
            hint_layout.addWidget(text, 1)
            self.score_breakdown_layout.addWidget(hint)

        for item in factors:
            row = InsightProgressRow()
            row.set_data(item)
            self.score_breakdown_layout.addWidget(row)
        self.score_breakdown_layout.addStretch(1)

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
            self.next_achievement_detail_label.setText(next_item.get("progress_text", "--"))
        else:
            self.next_achievement_title_label.setText("已全部解锁")
            self.next_achievement_detail_label.setText("")

    def _sync_settings_from_payload(self, settings: dict) -> None:
        new_rules = dict(settings["classification_rules"])
        new_exclusions = list(settings.get("excluded_patterns", []) or [])
        new_idle = int(settings.get("idle_threshold_seconds", 120) or 0)
        rules_changed = new_rules != self._last_saved_rules
        exclusions_changed = new_exclusions != self._last_saved_exclusions
        idle_changed = new_idle != self._last_saved_idle

        self._last_saved_rules = new_rules
        self._last_saved_retention = int(settings["retention_days"])
        self._last_saved_exclusions = new_exclusions
        self._last_saved_idle = new_idle

        token = str(settings.get("bridge_token", "") or "")
        if token and self.bridge_token_edit.text() != token:
            self.bridge_token_edit.setText(token)

        if self._force_settings_sync or not self._settings_dirty:
            self._set_selected_retention_days(self._last_saved_retention)
            self._set_retention_combo_value(self.quick_retention_combo, self._last_saved_retention)
            if self._force_settings_sync or rules_changed:
                self._rebuild_rule_editors(self._last_saved_rules)
                self._refresh_rules_json_preview(force=True)
            if self._force_settings_sync or exclusions_changed:
                self.exclusion_editor.set_patterns(self._last_saved_exclusions)
            if self._force_settings_sync or idle_changed:
                self._set_idle_threshold(self._last_saved_idle)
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
        content_width = self.width() - 54 - 180
        medium = content_width < 1100
        narrow = content_width < 1020
        compact = content_width < 900

        if hasattr(self, "sidebar"):
            self.sidebar.setFixedWidth(156 if compact else 172 if medium else 180)

        if hasattr(self, "dashboard_top_layout"):
            self.dashboard_top_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if medium else QBoxLayout.Direction.LeftToRight
            )

        if hasattr(self, "score_ring"):
            self.score_ring.set_diameter(96 if compact else 104 if medium else 112)

        if hasattr(self, "chart_header_layout"):
            self.chart_header_layout.setAlignment(Qt.AlignmentFlag.AlignRight)

        if hasattr(self, "daily_summary_layout"):
            self.daily_summary_layout.setDirection(
                QBoxLayout.Direction.TopToBottom if medium else QBoxLayout.Direction.LeftToRight
            )

        for attr in (
            "daily_metrics_layout",
            "week_metrics_layout",
            "achievement_metrics_layout",
            "achievement_filter_layout",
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
