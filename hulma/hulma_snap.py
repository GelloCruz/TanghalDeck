"""Snap your fingers to export. The microphone is read only while the button is on."""
import os
import time

import numpy as np

RATE = 16000
BLOCK = 160                     # 10 ms


class Detector:
    """A snap is a very short, bright click that stands far above the room and dies at once.
    Claps and sharp taps can sound the same, which is why the export waits a few seconds."""

    def __init__(self, sensitivity=1.0):
        self.floor = .12 / sensitivity
        self.quiet = []         # loudness of recent blocks
        self.pending = None     # [peak, blocks since]
        self.left = np.zeros(0, np.float32)

    def feed(self, samples):
        """True when a snap ended inside these samples (mono float, 16 kHz)."""
        data = np.concatenate([self.left, np.asarray(samples, np.float32).ravel()])
        whole = len(data) // BLOCK * BLOCK
        self.left = data[whole:]
        found = False
        for block in data[:whole].reshape(-1, BLOCK):
            found = self._block(block) or found
        return found

    def _block(self, block):
        level = float(np.sqrt(np.mean(block ** 2)))
        if self.pending:
            peak, since = self.pending
            self.pending[1] = since = since + 1
            if since >= 5:                          # 50 ms later: a snap is gone, speech is not
                if since >= 9:
                    self.pending = None
                    self.quiet = self.quiet[-30:]
                    return True
                if level > peak * .2:
                    self.pending = None
            elif level > peak:
                self.pending[0] = level
            self.quiet.append(level)
            return False
        room = float(np.median(self.quiet[-30:])) if self.quiet else 0.0
        if len(self.quiet) >= 10 and np.abs(block).max() > self.floor and level > max(.06, room * 2.5):
            spectrum = np.abs(np.fft.rfft(block * np.hanning(BLOCK))) ** 2
            if spectrum[BLOCK * 2000 // RATE:].sum() > spectrum.sum() * .55:       # mostly above 2 kHz
                self.pending = [level, 0]
        self.quiet = (self.quiet + [level])[-60:]
        return False


class Snap:
    """The toggle button, the microphone and the countdown."""

    def __init__(self, ed):
        from PySide6.QtCore import QObject, Signal

        class Heard(QObject):
            snap = Signal()

        self.ed, self.stream = ed, None
        self.heard = Heard(ed)
        self.heard.snap.connect(self.snapped)
        self.button = ed.button("🫰  Snap to export", self.toggle)
        self.button.setCheckable(True)
        self.button.setToolTip("On: snap your fingers and it exports after 3 seconds.")

    def toggle(self, *_):
        self.start() if self.button.isChecked() else self.stop()

    def start(self):
        if not (self.ed.clips or self.ed.layers):
            self.button.setChecked(False)
            return self.ed.log("Import a video first.")
        detector = Detector()

        def listen(data, frames, when, status):
            if detector.feed(data[:, 0]):
                self.heard.snap.emit()
        try:
            import sounddevice
            self.stream = sounddevice.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                                  blocksize=BLOCK * 4, callback=listen)
            self.stream.start()
        except Exception as error:
            self.stream = None
            self.button.setChecked(False)
            return self.ed.log(f"Couldn't open the microphone: {error}")
        self.button.setChecked(True)
        self.ed.log("Snap to export: on. Snap when you're ready.")

    def stop(self):
        if self.stream:
            try:
                self.stream.stop(); self.stream.close()
            except Exception:
                pass
        self.stream = None
        self.button.setChecked(False)

    def snapped(self):
        from PySide6.QtMultimedia import QMediaPlayer
        ed = self.ed
        playing = ed.player.playbackState() == QMediaPlayer.PlayingState     # its sound is not your snap
        if not self.stream or playing or ed.busy() or ed.rendering:
            return
        self.stop()                                                          # one snap, one export
        if self.countdown():
            self.export()
        else:
            ed.log("Snap export cancelled.")

    def countdown(self, seconds=3):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(self.ed)
        box.setWindowTitle("Snap!")
        cancel = box.addButton("Cancel", QMessageBox.RejectRole)
        left = [seconds]

        def tick():
            if left[0] <= 0:
                return box.accept()
            box.setText(f"Exporting in {left[0]}…")
            left[0] -= 1
        timer = QTimer(box); timer.timeout.connect(tick); tick(); timer.start(1000)
        box.exec()
        timer.stop()
        return box.clickedButton() is not cancel

    def export(self, folder=None):
        import hulma_editor
        import hulma_project
        folder = folder or os.path.join(os.path.expanduser("~"), "Videos", "Hulma")
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, time.strftime("hulma %Y-%m-%d %H%M%S.mp4"))
        self.ed.log(f"Snap! Exporting to {out}")
        hulma_project.export(self.ed, out, hulma_editor.text_picture,
                             dict(height=1080, crf=20, fps=30, gpu=False))
        return out
