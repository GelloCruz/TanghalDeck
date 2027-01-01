"""The song player shown under the piano: cover, waveform, seek bar and round buttons."""
import os

from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QVBoxLayout, QWidget

BLUE, CYAN = QColor("#2F6BFF"), QColor("#9BE8FF")


def blue(x1, x2):
    g = QLinearGradient(x1, 0, x2, 0)
    g.setColorAt(0, CYAN)
    g.setColorAt(1, BLUE)
    return g


def clock(ms):
    return f"{ms // 60000}:{ms // 1000 % 60:02d}"


class Cover(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(84, 84)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        g = QLinearGradient(0, 0, 84, 84)
        g.setColorAt(0, CYAN)
        g.setColorAt(1, BLUE)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 0, 84, 84), 12, 12)
        for radius, alpha in ((32, 70), (12, 90), (4, 220)):
            p.setBrush(QColor(255, 255, 255, alpha))
            p.drawEllipse(QPointF(42, 42), radius, radius)


class Wave(QWidget):
    """Waveform and progress line. Click or drag anywhere to jump."""
    sought = Signal(int)

    def __init__(self):
        super().__init__()
        self.peaks, self.position, self.length = [], 0, 0
        self.setMinimumSize(120, 44)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        width, middle = self.width() - 12, (self.height() - 10) / 2
        done = width * self.position / self.length if self.length else 0
        count = max(1, int(width // 5))
        for i in range(count):
            level = self.peaks[i * len(self.peaks) // count] if self.peaks else .08
            x, h = 6 + i * 5, max(1.5, level * (middle - 2))
            played = i * 5 < done
            p.setBrush(QColor("#5AA9FF" if played else "#55607A"))
            p.drawRect(QRectF(x, middle - h, 2, h))
            p.setBrush(QColor("#3B6EA8" if played else "#3A4254"))
            p.drawRect(QRectF(x, middle + 1, 2, h * .8))
        y = self.height() - 6
        p.setBrush(QColor("#454A55"))
        p.drawRoundedRect(QRectF(6, y - 2, width, 4), 2, 2)
        p.setBrush(blue(6, 6 + max(1, done)))
        p.drawRoundedRect(QRectF(6, y - 2, done, 4), 2, 2)
        p.setBrush(BLUE)
        p.drawEllipse(QPointF(6 + done, y), 5.5, 5.5)

    def mousePressEvent(self, e):
        if self.length:
            part = max(0.0, min(1.0, (e.position().x() - 6) / max(1, self.width() - 12)))
            self.sought.emit(int(part * self.length))

    mouseMoveEvent = mousePressEvent


class Round(QAbstractButton):
    """A drawn icon button, so it looks the same on every Windows."""

    def __init__(self, kind, tip, action, size=36):
        super().__init__()
        self.kind = kind
        self.setFixedSize(size, size)
        self.setToolTip(tip)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda _=False: action())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        colour = QColor("#5AA9FF") if self.isChecked() or self.underMouse() else self.palette().color(QPalette.WindowText)
        s = self.width()
        p.translate(s / 2, s / 2)
        pen = QPen(colour, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        if self.kind in ("play", "pause"):
            p.setPen(pen)
            p.drawEllipse(QPointF(0, 0), s / 2 - 2, s / 2 - 2)
        if self.kind in ("back", "forward"):
            p.setPen(pen)
            p.drawText(QRectF(-s / 2, -s / 2, s, s), Qt.AlignCenter, "−10" if self.kind == "back" else "+10")
            return

        def triangle(x, direction, h=8, w=12):
            path = QPainterPath(QPointF(x, -h))
            path.lineTo(x + w * direction, 0)
            path.lineTo(x, h)
            path.closeSubpath()
            p.fillPath(path, colour)
        if self.kind == "play":
            triangle(-4, 1, 9, 14)
        elif self.kind == "pause":
            p.fillRect(QRectF(-7, -9, 5, 18), colour)
            p.fillRect(QRectF(2, -9, 5, 18), colour)
        elif self.kind == "next":
            triangle(-7, 1)
            p.fillRect(QRectF(5, -8, 3, 16), colour)
        elif self.kind == "previous":
            triangle(7, -1)
            p.fillRect(QRectF(-8, -8, 3, 16), colour)
        else:
            p.setPen(pen)
            if self.kind == "repeat":
                p.drawArc(QRectF(-9, -9, 18, 18), 40 * 16, 290 * 16)
                p.drawPolyline([QPointF(3, -10), QPointF(8, -6), QPointF(2, -3)])
            else:                                               # shuffle
                for y in (-6, 6):
                    p.drawPolyline([QPointF(-10, y), QPointF(-5, y), QPointF(4, -y), QPointF(10, -y)])
                    p.drawPolyline([QPointF(6, -y - 4), QPointF(10, -y), QPointF(6, -y + 4)])


class SongPlayer(QWidget):
    def __init__(self, seek, skip, toggle, step):
        super().__init__()
        line = QHBoxLayout(self)
        line.setContentsMargins(4, 2, 4, 2)
        line.setSpacing(12)
        line.addWidget(Cover())
        names = QVBoxLayout()
        self.title, self.artist = QLabel(), QLabel()
        self.title.setStyleSheet("font-size:16px;font-weight:700")
        self.artist.setStyleSheet("color:#8C9BB3")
        names.addStretch()
        for label in (self.title, self.artist):
            label.setFixedWidth(260)
            names.addWidget(label)
        names.addStretch()
        line.addLayout(names)
        right = QVBoxLayout()
        right.setSpacing(0)
        line.addLayout(right, 1)
        self.wave = Wave()
        self.wave.sought.connect(seek)
        right.addWidget(self.wave)
        row = QHBoxLayout()
        right.addLayout(row)
        self.now, self.total = QLabel("0:00"), QLabel("0:00")
        self.repeat = Round("repeat", "Ulitin ang kanta", lambda: None)
        self.shuffle = Round("shuffle", "Shuffle ang mga kanta sa folder", lambda: None)
        for button in (self.repeat, self.shuffle):
            button.setCheckable(True)
        self.play = Round("play", "Play / Pause", toggle, 42)
        row.addWidget(self.now)
        row.addStretch()
        for widget in (self.repeat, Round("back", "Atras 10 segundo", lambda: skip(-10)),
                       Round("previous", "Umpisa / naunang kanta", lambda: step(-1)), self.play,
                       Round("next", "Susunod na kanta", lambda: step(1)),
                       Round("forward", "Abante 10 segundo", lambda: skip(10)), self.shuffle):
            row.addWidget(widget)
        row.addStretch()
        row.addWidget(self.total)

    def set_song(self, path, peaks):
        title, _, artist = os.path.splitext(os.path.basename(path))[0].partition(" - ")
        for label, text in ((self.title, title), (self.artist, artist)):
            label.setText(label.fontMetrics().elidedText(text, Qt.ElideRight, 255))
            label.setToolTip(text)
        self.wave.peaks = peaks

    def set_time(self, position, length):
        self.wave.position, self.wave.length = position, length
        self.wave.update()
        self.now.setText(clock(position))
        self.total.setText(clock(length))

    def set_playing(self, playing):
        self.play.kind = "pause" if playing else "play"
        self.play.update()
