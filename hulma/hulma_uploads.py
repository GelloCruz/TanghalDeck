"""Stacked, animated loading cards for media uploads. The first sits at the bottom, later ones go on top."""
from PySide6.QtCore import QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolButton, QVBoxLayout, QWidget

HEIGHT, GAP, EDGE = 38, 6, 6
TICK = 16                                   # ms, about 60 frames a second


class UploadCard(QWidget):
    def __init__(self, parent, name, accent, line):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)    # the media list stays clickable
        self.name, self.accent, self.line = name, accent, line
        self.target, self.shown = 0, 0.0    # real percent, and the smoothly moving one
        self.fade, self.y_now = 0.0, None
        self.failed, self.finished_for, self.phase = False, 0, 0.0
        self.failed_text, self.unknown = "Failed", False
        self.cross = None
        self.hide()

    def cancellable(self, cancel):
        """An X on the card that stops the job."""
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.cross = QToolButton(self)
        self.cross.setText("✕"); self.cross.setToolTip("Cancel"); self.cross.setCursor(Qt.PointingHandCursor)
        self.cross.setStyleSheet("QToolButton{color:#fff;background:transparent;border:0;padding:0}"
                                 "QToolButton:hover{background:#e5604d;border-radius:4px}")

        def pressed():
            if not self.done():
                self.failed, self.failed_text, self.unknown = True, "Cancelled", False
                self.cross.hide()
                cancel()
        self.cross.clicked.connect(pressed)

    def resizeEvent(self, e):
        if self.cross:
            self.cross.setGeometry(self.width() - 26, 5, 20, 20)

    def done(self):
        return self.failed or self.target >= 100

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.fade)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(self.line), 1)); p.setBrush(QColor(20, 22, 26, 240))
        p.drawRoundedRect(box, 8, 8)

        state = self.failed_text if self.failed else "Working…" if self.unknown else "Done ✓" if self.shown >= 99.5 else f"{self.shown:.0f}%"
        if self.cross:
            self.cross.setVisible(not self.done())
        text = box.adjusted(10, 5, -30 if self.cross and not self.done() else -10, -13)
        p.setPen(QColor("#ffffff"))
        name = p.fontMetrics().elidedText(self.name, Qt.ElideMiddle, int(text.width() - p.fontMetrics().horizontalAdvance(state) - 10))
        p.drawText(text, Qt.AlignLeft | Qt.AlignVCenter, name)
        p.drawText(text, Qt.AlignRight | Qt.AlignVCenter, state)

        track = QRectF(box.left() + 10, box.bottom() - 10, box.width() - 20, 4)
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 35))
        p.drawRoundedRect(track, 2, 2)
        fill = QRectF(track.left(), track.top(), track.width() * (1 if self.failed else self.shown / 100), 4)
        p.setBrush(QColor("#e5604d" if self.failed else self.accent))
        p.drawRoundedRect(fill, 2, 2)
        if not self.done():                 # light sweeping across, so it never looks frozen
            x = track.left() - 60 + (track.width() + 60) * self.phase
            shine = QLinearGradient(x, 0, x + 60, 0)
            for at, alpha in ((0, 0), (.5, 110), (1, 0)):
                shine.setColorAt(at, QColor(255, 255, 255, alpha))
            clip = QPainterPath(); clip.addRoundedRect(track, 2, 2)
            p.setClipPath(clip)
            p.fillRect(QRectF(x, track.top(), 60, 4), shine)


class UploadStack(QObject):
    def __init__(self, host, accent, line):
        super().__init__(host)
        self.host, self.accent, self.line = host, accent, line
        self.cards = {}                     # upload id -> card, oldest first
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)

    def add(self, job, name, cancel=None):
        self.cards[job] = UploadCard(self.host, name, self.accent, self.line)
        if cancel:
            self.cards[job].cancellable(cancel)
        self.step()
        self.timer.start(TICK)

    def update_job(self, job, percent):
        card = self.cards.get(job)
        if not card:
            return
        if percent < 0:
            card.failed = True
        else:
            card.target = max(card.target, min(percent, 100))

    def step(self):
        room = max(1, (self.host.height() - 24) // (HEIGHT + GAP))     # cards that fit in the media bin
        slot = 0
        for job, card in list(self.cards.items()):
            card.shown += (card.target - card.shown) * .18
            card.phase = (card.phase + .014) % 1
            if card.done() and (card.failed or card.shown >= 99.5):
                card.finished_for += TICK
            leaving = card.finished_for > (2500 if card.failed else 700)
            if slot >= room:                # waits its turn until there is space
                card.hide()
                continue
            y = self.host.height() - EDGE - HEIGHT - slot * (HEIGHT + GAP)
            if card.y_now is None:
                card.y_now = y + 24         # slides up into place
            card.y_now += (y - card.y_now) * .2
            card.fade = max(0.0, card.fade - .08) if leaving else min(1.0, card.fade + .1)
            if leaving and card.fade <= 0:
                card.hide(); card.deleteLater()
                del self.cards[job]         # the ones above slide down
                continue
            card.setGeometry(EDGE, round(card.y_now), self.host.width() - 2 * EDGE, HEIGHT)
            card.show(); card.raise_(); card.update()
            slot += 1
        if not self.cards:
            self.timer.stop()


class TaskCard(UploadCard):
    def __init__(self, name, accent, line):
        super().__init__(None, name, accent, line)
        self.fade, self.unknown = 1.0, False
        self.setFixedHeight(HEIGHT)


class TaskStack(QWidget):
    """Loading bars for long jobs (AI edits, cleaning...). Each job has its own, stacked."""
    def __init__(self, accent, line, parent=None):
        super().__init__(parent)
        self.accent, self.line, self.cards = accent, line, {}
        box = QVBoxLayout(self); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(GAP)
        self.timer = QTimer(self); self.timer.timeout.connect(self.step)
        self.hide()

    def start(self, key, name, percent=0, cancel=None):
        """percent None = the job cannot tell how far it is, so only the moving light shows."""
        self.remove(key)
        card = self.cards[key] = TaskCard(name, self.accent, self.line)
        card.unknown = percent is None
        if cancel:
            card.cancellable(cancel)
        self.layout().insertWidget(0, card)     # newest on top
        card.show(); self.show(); self.timer.start(TICK)

    def set(self, key, percent):
        card = self.cards.get(key)
        if card:
            card.unknown, card.target = False, max(card.target, min(percent, 99))

    def finish(self, key, ok=True, word="Failed"):
        card = self.cards.get(key)
        if card:
            card.unknown, card.failed, card.failed_text = False, not ok, word
            if ok:
                card.target = 100

    def remove(self, key):
        card = self.cards.pop(key, None)
        if card:
            self.layout().removeWidget(card); card.hide(); card.deleteLater()
        if not self.cards:
            self.timer.stop(); self.hide()

    def step(self):
        for key, card in list(self.cards.items()):
            card.shown += (card.target - card.shown) * .18
            card.phase = (card.phase + .014) % 1
            if card.done() and (card.failed or card.shown >= 99.5):
                card.finished_for += TICK
            if card.finished_for > (2500 if card.failed else 900):
                self.remove(key)
            else:
                card.update()
