"""README pictures from the screenshots in docs/<lang>/: the banner and the strips of screens.
Run: python tools/make_readme_images.py (needs docs/<lang>/screen-*.png from make_screenshots.py)."""
import os
import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QRadialGradient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
sys.path.insert(0, ROOT)


LANG = "en"
TEXT = {
    "en": ("Endless music by mood",
           "A word-guessing show mode and 10 more moods.\nEvery track is composed by code on your computer —\n"
           "no AI, no internet."),
    "ru": ("Бесконечная музыка по настроению",
           "Шоу «Угадайка» и ещё 10 настроений.\nКаждый трек сочиняется кодом прямо на компьютере —\n"
           "без нейросетей и интернета."),
}


def shot(name):
    return QImage(os.path.join(DOCS, LANG, f"screen-{name}.png"))


def glow(p, x, y, r, color, alpha):
    g = QRadialGradient(x, y, r)
    c = QColor(color)
    c.setAlpha(alpha)
    g.setColorAt(0, c)
    c.setAlpha(0)
    g.setColorAt(1, c)
    p.fillRect(QRectF(x - r, y - r, 2 * r, 2 * r), g)


def card(p, img, x, y, h, radius=22):
    w = img.width() * h / img.height()
    for i in range(14, 0, -2):  # soft shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 10))
        p.drawRoundedRect(QRectF(x - i, y - i + 10, w + 2 * i, h + 2 * i), radius + i, radius + i)
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), radius, radius)
    p.save()
    p.setClipPath(path)
    p.drawImage(QRectF(x, y, w, h), img)
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QColor(255, 255, 255, 30))
    p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)
    return w


def text_font(size, weight=QFont.Weight.Normal):
    f = QFont()
    f.setFamilies(["Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"])
    f.setPixelSize(size)
    f.setWeight(weight)
    return f


def banner():
    W, H = 1600, 760
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(QColor("#101016"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    glow(p, 260, 120, 520, "#FFB020", 70)
    glow(p, 1150, 700, 620, "#8B6CFF", 80)
    glow(p, 1450, 80, 420, "#FF4D6D", 60)
    icon = QImage(os.path.join(ROOT, "assets", "icon.png"))
    p.drawImage(QRectF(90, 190, 120, 120), icon)
    p.setPen(QColor("#ffffff"))
    p.setFont(text_font(96, QFont.Weight.Bold))
    p.drawText(QRectF(84, 320, 700, 120), Qt.AlignmentFlag.AlignLeft, "Moodbox")
    p.setFont(text_font(34, QFont.Weight.DemiBold))
    p.drawText(QRectF(90, 440, 700, 50), Qt.AlignmentFlag.AlignLeft, TEXT[LANG][0])
    p.setFont(text_font(24))
    p.setPen(QColor(255, 255, 255, 150))
    p.drawText(QRectF(90, 500, 680, 140), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, TEXT[LANG][1])
    h = 600
    x = 790
    for name, dy in (("show", 80), ("think", 30), ("finale", 80)):
        x += card(p, shot(name), x, dy, h) - 110
    p.end()
    img.save(os.path.join(DOCS, LANG, "banner.png"))


def strip(names, out):
    h = 640
    imgs = [shot(n) for n in names]
    gap, pad = 36, 40
    W = int(sum(i.width() * h / i.height() for i in imgs) + gap * (len(imgs) - 1) + pad * 2)
    img = QImage(W, h + pad * 2, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    x = pad
    for i in imgs:
        x += card(p, i, x, pad - 8, h) + gap
    p.end()
    img.save(os.path.join(DOCS, LANG, out))


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    for LANG in TEXT:
        banner()
        strip(["show", "think", "finale"], "show-modes.png")
        strip(["lofi", "horror", "chiptune"], "moods.png")
        strip(["lineup", "history"], "instruments.png")
    print("ok")
