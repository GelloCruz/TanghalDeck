"""Animated choice cards (Transitions, Effects) and the keyframe indicators."""
import math
import numpy as np
from PySide6.QtCore import Qt, QRectF, QPointF, QTimer, QElapsedTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QWidget
import hulma_extras as extras

W, H = 112, 63
ZOOM_KEY, SOUND_KEY = "#ffd23b", "#3fe0c8"


def scene(color, mark, shift=0.0, zoom=1.0, back=None):
    """A tiny picture: coloured backdrop, a sun and a letter, so movement is easy to see."""
    image = QImage(W, H, QImage.Format_RGB888); image.fill(QColor(back or color))
    p = QPainter(image); p.setRenderHint(QPainter.Antialiasing)
    p.translate(W / 2, H / 2); p.scale(zoom, zoom); p.translate(-W / 2 + shift, -H / 2)
    p.setPen(Qt.NoPen); p.setBrush(QColor("#ffd27a")); p.drawEllipse(QPointF(86, 18), 10, 10)
    p.setBrush(QColor(0, 0, 0, 90)); p.drawPolygon(QPolygonF([QPointF(0, H), QPointF(38, 30), QPointF(80, H)]))
    f = p.font(); f.setPixelSize(22); f.setBold(True); p.setFont(f); p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(0, 0, W, H), Qt.AlignCenter, mark)
    p.end()
    return image


def transition(kind):
    def draw(t):
        step = min(max((t * 2.2 - .5) / 1.2, 0.0), 1.0)         # hold A, change, hold B
        if step <= 0:
            return scene("#9a4f3b", "A")
        out = scene("#2f6b7a", "B")
        if kind and step < 1:
            p = QPainter(out); p.setRenderHint(QPainter.SmoothPixmapTransform)
            extras.draw_transition(p, dict(trans=kind, tdur=1.0), step, scene("#9a4f3b", "A"), W, H)
            p.end()
        return out
    return draw


def freeze(t):
    return scene("#2f6b7a", "❚❚" if t > .5 else "▶", math.sin(min(t, .5) * 4 * math.pi) * 18)


def reverse(t):
    return scene("#2f6b7a", "◀◀", 24 - 48 * t)


def green(t):
    image = scene("#2e9e4f", "☺")
    p = QPainter(image); p.setClipRect(QRectF(0, 0, W * min(t * 1.5, 1), H))
    p.drawImage(0, 0, scene("#4a4f8a", "☺")); p.end()
    return image


def backdrop(t):
    image = scene("#8a5a9a" if t > .5 else "#444444", "")
    p = QPainter(image); p.drawImage(QRectF(28, 13, 56, 36), scene("#2f6b7a", "☺")); p.end()
    return image


def remove_green(t):
    return green(1 - t)


def zoom_key(t):
    image = scene("#2f6b7a", "", zoom=1 + .7 * (1 - abs(2 * t - 1)))
    diamonds(image, (18, 94), 52)
    return image


def clear_keys(t):
    image = scene("#2f6b7a", "")
    if t < .5:
        diamonds(image, (18, 56, 94), 52)
    else:
        diamonds(image, (56,), 32, "✕")
    return image


def default(t):
    return scene("#3d3833", "↺", zoom=1.5 - .5 * min(t * 2, 1))


def look(values):
    """Sample picture: original on the left, filtered sweeping across."""
    bright, contrast, sat, warmth = values
    plain = scene("#3f7f9a", "")
    p = QPainter(plain); p.setPen(Qt.NoPen)
    for x, color in enumerate(("#e0ac84", "#d9433f", "#48a25a", "#f4f1ea", "#1c1a19")):
        p.setBrush(QColor(color)); p.drawRect(8 + x * 20, 40, 18, 18)
    p.end()
    a = np.frombuffer(plain.constBits(), np.uint8, H * plain.bytesPerLine()).reshape(H, -1)[:, :W * 3]
    a = a.reshape(H, W, 3).astype(np.float32) / 255
    a = (a - .5) * contrast + .5 + bright
    grey = (a @ np.array([.299, .587, .114], np.float32))[..., None]
    a = grey + (a - grey) * sat + np.array([warmth, 0, -warmth], np.float32)
    a = np.ascontiguousarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    graded = QImage(a.data, W, H, W * 3, QImage.Format_RGB888).copy()

    def draw(t):
        image = graded.copy()
        edge = int(W * max(0.0, .5 - t * 2))            # shows the original briefly, then the filter
        if edge:
            p = QPainter(image); p.drawImage(0, 0, plain, 0, 0, edge, H); p.end()
        return image
    return draw


def motion(a, b):
    def draw(t):
        k = min(t * 1.4, 1.0)
        zoom, shift = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        return scene("#2f6b7a", "☺", shift * W, zoom)
    return draw


def diamond(p, x, y, color, r=5):
    p.setPen(QPen(QColor("#111111"), 1)); p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF([QPointF(x, y - r), QPointF(x + r, y), QPointF(x, y + r), QPointF(x - r, y)]))


def diamonds(image, xs, y, mark=""):
    p = QPainter(image); p.setRenderHint(QPainter.Antialiasing)
    for x in xs:
        diamond(p, x, y, ZOOM_KEY, 6)
    p.setPen(QColor("#ffffff")); p.drawText(QRectF(0, 0, W, H), Qt.AlignCenter, mark)
    p.end()


class AnimCard(QAbstractButton):
    def __init__(self, name, draw, use, tip=""):
        super().__init__()
        self.name, self.draw = name, draw
        self.setFixedHeight(H + 26); self.setMinimumWidth(96)
        self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.NoFocus); self.setAttribute(Qt.WA_Hover)
        self.setToolTip(tip or name)
        self.clicked.connect(lambda _=False: use())
        self.clock = QElapsedTimer(); self.clock.start()
        self.timer = QTimer(self); self.timer.timeout.connect(self.update)

    def showEvent(self, e):
        self.timer.start(60)

    def hideEvent(self, e):
        self.timer.stop()                       # only visible cards use the processor

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor("#24211e")); p.setPen(QPen(QColor("#f2a93b" if self.underMouse() else "#35302a"), 1.5))
        p.drawRoundedRect(box, 8, 8)
        wide = min(W, self.width() - 8)
        p.drawImage(QRectF((self.width() - wide) / 2, 4, wide, H), self.draw(self.clock.elapsed() % 2200 / 2200))
        p.setPen(QColor("#f1ebe2"))
        p.drawText(QRectF(2, H + 5, self.width() - 4, 18), Qt.AlignCenter,
                   p.fontMetrics().elidedText(self.name, Qt.ElideRight, self.width() - 8))


def grid(cards):
    holder = QWidget(); box = QGridLayout(holder)
    box.setContentsMargins(0, 0, 0, 0); box.setSpacing(6)
    for i, card in enumerate(cards):
        box.addWidget(card, i // 2, i % 2)
    box.setRowStretch(len(cards) // 2 + 1, 1)
    return holder


# ---------------------------------------------------------------- keyframe indicators
def paint_keys(p, ed):
    """Diamonds on the timeline: yellow = zoom/position, teal = volume."""
    tl = ed.timeline
    for _, c, x, w, _at in tl.drawn():
        for key, color, y in (("keys", ZOOM_KEY, tl.VIDEO_TOP + 24), ("vkeys", SOUND_KEY, tl.VIDEO_TOP + tl.VIDEO_H - 36)):
            for k in c.get(key, ()):
                at = x + (k[0] - c["start"]) / c["speed"] * tl.scale()
                if x - 1 <= at <= x + w + 1:
                    diamond(p, at, y, color, 6)
    for s in ed.sounds:
        box = ed.audio.box(s)
        for k in s.get("vkeys", ()):
            if 0 <= k[0] <= s["dur"]:
                diamond(p, tl.x_of(s["at"] + k[0]), box.center().y(), SOUND_KEY, 6)
    for layer, box in ed.lanes.blocks():
        for k in layer.get("keys", ()):
            if 0 <= k[0] <= layer["dur"]:
                diamond(p, tl.x_of(layer["start"] + k[0]), box.top() + 8, ZOOM_KEY)


def badges(ed):
    """[(text, colour, on a keyframe now)] for what is under the playhead."""
    out, c, position = [], ed.clip() if ed.tail is None else None, ed.position()

    def add(label, color, keys, t):
        if keys:
            out.append((f"{label} keyframe ×{len(keys)}", color, any(abs(k[0] - t) <= .1 for k in keys)))
    if c:
        now = ed.fx.now(c)
        add("Zoom/Position", ZOOM_KEY, c.get("keys"), now)
        add("Volume", SOUND_KEY, c.get("vkeys"), now)
    for s in ed.sounds:
        if 0 <= position - s["at"] < s["dur"]:
            add("Audio volume", SOUND_KEY, s.get("vkeys"), position - s["at"])
    for layer in ed.layers:
        if 0 <= position - layer["start"] < layer["dur"]:
            add("Layer", ZOOM_KEY, layer.get("keys"), position - layer["start"])
    return out


def paint_badges(p, ed):
    """Over the preview, top left. A bigger diamond means the playhead is on a keyframe."""
    for row, (text, color, here) in enumerate(badges(ed)):
        wide = p.fontMetrics().horizontalAdvance(text) + 34
        box = QRectF(8, 8 + row * 24, wide, 20)
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 180)); p.drawRoundedRect(box, 10, 10)
        diamond(p, box.left() + 13, box.center().y(), color, 7 if here else 4)
        p.setPen(QColor("#ffffff")); p.drawText(box.adjusted(26, 0, 0, 0), Qt.AlignVCenter, text)
