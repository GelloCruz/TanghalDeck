"""Premiere-style track headers (lock, label, eye, M, S, mic) beside the timeline."""
from PySide6.QtCore import Qt, QRectF, QPointF, QTimer, QEvent, QObject
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget, QToolTip

import hulma_project as project

TIPS = {"lock": "Lock track", "eye": "Show / hide track", "M": "Mute", "S": "Solo", "mic": "Record voiceover (R)"}


class Headers(QWidget):
    def __init__(self, ed, theme):
        super().__init__()
        self.ed, self.c = ed, theme
        self.state = {name: set() for name in ("lock", "eye", "M", "S")}
        self.setFixedWidth(172)
        self.setMouseTracking(True)
        ed.scroller.verticalScrollBar().valueChanged.connect(lambda _: self.update())
        self.timer = QTimer(self); self.timer.timeout.connect(self.update); self.timer.start(200)
        QTimer.singleShot(0, self.hook)

    # ---- which tracks exist, and where ----
    def rows(self):
        tl, lanes = self.ed.timeline, getattr(self.ed, "lanes", None)
        if lanes:
            count = lanes.count()
            for i in range(count):
                yield f"L{i}", f"V{i + 2}", lanes.top() + (count - 1 - i) * 40, 36, ("eye",)
        yield "V1", "V1", tl.VIDEO_TOP, tl.VIDEO_H, ("M",)
        for i, (_, kind) in enumerate(tl.AUDIO_ROWS):
            y = tl.VIDEO_TOP + tl.VIDEO_H + 6 + i * (tl.AUDIO_H + 6)
            yield kind, f"A{i + 1}", y, tl.AUDIO_H, ("M", "S", "mic") if kind == "voice" else ("M", "S")

    def silent(self, key):
        solo = self.state["S"]
        return key in self.state["M"] or bool(solo) and key not in solo

    def filtered(self):
        ed = self.ed
        sounds = [s for s in ed.sounds if not self.silent(s.get("kind", "sfx"))]
        layers = [l for l in ed.layers if f"L{l.get('lane', 0)}" not in self.state["eye"]]
        return sounds, layers

    def swapped(self, fn, *args, mute_video=False):
        """Run fn while the editor only holds the audible and visible items."""
        ed = self.ed
        real = ed.sounds, ed.layers, ed.clips
        ed.sounds, ed.layers = self.filtered()
        if mute_video and self.silent("V1"):
            ed.clips = [dict(c, mute=True) for c in ed.clips]
        try:
            return fn(*args)
        finally:
            ed.sounds, ed.layers, ed.clips = real

    def hook(self):
        for obj, name in ((self.ed.audio, "tick"), (self.ed.extra, "tick"), (self.ed.extra, "draw")):
            setattr(obj, name, lambda *a, f=getattr(obj, name): self.swapped(f, *a))
        original = project.export
        project.export = lambda ed, *a: self.swapped(original, ed, *a, mute_video=True)
        self.ed.timeline.installEventFilter(self)

    def eventFilter(self, obj, e):
        """Ignore mouse presses on locked tracks."""
        if e.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            y = e.position().y()
            if any(k in self.state["lock"] and top <= y <= top + h for k, _, top, h, _ in self.rows()):
                return True
        return False

    # ---- drawing ----
    def buttons(self):
        offset = self.ed.scroller.verticalScrollBar().value()
        for key, label, top, h, extra in self.rows():
            y = top - offset + (h - 22) / 2
            yield key, "lock", QRectF(6, y, 22, 22)
            yield key, "label", QRectF(34, top - offset, 34, h)
            for i, name in enumerate(extra):
                yield key, name, QRectF(76 + i * 30, y, 26, 22)

    def paintEvent(self, _):
        p, c = QPainter(self), self.c
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(c["panel"]))
        offset = self.ed.scroller.verticalScrollBar().value()
        used = {s.get("kind", "sfx") for s in self.ed.sounds} | {f"L{l.get('lane', 0)}" for l in self.ed.layers}
        if self.ed.clips:
            used.add("V1")
        labels = {}
        for key, label, top, h, _ in self.rows():
            labels[key] = label
            p.setPen(QColor(c["line"]))
            p.drawLine(QPointF(0, top + h - offset + 2), QPointF(self.width(), top + h - offset + 2))
        for key, name, r in self.buttons():
            on = key in self.state.get(name, ())
            if name == "label":
                if key in used:
                    p.fillRect(r, QColor(c["accent"]))
                p.setPen(QColor(c["on_accent"] if key in used else c["dim"]))
                p.drawText(r, Qt.AlignCenter, labels[key])
                continue
            if on:
                p.setPen(Qt.NoPen); p.setBrush(QColor(c["accent"])); p.drawRoundedRect(r, 4, 4)
            p.setPen(QPen(QColor(c["on_accent"] if on else c["text"]), 1.5)); p.setBrush(Qt.NoBrush)
            x, y = r.center().x(), r.center().y()
            if name == "lock":
                p.drawRect(QRectF(x - 5, y - 1, 10, 8))
                p.drawArc(QRectF(x - 4 if on else x, y - 8, 8, 12), 0, 180 * 16)
            elif name == "eye":
                p.drawEllipse(QPointF(x, y), 8, 5); p.drawEllipse(QPointF(x, y), 2, 2)
                if on:
                    p.drawLine(QPointF(x - 8, y + 7), QPointF(x + 8, y - 7))
            elif name == "mic":
                p.drawRoundedRect(QRectF(x - 3, y - 8, 6, 10), 3, 3)
                p.drawArc(QRectF(x - 6, y - 6, 12, 11), 180 * 16, 180 * 16)
                p.drawLine(QPointF(x, y + 5), QPointF(x, y + 8))
            else:
                p.drawText(r, Qt.AlignCenter, name)
        p.fillRect(QRectF(0, 0, self.width(), self.ed.timeline.RULER), QColor(c["panel"]))   # beside the ruler

    def hit(self, pos):
        if pos.y() < self.ed.timeline.RULER:
            return None
        return next(((k, n) for k, n, r in self.buttons() if n != "label" and r.contains(pos)), None)

    def mousePressEvent(self, e):
        found = self.hit(e.position())
        if not found or self.ed.busy():
            return
        key, name = found
        if name == "mic":
            if "voice" not in self.state["lock"]:
                self.ed.pip.record()
            return
        self.state[name] ^= {key}
        self.ed.stage.refresh(); self.ed.timeline.update(); self.update()

    def mouseMoveEvent(self, e):
        found = self.hit(e.position())
        if found:
            QToolTip.showText(e.globalPosition().toPoint(), TIPS[found[1]], self)

    def wheelEvent(self, e):
        bar = self.ed.scroller.verticalScrollBar()
        bar.setValue(bar.value() - e.angleDelta().y())
