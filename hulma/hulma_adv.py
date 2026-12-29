"""Advanced tab: face tracking for blur, background removal, speed ramp, curves, colour wheels and thumbnail."""
import time
import math, os, threading
import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QObject
from PySide6.QtGui import QPainter, QPen, QColor, QConicalGradient
from PySide6.QtWidgets import *
import hulma_engine as engine
import hulma_effects as effects
import hulma_project as project
import hulma_target as target

RAMPS = {"Slow → Fast": (.5, 1, 2), "Fast → Slow": (2, 1, .5), 'Ease in-out (slow middle)': (2, 1, .4, 1, 2),
         'Fast in the middle': (.6, 1, 3, 1, .6)}
FLAT = [0, .25, .5, .75, 1]


def write_cube(curve, wheels, size=17):
    """curve = [all, red, green, blue]. Curves first, then a tint for shadows, midtones and highlights."""
    grid = np.linspace(0, 1, size)
    b, g, r = np.meshgrid(grid, grid, grid, indexing="ij")
    out = []
    for i, channel in enumerate((r, g, b)):
        v = np.interp(np.interp(channel, FLAT, curve[0]), FLAT, curve[i + 1])
        low, mid, high = (np.hypot(x, y) * np.cos(np.arctan2(y, x) - i * 2.0944) for x, y in wheels)
        out.append(np.clip(v + .25 * (low * (1 - v) ** 2 + mid * 4 * v * (1 - v) + high * v ** 2), 0, 1))
    path = effects.new_file(".cube")
    np.savetxt(path, np.stack(out, axis=-1).reshape(-1, 3), fmt="%.5f", header=f"LUT_3D_SIZE {size}", comments="")
    return path


class Curve(QWidget):
    def __init__(self, done):
        super().__init__()
        self.done, self.pick = done, None
        self.load(None)
        self.setFixedSize(200, 140)

    def load(self, saved):
        if saved and not isinstance(saved[0], list):          # saved by the earlier one-curve version
            saved = [saved, FLAT, FLAT, FLAT]
        self.all = [list(v) for v in (saved or [FLAT] * 4)]
        self.show_channel(getattr(self, "channel", 0))

    def show_channel(self, i):
        self.channel, self.values = i, self.all[i]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#121110"))
        points = [QPointF(8 + i * 46, 132 - v * 124) for i, v in enumerate(self.values)]
        p.setPen(QPen(QColor(("#f2a93b", "#e5604d", "#5fbf5f", "#4da3ff")[self.channel]), 2)); p.drawPolyline(points)
        for at in points:
            p.drawEllipse(at, 4, 4)

    def mousePressEvent(self, e):
        self.pick = min(4, max(0, round((e.position().x() - 8) / 46)))
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if self.pick is not None:
            self.values[self.pick] = min(1.0, max(0.0, (132 - e.position().y()) / 124)); self.update()

    def mouseReleaseEvent(self, _):
        self.pick = None; self.done()


class Wheel(QWidget):
    def __init__(self, done):
        super().__init__()
        self.done, self.value = done, (0.0, 0.0)
        self.setFixedSize(84, 84)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        g = QConicalGradient(42, 42, 0)
        for i in range(7):
            g.setColorAt(i / 6, QColor.fromHsv(i * 60 % 360, 170, 200))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QRectF(2, 2, 80, 80))
        p.setPen(QPen(Qt.black, 2)); p.setBrush(Qt.white)
        p.drawEllipse(QPointF(42 + self.value[0] * 40, 42 - self.value[1] * 40), 5, 5)

    def mouseMoveEvent(self, e):
        x, y = (e.position().x() - 42) / 40, (42 - e.position().y()) / 40
        k = max(1.0, (x * x + y * y) ** .5)
        self.value = (x / k, y / k); self.update()

    mousePressEvent = mouseMoveEvent

    def mouseReleaseEvent(self, _):
        self.done()


class Advanced(QObject):
    percent = Signal(int)
    note = Signal(str)
    finished = Signal(int, object, str)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed = ed
        self.percent.connect(lambda v: self.bar.setValue(v))
        self.finished.connect(self.cutout_done)
        page = QWidget(); box = QVBoxLayout(page)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(page)
        ed.tabs.addTab(scroll, "Advanced")

        def button(text, fn):
            box.addWidget(ed.button(text, fn, edits=True))
        button('Motion tracking: follow the selected blur', self.track)
        button('Remove background (no green screen)', self.cutout)
        button('Save thumbnail', self.thumbnail)
        ramp = QComboBox(); ramp.addItems(list(RAMPS)); box.addWidget(ramp)
        button('Apply speed ramp to clip', lambda: self.ramp(ramp.currentText()))
        box.addWidget(QLabel("Curve (dark → light)"))
        channel = QComboBox(); channel.addItems(['All', "Red", "Green", "Blue"]); box.addWidget(channel)
        self.curve = Curve(self.grade); box.addWidget(self.curve)
        channel.currentIndexChanged.connect(self.curve.show_channel)
        box.addWidget(QLabel("Color wheels: Shadows · Midtones · Highlights"))
        row = QHBoxLayout(); box.addLayout(row)
        self.wheels = [Wheel(self.grade) for _ in range(3)]
        for w in self.wheels:
            row.addWidget(w)
        button('Reset curve and wheels', self.reset)
        box.addStretch()
        self.shown = None

    # ----- colour -----
    def grade(self):
        c = target.current(self.ed)
        if not target.supports(c, "gradecube") or self.ed.busy():
            return
        curve, wheels = [list(v) for v in self.curve.all], [w.value for w in self.wheels]
        self.ed.remember()
        c.update(grade=[curve, wheels], gradecube=write_cube(curve, wheels))
        self.shown = (id(c), c["gradecube"]); self.ed.stage.refresh()

    def reset(self):
        c = target.current(self.ed)
        if c:
            self.ed.remember(); c.update(grade=None, gradecube=""); self.ed.stage.refresh()

    def tick(self):
        """Show the settings of whichever clip is current."""
        c = target.current(self.ed)
        seen = (id(c), c.get("gradecube", "")) if c else None
        if seen != self.shown:
            self.shown = seen
            curve, wheels = (c and c.get("grade")) or (None, [(0, 0)] * 3)
            self.curve.load(curve)
            for w, v in zip(self.wheels, wheels):
                w.value = tuple(v); w.update()

    # ----- speed ramp: the clip becomes short pieces, each with its own speed -----
    def ramp(self, name):
        ed, c = self.ed, self.ed.clip()
        if not c:
            return
        n = min(24, int((c["end"] - c["start"]) / .25))
        if n < 8:
            return ed.log('The clip is too short for a speed ramp.')
        shape = RAMPS[name]
        step = (c["end"] - c["start"]) / n
        speeds = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(shape)), shape)
        pieces = [engine.copy_clip(c, start=c["start"] + i * step, end=c["start"] + (i + 1) * step, speed=round(float(s), 2),
                                   trans=c["trans"] if i == 0 else "", text=c["text"] if i == 0 else "",
                                   fadein=c["fadein"] if i == 0 else 0.0, fadeout=c["fadeout"] if i == n - 1 else 0.0)
                  for i, s in enumerate(speeds)]
        ed.remember()
        ed.clips[ed.current:ed.current + 1] = pieces
        ed.select(ed.current); ed.timeline.fit()

    # ----- tracking -----
    def view(self, c, src, W0, H0):
        """Where the clip sits at source time src: pixels scale, turn, centre offset."""
        W, H = self.ed.canvas
        scale, x, y = engine.at_key(c, src) if c["keys"] else (c["scale"], c["x"], c["y"])
        k = (max if self.ed.vertical and not c["blurbg"] else min)(W / W0, H / H0) * scale
        a = math.radians(c["rot"])
        return k, math.cos(a), math.sin(a), x, y

    def track(self):
        ed, l, c = self.ed, self.ed.extra.current(), self.ed.clip()
        if not c or not l or l["kind"] != "blur":
            return ed.log('Add a face blur (More tab), select it, then press again.')
        began = ed.position()
        if not 0 <= began - l["start"] < l["dur"]:
            return ed.log('Move the playhead to where the blur is visible.')
        try:
            import cv2
        except ImportError:
            return ed.log('Required: pip install opencv-python-headless')
        video = cv2.VideoCapture(c["path"])
        src = ed.fx.now(c)

        def read(t):
            video.set(cv2.CAP_PROP_POS_MSEC, (src + (t - began) * c["speed"]) * 1000)
            return video.read()
        ok, frame = read(began)
        if not ok:
            return ed.log('Could not read the video.')
        H0, W0 = frame.shape[:2]
        W = ed.canvas[0]
        mx, my = (-1 if c["flip"] else 1), (-1 if c["flipv"] else 1)
        k, cos, sin, x0, y0 = self.view(c, src, W0, H0)
        dx, dy = l["x"] - x0, l["y"] - y0
        cx, cy = (dx * cos + dy * sin) / k * mx + W0 / 2, (dy * cos - dx * sin) / k * my + H0 / 2
        bw, bh = W * l["scale"] / k, W * l["scale"] * l["ratio"] / k        # box size in source pixels
        x, y = int(max(0, cx - bw / 2)), int(max(0, cy - bh / 2))
        first = frame[y:int(min(H0, cy + bh / 2)), x:int(min(W0, cx + bw / 2))].copy()
        if min(first.shape[:2]) < 8:
            return ed.log('The blur is not inside the video.')
        h, w = first.shape[:2]
        clip_at = sum(map(engine.length, ed.clips[:ed.current]))
        low, high = max(l["start"], clip_at), min(l["start"] + l["dur"], clip_at + engine.length(c))
        found, biggest = {}, k
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for step in (.1, -.1):                      # forward, then backward from the same spot
                t, px, py, patch = began, x, y, first
                while low - .001 <= t <= high:
                    ok, frame = read(t)
                    if not ok:
                        break
                    left, top = max(0, px - w), max(0, py - h)
                    area = frame[top:py + 2 * h, left:px + 2 * w]
                    if area.shape[0] < h or area.shape[1] < w:
                        break
                    _, score, _, best = cv2.minMaxLoc(cv2.matchTemplate(area, patch, cv2.TM_CCOEFF_NORMED))
                    if score < .4:
                        ed.log(f"Lost the target at {engine.clock(t)}. Fix the blur there and try again.")
                        break
                    px, py = left + best[0], top + best[1]
                    if score > .7:
                        patch = frame[py:py + h, px:px + w].copy()
                    k, cos, sin, x0, y0 = self.view(c, src + (t - began) * c["speed"], W0, H0)
                    u, v = (px + w / 2 - W0 / 2) * k * mx, (py + h / 2 - H0 / 2) * k * my
                    found[round(t - l["start"], 3)] = (u * cos - v * sin + x0, u * sin + v * cos + y0)
                    biggest = max(biggest, k)
                    t += step
        finally:
            QApplication.restoreOverrideCursor()
        if found:
            ed.remember()
            size = bw * biggest / W                     # large enough at the closest zoom
            new = [[t, size, *found[t]] for t in sorted(found)]
            old = [q for q in l.get("keys", []) if not new[0][0] - .05 <= q[0] <= new[-1][0] + .05]
            l.update(keys=sorted(old + new), scale=size)
            ed.stage.refresh()
            ed.log(f"Tracked the {new[-1][0] - new[0][0]:.1f} segundo.")

    # ----- background removal: runs on its own thread and bakes in the new background -----
    def cutout(self, picture=None):
        ed, c = self.ed, self.ed.clip()
        if not c:
            return
        if c["end"] - c["start"] > 60:
            return ed.log('Up to 60 seconds only. Cut the clip first.')
        if not isinstance(picture, str):            # from the button: ask for one
            picture = QFileDialog.getOpenFileName(ed, 'Background picture (Cancel = black)', "", "Pictures (*.png *.jpg *.jpeg *.bmp *.webp)")[0]
        stop = threading.Event()
        self.bar = QProgressDialog('Removing background… (first time downloads a model)', "Cancel", 0, 100, ed)
        self.bar.setMinimumDuration(0); self.bar.setAutoClose(False); self.bar.setAutoReset(False)
        self.note.connect(self.bar.setLabelText)
        self.bar.canceled.connect(stop.set); self.bar.setValue(0); self.bar.show()
        ed.player.pause(); ed.exporting = True; ed.centralWidget().setEnabled(False)
        threading.Thread(target=self.cut_work, args=(dict(c), picture, stop), daemon=True).start()

    def cut_work(self, c, picture, stop):
        try:
            import cv2
            from rembg import new_session, remove
            import onnxruntime
            if "CUDAExecutionProvider" in onnxruntime.get_available_providers() and hasattr(onnxruntime, "preload_dlls"):
                onnxruntime.preload_dlls()          # finds CUDA installed through pip
            session = new_session("u2net_human_seg")
            inner = getattr(session, "inner_session", None)
            device = "GPU" if inner and "CUDAExecutionProvider" in inner.get_providers() else "CPU (slow)"
            video = cv2.VideoCapture(c["path"])
            fps = video.get(cv2.CAP_PROP_FPS) or 30
            video.set(cv2.CAP_PROP_POS_MSEC, c["start"] * 1000)
            total, writer, back = max(1, int((c["end"] - c["start"]) * fps)), None, None
            silent, out = effects.new_file(".mp4"), effects.new_file(".mp4")
            began = time.monotonic()
            for n in range(total):
                left = ""
                if n:
                    m, sec = divmod(int((time.monotonic() - began) / n * (total - n)), 60)
                    left = f", about {m}:{sec:02d} left"
                self.note.emit(f"Removing background on {device}\nFrame {n + 1} of {total}{left}")
                ok, frame = video.read()
                if not ok or stop.is_set():
                    break
                h, w = frame.shape[:2]
                if writer is None:
                    writer = cv2.VideoWriter(silent, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                    back = np.zeros_like(frame)
                    if picture:
                        image = cv2.imdecode(np.fromfile(picture, np.uint8), cv2.IMREAD_COLOR)
                        k = max(w / image.shape[1], h / image.shape[0])
                        image = cv2.resize(image, (math.ceil(image.shape[1] * k), math.ceil(image.shape[0] * k)))
                        top, left = (image.shape[0] - h) // 2, (image.shape[1] - w) // 2
                        back = image[top:top + h, left:left + w]
                alpha = remove(frame, session=session, only_mask=True).astype(np.float32)[..., None] / 255
                writer.write((frame * alpha + back * (1 - alpha)).astype(np.uint8))
                self.percent.emit(int(99 * n / total))
            if writer is None or stop.is_set():
                return self.finished.emit(c["uid"], None, 'Cancelled.')
            writer.release()
            done = engine.ffmpeg("-i", silent, "-ss", f"{c['start']:.3f}", "-t", f"{c['end'] - c['start']:.3f}", "-i", c["path"],
                                 "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                 "-pix_fmt", "yuv420p", "-c:a", "aac", out)
            if done.returncode:
                raise RuntimeError('Could not build the video.')
            self.finished.emit(c["uid"], engine.load_media(out), "")
        except ImportError:
            self.finished.emit(c["uid"], None, 'Required: pip install rembg onnxruntime opencv-python-headless')
        except Exception as error:
            self.finished.emit(c["uid"], None, f"Could not remove the background: {error}")

    def cutout_done(self, uid, media, error):
        ed = self.ed
        ed.exporting = False; ed.centralWidget().setEnabled(True)
        self.note.disconnect(self.bar.setLabelText)
        self.bar.canceled.disconnect(); self.bar.close()
        n = next((i for i, c in enumerate(ed.clips) if c["uid"] == uid), -1)
        if error or n < 0:
            return ed.log(error)
        ed.remember()
        c = ed.clips[n]
        shift = lambda keys: [[k[0] - c["start"], *k[1:]] for k in keys]
        c.update(media=media, path=media["path"], start=0.0, end=media["dur"], chroma="", bgimg="",
                 keys=shift(c["keys"]), vkeys=shift(c.get("vkeys", [])))
        ed.layout_ = project.layout(ed)
        ed.select(n)
        ed.log('Done. Press Ctrl+Z to undo.')

    # ----- volume keyframes on the timeline -----
    def paint(self, p):
        ed, tl = self.ed, self.ed.timeline
        lines = []
        for s in ed.sounds:
            if s.get("vkeys"):
                box = ed.audio.box(s)
                lines.append((box, [(tl.x_of(s["at"] + t), g) for t, g in s["vkeys"]]))
        for _, c, x, w, _at in tl.drawn():
            if c.get("vkeys"):
                box = QRectF(x, tl.VIDEO_TOP + 18, w, tl.VIDEO_H - 22)
                lines.append((box, [(x + (t - c["start"]) / c["speed"] * tl.scale(), g) for t, g in c["vkeys"]]))
        for box, keys in lines:
            points = [QPointF(px, box.bottom() - min(g, 2) / 2 * box.height()) for px, g in keys]
            p.save(); p.setClipRect(box)
            p.setPen(QPen(QColor("#ffffff"), 1.5)); p.setBrush(QColor("#ffffff"))
            p.drawPolyline([QPointF(box.left(), points[0].y()), *points, QPointF(box.right(), points[-1].y())])
            for at in points:
                p.drawEllipse(at, 3, 3)
            p.restore()

    def thumbnail(self):
        ed, c = self.ed, self.ed.clip()
        if not c:
            return
        out = QFileDialog.getSaveFileName(ed, "Thumbnail", "thumbnail.jpg", "Pictures (*.jpg *.png)")[0]
        if not out:
            return
        from hulma_editor import Stage, qimage
        from PySide6.QtGui import QImage
        full = effects.new_file(".png")
        engine.ffmpeg("-ss", f"{ed.fx.now(c):.3f}", "-i", c["path"], "-frames:v", "1", full)
        stage = Stage(ed); stage.resize(*ed.canvas)
        stage.frame = QImage(full).convertToFormat(QImage.Format_RGB888) if os.path.exists(full) else ed.stage.frame
        ed.log('Thumbnail saved.' if stage.grab().save(out) else 'Thumbnail was not saved.')
        stage.deleteLater()
