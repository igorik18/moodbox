"""Hand-painted widgets: visualiser, mood tile, round button."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Property, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from ..engine import SR
from ..i18n import mood_hint, mood_name

EMOJI_FAMILIES = ["Segoe UI Emoji", "Noto Color Emoji", "Apple Color Emoji", "Segoe UI Symbol"]
TEXT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"]


def font(size: float, weight=QFont.Weight.Normal, emoji=False) -> QFont:
    f = QFont()
    f.setFamilies(EMOJI_FAMILIES + TEXT_FAMILIES if emoji else TEXT_FAMILIES + EMOJI_FAMILIES)
    f.setPointSizeF(size)
    f.setWeight(weight)
    return f


def mix(a: QColor, b: QColor, k: float) -> QColor:
    return QColor(int(a.red() + (b.red() - a.red()) * k), int(a.green() + (b.green() - a.green()) * k),
                  int(a.blue() + (b.blue() - a.blue()) * k), int(a.alpha() + (b.alpha() - a.alpha()) * k))


class Visualizer(QWidget):
    """Spectrum of the current sound: bars in the mood colour with a reflection."""

    BANDS = 40

    def __init__(self, mixer, parent=None):
        super().__init__(parent)
        self.mixer = mixer
        self.color = QColor("#FFB020")
        self.levels = np.zeros(self.BANDS)
        self.phase = 0.0
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        n = 2048
        freqs = np.fft.rfftfreq(n, 1 / SR)
        edges = np.geomspace(45, 14000, self.BANDS + 1)
        self._bins = [(np.searchsorted(freqs, lo), max(np.searchsorted(freqs, hi), np.searchsorted(freqs, lo) + 1))
                      for lo, hi in zip(edges[:-1], edges[1:])]
        self._win = np.hanning(n).astype(np.float32)
        self._tilt = np.linspace(0.0, 1.0, self.BANDS) ** 1.5 * 24  # tilt up the highs so the spectrum looks even
        self.timer = QTimer(self, interval=33, timeout=self._tick)
        self.timer.start()

    def sizeHint(self):  # noqa: N802
        return QSize(400, 130)

    def set_color(self, c: str):
        self.color = QColor(c)
        self.update()

    def _tick(self):
        self.phase += 0.05
        scope = self.mixer.scope
        if self.mixer.paused or not np.any(scope):
            target = np.zeros(self.BANDS)
        else:
            spec = np.abs(np.fft.rfft(scope[-2048:] * self._win))
            db = np.array([20 * np.log10(spec[a:b].mean() + 1e-9) for a, b in self._bins]) + self._tilt
            target = np.clip((db + 2) / 46, 0, 1)
        up = target > self.levels
        self.levels = np.where(up, self.levels * 0.4 + target * 0.6, self.levels * 0.86 + target * 0.14)
        self.update()

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        base = h * 0.72
        gap = 3
        bw = (w - gap * (self.BANDS - 1)) / self.BANDS
        top_c = mix(self.color, QColor("#ffffff"), 0.35)
        for i, lv in enumerate(self.levels):
            idle = 0.05 + 0.035 * (1 + math.sin(self.phase * 2 + i * 0.45))
            v = max(lv, idle if self.mixer.paused else 0.03)
            bh = max(3.0, v * (base - 6))
            x = i * (bw + gap)
            g = QLinearGradient(QPointF(x, base - bh), QPointF(x, base))
            g.setColorAt(0, top_c)
            g.setColorAt(1, self.color)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(x, base - bh, bw, bh), bw / 2.2, bw / 2.2)
            refl = QColor(self.color)
            refl.setAlpha(46)
            p.setBrush(refl)
            rh = bh * 0.32
            p.drawRoundedRect(QRectF(x, base + 4, bw, rh), bw / 2.2, bw / 2.2)
        p.end()


class MoodTile(QAbstractButton):
    """Mood tile: emoji, name, hint. Glows in the mood colour."""

    def __init__(self, mood, big=False, parent=None):
        super().__init__(parent)
        self.mood = mood
        self.big = big
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retranslate()
        self._hover = 0.0
        self.anim = QPropertyAnimation(self, b"hover", self)
        self.anim.setDuration(140)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMinimumHeight(96 if big else 58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def retranslate(self):
        self.setToolTip(f"{mood_name(self.mood.id)} — {mood_hint(self.mood.id)}")
        self.update()

    def get_hover(self):
        return self._hover

    def set_hover(self, v):
        self._hover = v
        self.update()

    hover = Property(float, get_hover, set_hover)

    def enterEvent(self, e):  # noqa: N802
        self.anim.stop()
        self.anim.setEndValue(1.0)
        self.anim.start()
        super().enterEvent(e)

    def leaveEvent(self, e):  # noqa: N802
        self.anim.stop()
        self.anim.setEndValue(0.0)
        self.anim.start()
        super().leaveEvent(e)

    def sizeHint(self):  # noqa: N802
        return QSize(120, 96 if self.big else 58)

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        accent = QColor(self.mood.color)
        card = QColor("#1b1b24")
        if self.isChecked():
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            c1, c2 = QColor(accent), QColor(accent)
            c1.setAlpha(80)
            c2.setAlpha(28)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.setBrush(card)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, 16, 16)
            p.setBrush(g)
            p.setPen(QPen(accent, 1.6))
        else:
            p.setBrush(mix(card, QColor("#262633"), self._hover))
            border = QColor(accent)
            border.setAlpha(int(25 + 90 * self._hover))
            p.setPen(QPen(border, 1.2))
        p.drawRoundedRect(r, 16, 16)

        pad = 14
        if self.big:
            p.setFont(font(22, emoji=True))
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(pad, 8, r.width() - pad, 38), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       self.mood.emoji)
            name = mood_name(self.mood.id, short=True)
            p.setFont(font(11.5, QFont.Weight.DemiBold))
            p.drawText(QRectF(pad, 46, r.width() - pad * 1.5, 22), Qt.AlignmentFlag.AlignLeft, name)
            p.setFont(font(8.5))
            p.setPen(QColor(255, 255, 255, 140))
            p.drawText(QRectF(pad, 66, r.width() - pad * 1.5, 30),
                       Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, mood_hint(self.mood.id))
        else:
            p.setFont(font(17, emoji=True))
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(pad - 2, 0, 34, r.height()), Qt.AlignmentFlag.AlignCenter, self.mood.emoji)
            p.setFont(font(10.5, QFont.Weight.DemiBold))
            p.drawText(QRectF(pad + 40, 10, r.width() - pad - 44, 20), Qt.AlignmentFlag.AlignLeft, mood_name(self.mood.id))
            p.setFont(font(8.5))
            p.setPen(QColor(255, 255, 255, 130))
            fm = p.fontMetrics()
            hint = fm.elidedText(mood_hint(self.mood.id), Qt.TextElideMode.ElideRight, int(r.width() - pad - 48))
            p.drawText(QRectF(pad + 40, 30, r.width() - pad - 44, 18), Qt.AlignmentFlag.AlignLeft, hint)
        if self.isChecked():
            dot = QColor(accent)
            p.setBrush(dot)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(r.right() - 14, r.top() + 14), 4, 4)
        p.end()


class RoundButton(QAbstractButton):
    """Round button with a painted icon: play / pause / next / save / midi / lineup."""

    def __init__(self, icon: str, size: int = 48, primary=False, parent=None):
        super().__init__(parent)
        self.icon = icon
        self.primary = primary
        self.color = QColor("#FFB020")
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def set_color(self, c: str):
        self.color = QColor(c)
        self.update()

    def set_icon(self, icon: str):
        self.icon = icon
        self.update()

    def enterEvent(self, e):  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.primary:
            glow = QColor(self.color)
            glow.setAlpha(60 if self._hover else 35)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(r)
            inner = r.adjusted(5, 5, -5, -5)
            p.setBrush(mix(self.color, QColor("#ffffff"), 0.12 if self._hover else 0.0))
            p.drawEllipse(inner)
            fg = QColor("#14141b")
        else:
            p.setPen(QPen(QColor(255, 255, 255, 40), 1.2))
            p.setBrush(QColor(255, 255, 255, 30 if self._hover else 14))
            p.drawEllipse(r)
            fg = QColor("#ffffff") if self.isEnabled() else QColor(255, 255, 255, 80)
        c = r.center()
        s = r.width() * (0.17 if self.primary else 0.2)
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        if self.icon == "play":
            path = QPainterPath()
            path.moveTo(c.x() - s * 0.75, c.y() - s * 1.1)
            path.lineTo(c.x() + s * 1.2, c.y())
            path.lineTo(c.x() - s * 0.75, c.y() + s * 1.1)
            path.closeSubpath()
            p.drawPath(path)
        elif self.icon == "pause":
            bw = s * 0.62
            p.drawRoundedRect(QRectF(c.x() - s * 0.85, c.y() - s, bw, s * 2), 2, 2)
            p.drawRoundedRect(QRectF(c.x() + s * 0.23, c.y() - s, bw, s * 2), 2, 2)
        elif self.icon == "next":  # a die: "new random track"
            box = QRectF(c.x() - s * 1.1, c.y() - s * 1.1, s * 2.2, s * 2.2)
            p.setPen(QPen(fg, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, s * 0.45, s * 0.45)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fg)
            for dx, dy in ((-0.5, -0.5), (0.5, 0.5), (0, 0), (0.5, -0.5), (-0.5, 0.5)):
                p.drawEllipse(QPointF(c.x() + dx * s * 1.1, c.y() + dy * s * 1.1), s * 0.17, s * 0.17)
        elif self.icon == "save":
            pen = QPen(fg, 1.9)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawLine(QPointF(c.x(), c.y() - s * 1.1), QPointF(c.x(), c.y() + s * 0.4))
            arrow = QPainterPath()
            arrow.moveTo(c.x() - s * 0.6, c.y() - s * 0.15)
            arrow.lineTo(c.x(), c.y() + s * 0.45)
            arrow.lineTo(c.x() + s * 0.6, c.y() - s * 0.15)
            p.drawPath(arrow)
            p.drawLine(QPointF(c.x() - s * 1.1, c.y() + s * 1.1), QPointF(c.x() + s * 1.1, c.y() + s * 1.1))
        elif self.icon == "midi":  # two beamed eighth notes
            pen = QPen(fg, 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            x1, x2 = c.x() - s * 0.55, c.x() + s * 0.85
            p.drawLine(QPointF(x1, c.y() + s * 0.75), QPointF(x1, c.y() - s * 0.95))
            p.drawLine(QPointF(x2, c.y() + s * 0.45), QPointF(x2, c.y() - s * 1.25))
            p.setPen(QPen(fg, 3.2))
            p.drawLine(QPointF(x1, c.y() - s * 0.95), QPointF(x2, c.y() - s * 1.25))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(x1 - s * 0.38, c.y() + s * 0.8), s * 0.42, s * 0.32)
            p.drawEllipse(QPointF(x2 - s * 0.38, c.y() + s * 0.5), s * 0.42, s * 0.32)
        elif self.icon == "lineup":  # mixer faders
            pen = QPen(fg, 1.7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            for k, knob in enumerate((0.35, -0.45, 0.1)):
                x = c.x() + (k - 1) * s * 0.85
                p.setPen(pen)
                p.drawLine(QPointF(x, c.y() - s * 1.1), QPointF(x, c.y() + s * 1.1))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(QRectF(x - s * 0.32, c.y() + knob * s - s * 0.2, s * 0.64, s * 0.4), 2, 2)
        p.end()


class ThinProgress(QWidget):
    """Thin track progress bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = 0.0
        self.color = QColor("#FFB020")
        self.setFixedHeight(4)

    def set(self, v: float, color: str | None = None):
        self.value = max(0.0, min(1.0, v))
        if color:
            self.color = QColor(color)
        self.update()

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawRoundedRect(r, 2, 2)
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(0, 0, r.width() * self.value, r.height()), 2, 2)
        p.end()
