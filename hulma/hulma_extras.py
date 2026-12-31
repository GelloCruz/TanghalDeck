"""Autosave, transitions, layers and auto captions for Hulma."""
import json, os, threading, time
from pathlib import Path
from PySide6.QtCore import Qt, QUrl, QRectF, QPointF, QTimer, Signal, QObject
from PySide6.QtGui import QImage, QPainterPath
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink, QAudioOutput
import hulma_engine as engine
from hulma_jobs import Job
import hulma_more as more
import hulma_project as project
import hulma_target as target

import hulma_fx

SAVE = Path(os.environ.get("APPDATA") or Path.home()) / "Hulma" / "autosave.json"
TRANSITIONS = [('None', ""), ("Cross-dissolve", "fade"), ("Slide", "slideleft"), ("Wipe", "wipeleft"), ("Zoom", "zoomin"),
               ('Fade to black', "fadeblack"), ('Fade to white', "fadewhite"), ('Slide right', "slideright"),
               ('Slide up', "slideup"), ('Slide down', "slidedown"), ('Wipe right', "wiperight"),
               ('Wipe up', "wipeup"), ('Wipe down', "wipedown"), ('Circle', "circleclose"), ('Circle open', "circleopen"),
               ('Door open', "vertopen"), ('Door close', "vertclose"), ('Split open', "horzopen"),
               ('Split close', "horzclose"), ('Box', "rectcrop"), ('Iris black', "circlecrop"),
               ('Squeeze flat', "squeezeh"), ('Squeeze thin', "squeezev"), ('Clock', "radial"),
               ('Corner top left', "wipetl"), ('Corner top right', "wipetr"), ('Corner bottom left', "wipebl"),
               ('Corner bottom right', "wipebr"), ('Pixelate', "pixelize")]
TRANSITIONS += hulma_fx.TRANSITIONS
IMAGES = (".png", ".jpg", ".jpeg", ".bmp", ".webp")


def draw_transition(p, c, inside, old, W, H):
    """Call after the new picture is drawn: puts what is left of the old one over it."""
    if not c["trans"] or old is None or inside >= c["tdur"]:
        return
    t, kind = inside / c["tdur"], c["trans"]
    kind = hulma_fx.AS_SLIDE.get(kind, kind)
    p.save()
    if kind in hulma_fx.MASKS:
        hulma_fx.draw_mask(p, kind, t, old, W, H)
    elif kind == "slideleft":                       # the new picture is already in place; the old one leaves
        p.drawImage(QRectF(-W * t, 0, W, H), old)
    elif kind == "wipeleft":
        p.setClipRect(QRectF(0, 0, W * (1 - t), H)); p.drawImage(QRectF(0, 0, W, H), old)
    elif kind in ("slideright", "slideup", "slidedown"):
        dx, dy = {"slideright": (1, 0), "slideup": (0, -1), "slidedown": (0, 1)}[kind]
        p.drawImage(QRectF(W * t * dx, H * t * dy, W, H), old)
    elif kind in ("wiperight", "wipeup", "wipedown"):
        p.setClipRect({"wiperight": QRectF(W * t, 0, W * (1 - t), H), "wipeup": QRectF(0, 0, W, H * (1 - t)),
                       "wipedown": QRectF(0, H * t, W, H * (1 - t))}[kind]); p.drawImage(QRectF(0, 0, W, H), old)
    elif kind == "circleclose":
        path, r = QPainterPath(), (W * W + H * H) ** .5 / 2 * (1 - t)
        path.addEllipse(QPointF(W / 2, H / 2), r, r); p.setClipPath(path); p.drawImage(QRectF(0, 0, W, H), old)
    elif kind in ("circleopen", "vertopen", "horzopen"):          # the new picture grows from the middle
        hole = QPainterPath(); hole.addRect(QRectF(0, 0, W, H))
        if kind == "circleopen":
            r = (W * W + H * H) ** .5 / 2 * t
            hole.addEllipse(QPointF(W / 2, H / 2), r, r)
        elif kind == "vertopen":
            hole.addRect(QRectF(W * (1 - t) / 2, 0, W * t, H))
        else:
            hole.addRect(QRectF(0, H * (1 - t) / 2, W, H * t))
        p.setClipPath(hole); p.drawImage(QRectF(0, 0, W, H), old)
    elif kind in ("vertclose", "horzclose"):
        p.setClipRect(QRectF(W * t / 2, 0, W * (1 - t), H) if kind == "vertclose" else QRectF(0, H * t / 2, W, H * (1 - t)))
        p.drawImage(QRectF(0, 0, W, H), old)
    elif kind in ("rectcrop", "circlecrop"):                       # shrink to black, then open again
        z = abs(1 - 2 * t)
        shape = QPainterPath()
        if kind == "rectcrop":
            shape.addRect(QRectF(W * (1 - z) / 2, H * (1 - z) / 2, W * z, H * z))
        else:
            r = (W * W + H * H) ** .5 / 2 * z
            shape.addEllipse(QPointF(W / 2, H / 2), r, r)
        outside = QPainterPath(); outside.addRect(QRectF(0, 0, W, H))
        p.fillPath(outside.subtracted(shape), Qt.black)
        if t < .5:
            p.setClipPath(shape); p.drawImage(QRectF(0, 0, W, H), old)
    elif kind in ("squeezeh", "squeezev"):
        w, h = (W, H * (1 - t)) if kind == "squeezeh" else (W * (1 - t), H)
        p.drawImage(QRectF((W - w) / 2, (H - h) / 2, w, h), old)
    elif kind == "radial":
        pie, r = QPainterPath(QPointF(W / 2, H / 2)), W + H
        pie.arcTo(QRectF(W / 2 - r, H / 2 - r, 2 * r, 2 * r), 90, 360 * (1 - t)); pie.closeSubpath()
        p.setClipPath(pie); p.drawImage(QRectF(0, 0, W, H), old)
    elif kind in ("wipetl", "wipetr", "wipebl", "wipebr"):
        w, h = W * (1 - t), H * (1 - t)
        p.setClipRect(QRectF(W - w if kind[-1] == "r" else 0, H - h if kind[-2] == "b" else 0, w, h))
        p.drawImage(QRectF(0, 0, W, H), old)
    elif kind == "pixelize":
        block = 1 + int(20 * (1 - abs(2 * t - 1)))
        small = old.scaled(max(1, old.width() // block), max(1, old.height() // block))
        p.setOpacity(min(1.0, 2 * (1 - t))); p.drawImage(QRectF(0, 0, W, H), small)
    elif kind in ("fadeblack", "fadewhite"):
        if t < .5:
            p.drawImage(QRectF(0, 0, W, H), old)
        p.setOpacity(1 - abs(2 * t - 1))
        p.fillRect(QRectF(0, 0, W, H), Qt.black if kind == "fadeblack" else Qt.white)
    else:
        p.setOpacity(1 - t)
        z = 1 + t if kind == "zoomin" else 1
        p.drawImage(QRectF(W * (1 - z) / 2, H * (1 - z) / 2, W * z, H * z), old)
    p.restore()


class Layers(QObject):
    captioned = Signal(object, str)
    stepped = Signal(int)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.players = ed, {}
        self.stills, self.words, self.sought = {}, {}, {}      # pictures, drawn captions, last seek
        tab = QWidget(); box = QVBoxLayout(tab)
        row = QHBoxLayout(); box.addLayout(row)
        for name, fn in (("+ Text", self.add_text), ("+ Video/Picture", self.add_file), ('Delete', self.remove)):
            row.addWidget(ed.button(name, fn, edits=True))
        row = QHBoxLayout(); box.addLayout(row)
        row.addWidget(ed.button("+ Lane above", lambda: ed.lanes.add_lane(True), edits=True))
        row.addWidget(ed.button("+ Lane below", lambda: ed.lanes.add_lane(False), edits=True))
        self.list = QListWidget(); box.addWidget(self.list, 1)
        self.list.setMinimumHeight(90)
        self.list.currentRowChanged.connect(self.show_fields)
        self.list.itemClicked.connect(lambda _: target.focus(ed, self.current()))
        form = QFormLayout(); box.addLayout(form)
        self.text = QLineEdit(); form.addRow("Text", self.text)
        self.text.textEdited.connect(lambda v: self.set("text", v))
        self.spins = {}
        for key, name, low, high in (("start", 'Start (s)', 0, 36000), ("dur", 'Length (s)', .2, 36000),
                                     ("x", "X", -1920, 1920), ("y", "Y", -1920, 1920), ("scale", 'Size', .05, 3), ("ratio", 'Blur height', .1, 4)):
            s = QDoubleSpinBox(); s.setRange(low, high); s.setSingleStep(.05 if key in ("scale", "ratio") else 1 if key in ("start", "dur") else 20)
            s.setKeyboardTracking(False)
            s.valueChanged.connect(lambda v, k=key: self.set(k, v, True))
            form.addRow(name, s); self.spins[key] = s
        self.font, self.anim = QFontComboBox(), QComboBox()
        for name, value in more.ANIMS:
            self.anim.addItem(name, value)
        self.font.activated.connect(lambda _: self.set("font", self.font.currentFont().family(), True))
        self.anim.activated.connect(lambda _: self.set("anim", self.anim.currentData(), True))
        form.addRow("Font", self.font); form.addRow("Animation", self.anim)
        row = QHBoxLayout(); box.addLayout(row)
        self.style_buttons = [ed.button(name, lambda k=key: self.pick(k), tip=tip, edits=True) for name, key, tip in
                              (('Color', "color", ""), ("Outline", "outline", 'Press again to remove'),
                               ("Background", "bg", 'Press again to remove'))]
        for b in self.style_buttons:
            row.addWidget(b)
        box.addWidget(ed.button('Apply style to all captions', self.style_all, edits=True))
        row = QHBoxLayout(); box.addLayout(row)
        row.addWidget(ed.button("+ Sound effect", lambda: ed.audio.add("sfx"), edits=True))
        row.addWidget(ed.button("Detach audio", lambda: ed.audio.detach(), edits=True))
        box.addWidget(ed.button("Auto caption (Tagalog/English)", self.caption, primary=True, edits=True))
        import hulma_autocaption
        ed.autocap = hulma_autocaption.AutoCaption(ed)
        ed.autocap.controls(box)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(tab)
        ed.tabs.addTab(scroll, "Layers")
        self.captioned.connect(self.captions_ready)

    def current(self):
        i = self.list.currentRow()
        return self.ed.layers[i] if 0 <= i < len(self.ed.layers) else None

    def sync(self):
        row = self.list.currentRow()
        self.list.blockSignals(True); self.list.clear()
        for l in self.ed.layers:
            self.list.addItem(f"{engine.clock(l['start'])}  {l['text'] or os.path.basename(l['path'])}")
        self.list.setCurrentRow(min(row, len(self.ed.layers) - 1)); self.list.blockSignals(False)
        self.show_fields(); self.ed.timeline.update()

    def show_fields(self, *_):
        l = self.current()
        self.text.setEnabled(bool(l) and l["kind"] == "text")
        self.text.setText(l["text"] if l else "")
        for w in (self.font, self.anim):
            w.setEnabled(bool(l) and l["kind"] == "text")
        if l:
            self.font.setCurrentFont(more.QFont(l.get("font", "Arial")))
            self.anim.setCurrentIndex(self.anim.findData(l.get("anim", "")))
        for key, s in self.spins.items():
            s.setEnabled(bool(l)); s.blockSignals(True); s.setValue(l.get(key, 1) if l else 0); s.blockSignals(False)

    def set(self, key, value, undo=False):
        l = self.current()
        if not l or self.ed.busy() or l.get(key) == value:
            return
        if undo:
            self.ed.remember()
        l[key] = value
        if key == "color" and l.get("fx"):             # a chosen colour replaces the two-colour fill
            l["fx"] = dict(l["fx"], color2="")
        if key in ("x", "y", "scale"):
            self.ed.pip.edited(l)
        if key in ("text", "start"):
            item = self.list.currentItem()
            item.setText(f"{engine.clock(l['start'])}  {l['text'] or os.path.basename(l['path'])}")
        self.ed.stage.refresh(); self.ed.timeline.update()

    def add(self, kind, **kw):
        self.ed.remember()
        self.ed.layers.append(dict(dict(kind=kind, path="", text="", start=round(self.ed.position(), 2), dur=4.0,
                                        x=0.0, y=0.0, scale=1.0), **kw))
        self.sync(); self.list.setCurrentRow(len(self.ed.layers) - 1); self.ed.stage.refresh()
        target.focus(self.ed, self.ed.layers[-1])

    def add_text(self):
        self.add("text", text='New text', y=-400.0)

    def add_file(self):
        path = QFileDialog.getOpenFileName(self.ed, "Layer", "", "Media (*.mp4 *.mov *.mkv *.webm *.png *.jpg *.jpeg *.bmp *.webp)")[0]
        if path:
            self.add("image" if path.lower().endswith(IMAGES) else "video", path=path, scale=.35, x=self.ed.canvas[0] * .28, y=-self.ed.canvas[1] * .26)

    def remove(self):
        if self.current():
            self.ed.remember(); self.ed.layers.pop(self.list.currentRow()); self.sync(); self.ed.stage.refresh()

    def pick(self, key):
        l = self.current()
        if not l or l["kind"] != "text":
            return self.ed.log('Select a text in the list first.')
        if key != "color" and l.get(key):
            return self.set(key, "", True)
        color = QColorDialog.getColor(parent=self.ed)
        if color.isValid():
            self.set(key, color.name(), True)

    def style_all(self):
        l = self.current()
        if not l or l["kind"] != "text":
            return self.ed.log('Select a text with the style you want first.')
        captions = [c for c in self.ed.layers if c.get("auto")]
        if not captions:
            return self.ed.log("No captions yet.")
        self.ed.remember()
        for c in captions:
            for key, default in (("font", "Arial"), ("color", "#ffffff"), ("outline", ""), ("bg", ""),
                                 ("anim", ""), ("scale", 1.0), ("x", 0.0), ("y", 0.0)):
                c[key] = l.get(key, default)
            if l.get("fx"):
                c["fx"] = dict(l["fx"])
            else:
                c.pop("fx", None)
        self.ed.stage.refresh()
        self.ed.log(f"Applied the style to {len(captions)} caption.")

    # ----- preview -----
    def player(self, path):
        if path not in self.players:
            player, sink = QMediaPlayer(self), QVideoSink(self)
            out = QAudioOutput(self); player.setAudioOutput(out)
            holder = dict(player=player, image=None, out=out)

            def got(frame):
                image = frame.toImage()
                if not image.isNull():
                    holder["image"] = image.scaledToWidth(640) if image.width() > 640 else image
                    self.ed.stage.update()
            sink.videoFrameChanged.connect(got)
            player.setVideoOutput(sink); player.setSource(QUrl.fromLocalFile(path))
            self.players[path] = holder
        return self.players[path]

    def tick(self, position, playing):
        active = set()
        for l in self.ed.layers:
            t = position - l["start"]
            src = l.get("src", 0.0)
            if l["kind"] != "video" or not 0 <= t < l["dur"] or l["path"] in active:
                continue
            active.add(l["path"])
            holder = self.player(l["path"])
            player = holder["player"]
            holder["out"].setVolume(l.get("vol", 1.0) if playing and not l.get("mute") else 0)
            speed = l.get("speed", 1.0)
            at = src + t * speed
            player.setPlaybackRate(speed)
            late = abs(player.position() - at * 1000) > (300 * speed if playing else 50)
            # seeking again before the last seek has landed is what froze the window
            if late and (not playing or time.monotonic() - self.sought.get(l["path"], 0) > 1.5):
                self.sought[l["path"]] = time.monotonic()
                player.setPosition(int(at * 1000))
            player.play() if playing else player.pause()
        for path, holder in self.players.items():
            if path not in active:
                holder["player"].pause()

    def still(self, path):
        """A picture is read once, and made no bigger than the preview needs."""
        if path not in self.stills:
            image = QImage(path)
            if image.width() > 1920:
                image = image.scaledToWidth(1920, Qt.SmoothTransformation)
            self.stills[path] = dict(image=image)
        return self.stills[path]

    def written(self, l, W, H):
        """A caption is drawn once and reused until its words or style change."""
        moving = ("start", "dur", "x", "y", "scale", "lane", "keys", "rot", "opacity", "fadein", "fadeout")
        key = (W, H, repr(sorted((k, v) for k, v in l.items() if k not in moving)))
        if key not in self.words:
            if len(self.words) >= 16:
                self.words.pop(next(iter(self.words)))
            self.words[key] = self.ed.text_picture(l["text"], W, H, l.get("font", "Arial"), l)
        return self.words[key]

    def draw(self, p, W, H, position):
        for l in self.ed.layers:
            if not 0 <= position - l["start"] < l["dur"] or (l.get("capbg") and self.ed.clips):
                continue
            self.ed.pip.follow(l, position)
            if l["kind"] == "text":
                anim, t = l.get("anim", ""), min(1, (position - l["start"]) / .4)
                slide = 200 * (1 - t)
                p.save()
                p.setOpacity((t if anim else 1) * l.get("opacity", 1.0) * target.fade_level(l, position))
                p.translate(W / 2 + l["x"] - (slide if anim == "right" else 0), H / 2 + l["y"] + (slide if anim == "up" else 0))
                p.rotate(l.get("rot", 0.0))
                p.scale(l["scale"], l["scale"])
                p.drawImage(-W // 2, -H // 2, self.written(l, W, H)); p.restore()
                continue
            if l["kind"] == "blur":               # the preview only marks the area; export does the hiding
                w, h = W * l["scale"], W * l["scale"] * l["ratio"]
                area = QRectF((W - w) / 2 + l["x"], (H - h) / 2 + l["y"], w, h)
                p.fillRect(area, more.QColor(110, 110, 110, 215))
                p.fillRect(area, more.Qt.Dense4Pattern)
                continue
            if l["kind"] == "image":
                holder = self.still(l["path"])
            else:
                holder = self.player(l["path"])
            image = holder["image"]
            if image is not None and not image.isNull():
                w = W * l["scale"]; h = w * image.height() / image.width()
                image = self.ed.pip.picture(l, image)
                p.save(); p.setRenderHint(p.RenderHint.SmoothPixmapTransform)
                if l.get("blurbg"):             # a soft, filled copy behind the whole picture
                    soft = target.styled(self.ed, l, image).scaledToWidth(32, Qt.SmoothTransformation)
                    k = max(W / soft.width(), H / soft.height())
                    p.drawImage(QRectF((W - soft.width() * k) / 2, (H - soft.height() * k) / 2,
                                       soft.width() * k, soft.height() * k), soft)
                p.setOpacity(l.get("opacity", 1.0) * target.fade_level(l, position))
                p.translate(W / 2 + l["x"], H / 2 + l["y"]); p.rotate(l.get("rot", 0.0))
                p.drawImage(QRectF(-w / 2, -h / 2, w, h), target.styled(self.ed, l, image)); p.restore()

    # ----- captions -----
    def caption(self):
        if not self.ed.clips:
            return self.ed.log('Import a video first.')
        jobs, at = [], 0.0
        for c in self.ed.clips:
            if c["media"]["audio"]:
                jobs.append((c["path"], c["start"], c["end"], c["speed"], at))
            at += engine.length(c)
        self.ed.log('Creating captions… (first time downloads a model; needs internet)')
        self.ed.exporting = True; self.ed.freeze(True)
        stop = Job()

        def cancel():
            stop.set()
            self.ed.exporting = False; self.ed.freeze(False)
            self.ed.log("Captions cancelled.")
        self.ed.tasks.start("captions", "Creating captions", cancel=cancel)
        if not getattr(self, "stepping", False):
            self.stepping = True
            self.stepped.connect(lambda percent: self.ed.tasks.set("captions", percent))
        stop.start(lambda: self.transcribe(jobs, stop))

    def transcribe(self, jobs, stop):
        try:
            import hulma_hear, hulma_smart
            found = []
            for n, (path, a, b, speed, at) in enumerate(jobs):
                stop.post(self.stepped.emit, n * 100 // len(jobs))
                heard = hulma_hear.words(path, a, b, self.ed.tmp)
                found += [(at + s / speed, max(.3, e - s) / speed, text)        # timed word by word
                          for s, e, text in hulma_smart.units(heard, most=getattr(self.ed, "caption_words", 4))]
            stop.post(self.captioned.emit, found, "")
        except Exception as error:
            stop.post(self.captioned.emit, [], str(error))

    def captions_ready(self, found, error):
        self.ed.tasks.finish("captions", bool(found) and not error)
        self.ed.exporting = False; self.ed.freeze(False)
        if error or not found:
            self.ed.caption_style_pending = None
            return self.ed.log(f"No captions were made. {error or 'No speech was heard.'}")
        self.ed.remember()                        # running it again replaces the old captions
        self.ed.layers[:] = [l for l in self.ed.layers if not l.get("auto")]
        for start, dur, text in found:
            self.ed.layers.append(dict(kind="text", path="", text=text, start=start, dur=dur,
                                       x=0.0, y=0.0, scale=1.0, auto=True))
        caption_style = getattr(self.ed, "caption_style_pending", None)
        if caption_style:
            try:
                import hulma_production_intelligence
                hulma_production_intelligence.format_caption_layers(self.ed.layers, *caption_style)
            finally:
                self.ed.caption_style_pending = None
        self.sync(); self.ed.stage.refresh()
        self.ed.log(f"{len(found)} caption(s) added. You can edit them in Layers.")


class Autosave(QObject):
    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.last, self.restoring = ed, "", None
        self.timer = QTimer(self); self.timer.timeout.connect(self.save)
        QTimer.singleShot(300, self.recover)

    def save(self):
        ed = self.ed
        if not (ed.clips or ed.layers) or ed.director.running:
            return
        data = project.data(ed)
        if data != self.last:
            try:
                SAVE.parent.mkdir(parents=True, exist_ok=True)
                temp = SAVE.with_suffix(".tmp"); temp.write_text(data, encoding="utf-8"); os.replace(temp, SAVE)
                self.last = data
            except OSError as error:
                ed.log(f"Could not autosave: {error}")

    def recover(self):
        ed = self.ed
        if SAVE.exists() and QMessageBox.question(ed, "Recovery", 'Hulma did not close properly. Restore the last project?') == QMessageBox.Yes:
            try:
                missing = project.load(ed, SAVE.read_text(encoding="utf-8"))
                if missing is None:             # cancelled: keep a copy of the autosave
                    SAVE.replace(SAVE.with_suffix(".bak"))
                elif missing:
                    ed.log(f"{missing} file(s) could not be restored (missing or moved).")
                    SAVE.replace(SAVE.with_suffix(".bak"))
            except Exception as error:
                ed.log(f"Could not restore: {error}")
                SAVE.replace(SAVE.with_suffix(".bak"))
        self.timer.start(5000)

    def clear(self):
        self.timer.stop()
        SAVE.unlink(missing_ok=True)
