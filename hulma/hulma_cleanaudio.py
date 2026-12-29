"""Clean Audio: remove hum and noise, then balance and level a live recording."""
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

import hulma_engine as engine
from hulma_jobs import Job
import hulma_link as link
from hulma_more import sound
from hulma_uploads import TaskStack

HUM = "highpass=f=35,bandreject=f=60:width_type=h:w=3,bandreject=f=120:width_type=h:w=3"
# strength -> (tone boost, noise reduction, compressor threshold, ratio)
STRENGTHS = {"Light": (.7, .7, .16, 2.0), "Medium": (1.3, 1.0, .11, 2.8), "Strong": (2.0, 1.3, .08, 3.8)}


def eq(gain, bands):
    return ",".join(f"equalizer=f={f}:width_type=o:w=1.2:g={g * gain:.1f}" for f, g in bands)


PRESETS = {   # gentle noise removal for music: strong settings make cymbals sound watery
    "Worship band (balanced)": (8, ((80, 2), (300, -3), (3000, 2.5), (10000, 3))),
    "Singer forward": (8, ((100, -1), (300, -3), (2500, 4), (5000, 2))),
    "Drums and bass punch": (8, ((70, 4), (400, -3), (4000, 2), (10000, 2))),
    "Speech / preaching": (16, ((120, -3), (300, -2), (3000, 4))),
}


def chain(preset, strength):
    noise, bands = PRESETS[preset]
    tone, denoise, threshold, ratio = STRENGTHS[strength]
    return (f"{HUM},afftdn=nr={noise * denoise:.0f}:nf=-40:tn=1,{eq(tone, bands)},"
            f"acompressor=threshold={threshold}:ratio={ratio}:attack=15:release=200,"
            "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000")


def render(path, start, end, preset, out, strength="Medium", report=lambda percent: None):
    done = engine.ffmpeg_progress(["-ss", str(start), "-t", str(end - start), "-i", path, "-vn",
                                   "-af", chain(preset, strength), "-ac", "2", out], end - start, report)
    if done.returncode:
        raise RuntimeError(done.stderr.decode("utf-8", "replace")[-300:])


def has_sound(path):
    return b"Audio:" in engine.ffmpeg("-i", path).stderr


def targets(ed):
    """Everything with sound: videos on any track, and audio files added to the A tracks."""
    found = []                                      # (kind, item, path, from, to)
    cleaned = {s.get("link") for s in ed.sounds if s.get("cleaned")}
    for c in ed.clips:
        if c["media"]["audio"] and (not c["mute"] or c.get("aid") in cleaned):
            found.append(("video", c, c["path"], c["start"], c["end"]))
    for l in ed.layers:
        if l["kind"] == "video" and (not l.get("mute") or l.get("aid") in cleaned) and has_sound(l["path"]):
            a = l.get("src", 0.0)
            found.append(("video", l, l["path"], a, a + l["dur"] * l.get("speed", 1.0)))
    for s in ed.sounds:
        if s.get("cleaned"):
            continue                                # redone from its video above
        path, start = s.get("original") or (s["path"], s["start"])
        found.append(("sound", s, path, start, start + s["dur"] * s["speed"]))
    return found


class CleanDialog(QDialog):
    made = Signal(object, str)
    stepped = Signal(int)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.mode = ed, ""
        self.setWindowTitle("Clean audio"); self.resize(380, 240)
        box = QVBoxLayout(self)
        self.preset = QComboBox(); self.preset.addItems(PRESETS)
        self.strength = QComboBox(); self.strength.addItems(STRENGTHS); self.strength.setCurrentText("Medium")
        self.status = QLabel("Preview plays 15 seconds of the selected video or audio.")
        self.status.setWordWrap(True)
        self.tasks = TaskStack(ed.tasks.accent, ed.tasks.line)
        box.addWidget(self.preset); box.addWidget(self.strength); box.addWidget(self.status); box.addWidget(self.tasks)
        row = QHBoxLayout(); box.addLayout(row)
        self.buttons = []
        for text, mode in (("▶ Original", "original"), ("▶ Cleaned", "preview"), ("Apply", "apply")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, m=mode: self.run(m))
            row.addWidget(button); self.buttons.append(button)
        self.player, output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(output)
        self.made.connect(self.ready)
        self.stepped.connect(lambda percent: self.tasks.set("clean", percent))
        self.finished.connect(self.player.stop)

    def run(self, mode):
        ed = self.ed
        found = targets(ed)
        if not found:
            return self.status.setText("Put a video with sound on the timeline, or add an audio file to an A track, first.")
        picked = [t for t in found if t[1] is ed.audio.picked] or [t for t in found if t[1] is ed.clip()]
        current = (picked or found)[0]
        if mode == "original":
            self.player.setSource(QUrl.fromLocalFile(current[2]))
            self.player.setPosition(int(current[3] * 1000)); self.player.play()
            return
        self.mode, preset, strength = mode, self.preset.currentText(), self.strength.currentText()
        folder = Path(tempfile.gettempdir()) if mode == "preview" else Path.home() / "Videos" / "Hulma AI" / "audio"
        folder.mkdir(parents=True, exist_ok=True)
        if mode == "preview":
            jobs = [(*current[:4], min(current[4], current[3] + 15))]
        else:
            jobs = found
        for button in self.buttons:
            button.setEnabled(False)
        self.status.setText("Cleaning… long files take a while.")
        stop = Job()

        def cancel():
            stop.set()
            for button in self.buttons:
                button.setEnabled(True)
            self.status.setText("Cancelled.")
        self.tasks.start("clean", "Cleaning audio", cancel=cancel)

        def work():
            try:
                done, total, past = [], sum(j[4] - j[3] for j in jobs), 0.0
                for kind, item, path, a, b in jobs:
                    out = str(folder / f"clean_{time.time_ns()}.wav")
                    report = lambda p: stop.post(self.stepped.emit, int((past + (b - a) * p / 100) * 100 / total))
                    render(path, a, b, preset, out, strength, report)
                    done.append((kind, item, path, a, b, out))
                    past += b - a
                stop.post(self.made.emit, done, "")
            except Exception as error:
                stop.post(self.made.emit, [], str(error))
        stop.start(work)

    def ready(self, done, error):
        for button in self.buttons:
            button.setEnabled(True)
        self.tasks.finish("clean", not error)
        self.status.setText(f"Failed: {error}" if error else "")
        ed = self.ed
        if error or not self.isVisible():
            return
        if self.mode == "preview":
            self.player.setSource(QUrl.fromLocalFile(done[0][5])); self.player.play()
            return
        if ed.busy():
            return
        ed.remember()
        for kind, item, path, a, b, out in done:
            if kind == "video":
                aid = link.tag(item)
                # replace an earlier pass, or separated audio of the same video
                ed.sounds[:] = [s for s in ed.sounds if not (s.get("cleaned") and s.get("link") == aid)]
                item["mute"] = True
                ed.sounds.append(dict(sound("custom", out, 0.0, b - a), cleaned=True, link=aid, shift=a, lo=a, hi=b))
            elif any(item is s for s in ed.sounds):
                item.setdefault("original", (path, a))
                if item.get("link"):                # separated audio keeps following its video
                    video_from = item["start"] + item["shift"]
                    item.update(shift=video_from, lo=video_from, hi=video_from + (b - a))
                item.update(path=out, start=0.0)
        link.sync(ed)
        ed.timeline.update()
        ed.log("Audio cleaned. A video's cleaned sound is on A4 and follows it. Ctrl+Z to undo.")
        self.accept()


def install(ed):
    button = ed.button("Clean audio", lambda: CleanDialog(ed).exec())
    layout = ed.auto_button.parentWidget().layout()
    layout.insertWidget(layout.indexOf(ed.auto_button) + 1, button)
