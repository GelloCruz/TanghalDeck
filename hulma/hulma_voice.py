"""AI Voice: choose a narrator, preview it, then add it to A2 with captions (uses edge-tts)."""
import asyncio
import os
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal, QObject, QEvent, QMimeData, QPoint, QTimer
from PySide6.QtGui import QDrag
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QPlainTextEdit, QPushButton, QVBoxLayout)

import hulma_engine as engine
from hulma_jobs import Job
from hulma_more import sound, file_length

STYLES = {"Normal": ("+0%", "+0Hz"), "Storytelling (slow, low)": ("-10%", "-4Hz"),
          "Energetic / TikTok": ("+15%", "+6Hz"), "News": ("+5%", "-2Hz"), "Deep": ("-5%", "-15Hz")}


def say(text, voice, rate, pitch, path):
    """Speak text into path, then trim the silence edge-tts leaves at both ends."""
    import edge_tts
    raw = path + ".raw.mp3"
    asyncio.run(edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(raw))
    trim = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse"
    engine.ffmpeg("-y", "-i", raw, "-af", f"{trim},{trim}", "-b:a", "128k", path)
    full = file_length(raw)
    if full <= 0:
        raise RuntimeError("The voice service returned no audio. Try another voice or check the internet.")
    if file_length(path) >= full * .5:          # a much shorter result means trimming ate the speech
        os.remove(raw)
    else:
        os.replace(raw, path)          # trimming failed: keep the untouched voice


def mood(text, rate, pitch):
    """A little variety from punctuation. This is not real emotion."""
    speed, tone = int(rate[:-1]), int(pitch[:-2])
    if text.endswith("!"):
        speed, tone = speed + 6, tone + 8
    elif text.endswith("?"):
        tone += 6
    elif text.endswith(("...", "…")):
        speed, tone = speed - 10, tone - 5
    return f"{speed:+d}%", f"{tone:+d}Hz"


class VoiceDialog(QDialog):
    listed = Signal(object, str)
    made = Signal(str, bool, str)          # path, is_preview, error
    stepped = Signal(int)
    narrated = Signal(object, str)           # [(start, path)], error

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.voices, self.text_used = ed, [], ""
        self.setWindowTitle("AI Voice"); self.resize(460, 520)
        box = QVBoxLayout(self)
        self.text = QPlainTextEdit(); self.text.setPlaceholderText("Type what the voice should say…")
        self.search = QLineEdit(); self.search.setPlaceholderText("Search: fil, en-US, female…")
        self.list = QListWidget()
        self.style_box = QComboBox(); self.style_box.addItems(STYLES)
        self.captions = QCheckBox("Add captions"); self.captions.setChecked(True)
        self.status = QLabel("Loading voices…")
        row = QHBoxLayout()
        self.preview_button = QPushButton("▶  Preview")
        self.add_button = QPushButton("Add to project"); self.add_button.setObjectName("primary")
        self.cancel_button = QPushButton("✕  Cancel"); self.cancel_button.hide()
        self.cancel_button.clicked.connect(self.cancel)
        row.addWidget(self.preview_button); row.addWidget(self.add_button); row.addWidget(self.cancel_button)
        for widget in (self.text, self.search, self.list, self.style_box, self.captions, self.status):
            box.addWidget(widget)
        self.read_captions = QCheckBox("Read the captions on the timeline")
        self.replace = QCheckBox("Replace the video's original voice"); self.replace.setChecked(True)
        self.read_captions.toggled.connect(self.caption_mode)
        box.addWidget(self.read_captions); box.addWidget(self.replace)
        self.replace.setVisible(False)
        self.narrated.connect(self.place_narration)
        self.stepped.connect(lambda percent: self.status.setText(f"Generating voice… {percent}%"))
        box.addLayout(row)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.search.textChanged.connect(self.filter)
        self.preview_button.clicked.connect(lambda: self.make(True))
        self.add_button.clicked.connect(lambda: self.make(False))
        self.listed.connect(self.show_voices); self.made.connect(self.ready)
        self.finished.connect(self.player.stop)
        threading.Thread(target=self.load, daemon=True).start()

    def load(self):
        try:
            import edge_tts
            self.listed.emit(asyncio.run(edge_tts.list_voices()), "")
        except Exception as error:
            self.listed.emit([], f"edge-tts and internet are required ({error})")

    def show_voices(self, voices, error):
        # Filipino first, then English, then every other language
        order = lambda v: (not v["Locale"].startswith("fil"), not v["Locale"].startswith("en"), v["ShortName"])
        self.voices = sorted(voices, key=order)
        self.filter(self.search.text())
        self.status.setText(error or f"{len(voices)} voices")

    def filter(self, words):
        self.list.clear()
        for v in self.voices:
            label = f'{v["ShortName"].split("-", 2)[-1].replace("Neural", "")} · {v["Locale"]} · {v["Gender"]}'
            if all(w in label.lower().split() if w in ("male", "female") else w in label.lower()
                   for w in words.lower().split()):
                self.list.addItem(label)
                self.list.item(self.list.count() - 1).setData(Qt.UserRole, v["ShortName"])
        self.list.setCurrentRow(0)

    def caption_mode(self, on):
        self.text.setEnabled(not on); self.captions.setVisible(not on); self.replace.setVisible(on)

    def phrases(self):
        """Join neighbouring captions into sentences so the voice does not sound choppy."""
        found = []
        for l in sorted((l for l in self.ed.layers if l.get("auto")), key=lambda l: l["start"]):
            start, end, text = l["start"], l["start"] + l["dur"], l["text"].strip()
            last = found[-1] if found else None
            if last and start - last[1] < .4 and end - last[0] < 9 and not last[2].endswith((".", "!", "?")):
                last[1], last[2] = end, f"{last[2]} {text}"
            elif text:
                found.append([start, end, text])
        return found

    def narrate(self, voice):
        phrases = self.phrases()
        if not phrases:
            return self.status.setText("No auto captions. Run auto caption first.")
        folder = Path.home() / "Videos" / "Hulma AI" / "voices"
        folder.mkdir(parents=True, exist_ok=True)
        rate, pitch = STYLES[self.style_box.currentText()]
        self.busy(True)
        stop = self.job = Job()

        def work():
            try:
                done = []
                for n, (start, end, text) in enumerate(phrases):
                    stop.post(self.stepped.emit, n * 100 // len(phrases))
                    path = str(folder / f"voice_{time.time_ns()}.mp3")
                    speed, tone = mood(text, rate, pitch)
                    say(text, voice, speed, tone, path)
                    over = file_length(path) / max(.5, end - start)
                    if over > 1.05:                     # speak faster so it fits its caption
                        faster = min(20, int((over * (1 + int(speed[:-1]) / 100) - 1) * 100))   # faster gets unclear
                        say(text, voice, f"{faster:+d}%", tone, path)
                    done.append((start, path))
                stop.post(self.narrated.emit, done, "")
            except Exception as error:
                stop.post(self.narrated.emit, [], str(error))
        stop.start(work)

    def place_narration(self, done, error):
        self.busy(False)
        if error:
            return self.status.setText(f"Failed: {error}")
        ed = self.ed
        if not self.isVisible() or ed.busy():
            return
        done = [(start, path) for start, path in done if file_length(path) > 0]
        if not done:
            return self.status.setText("No audio was made. Try another voice.")
        ed.remember()
        originals = {c["path"] for c in ed.clips} if self.replace.isChecked() else set()
        ed.sounds[:] = [s for s in ed.sounds
                        if not s.get("ai_caption") and not (s.get("kind") == "voice" and s["path"] in originals)]
        if originals:
            for c in ed.clips:
                c["mute"] = True
        free = 0.0
        for start, path in done:
            start = max(start, free)                  # never let two lines talk at once
            free = start + file_length(path) + .05
            ed.sounds.append(dict(sound("voice", path, start, file_length(path)), ai_caption=True))
        ed.log(f"AI Voice: {len(done)} audio clip(s) on A2.")
        headers = getattr(ed, "headers", None)
        if headers and headers.silent("voice"):
            ed.log("A2 is muted (or another track is soloed). Turn off M/S to hear it.")
        ed.timeline.update()
        self.accept()

    def make(self, preview):
        item, text = self.list.currentItem(), self.text.toPlainText().strip()
        if item and not preview and self.read_captions.isChecked():
            return self.narrate(item.data(Qt.UserRole))
        if not item or (not text and not preview):
            return self.status.setText("Choose a voice and type some text.")
        if preview:
            text = text[:200] or "Hello! This is how my voice sounds."
        folder = Path(tempfile.gettempdir()) if preview else Path.home() / "Videos" / "Hulma AI" / "voices"
        folder.mkdir(parents=True, exist_ok=True)
        path = str(folder / f"voice_{time.time_ns()}.mp3")
        self.text_used = text
        rate, pitch = STYLES[self.style_box.currentText()]
        self.busy(True)
        voice = item.data(Qt.UserRole)
        stop = self.job = Job()

        def work():
            try:
                say(text, voice, rate, pitch, path)
                stop.post(self.made.emit, path, preview, "")
            except Exception as error:
                stop.post(self.made.emit, path, preview, str(error))
        stop.start(work)

    def cancel(self):
        self.job.set()
        self.busy(False)
        self.status.setText("Cancelled.")

    def busy(self, on):
        self.preview_button.setEnabled(not on); self.add_button.setEnabled(not on)
        self.cancel_button.setVisible(on)
        self.status.setText("Generating voice…" if on else "")

    def ready(self, path, preview, error):
        self.busy(False)
        if error:
            return self.status.setText(f"Failed: {error}")
        if not self.isVisible():
            return
        if preview:
            self.player.setSource(QUrl.fromLocalFile(path)); self.player.play()
            return
        length, ed = file_length(path), self.ed
        if not length or ed.busy():
            return self.status.setText("Cannot add it right now. Try again.")
        ed.remember()
        at = ed.position()
        ed.sounds.append(sound("voice", path, at, length))
        if self.captions.isChecked():
            add_captions(ed, self.text_used, at, length)
        ed.timeline.update(); ed.stage.refresh()
        self.accept()


def add_captions(ed, text, at, length):
    """Short lines, timed in proportion to their length (approximate)."""
    lines, line = [], []
    for word in text.split():
        line.append(word)
        if len(line) >= 6 or word[-1] in ".!?":
            lines.append(" ".join(line)); line = []
    if line:
        lines.append(" ".join(line))
    total = sum(map(len, lines))
    for words in lines:
        dur = length * len(words) / total
        ed.extra.add("text", text=words, start=at, dur=dur, font="Arial", color="#ffffff",
                     outline="#17120c", bg="#66000000")
        at += dur


MIME = "application/x-hulma-ai-voice"


class DragVoice(QObject):
    """Drag the AI Voice button onto the timeline to have the captions read out."""
    def __init__(self, ed, button):
        super().__init__(ed)
        self.ed, self.button, self.pressed = ed, button, QPoint()
        button.installEventFilter(self)
        ed.timeline.installEventFilter(self)

    def eventFilter(self, obj, e):
        kind = e.type()
        if obj is self.button:
            if kind == QEvent.MouseButtonPress:
                self.pressed = e.position().toPoint()
            elif kind == QEvent.MouseMove and e.buttons() & Qt.LeftButton \
                    and (e.position().toPoint() - self.pressed).manhattanLength() > 12:
                self.button.setDown(False)
                drag, data = QDrag(self.button), QMimeData()
                data.setData(MIME, b"1"); drag.setMimeData(data)
                drag.exec(Qt.CopyAction)
                return True
        elif kind in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop) and e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()
            if kind == QEvent.Drop:
                QTimer.singleShot(0, lambda: open_dialog(self.ed, True))
            return True
        return False


def open_dialog(ed, read_captions=False):
    dialog = VoiceDialog(ed)
    dialog.read_captions.setChecked(read_captions)
    dialog.exec()


def install(ed):
    button = ed.button("AI Voice", lambda: open_dialog(ed))
    button.setToolTip("Click, or drag onto the timeline to read the captions")
    layout = ed.auto_button.parentWidget().layout()
    layout.insertWidget(layout.indexOf(ed.auto_button) + 1, button)
    ed.voice_drag = DragVoice(ed, button)
