"""Globe and 3D presets: a highlighted part, the whole picture, or a round part moves; the rest stays still."""
import hashlib
import os
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QPen, QColor, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget)

import hulma_3d
import hulma_cards
import hulma_engine as engine
from hulma_jobs import Job

FPS, PERIOD, SWING = 30, 6.0, 35.0          # seconds for one cycle; degrees to each side when rocking
MODES = (("Globe Rock", "rock"), ("Globe Spin", "spin")) + tuple((title, key) for key, title in hulma_3d.TITLES.items())


def named(words):
    """The preset a chat message names, or None."""
    low = words.lower()
    for old, key in (("globe uga", "rock"), ("globe ikot", "spin"), ("globe tango", "nodglobe"),
                     ("flip pahalang", "flip_side"), ("flip patayo", "flip_up"), ("tango 3d", "nod")):
        if old in low:
            return key
    for title, key in sorted(MODES, key=lambda m: -len(m[0])):      # "slow coin spin" before "coin spin"
        name = title.lower().replace(" 3d", "")
        if title.lower() in low or f"3d {name}" in low or (" " in name and name in low):
            return key
    return None


def picture(path):
    """The picture on black, no bigger than 1920, with even sides (the video format needs them)."""
    with Image.open(path) as opened:
        rgba = opened.convert("RGBA")
    rgba.thumbnail((1920, 1920), Image.LANCZOS)
    flat = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
    flat.alpha_composite(rgba)
    return np.array(flat.convert("RGB").crop((0, 0, flat.width // 2 * 2, flat.height // 2 * 2)))


class Shape:
    """The highlighted part (or the whole picture) in 3D. Globe presets act as their flat cousins."""
    FLAT = {"spin": "coin", "rock": "card", "nodglobe": "nod"}

    def __init__(self, image, mask, clean):
        high, wide = image.shape[:2]
        if mask.shape != (high, wide):
            mask = np.array(Image.fromarray(mask).resize((wide, high), Image.BILINEAR))
        if clean:
            image, mask = hulma_3d.without_background(image, mask)
        self.image, self.cut = image, hulma_3d.Cutout(image, mask)

    def frame(self, t, mode):
        return np.clip(self.cut.frame(t / PERIOD % 1, self.FLAT.get(mode, mode)), 0, 255).astype(np.uint8)


class Ball:
    """circle = (centre x, centre y, radius), each as a fraction: of the width, height and shorter side."""

    def __init__(self, image, circle):
        self.image = image
        high, wide = image.shape[:2]
        cx, cy, r = circle[0] * wide, circle[1] * high, max(4.0, circle[2] * min(wide, high))
        ys, xs = np.mgrid[max(0, int(cy - r)):min(high, int(cy + r) + 2),
                          max(0, int(cx - r)):min(wide, int(cx + r) + 2)]
        u, v = (xs - cx) / r, (ys - cy) / r
        inside = u * u + v * v < 1
        self.ys, self.xs, self.u, self.v = ys[inside], xs[inside], u[inside], v[inside]
        self.z = np.sqrt(1 - self.u ** 2 - self.v ** 2)
        self.cx, self.cy, self.r = cx, cy, r
        self.circle, self.disc, self.sideways = circle, None, None
        edge = np.clip((1 - np.sqrt(self.u ** 2 + self.v ** 2)) * r / 3, 0, 1)     # soft 3 px rim
        self.blend = edge[:, None]
        self.shade = (0.72 + 0.28 * np.sqrt(self.z))[:, None]                        # darker toward the rim

    def frame(self, t, mode):
        if mode in hulma_3d.POSES or mode in hulma_3d.WARPS:
            self.disc = self.disc or hulma_3d.Disc(self.image, self.cx, self.cy, self.r)
            return np.clip(self.disc.frame(t / PERIOD % 1, mode), 0, 255).astype(np.uint8)
        if mode == "nodglobe":                        # the same globe rocking, on a picture turned a quarter
            if self.sideways is None:
                high, wide = self.image.shape[:2]
                cx, cy, r = self.circle
                self.sideways = Ball(np.ascontiguousarray(self.image.transpose(1, 0, 2)), (cy, cx, r))
            return np.ascontiguousarray(self.sideways.frame(t, "rock").transpose(1, 0, 2))
        turn = 2 * np.pi * t / PERIOD
        across = np.sqrt(1 - self.v ** 2)             # half width of the ball at this height
        longitude = np.arcsin(np.clip(self.u / across, -1, 1))
        if mode == "spin":
            longitude = longitude + turn
            across = across * 0.97                    # stay inside the outline, away from the background
        else:                                         # the middle sways, the rim stays put and never tears
            longitude = longitude + np.radians(SWING) * np.sin(turn) * np.cos(longitude)
        x = np.clip(self.cx + self.r * across * np.sin(longitude), 0, self.image.shape[1] - 1.001)
        y = np.clip(self.cy + self.r * self.v, 0, self.image.shape[0] - 1.001)
        x0, y0 = x.astype(int), y.astype(int)
        fx, fy = (x - x0)[:, None], (y - y0)[:, None]
        top = self.image[y0, x0] * (1 - fx) + self.image[y0, x0 + 1] * fx
        low = self.image[y0 + 1, x0] * (1 - fx) + self.image[y0 + 1, x0 + 1] * fx
        ball = (top * (1 - fy) + low * fy) * self.shade
        out = self.image.copy()
        out[self.ys, self.xs] = ball * self.blend + self.image[self.ys, self.xs] * (1 - self.blend)
        return out


def render(source, circle, mode, report=lambda percent: None):
    """A 60 second video of the picture with its ball moving (kept, because projects point to it)."""
    import imageio_ffmpeg
    folder = Path(os.environ.get("APPDATA") or Path.home()) / "Hulma" / "made"
    folder.mkdir(parents=True, exist_ok=True)
    # circle is either (cx, cy, r) or (highlight mask, remove background)
    what = circle if len(circle) == 3 else (hashlib.sha1(circle[0].tobytes()).hexdigest(), circle[1])
    key = hashlib.sha1(f"{os.path.abspath(source)}{os.path.getmtime(source)}{what}{mode}".encode()).hexdigest()[:16]
    out = folder / f"globe-{key}.mp4"
    if out.exists():
        return str(out)
    ball = Ball(picture(source), circle) if len(circle) == 3 else Shape(picture(source), *circle)
    high, wide = ball.image.shape[:2]
    cycle, part = folder / f"globe-{key}.cycle.mp4", folder / f"globe-{key}.part.mp4"
    job = subprocess.Popen(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", f"{wide}x{high}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-g", str(FPS), "-bf", "0", str(cycle)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=engine.NO_WINDOW)
    try:
        total = int(FPS * PERIOD)
        for n in range(total):
            report(int(n * 95 / total))
            job.stdin.write(ball.frame(n / FPS, mode).tobytes())
        job.stdin.close()
        if job.wait():
            raise ValueError("the animation could not be written")
        done = engine.ffmpeg("-stream_loop", str(int(60 / PERIOD) - 1), "-i", str(cycle), "-c", "copy", str(part))
        if done.returncode:
            raise ValueError("the animation could not be written")
        os.replace(part, out)
    finally:
        if job.poll() is None:
            job.kill(); job.wait()
        for temp in (cycle, part):
            temp.unlink(missing_ok=True)
    return str(out)


def pixmap(array):
    high, wide = array.shape[:2]
    return QPixmap.fromImage(QImage(array.tobytes(), wide, high, 3 * wide, QImage.Format_RGB888).copy())


class View(QLabel):
    """A moving preview. Paint over what should become 3D (right-drag erases), or place the circle."""

    def __init__(self, source):
        super().__init__()
        full = Image.fromarray(picture(source))
        full.thumbnail((640, 420), Image.LANCZOS)
        self.image = np.array(full)
        self.setFixedSize(full.width, full.height)
        self.setCursor(Qt.CrossCursor)
        self.circle, self.mode, self.started = [0.5, 0.38, 0.3], "rock", time.monotonic()
        self.mask = np.zeros(self.image.shape[:2], np.uint8)
        edge = np.concatenate((self.image[0], self.image[-1], self.image[:, 0], self.image[:, -1]))
        r, g, b = (float(v) for v in np.median(edge, axis=0))
        self.clean = g > 60 and g > r * 1.25 and g > b * 1.25          # green backdrop: remove it
        self.painting, self.brush, self.last, self.round = False, 24, None, False
        self.tool, self.start, self.box = "box", None, None
        self.clock = QTimer(self); self.clock.timeout.connect(self.draw); self.clock.setTimerType(Qt.PreciseTimer); self.clock.start(16)          # 60 fps
        self.rebuild()

    def rebuild(self):
        self.ball = Ball(self.image, self.circle) if self.round else Shape(self.image, self.mask, self.clean)
        self.draw()

    def draw(self):
        if self.painting:                       # a still picture with the highlight while painting
            tint = self.mask[..., None] / 255 * .55
            shown = pixmap((self.image * (1 - tint) + np.array([139, 92, 246]) * tint).astype(np.uint8))
            if self.box:
                p = QPainter(shown); p.setPen(QPen(QColor("#f2a93b"), 2, Qt.DashLine))
                p.drawRect(QRectF(QPointF(*self.box[:2]), QPointF(*self.box[2:])))
                p.end()
        else:
            shown = pixmap(self.ball.frame(time.monotonic() - self.started, self.mode))
        if self.round:
            p = QPainter(shown); p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#8b5cf6"), 2, Qt.DashLine))
            p.drawEllipse(QPointF(self.ball.cx, self.ball.cy), self.ball.r, self.ball.r)
            p.end()
        self.setPixmap(shown)

    def stroke(self, e):
        x, y = e.position().x(), e.position().y()
        if self.round:
            self.circle[0] = min(1.0, max(0.0, x / self.width()))
            self.circle[1] = min(1.0, max(0.0, y / self.height()))
            return self.rebuild()
        if self.tool == "box":
            x, y = min(max(x, 0), self.width()), min(max(y, 0), self.height())
            self.start = self.start or (x, y)
            self.box = (min(x, self.start[0]), min(y, self.start[1]), max(x, self.start[0]), max(y, self.start[1]))
            return self.draw()
        layer = Image.fromarray(self.mask)
        pen, half = ImageDraw.Draw(layer), self.brush / 2
        value = 0 if e.buttons() & Qt.RightButton else 255
        pen.line([self.last or (x, y), (x, y)], fill=value, width=self.brush)
        pen.ellipse((x - half, y - half, x + half, y + half), fill=value)
        self.mask, self.last = np.array(layer), (x, y)
        self.draw()

    def mousePressEvent(self, e):
        self.painting, self.last, self.start, self.box = not self.round, None, None, None
        self.stroke(e)

    mouseMoveEvent = stroke

    def mouseReleaseEvent(self, e):
        if self.painting:
            if self.box:
                box = tuple(int(round(v)) for v in self.box)
                if e.button() == Qt.RightButton:
                    self.mask[box[1]:box[3], box[0]:box[2]] = 0
                else:
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                    try:
                        self.mask = np.maximum(self.mask, hulma_3d.detect(self.image, box))
                    finally:
                        QApplication.restoreOverrideCursor()
                self.box = None
            self.painting, self.started = False, time.monotonic()
            self.rebuild()


def card_sample():
    """A small round picture with a letter on it, so every kind of movement is easy to see."""
    image = QImage(hulma_cards.W, hulma_cards.H, QImage.Format_RGB888); image.fill(QColor("#2b2723"))
    p = QPainter(image); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
    middle = QPointF(hulma_cards.W / 2, hulma_cards.H / 2)
    p.setBrush(QColor("#2f6b7a")); p.drawEllipse(middle, 24, 24)
    p.setBrush(QColor("#ffd27a")); p.drawEllipse(middle + QPointF(11, -11), 5, 5)
    f = p.font(); f.setPixelSize(26); f.setBold(True); p.setFont(f); p.setPen(QColor("#ffffff"))
    p.drawText(image.rect(), Qt.AlignCenter, "A")
    p.end()
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(hulma_cards.H, image.bytesPerLine())
    return rows[:, :hulma_cards.W * 3].reshape(hulma_cards.H, hulma_cards.W, 3).copy()


def moving(sample, mode):
    ball = Ball(sample, (.5, .5, 24 / hulma_cards.H))
    made = {}                                   # each frame is drawn once, then only replayed

    def draw(t):
        n = int(t * 36)
        if n not in made:
            made[n] = pixmap(ball.frame(n / 36 * PERIOD, mode)).toImage()
        return made[n]
    return draw


class Card(hulma_cards.AnimCard):
    """The same moving card as Filters and Transitions, with a mark on the chosen one."""
    selected = False

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.selected:
            p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#f2a93b"), 3))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 8, 8)


class Dialog(QDialog):
    def __init__(self, parent, source, mode="rock"):
        super().__init__(parent)
        self.setWindowTitle("3D Animation")
        outer = QHBoxLayout(self)
        box = QVBoxLayout(); outer.addLayout(box)
        note = QLabel("Drag a box around a text or object, or use the brush (right-drag to erase). "
                      "With no highlight, the whole picture moves.")
        note.setWordWrap(True); box.addWidget(note)
        box.addWidget(QLabel("Full-size video rendering uses " + hulma_3d.device()))
        self.view = View(source); box.addWidget(self.view, 0, Qt.AlignCenter)
        form = QFormLayout(); box.addLayout(form)
        ways = QComboBox(); ways.addItems(["Highlight a part", "Circle (globe)"])
        ways.currentIndexChanged.connect(self.switch)
        form.addRow("Method", ways)
        tools = QComboBox(); tools.addItems(["Rectangle (auto-detect text / object)", "Brush"])
        tools.currentIndexChanged.connect(lambda i: setattr(self.view, "tool", "brush" if i else "box"))
        form.addRow("Selection tool", tools)
        size = self.size_bar = QSlider(Qt.Horizontal); size.setRange(5, 60); size.setValue(24)
        size.valueChanged.connect(self.resize_tool)
        form.addRow("Brush / circle size", size)
        row = QHBoxLayout(); form.addRow(row)
        for title, action in (("Snap to edges", lambda: hulma_3d.snap(self.view.image, self.view.mask)),
                              ("Clear highlight", lambda: np.zeros_like(self.view.mask))):
            button = QPushButton(title); button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, act=action: self.remask(act))
            row.addWidget(button)
        clean = QCheckBox("Remove background (green, or the edge colour)")
        clean.setChecked(self.view.clean)
        clean.toggled.connect(lambda on: (setattr(self.view, "clean", on), self.view.rebuild()))
        form.addRow(clean)
        self.cards = {}
        holder = QWidget(); grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0); grid.setSpacing(6)
        sample = card_sample()
        for i, (title, value) in enumerate(MODES):
            card = self.cards[value] = Card(title, moving(sample, value), lambda v=value: self.pick(v))
            grid.addWidget(card, i // 3, i % 3)
        grid.setRowStretch(len(MODES) // 3 + 1, 1)
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(holder); area.setFixedWidth(390)
        outer.addWidget(area)
        self.pick(mode if mode in self.cards else "rock")
        area.ensureWidgetVisible(self.cards[self.view.mode])
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); box.addWidget(buttons)

    def pick(self, value):
        self.view.mode = value
        for key, card in self.cards.items():
            card.selected = key == value
            card.update()

    def remask(self, action):
        self.view.mask = action()
        self.view.rebuild()

    def switch(self, index):
        self.view.round = index == 1
        self.size_bar.setValue(30 if self.view.round else 24)
        self.view.rebuild()

    def resize_tool(self, value):
        if self.view.round:
            self.view.circle[2] = value / 100
            self.view.rebuild()
        else:
            self.view.brush = value

    def chosen(self):
        if self.view.round:
            return tuple(round(v, 4) for v in self.view.circle)
        return self.view.mask.copy(), self.view.clean

    def done(self, result):
        self.view.clock.stop()
        super().done(result)


def ask(ed, clip, mode="rock"):
    """Show the dialog for a picture clip on the main video track, then swap in the animated video."""
    source = clip["media"].get("globe_of") or clip["media"].get("source") or ""
    if not source.lower().endswith(engine.IMAGES) or not os.path.isfile(source):
        raise ValueError("Globe works on a picture clip on V1. To change an existing globe, press Ctrl+Z first")
    dialog = Dialog(ed, source, mode)
    if dialog.exec() != QDialog.Accepted:
        raise ValueError("cancelled")
    circle, mode = dialog.chosen(), dialog.view.mode
    uid, name, stop = clip["uid"], clip["media"]["name"], Job()

    def cancel():
        stop.set()
        ed.log("Cancelled.")

    def ready(media, error):
        ed.tasks.finish("globe", not error)
        if error:
            return ed.log(f"Could not make the animation: {error}")
        target = next((c for c in ed.clips if c["uid"] == uid), None)
        if target is None:
            return ed.log("The clip was removed, so the animation was not added.")
        ed.remember()
        # no "source" key, so a saved project reopens the video and not the still picture
        changed = dict(target, media=dict(media, name=name, globe_of=source), path=media["path"])
        ed.clips[ed.clips.index(target)] = changed
        ed.select(ed.clips.index(changed))
        ed.log("Hulma: The animation is ready. Press play to see it; Ctrl+Z to undo.")

    hulma_3d.device()
    ed.tasks.start("globe", "Making the 3D animation", 0, cancel)

    def work():
        try:
            def report(percent):
                stop.check()
                stop.post(ed.tasks.set, "globe", percent)
            media = engine.load_media(render(source, circle, mode, report))
            media.pop("source", None)
            stop.post(ready, media, "")
        except Exception as error:
            stop.post(ready, None, str(error))
    stop.start(work)
