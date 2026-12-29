"""Remove lyrics or captions that are burned into the picture of one chosen clip."""
import hashlib, os, subprocess, re, time
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QObject, QEvent, QMimeData, QPoint, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QImage, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout,
                               QWidget)

import hulma_engine as engine
from hulma_jobs import Job

MIME = "application/x-hulma-remove-text"
MODES = (("Text only (keeps more of the picture)", "text"),
         ("Everything inside the box (strongest)", "box"),
         ("Blur the box", "blur"))


def erase(frame, region, mode, colors=()):
    """frame is BGR; region is (x, y, w, h) as fractions of the picture."""
    H, W = frame.shape[:2]
    x, y, w, h = region
    x0, y0 = max(0, int(x * W)), max(0, int(y * H))
    x1, y1 = min(W, int((x + w) * W)), min(H, int((y + h) * H))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return frame
    out = frame.copy()
    if mode == "blur":
        part = out[y0:y1, x0:x1]
        small = cv2.resize(part, (max(2, (x1 - x0) // 24), max(2, (y1 - y0) // 24)), interpolation=cv2.INTER_AREA)
        out[y0:y1, x0:x1] = cv2.resize(small, (x1 - x0, y1 - y0), interpolation=cv2.INTER_CUBIC)
        return out
    pad = max(8, H // 60)                              # surroundings to rebuild from
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    area = out[Y0:Y1, X0:X1]
    mask = np.zeros(area.shape[:2], np.uint8)
    inside = area[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
    if mode == "box":
        found = np.full(inside.shape[:2], 255, np.uint8)
    else:
        if colors:                                     # the colours the person clicked on
            lab = cv2.cvtColor(inside, cv2.COLOR_BGR2LAB).astype(np.int16)
            found = np.zeros(inside.shape[:2], np.uint8)
            for color in colors:
                want = cv2.cvtColor(np.uint8([[color]]), cv2.COLOR_BGR2LAB).astype(np.int16)[0, 0]
                found[np.sqrt(((lab - want) ** 2).sum(axis=2)) < 38] = 255
        else:                                          # thin strokes much brighter or darker than around them
            gray = cv2.cvtColor(inside, cv2.COLOR_BGR2GRAY)
            size = max(9, H // 40) | 1
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
            light = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
            dark = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
            found = np.where((light > 60) | (dark > 60), 255, 0).astype(np.uint8)
        grow = max(3, H // 150) | 1                    # take the outline and soft edges too
        found = cv2.dilate(found, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (grow * 2 + 1, grow * 2 + 1)))
    mask[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = found
    if mask.any():
        out[Y0:Y1, X0:X1] = cv2.inpaint(area, mask, 4, cv2.INPAINT_TELEA)
    return out


def probe(path):
    info = engine.ffmpeg("-i", path).stderr.decode("utf-8", "replace")
    rate = re.search(r"Video:.*?([\d.]+) fps", info)
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    fps = float(rate[1]) if rate and 1 <= float(rate[1]) <= 120 else 30.0
    dur = int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3]) if length else 0.0
    return fps, dur


def frame_at(path, t):
    """One frame as BGR, turned upright the same way the player shows it."""
    import imageio_ffmpeg
    data = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-ss", f"{max(0, t):.3f}", "-i", path,
                           "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                          capture_output=True, creationflags=engine.NO_WINDOW).stdout
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None


def clean_video(path, region, mode, colors, progress=lambda percent: None):
    """Write a cleaned copy of the whole file (so trims stay valid) and return its path."""
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    fps, dur = probe(path)
    first = frame_at(path, 0)
    if first is None:
        raise RuntimeError("Could not read this video.")
    H, W = first.shape[:2]
    W, H = W - W % 2, H - H % 2
    folder = Path(os.environ.get("APPDATA") or Path.home()) / "Hulma" / "cleaned"
    folder.mkdir(parents=True, exist_ok=True)
    tag = hashlib.sha1(f"{path}{region}{mode}{colors}{time.time_ns()}".encode()).hexdigest()[:8]
    out = folder / f"{Path(path).stem[:60]}_notext_{tag}.mp4"
    temp = out.with_suffix(".part.mp4")
    read = subprocess.Popen([exe, "-loglevel", "error", "-i", path, "-an", "-sn", "-vf",
                             f"fps={fps},crop={W}:{H}:0:0", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=engine.NO_WINDOW)
    write = subprocess.Popen([exe, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                              "-r", f"{fps}", "-i", "-", "-i", path, "-map", "0:v", "-map", "1:a?",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                              "-c:a", "aac", "-b:a", "192k", str(temp)],
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=engine.NO_WINDOW)
    done, ok = 0, False
    try:
        while True:
            data = read.stdout.read(W * H * 3)
            if len(data) < W * H * 3:
                break
            frame = np.frombuffer(data, np.uint8).reshape(H, W, 3)
            write.stdin.write(erase(frame, region, mode, colors).tobytes())
            done += 1
            if not done % 10:
                progress(min(95, int(100 * done / max(1, dur * fps))))
        write.stdin.close()
        ok = write.wait() == 0 and done > 0 and read.wait() == 0
    finally:                                           # also runs on cancel
        for job in (read, write):
            if job.poll() is None:
                job.kill()
            job.wait()
        read.stdout.close()
        if not ok:
            temp.unlink(missing_ok=True)
    if not ok:
        raise RuntimeError("The video could not be processed.")
    os.replace(temp, out)
    return str(out)


def to_image(frame):
    h, w = frame.shape[:2]
    return QImage(np.ascontiguousarray(frame[..., ::-1]).data, w, h, w * 3, QImage.Format_RGB888).copy()


class Picker(QWidget):
    """Drag a box over the words. A plain click picks the text colour."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 360)
        self.frame, self.shown, self.preview = None, None, False
        self.region, self.colors, self.mode = (.05, .68, .9, .27), [], "text"
        self.from_ = None

    def area(self):
        if self.shown is None:
            return QRectF()
        k = min(self.width() / self.shown.width(), self.height() / self.shown.height())
        w, h = self.shown.width() * k, self.shown.height() * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def redraw(self):
        if self.frame is not None:
            picture = erase(self.frame, self.region, self.mode, self.colors) if self.preview else self.frame
            self.shown = to_image(picture)
        self.update()

    def fraction(self, point):
        a = self.area()
        return (min(1, max(0, (point.x() - a.x()) / max(1, a.width()))),
                min(1, max(0, (point.y() - a.y()) / max(1, a.height()))))

    def mousePressEvent(self, e):
        self.from_ = self.fraction(e.position())

    def mouseMoveEvent(self, e):
        if not self.from_:
            return
        (ax, ay), (bx, by) = self.from_, self.fraction(e.position())
        if abs(bx - ax) > .01 or abs(by - ay) > .01:
            self.region = (min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay))
            self.preview = False
            self.redraw()
            self.changed.emit()

    def mouseReleaseEvent(self, e):
        start, self.from_ = self.from_, None
        if not start or self.frame is None:
            return
        x, y = self.fraction(e.position())
        if abs(x - start[0]) <= .01 and abs(y - start[1]) <= .01:
            H, W = self.frame.shape[:2]
            self.colors.append(tuple(int(v) for v in self.frame[min(H - 1, int(y * H)), min(W - 1, int(x * W))]))
            self.redraw()
            self.changed.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000000"))
        if self.shown is None:
            return
        a = self.area()
        p.drawImage(a, self.shown)
        if not self.preview:
            x, y, w, h = self.region
            p.setPen(QPen(QColor("#f2a93b"), 2, Qt.DashLine))
            p.drawRect(QRectF(a.x() + x * a.width(), a.y() + y * a.height(), w * a.width(), h * a.height()))


class RemoveDialog(QDialog):
    def __init__(self, ed, clip):
        super().__init__(ed)
        self.clip = clip
        self.setWindowTitle(f"Remove lyrics / caption: {clip['media']['name']}")
        self.resize(820, 620)
        box = QVBoxLayout(self)
        help_ = QLabel("Drag a box over the words. In \"Text only\", you can also click a letter to pick its colour. "
                       "Use the slider and Preview to check several lines before you apply.")
        help_.setWordWrap(True)
        self.picker = Picker()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(clip["start"] * 10), max(int(clip["start"] * 10), int(clip["end"] * 10) - 1))
        self.mode = QComboBox()
        for name, value in MODES:
            self.mode.addItem(name, value)
        self.preview = QPushButton("Preview")
        self.preview.setCheckable(True)
        reset = QPushButton("Reset colours")
        apply_ = QPushButton("Apply to this video")
        apply_.setObjectName("primary")
        row = QHBoxLayout()
        for w in (self.mode, self.preview, reset, apply_):
            row.addWidget(w)
        box.addWidget(help_)
        box.addWidget(self.picker, 1)
        box.addWidget(self.slider)
        box.addLayout(row)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.timeout.connect(self.load)
        self.slider.valueChanged.connect(lambda _: self.wait.start(150))
        self.mode.currentIndexChanged.connect(self.set_mode)
        self.preview.toggled.connect(self.set_preview)
        self.picker.changed.connect(self.sync)
        reset.clicked.connect(lambda: (self.picker.colors.clear(), self.picker.redraw()))
        apply_.clicked.connect(self.accept)
        self.slider.setValue((self.slider.minimum() + self.slider.maximum()) // 2)
        self.load()

    def load(self):
        frame = frame_at(self.clip["path"], self.slider.value() / 10)
        if frame is not None:
            self.picker.frame = frame
            self.picker.redraw()

    def set_mode(self):
        self.picker.mode = self.mode.currentData()
        self.picker.redraw()

    def set_preview(self, on):
        self.picker.preview = on
        self.picker.redraw()

    def sync(self):
        self.preview.blockSignals(True)
        self.preview.setChecked(self.picker.preview)
        self.preview.blockSignals(False)


class Remover(QObject):
    """Click a clip then the button, or drag the button onto a clip."""
    finished = Signal(int, object, str)            # clip uid, new media, error
    stepped = Signal(int)

    def __init__(self, ed, button):
        super().__init__(ed)
        self.ed, self.button, self.pressed, self.picked = ed, button, QPoint(), None
        button.installEventFilter(self)
        ed.timeline.installEventFilter(self)
        button.clicked.connect(self.clicked)
        self.finished.connect(self.replace)
        self.stepped.connect(lambda percent: ed.tasks.set("removetext", percent))

    def clip_at(self, x, y):
        tl = self.ed.timeline
        if not tl.VIDEO_TOP <= y <= tl.VIDEO_TOP + tl.VIDEO_H:
            return None
        return next((c["uid"] for _, c, left, w, _ in tl.blocks() if left <= x <= left + w), None)

    def eventFilter(self, obj, e):
        kind = e.type()
        if obj is self.button:
            if kind == QEvent.MouseButtonPress:
                self.pressed = e.position().toPoint()
            elif kind == QEvent.MouseMove and e.buttons() & Qt.LeftButton \
                    and (e.position().toPoint() - self.pressed).manhattanLength() > 12:
                self.button.setDown(False)
                drag, data = QDrag(self.button), QMimeData()
                data.setData(MIME, b"1")
                drag.setMimeData(data)
                drag.exec(Qt.CopyAction)
                return True
            return False
        if kind == QEvent.MouseButtonPress:            # remember which clip the person clicked
            self.picked = self.clip_at(e.position().x(), e.position().y())
        elif kind in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop) and e.mimeData().hasFormat(MIME):
            uid = self.clip_at(e.position().x(), e.position().y())
            if kind == QEvent.DragEnter:
                e.acceptProposedAction()
            elif uid is None:
                e.ignore()
            else:
                e.acceptProposedAction()
                if kind == QEvent.Drop:
                    QTimer.singleShot(0, lambda: self.open(uid))
            return True
        return False

    def clicked(self):
        if not any(c["uid"] == self.picked for c in self.ed.clips):
            return self.ed.log("Click the video on the timeline first, or drag this button onto it.")
        self.open(self.picked)

    def open(self, uid):
        ed = self.ed
        n = next((i for i, c in enumerate(ed.clips) if c["uid"] == uid), None)
        if n is None or ed.busy():
            return
        ed.select(n)
        clip = ed.clips[n]
        dialog = RemoveDialog(ed, clip)
        if dialog.exec() == QDialog.Accepted:
            picker = dialog.picker
            self.start(clip, picker.region, picker.mode, list(picker.colors))

    def start(self, clip, region, mode, colors):
        ed, stop, uid, path = self.ed, Job(), clip["uid"], clip["path"]
        ed.exporting = True
        ed.freeze(True)

        def cancel():
            stop.set()
            self.release()
            ed.log("Removing text cancelled. The video was not changed.")
        ed.tasks.start("removetext", "Removing lyrics / caption", cancel=cancel)

        def work():
            try:
                def report(percent):
                    stop.check()
                    stop.post(self.stepped.emit, percent)
                out = clean_video(path, region, mode, colors, report)
                stop.post(self.finished.emit, uid, engine.load_media(out), "")
            except Exception as error:
                stop.post(self.finished.emit, uid, None, str(error))
        stop.start(work)

    def release(self):
        self.ed.exporting = False
        self.ed.freeze(False)

    def replace(self, uid, media, error):
        ed = self.ed
        ed.tasks.finish("removetext", not error)
        self.release()
        n = next((i for i, c in enumerate(ed.clips) if c["uid"] == uid), None)
        if error or n is None:
            return ed.log(f"Could not remove the text. {error}")
        ed.remember()                                  # Undo brings the original back
        import hulma_studio
        hulma_studio.tile(ed, media, to_image(media["frames"][len(media["frames"]) // 4][..., ::-1]))
        ed.clips[n]["media"], ed.clips[n]["path"] = media, media["path"]
        ed.select(n)
        ed.timeline.update()
        ed.log("Lyrics / caption removed from this clip. Play it to check. Ctrl+Z brings back the original.")


def install(ed):
    button = ed.button("Remove Lyrics / Caption", lambda: None)
    button.setToolTip("Click a video on the timeline then this button, or drag this button onto the video")
    layout = ed.auto_button.parentWidget().layout()
    layout.insertWidget(layout.indexOf(ed.auto_button) + 1, button)
    ed.text_remover = Remover(ed, button)
