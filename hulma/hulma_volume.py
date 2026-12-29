"""A sound strip on each video clip: waveform plus a volume line you can drag up and down."""
from PySide6.QtCore import QObject, QEvent, QRectF, QPointF, Qt
from PySide6.QtGui import QColor, QPen

import hulma_engine as engine

STRIP, TOP_VOL = 24, 2.0          # strip height in pixels; 2.0 = 200%


class VolumeLine(QObject):
    def __init__(self, ed, accent, line):
        super().__init__(ed)
        self.ed, self.accent, self.line = ed, accent, line
        self.clip, self.changed = None, False       # clip being dragged
        ed.timeline.installEventFilter(self)

    def strips(self):
        tl = self.ed.timeline
        top = tl.VIDEO_TOP + tl.VIDEO_H - STRIP - 2
        for _i, c, left, width, *_ in tl.drawn():
            if c["media"]["audio"] and width > 8:
                yield c, QRectF(left + 2, top, width - 4, STRIP)

    @staticmethod
    def level_y(c, strip):
        return strip.bottom() - 2 - (strip.height() - 4) * min(c["vol"], TOP_VOL) / TOP_VOL

    def paint(self, p):
        for c, strip in self.strips():
            p.fillRect(strip, QColor(0, 0, 0, 170))
            p.setPen(QPen(QColor(self.line), 1))
            p.drawLine(strip.topLeft(), strip.topRight())          # divides picture and sound
            env = c["media"]["env"]
            if len(env):                                           # waveform
                p.setPen(QPen(QColor(255, 255, 255, 90), 1))
                first, last = c["start"] * engine.ENV_RATE, c["end"] * engine.ENV_RATE
                gain = 0 if c["mute"] else min(c["vol"], TOP_VOL)
                # loudest part of the file reaches the volume line, so the wave grows and shrinks with it
                peak = max(float(env.max()), 1e-6)
                for x in range(0, int(strip.width()), 3):
                    at = int(first + (last - first) * x / strip.width())
                    if at < len(env):
                        h = float(env[at]) / peak * (strip.height() - 4) * gain / TOP_VOL
                        p.drawLine(QPointF(strip.left() + x, strip.bottom() - h),
                                   QPointF(strip.left() + x, strip.bottom()))
            if c["mute"]:
                continue
            y = self.level_y(c, strip)
            p.setPen(QPen(QColor(self.accent), 2))
            p.drawLine(QPointF(strip.left(), y), QPointF(strip.right(), y))
            if c is self.clip:
                p.setPen(QColor("#ffffff"))
                p.drawText(strip.adjusted(6, -18, 0, -STRIP), Qt.AlignLeft | Qt.AlignVCenter, f"{c['vol']:.0%}")

    def near(self, pos):
        headers = getattr(self.ed, "headers", None)
        if self.ed.busy() or headers and "V1" in headers.state["lock"]:
            return None
        return next((c for c, r in self.strips() if not c["mute"] and r.left() <= pos.x() <= r.right()
                     and abs(pos.y() - self.level_y(c, r)) <= 5), None)

    def eventFilter(self, obj, e):
        kind, tl = e.type(), self.ed.timeline
        if kind == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            self.clip, self.changed = self.near(e.position()), False
            tl.update()
            return self.clip is not None
        if kind == QEvent.MouseMove:
            if self.clip is None:
                if not e.buttons() and self.near(e.position()):
                    tl.setCursor(Qt.SizeVerCursor)
                    return True
                return False
            if not self.changed:
                self.ed.remember(); self.changed = True
            bottom = tl.VIDEO_TOP + tl.VIDEO_H - 4
            level = max(0.0, min(TOP_VOL, (bottom - e.position().y()) / (STRIP - 4) * TOP_VOL))
            self.clip["vol"] = 1.0 if abs(level - 1) < .08 else round(level, 2)     # snaps at 100%
            tl.update()
            return True
        if kind == QEvent.MouseButtonRelease and self.clip is not None:
            self.clip = None
            tl.update(); self.ed.refresh()
            return True
        return False
