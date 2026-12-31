"""Export settings dialog and the floating progress card for Hulma."""
import os, subprocess, sys, time
from PySide6.QtCore import Qt, QTimer, QUrl, QRectF
from PySide6.QtGui import QColor, QPainter, QLinearGradient, QDesktopServices, QImage, QPixmap
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink

STYLE = """
QDialog, QFrame#card { background:#171412; border:1px solid #3a332b; border-radius:16px; }
QLabel { color:#f1ebe2; background:transparent; border:0; }
QLabel#head { font-size:18px; font-weight:700; } QLabel#sub { color:#9d9387; }
QLabel#pct { font-size:30px; font-weight:800; color:#f2a93b; }
QComboBox { background:#221e1a; color:#f1ebe2; border:1px solid #3a332b; border-radius:8px; padding:7px 10px; min-width:200px; }
QCheckBox { color:#f1ebe2; }
QPushButton { background:#26211c; color:#f1ebe2; border:1px solid #3a332b; border-radius:9px; padding:8px 16px; }
QPushButton:hover { border-color:#f2a93b; }
QPushButton#main { background:#f2a93b; color:#171412; border:0; font-weight:700; }
"""


def label(text, name=""):
    w = QLabel(text); w.setObjectName(name)
    return w


def button(text, fn, main=False):
    b = QPushButton(text); b.setObjectName("main" if main else ""); b.clicked.connect(fn)
    b.setCursor(Qt.PointingHandCursor); b.setAutoDefault(main)
    return b


def settings(parent):
    d = QDialog(parent); d.setWindowTitle("Export video"); d.setStyleSheet(STYLE)
    box = QVBoxLayout(d); box.setContentsMargins(24, 22, 24, 20); box.setSpacing(12)
    box.addWidget(label("Export your video", "head"))
    box.addWidget(label("You can keep editing while it renders.", "sub"))
    form = QFormLayout(); form.setVerticalSpacing(10); box.addLayout(form)
    picks = {}
    for key, title, items, chosen in (
            ("height", "Resolution", (("720p HD", 720), ("1080p Full HD", 1080), ("4K Ultra HD", 2160)), 1),
            ("crf", "Quality", (("High (larger file)", 18), ("Balanced", 22), ("Small file", 27)), 0),
            ("fps", "Frame rate", (("24 fps", 24), ("30 fps", 30), ("60 fps", 60)), 1)):
        combo = picks[key] = QComboBox()
        for text, value in items:
            combo.addItem(text, value)
        combo.setCurrentIndex(chosen)
        form.addRow(label(title, "sub"), combo)
    gpu = QCheckBox("Use GPU (faster)"); box.addWidget(gpu)
    row = QHBoxLayout(); box.addLayout(row); row.addStretch()
    row.addWidget(button("Cancel", d.reject)); row.addWidget(button("Export", d.accept, True))
    if d.exec() != QDialog.Accepted:
        return None
    return dict({k: c.currentData() for k, c in picks.items()}, gpu=gpu.isChecked())


class Bar(QWidget):
    def __init__(self):
        super().__init__()
        self.value, self.phase, self.live = 0.0, 0.0, True
        self.setFixedHeight(10)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2b261f")); p.drawRoundedRect(QRectF(self.rect()), 5, 5)
        w = self.width() * self.value / 100
        if w < 1:
            return
        g = QLinearGradient(0, 0, w, 0); g.setColorAt(0, QColor("#d9822b")); g.setColorAt(1, QColor("#ffd27a"))
        p.setBrush(g); p.drawRoundedRect(QRectF(0, 0, max(w, 10), 10), 5, 5)
        if self.live:                                   # a moving shine, so it never looks stuck
            x = self.phase * (w + 80) - 80
            shine = QLinearGradient(x, 0, x + 80, 0)
            for at, alpha in ((0, 0), (.5, 110), (1, 0)):
                shine.setColorAt(at, QColor(255, 255, 255, alpha))
            p.setBrush(shine); p.drawRoundedRect(QRectF(0, 0, max(w, 10), 10), 5, 5)


class Card(QFrame):
    """Floats in the lower right corner and leaves the rest of the editor usable."""

    def __init__(self, ed, out, cancel):
        super().__init__(ed)
        self.ed, self.out, self.cancel, self.began, self.goal, self.small = ed, out, cancel, time.time(), 0, False
        self.setObjectName("card"); self.setStyleSheet(STYLE); self.setFixedWidth(420)
        box = QVBoxLayout(self); box.setContentsMargins(18, 14, 18, 14); box.setSpacing(8)
        self.peek, self.seen, self.player = "", 0, None
        top = QHBoxLayout(); box.addLayout(top)
        self.head = label("Exporting…", "head"); top.addWidget(self.head, 1)
        self.fold = button("–", self.toggle); top.addWidget(self.fold)
        self.screen = QLabel(); self.screen.setAlignment(Qt.AlignCenter); box.addWidget(self.screen); self.screen.hide()
        self.pct = label("0%", "pct"); box.addWidget(self.pct)
        self.bar = Bar(); box.addWidget(self.bar)
        self.info = label(os.path.basename(out), "sub"); self.info.setWordWrap(True); box.addWidget(self.info)
        row = QHBoxLayout(); box.addLayout(row); row.addStretch()
        self.play = button("▶  Play video", self.toggle_play); row.addWidget(self.play); self.play.hide()
        self.folder = button("Open folder", self.open_folder, True); row.addWidget(self.folder); self.folder.hide()
        self.stop = button("Cancel export", self.ask_cancel); row.addWidget(self.stop)
        self.timer = QTimer(self); self.timer.timeout.connect(self.animate); self.timer.start(30)
        self.show(); self.place(); self.raise_()

    def place(self):
        """In the middle of the window; a minimized card waits at the top right instead."""
        self.layout().invalidate(); self.layout().activate()
        wrapped = self.layout().totalHeightForWidth(self.width())      # long messages need the room
        self.setFixedHeight(max(wrapped, self.layout().totalSizeHint().height()))
        if self.small:
            self.move(self.ed.width() - self.width() - 20, 64)
        else:
            self.move((self.ed.width() - self.width()) // 2, (self.ed.height() - self.height()) // 2)

    def toggle(self):
        self.small = not self.small
        if self.small and self.player:
            self.player.pause()
        self.screen.setVisible(not self.small and not self.screen.pixmap().isNull())
        self.play.setVisible(not self.small and self.player is not None)
        for w in (self.pct, self.info, self.stop):
            w.setVisible(not self.small and (w is not self.stop or self.bar.live))
        self.folder.setVisible(not self.small and not self.bar.live and os.path.isfile(self.out))
        self.fold.setText("+" if self.small else "–")
        self.place()

    def wasCanceled(self):
        return self.cancel.is_set()

    def setValue(self, value):
        self.goal = value

    def show_picture(self, image):
        room = min(320, max(120, self.ed.height() - 330))     # the card must fit a small window
        first = self.screen.pixmap().isNull()
        self.screen.setPixmap(QPixmap.fromImage(image.scaled(384, room, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        if first and not self.small:
            self.screen.show(); self.place()

    def look(self):
        """The newest frame the renderer has written, if any."""
        try:
            changed = os.stat(self.peek).st_mtime_ns
        except OSError:
            return
        if changed != self.seen:
            image = QImage(self.peek)                  # half-written files load as null: keep the last one
            if not image.isNull():
                self.seen = changed
                self.show_picture(image)

    def load_video(self):
        """The finished file plays inside the card."""
        self.player, self.sink = QMediaPlayer(self), QVideoSink(self)
        self.speaker = QAudioOutput(self)
        self.player.setVideoSink(self.sink); self.player.setAudioOutput(self.speaker)
        self.sink.videoFrameChanged.connect(
            lambda frame: frame.isValid() and not self.small and self.show_picture(frame.toImage()))
        self.player.playbackStateChanged.connect(
            lambda state: self.play.setText("❚❚  Pause" if state == QMediaPlayer.PlayingState else "▶  Play video"))
        self.player.setSource(QUrl.fromLocalFile(os.path.abspath(self.out)))
        self.player.pause()                            # shows the first frame
        self.play.show()

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.ed.player.pause()
            self.player.play()

    def animate(self):
        self.look()
        self.bar.value += (self.goal - self.bar.value) * .08
        self.bar.phase = (self.bar.phase + .02) % 1
        self.bar.update()
        self.pct.setText(f"{min(self.bar.value, 99.9):.1f}%")          # decimals: long videos move slowly
        spent = time.time() - self.began
        m, s = divmod(int(spent), 60)
        left = ""
        if spent > 20 and self.goal >= 2:
            lm, ls = divmod(int(spent * (100 - self.goal) / self.goal), 60)
            left = f"  •  about {lm}:{ls:02d} left"
        self.info.setText(f"{os.path.basename(self.out)}  •  {m}:{s:02d} elapsed{left}")
        if not self.cancel.is_set():
            self.head.setText(f"Exporting… {round(self.bar.value)}%" if self.small else "Exporting…")

    def ask_cancel(self):
        self.cancel.set(); self.head.setText("Cancelling…")

    def finish(self, message, ok):
        self.timer.stop(); self.bar.live = False
        if ok:
            self.bar.value = 100; self.pct.setText("100%")
        self.bar.update()
        self.head.setText("Export complete" if ok else "Export cancelled" if self.cancel.is_set() else "Export failed")
        self.info.setText(f"Saved as {os.path.basename(self.out)}\nin {os.path.dirname(os.path.abspath(self.out))}" if ok else message)
        self.fold.hide()
        self.stop.setText("Close"); self.stop.clicked.disconnect(); self.stop.clicked.connect(self.dismiss)
        if self.small:
            self.toggle()
        self.folder.setDefault(ok)
        if ok and self.out.lower().endswith((".mp4", ".mov")) and os.path.isfile(self.out):
            self.load_video()
        self.stop.show(); self.folder.setVisible(ok); self.place(); self.raise_()

    def open_folder(self):
        path = os.path.normpath(os.path.abspath(self.out))
        if sys.platform == "win32" and os.path.isfile(path):
            subprocess.Popen(f'explorer /select,"{path}"')            # opens the folder with the video selected
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def dismiss(self):
        if self.player:
            self.player.stop(); self.player.setSource(QUrl())     # lets go of the file
        if self.ed.progress is self:
            self.ed.progress = None
        self.deleteLater()
