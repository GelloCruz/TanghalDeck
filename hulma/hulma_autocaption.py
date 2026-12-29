"""Imported audio gets captions by itself, over a black screen when the timeline has no video."""
import os, time
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QObject, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog, QHBoxLayout, QLabel)

import hulma_engine as engine
from hulma_jobs import Job
from hulma_more import file_length, sound

def to_bin(ed, path):
    """An imported song waits in Media; nothing goes on the timeline yet."""
    full = file_length(path)
    if not full:
        return ed.log(f"Could not open {os.path.basename(path)}")
    cover = np.full((54, 96, 3), (45, 36, 66), np.uint8)
    for n, h in enumerate((10, 22, 34, 18, 40, 26, 14, 30, 20, 8)):
        cover[27 - h // 2:27 + h // 2, 10 + n * 8:14 + n * 8] = (242, 169, 59)
    media = dict(kind="audio", path=path, name=os.path.basename(path), dur=full, audio=True, rate=1,
                 frames=np.stack([cover]), env=np.zeros(0, np.float32))
    import hulma_studio
    hulma_studio.tile(ed, media, QImage(cover.data, 96, 54, 96 * 3, QImage.Format_RGB888).copy())
    ed.log(f"Added to Media: {media['name']}. Drag it to the timeline when ready.")


def picture_media(item):
    media = getattr(item, "media", None)
    return None if media is None or media.get("kind") == "audio" else media


def place_audio(ed, media, at, kind="music"):
    """The whole song at volume 1: no trimming, no fades, never turned down."""
    ed.remember()
    ed.sounds.append(sound(kind, media["path"], max(0.0, at), media["dur"], vol=1.0, fadein=0.0, fadeout=0.0,
                           noduck=True))
    ed.autocap.placed(ed.sounds[-1])
    ed.timeline.fit()
    ed.timeline.update()


def drop_audio(ed, media, x, y):
    tl = ed.timeline
    row = int((y - tl.VIDEO_TOP - tl.VIDEO_H - 6) // (tl.AUDIO_H + 6))
    kind = tl.AUDIO_ROWS[row][1] if 0 <= row < len(tl.AUDIO_ROWS) else "music"
    empty = not (ed.clips or ed.sounds)
    place_audio(ed, media, 0.0 if empty else (x - 10) / tl.scale(), kind)


LANGUAGES = (("Tagalog / Taglish", "tl"), ("English", "en"), ("Auto detect", ""))


def folder():
    path = Path(os.environ.get("APPDATA") or Path.home()) / "Hulma" / "backgrounds"
    path.mkdir(parents=True, exist_ok=True)
    return path


def background(size, color="#000000", picture=""):
    """Twice as tall as wide, so it still covers the screen after the aspect ratio changes."""
    W, H = size
    image = QImage(W, W * 2, QImage.Format_RGB32)
    image.fill(QColor(color))
    if picture:
        source = QImage(picture)
        if source.isNull():
            raise ValueError("Could not open that picture.")
        fitted = source.scaled(W, H, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p = QPainter(image)                      # fill what is on screen; the rest keeps the colour
        p.setClipRect(0, (W * 2 - H) // 2, W, H)
        p.drawImage((W - fitted.width()) // 2, (W * 2 - fitted.height()) // 2, fitted)
        p.end()
    path = folder() / f"bg_{time.time_ns()}.png"
    if not image.save(str(path)):
        raise ValueError("Could not save the background.")
    return str(path)


class AutoCaption(QObject):
    heard = Signal(object, object, str)          # sound, [(start, length, text)], error

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.waiting, self.running = ed, [], False
        self.heard.connect(self.place)

    def controls(self, box):
        ed = self.ed
        self.on = QCheckBox("Auto caption imported audio")
        self.on.setChecked(False)          # captions only when asked (right-click > Auto Caption)
        self.language = QComboBox()
        for name, code in LANGUAGES:
            self.language.addItem(name, code)
        row = QHBoxLayout()
        row.addWidget(QLabel("Caption language"))
        row.addWidget(self.language, 1)
        box.addWidget(self.on)
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(ed.button("Background color", self.pick_color, edits=True))
        row.addWidget(ed.button("Background picture", self.pick_picture, edits=True))
        box.addLayout(row)

    # ----- transcribing -----
    def placed(self, sound):
        """A song was put on the timeline: keep all of it playable, then caption it."""
        if sound.get("kind") == "sfx":
            return
        self.cover(sound["at"], sound["dur"])      # black screen wherever there is no video
        self.ed.extra.sync()
        self.ed.stage.refresh()
        self.queue(sound)

    def queue(self, sound):
        if not self.on.isChecked() or sound.get("kind") == "sfx":
            return
        self.waiting.append(sound)
        QTimer.singleShot(0, self.next)

    def next(self):
        if self.running or not self.waiting:
            return
        if self.ed.busy():                       # an export or AI edit is running: try again soon
            return QTimer.singleShot(1000, self.next)
        sound = self.waiting.pop(0)
        if not any(s is sound for s in self.ed.sounds):
            return self.next()
        self.running = True
        ed, stop = self.ed, Job()
        ed.exporting = True
        ed.freeze(True)

        def cancel():
            stop.set()
            self.waiting.clear()
            self.release()
            ed.log("Captions cancelled.")
        ed.tasks.start("songcaptions", "Captioning " + os.path.basename(sound["path"]), cancel=cancel)
        language = self.language.currentData()
        args = dict(sound)

        def work():
            try:
                import hulma_hear, hulma_smart
                speed = args.get("speed") or 1.0
                a = args.get("start", 0.0)
                b = min(a + args["dur"] * speed, file_length(args["path"]))
                words = hulma_hear.words(args["path"], a, b, ed.tmp, language=language, vad=False)
                found = [(args["at"] + s / speed, max(.3, e - s) / speed, text)
                         for s, e, text in hulma_smart.units(words, most=6)]
                stop.post(self.heard.emit, sound, found, "")
            except Exception as error:
                stop.post(self.heard.emit, sound, [], str(error))
        stop.start(work)

    def release(self):
        self.running = False
        self.ed.exporting = False
        self.ed.freeze(False)

    def place(self, sound, found, error):
        ed = self.ed
        ed.tasks.finish("songcaptions", not error)
        self.release()
        if error:
            ed.log(f"No captions were made. {error}")
        ed.remember()
        if found:
            key = f"{sound['path']}|{sound['at']:.2f}"
            ed.layers[:] = [l for l in ed.layers if l.get("song") != key]
            for start, dur, text in found:
                ed.layers.append(dict(kind="text", path="", text=text, start=start, dur=dur, x=0.0, y=0.0,
                                      scale=1.0, auto=True, song=key, color="#ffffff", bg="#000000"))
            ed.log(f"{len(found)} caption(s) added. Check the words, then edit them in Layers.")
        elif not error:
            ed.log("No words were heard in this audio.")
        ed.extra.sync()
        ed.timeline.update()
        ed.stage.refresh()
        QTimer.singleShot(0, self.next)

    # ----- the screen behind the captions -----
    def cover(self, start, dur):
        ed = self.ed
        end = start + dur
        old = next((l for l in ed.layers if l.get("capbg")), None)
        if old:
            first = min(old["start"], start)
            old["dur"] = max(old["start"] + old["dur"], end) - first
            old["start"] = first
            return
        ed.lanes.assign()
        for layer in ed.layers:                  # make room underneath everything
            layer["lane"] += 1
        ed.layers.insert(0, dict(kind="image", path=background(ed.canvas), text="", start=start, dur=dur,
                                 x=0.0, y=0.0, scale=1.0, lane=0, capbg=True))

    def change(self, color="#000000", picture=""):
        ed = self.ed
        layer = next((l for l in ed.layers if l.get("capbg")), None)
        if not layer:
            return ed.log("There is no caption background yet. Import audio into an empty timeline first.")
        try:
            path = background(ed.canvas, color, picture)
        except ValueError as error:
            return ed.log(str(error))
        ed.remember()
        layer["path"] = path
        ed.extra.sync()
        ed.stage.refresh()

    def pick_color(self):
        color = QColorDialog.getColor(QColor("#000000"), self.ed)
        if color.isValid():
            self.change(color.name())

    def pick_picture(self):
        path = QFileDialog.getOpenFileName(self.ed, "Background picture", "",
                                           "Pictures (*.png *.jpg *.jpeg *.bmp *.webp)")[0]
        if path:
            self.change(picture=path)
