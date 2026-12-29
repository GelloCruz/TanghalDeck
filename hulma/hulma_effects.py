"""The Effects tab: freeze frame, reverse, green screen and keyframes."""
import os, threading, uuid
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt, QRectF, Signal, QObject
from PySide6.QtGui import QImage
from PySide6.QtWidgets import *
import hulma_engine as engine
from hulma_jobs import Job
import hulma_cards
import hulma_fx
import hulma_project as project
import hulma_target as target


def new_file(ext):
    folder = Path(os.environ.get("APPDATA") or Path.home()) / "Hulma" / "made"   # kept: projects point here
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder / f"{uuid.uuid4().hex[:16]}{ext}")


def keyed(image, c):
    """Make the screen colour clear, with the same measure the export uses."""
    image = image.convertToFormat(QImage.Format_RGBA8888)
    h, w, stride = image.height(), image.width(), image.bytesPerLine()
    a = np.frombuffer(image.constBits(), np.uint8, h * stride).reshape(h, stride)[:, :w * 4].reshape(h, w, 4).copy()
    uv = np.array([[-.169, -.331, .5], [.5, -.419, -.081]], np.float32)
    key = np.array([int(c["chroma"][i:i + 2], 16) for i in (1, 3, 5)], np.float32)
    far = np.sqrt(((a[..., :3].astype(np.float32) @ uv.T - uv @ key) ** 2).sum(axis=-1) / (2 * 255 ** 2))
    a[..., 3] = (np.clip((far - c["sim"]) / .05, 0, 1) * 255).astype(np.uint8)
    return QImage(a.data, w, h, w * 4, QImage.Format_RGBA8888).copy()


class Effects(QObject):
    reversed_ = Signal(int, object, str)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.seen, self.pictures = ed, None, {}
        self.reversing, self.ticket = {}, 0        # layers being reversed, by a number below zero
        tab = QWidget(); box = QVBoxLayout(tab)

        def cards(*items):
            made = [hulma_cards.AnimCard(name, draw, lambda fn=fn: None if ed.busy() else fn(), tip)
                    for name, draw, fn, tip in items]
            box.addWidget(hulma_cards.grid(made))
        cards(("Freeze 3s", hulma_cards.freeze, self.freeze, "Freeze frame (3s) at playhead"),
              ("Reverse", hulma_cards.reverse, self.reverse, "Reverse clip"))
        box.addWidget(QLabel("Green screen"))
        cards(("Pick color", hulma_cards.green, self.pick, "Pick the color to remove"),
              ("Background", hulma_cards.backdrop, self.background, "Background picture"),
              ("Remove screen", hulma_cards.remove_green, lambda: self.put(chroma="", bgimg=""), "Remove green screen"))
        box.addWidget(QLabel('Removal strength'))
        self.sim = QSlider(Qt.Horizontal); self.sim.setRange(2, 50)
        self.sim.sliderPressed.connect(ed.remember)
        self.sim.valueChanged.connect(lambda v: ed.set_value("sim", v / 100))
        box.addWidget(self.sim)
        box.addWidget(QLabel("Keyframes (zoom at posisyon)"))
        cards(("Add keyframe", hulma_cards.zoom_key, self.add_key, "Add keyframe at the playhead"),
              ("Delete keys", hulma_cards.clear_keys, lambda: self.put(keys=[]), "Delete keyframes"),
              ("Default", hulma_cards.default, self.reset,
               "Reset this clip: keyframes, zoom, position and green screen"))
        box.addWidget(QLabel("Camera motion"))
        # (zoom, x as part of the width, y as part of the height) spread over the clip
        moves = {"Zoom in": ((1, 0, 0), (1.3, 0, 0)), "Zoom out": ((1.3, 0, 0), (1, 0, 0)),
                 "Slow zoom": ((1, 0, 0), (1.12, 0, 0)), "Pan left": ((1.25, .1, 0), (1.25, -.1, 0)),
                 "Pan right": ((1.25, -.1, 0), (1.25, .1, 0)), "Pan up": ((1.25, 0, .1), (1.25, 0, -.1)),
                 "Pan down": ((1.25, 0, -.1), (1.25, 0, .1)), "Punch in": ((1, 0, 0), (1.4, 0, 0), (1.4, 0, 0)),
                 "Pulse": ((1, 0, 0), (1.15, 0, 0), (1, 0, 0), (1.15, 0, 0), (1, 0, 0)),
                 "Shake": tuple((1.12, (.025, -.025)[i % 2] if 0 < i < 12 else 0, 0) for i in range(13))}
        L, C = 1.25, 1.35
        moves.update({
            "Zoom to top": ((1, 0, 0), (C, 0, .15)), "Zoom to bottom": ((1, 0, 0), (C, 0, -.15)),
            "Zoom to left": ((1, 0, 0), (C, .15, 0)), "Zoom to right": ((1, 0, 0), (C, -.15, 0)),
            "Zoom top left": ((1, 0, 0), (C, .15, .15)), "Zoom top right": ((1, 0, 0), (C, -.15, .15)),
            "Zoom bottom left": ((1, 0, 0), (C, .15, -.15)), "Zoom bottom right": ((1, 0, 0), (C, -.15, -.15)),
            "Diagonal up": ((L, -.1, .1), (L, .1, -.1)), "Diagonal down": ((L, -.1, -.1), (L, .1, .1)),
            "Zoom in and out": ((1, 0, 0), (C, 0, 0), (1, 0, 0), (1, 0, 0)), "Shrink away": ((1, 0, 0), (.6, 0, 0)),
            "Grow in": ((.6, 0, 0), (1, 0, 0), (1, 0, 0)), "Slide in left": ((1, -1, 0), (1, 0, 0), (1, 0, 0)),
            "Slide in right": ((1, 1, 0), (1, 0, 0), (1, 0, 0)), "Drop in": ((1, 0, -1), (1, 0, 0), (1, 0, 0)),
            "Rise in": ((1, 0, 1), (1, 0, 0), (1, 0, 0)), "Float": ((1.15, 0, 0), (1.15, 0, .05), (1.15, 0, 0), (1.15, 0, -.05), (1.15, 0, 0)),
            "Sway": ((1.2, 0, 0), (1.2, .06, 0), (1.2, -.06, 0), (1.2, .06, 0), (1.2, 0, 0)),
            "Heartbeat zoom": ((1, 0, 0), (1.18, 0, 0), (1, 0, 0), (1.12, 0, 0), (1, 0, 0), (1, 0, 0), (1, 0, 0))})
        self.moves = moves
        cards(*[(name, hulma_cards.motion(s[0], s[1] if name not in ("Pulse", "Shake") else (1.2, .08)),
                 lambda s=s: self.move_camera(s), name) for name, s in moves.items()])
        box.addWidget(QLabel("Colour effects"))
        cards(("No effect", hulma_cards.default, lambda: self.put(lut=""), "Remove the colour effect"),
              *[(name, hulma_fx.sample(name), lambda n=name: self.put(lut=hulma_fx.lut(n)), name) for name in hulma_fx.EFFECTS])
        self.count = QLabel(); box.addWidget(self.count); box.addStretch()
        ed.tabs.addTab(tab, "Effects")
        self.reversed_.connect(self.reverse_done)

    def put(self, **values):
        c = target.current(self.ed)
        values = {k: v for k, v in values.items() if target.supports(c, k)}
        if c and values:
            self.ed.remember(); c.update(values); self.ed.stage.refresh(); self.ed.timeline.update()
        elif c:
            self.ed.log("Para sa main video (V1) lang ang function na ito.")

    def move_camera(self, steps):
        c = target.current(self.ed)
        if not c:
            return self.ed.log("Import a video first.")
        W, H = self.ed.canvas
        a, b = c["start"], c["end"]
        if len(steps) == 3 and steps[0][0] == 1 and steps[1] == steps[2] and steps[1][0] == 1.4:                                  # punch: fast, then hold
            times = [a, min(b, a + .3), b]
        else:
            times = [a + (b - a) * i / (len(steps) - 1) for i in range(len(steps))]
        self.seen = None
        self.put(keys=[[t, z, x * W, y * H] for t, (z, x, y) in zip(times, steps)])

    def reset(self):
        self.put(keys=[], chroma="", bgimg="", sim=.18, scale=1.0, x=0.0, y=0.0)
        self.ed.sync_inspector()

    def pick(self):
        color = QColorDialog.getColor(Qt.green, self.ed)
        if color.isValid():
            self.put(chroma=color.name())

    def background(self):
        path = QFileDialog.getOpenFileName(self.ed, 'Background picture', "", "Pictures (*.png *.jpg *.jpeg *.bmp *.webp)")[0]
        if path:
            self.put(bgimg=path)

    def picture(self, path):
        if path not in self.pictures:
            self.pictures[path] = QImage(path)
        return self.pictures[path]

    def draw_background(self, p, c, W, H):
        image = self.picture(c["bgimg"]) if c["bgimg"] else None
        if image is not None and not image.isNull():
            k = max(W / image.width(), H / image.height())
            p.drawImage(QRectF((W - image.width() * k) / 2, (H - image.height() * k) / 2, image.width() * k, image.height() * k), image)

    # ----- keyframes -----
    def now(self, c):
        return min(max(self.ed.player.position() / 1000, c["start"]), c["end"])

    def follow_keys(self, c):
        """Called before drawing: when the playhead has moved, take the values from the keyframes."""
        self.count.setText(f"{len(c['keys'])} keyframe(s) on this clip")
        seen = (c["uid"], round(self.now(c), 2), len(c["keys"]))
        if c["keys"] and seen != self.seen:
            c["scale"], c["x"], c["y"] = engine.at_key(c, seen[1])
            self.ed.sync_inspector()
        self.seen = seen

    def record(self):
        """An edit on an animated clip becomes a keyframe at the playhead."""
        c = self.ed.clip()
        if c and c["keys"]:
            self.write(c)

    def write(self, c):
        t = self.now(c)
        others = [k for k in c["keys"] if abs(k[0] - t) > .1]
        c["keys"] = sorted(others + [[t, c["scale"], c["x"], c["y"]]])     # a new list: split clips share the old one
        self.seen = (c["uid"], round(t, 2), len(c["keys"]))

    def add_key(self):
        c = self.ed.clip()
        if c:
            self.ed.remember(); self.write(c); self.ed.stage.refresh(); self.ed.timeline.update()
            self.count.setText(f"{len(c['keys'])} keyframe(s) on this clip")

    # ----- freeze and reverse -----
    def freeze(self):
        ed, c = self.ed, target.current(self.ed)
        if target.is_layer(c):
            return self.freeze_layer(c)
        if not c:
            return
        at, png = self.now(c), new_file(".png")
        engine.ffmpeg("-ss", f"{max(c['start'], min(at, c['end'] - .1)):.3f}", "-i", c["path"], "-frames:v", "1", png)
        if not os.path.exists(png):
            return ed.log('Could not get the frame.')
        media = engine.load_media(png)
        ed.remember()
        still = engine.copy_clip(c, media=media, path=media["path"], start=0.0, end=3.0, speed=1.0, keys=[],
                                 text="", fadein=0.0, fadeout=0.0, stab=False, mute=False)
        n = ed.current
        if at >= c["end"] - .1:
            ed.clips.insert(n + 1, still)
            n += 1
        elif at <= c["start"] + .1:
            ed.clips.insert(n, still)
        else:
            ed.clips[n:n + 1] = [dict(c, end=at, fadeout=0.0), still, engine.copy_clip(c, start=at, text="", fadein=0.0)]
            n += 1
        ed.select(n)

    def freeze_layer(self, l):
        ed, at = self.ed, self.ed.position() - l["start"]
        if l["kind"] != "video" or not 0 <= at <= l["dur"]:
            return ed.log("Pumili ng video layer at ilagay ang playhead sa loob nito.")
        src, speed, png = l.get("src", 0.0), l.get("speed", 1.0), new_file(".png")
        engine.ffmpeg("-ss", f"{src + min(at, l['dur'] - .1) * speed:.3f}", "-i", l["path"], "-frames:v", "1", png)
        if not os.path.exists(png):
            return ed.log('Could not get the frame.')
        ed.remember()
        still = {k: v for k, v in l.items() if k not in ("src", "aid", "keys")}
        still.update(kind="image", path=png, start=l["start"] + at, dur=3.0)
        rest = dict(l, start=l["start"] + at + 3.0, dur=l["dur"] - at, src=src + at * speed)
        for other in ed.layers:                     # what comes later in this lane moves along
            if other is not l and other.get("lane") == l.get("lane") and other["start"] >= l["start"] + l["dur"] - .01:
                other["start"] += 3.0
        l["dur"] = at
        ed.layers[:] = [o for o in ed.layers if o is not l or at > .05]
        ed.layers.extend([still] + ([rest] if rest["dur"] > .05 else []))
        ed.focus = still
        ed.extra.sync(); ed.lanes.fit(); ed.timeline.fit(); ed.sync_inspector(); ed.stage.refresh()

    def reverse(self):
        ed, c = self.ed, target.current(self.ed)
        if target.is_layer(c):
            if c["kind"] != "video":
                return ed.log("Video lang ang nare-reverse.")
            self.ticket -= 1
            self.reversing[self.ticket] = c
            a = c.get("src", 0.0)
            c = dict(uid=self.ticket, path=c["path"], start=a, end=a + c["dur"] * c.get("speed", 1.0),
                     media=dict(audio=b"Audio:" in engine.ffmpeg("-i", c["path"]).stderr))
        if not c:
            return
        if c["end"] - c["start"] > 60:
            return ed.log('Only up to 60 seconds can be reversed. Cut the clip first.')
        ed.player.pause(); ed.log('Reversing the clip…')
        ed.exporting = True; ed.freeze(True)
        job, stop = dict(c), Job()

        def cancel():
            stop.set()
            ed.exporting = False; ed.freeze(False)
            ed.log("Reverse cancelled.")
        ed.tasks.start("reverse", "Reversing the clip", cancel=cancel)

        def report(percent):
            stop.post(ed.tasks.set, "reverse", percent)

        def work():
            try:
                out = new_file(".mp4")
                sound = ["-af", "areverse", "-c:a", "aac"] if job["media"]["audio"] else ["-an"]
                done = engine.ffmpeg_progress(["-ss", f"{job['start']:.3f}", "-t", f"{job['end'] - job['start']:.3f}", "-i", job["path"],
                                     "-vf", "scale='min(1920,iw)':-2,reverse,format=yuv420p", "-c:v", "libx264",
                                     "-preset", "veryfast", "-crf", "18", "-g", "15", *sound, out], job["end"] - job["start"], report)
                if done.returncode:
                    raise RuntimeError('Could not reverse the video.')
                stop.post(self.reversed_.emit, job["uid"], engine.load_media(out, stop.check), "")
            except Exception as error:
                stop.post(self.reversed_.emit, job["uid"], None, str(error))
        stop.start(work)

    def reverse_done(self, uid, media, error):
        ed = self.ed
        ed.exporting = False; ed.freeze(False)
        ed.tasks.finish("reverse", not error)
        if uid < 0:
            l = self.reversing.pop(uid, None)
            if error or not any(l is o for o in ed.layers):
                return ed.log(error or "Wala na ang layer na nire-reverse.")
            ed.remember()
            l.update(path=media["path"], src=0.0)
            ed.extra.sync(); ed.stage.refresh()
            return ed.log('Done. Press Ctrl+Z to undo.')
        n = next((i for i, c in enumerate(ed.clips) if c["uid"] == uid), -1)
        if error or n < 0:
            return ed.log(error)
        ed.remember()
        c = ed.clips[n]
        keys = sorted([max(0.0, c["end"] - k[0]), *k[1:]] for k in c["keys"])
        c.update(media=media, path=media["path"], start=0.0, end=media["dur"], keys=keys)
        ed.layout_ = project.layout(ed)             # same length, so text and audio stay put
        ed.select(n)
        ed.log('Done. Press Ctrl+Z to undo.')
