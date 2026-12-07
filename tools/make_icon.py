"""Рисует иконку приложения: assets/icon.png и assets/icon.ico. Запуск: python tools/make_icon.py"""
import os
import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#FFB020"))
    g.setColorAt(0.55, QColor("#FF4D6D"))
    g.setColorAt(1, QColor("#8B6CFF"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 58 * s, 58 * s)
    p.setBrush(QColor(255, 255, 255, 240))
    heights = [70, 120, 160, 100, 140, 80]
    bw, gap = 22 * s, 12 * s
    x0 = (size - (len(heights) * bw + (len(heights) - 1) * gap)) / 2
    for i, h in enumerate(heights):
        hh = h * s
        p.drawRoundedRect(QRectF(x0 + i * (bw + gap), (size - hh) / 2 + 6 * s, bw, hh), bw / 2, bw / 2)
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    draw(256).save(os.path.join(ROOT, "assets", "icon.png"))
    ok = draw(256).save(os.path.join(ROOT, "assets", "icon.ico"))
    print("icon.ico:", ok)
