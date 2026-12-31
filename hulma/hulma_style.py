"""Audio tab (ducking, meter, beats, volume keyframes) and Itsura tab (filters, LUT, shapes, presets, intro/outro)."""
import math, shutil, threading
import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QColor, QPolygonF, QFont, QLinearGradient
from PySide6.QtWidgets import *
import hulma_engine as engine
import hulma_effects as effects
import hulma_project as project
import hulma_target as target

LOOKS = {"Orihinal": (0, 1, 1, 0), "Maliwanag": (.06, 1.05, 1.1, 0), "Mainit": (.02, 1.04, 1.1, .05),
         "Malamig": (0, 1.04, .95, -.05), "Cinematic": (-.02, 1.15, .9, .025), "Vintage": (.04, .9, .75, .06),
         "Black && White": (0, 1.12, 0, 0), "Matingkad": (0, 1.1, 1.45, 0),
         "Pasko": (.03, 1.08, 1.2, .045), "Golden hour": (.035, 1.02, 1.12, .09), "Lumang pelikula": (.05, .85, .6, .035),
         "Teal cool": (-.01, 1.12, 1.05, -.08), "Pang-gabi": (.12, 1.08, 1.05, -.01), "Soft pastel": (.08, .88, .9, .01)}
# 50 more filters: (brightness, contrast, saturation, warmth)
_MOODS = (("Soft", .06, .9, .92), ("Bold", -.01, 1.24, 1.2), ("Film", .03, .96, .8), ("Night", -.07, 1.14, .92), ("Bright", .1, 1.04, 1.12))
_TINTS = (("neutral", .004), ("amber", .085), ("rose", .048), ("honey", .115), ("sunfire", .15),
          ("azure", -.048), ("cobalt", -.085), ("arctic", -.12), ("cream", .022), ("slate", -.024))
LOOKS.update({f"{m} {t}": (b, c, s, w) for m, b, c, s in _MOODS for t, w in _TINTS})

# 50 more: five new moods in the same ten tints
LOOKS.update({f"{m} {t}": (b, c, s, w) for m, b, c, s in (
    ("Dreamy", .09, .86, 1.08), ("Moody", -.09, 1.2, .72), ("Crisp", .02, 1.3, 1.05),
    ("Faded", .08, .78, .62), ("Rich", -.02, 1.12, 1.4)) for t, w in _TINTS})

# 86 more: eight moods in the ten tints, and six single looks
LOOKS.update({f"{m} {t}": (b, c, s, w) for m, b, c, s in (
    ("Airy light", .12, .9, .95), ("Deep", -.11, 1.26, 1.05), ("Pop", .03, 1.18, 1.55), ("Muted", .01, .94, .55),
    ("Glow", .09, 1.02, 1.2), ("Cinema", -.04, 1.2, .85), ("Retro", .05, .86, .72), ("Mono", 0, 1.15, .1))
    for t, w in _TINTS})
LOOKS.update({"Fiesta colors": (.03, 1.14, 1.7, .03), "Rainy day": (-.05, .9, .7, -.07), "Beach day": (.08, 1.06, 1.3, .05),
              "Old church": (-.03, 1.08, .8, .09), "Stage blue": (-.06, 1.22, 1.15, -.13), "Warm skin": (.04, 1.02, 1.06, .055)})

TEXTS = {  # font, colour, outline, background, animation, scale, y
    "Malaking title": ("Impact", "#ffffff", "#000000", "", "fade", 1.8, -420),
    "Lower third": ("Arial", "#ffffff", "", "#1b1917", "right", .9, -20),
    "Subtitle": ("Arial", "#ffffff", "#000000", "", "", .8, 0),
    'Yellow highlight': ("Arial", "#111111", "", "#f2d03b", "up", 1.1, -200),
    "Bible verse": ("Georgia", "#fff4d6", "#000000", "", "fade", 1.1, -350),
    "Christmas greeting": ("Georgia", "#ffffff", "#8b0f14", "", "fade", 1.6, -420),
    "Birthday": ("Impact", "#ffd84d", "#7a1f5c", "", "up", 1.6, -400),
    "Name tag": ("Arial", "#ffffff", "", "#0b5d46", "right", .8, -60),
    "Announcement": ("Impact", "#ffffff", "", "#b3261e", "up", 1.2, -420),
    "Quote": ("Times New Roman", "#ffffff", "#000000", "", "fade", 1.2, -300)}
THEMES = {"Simple": ("#000000", "#000000"), 'Blue night': ("#0b1d3a", "#000000"), "Mainit": ("#7a2e0e", "#1a0803"),
          "Pasko": ("#8b0f14", "#08361f"), "Gold night": ("#5c4310", "#0d0a03"), "Pink party": ("#8a1c5a", "#24041a"),
          "Forest": ("#14532d", "#03150a")}
SHAPES = ["→ Arrow pakanan", "← Arrow pakaliwa", "↑ Arrow pataas", "↓ Arrow pababa", "Kahon", 'Circle', "Linya",
          "⭐", "❤️", "🔥", "👍", "😂", "✅", "❗", "🎵", "🙏"]


def shape_file(name, color):
    img = QImage(512, 512, QImage.Format_ARGB32); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 28, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if "Arrow" in name:
        p.translate(256, 256); p.rotate({"→": 0, "↓": 90, "←": 180, "↑": 270}[name[0]])
        p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ((-230, -55), (30, -55), (30, -150), (235, 0), (30, 150), (30, 55), (-230, 55))]))
    elif name == "Kahon":
        p.drawRoundedRect(QRectF(30, 100, 452, 312), 24, 24)
    elif name == 'Circle':
        p.drawEllipse(QRectF(30, 30, 452, 452))
    elif name == "Linya":
        p.drawLine(30, 256, 482, 256)
    else:
        f = QFont("Segoe UI Emoji"); f.setPixelSize(380); p.setFont(f)
        p.drawText(img.rect(), Qt.AlignCenter, name)
    p.end()
    path = effects.new_file(".png"); img.save(path)
    return path


def read_cube(path):
    size, rows = 0, []
    for line in open(path, encoding="utf-8", errors="replace"):
        part = line.split()
        if part[:1] == ["LUT_3D_SIZE"]:
            size = int(part[1])
        elif len(part) == 3 and part[0][0] in "-.0123456789":
            rows.append([float(v) for v in part])
    if not size or len(rows) != size ** 3:
        raise ValueError('Not a 3D LUT .cube file.')
    return (np.clip(rows, 0, 1) * 255).astype(np.uint8).reshape(size, size, size, 3)     # blue, green, red


def volume_at(item, t):
    keys = item.get("vkeys")
    return float(np.interp(t, [k[0] for k in keys], [k[1] for k in keys])) if keys else 1.0


def beat_times(samples, rate=8000):
    """Sudden rises in loudness, at least 0.3 s apart."""
    hop = rate // 50
    energy = np.sqrt((samples[:len(samples) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1))
    rise = np.maximum(np.diff(energy, prepend=energy[:1]), 0)
    out = []
    for i, v in enumerate(rise):
        near = rise[max(0, i - 50):i + 50]
        if v > .01 and v >= rise[max(0, i - 4):i + 5].max() and v > near.mean() + 1.5 * near.std() and (not out or i / 50 - out[-1] >= .3):
            out.append(i / 50)
    return out


def pcm(path):
    raw = engine.ffmpeg("-i", path, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-").stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


class Style:
    def __init__(self, ed):
        self.ed, self.peaks, self.luts, self.level = ed, {}, {}, 0.0

        def tab(title):
            w = QWidget(); box = QVBoxLayout(w); ed.tabs.addTab(w, title)
            return box

        def button(box, text, fn):
            box.addWidget(ed.button(text, fn, edits=True))

        def combo(box, items):
            c = QComboBox(); c.addItems(list(items)); box.addWidget(c)
            return c

        def number(box, label, low, high, value):
            box.addWidget(QLabel(label))
            s = QSpinBox(); s.setRange(low, high); s.setValue(value); box.addWidget(s)
            return s

        a = tab('Sound')
        self.duck = number(a, 'Lower music when someone speaks (%)', 0, 100, 75)
        self.duck.valueChanged.connect(lambda v: setattr(ed, "duck", v / 100))
        every = number(a, 'Marker every few beats', 1, 16, 4)
        button(a, 'Find the music beats', lambda: self.beats(every.value()))
        button(a, 'Split video at markers', self.split)
        vol = number(a, 'Volume at keyframe (%) — select audio, or none = clip', 0, 200, 100)
        button(a, '◆ Volume keyframe here', lambda: self.volume_key(vol.value() / 100))
        button(a, 'Delete volume keyframes', self.clear_keys)
        button(a, '↺  Default audio', lambda: (every.setValue(4), vol.setValue(100), self.reset_audio()))
        a.addStretch()

        b = tab("Look")
        look = combo(b, LOOKS); look.textActivated.connect(self.look)
        button(b, 'Load LUT (.cube)', self.load_lut)
        button(b, 'Remove LUT', lambda: self.put(lut=""))
        shape = combo(b, SHAPES)
        button(b, "+ Sticker / shape", lambda: self.shape(shape.currentText()))
        text = combo(b, TEXTS)
        button(b, 'Apply text preset', lambda: self.text(text.currentText()))
        theme = combo(b, THEMES)
        button(b, '+ Intro at the start', lambda: self.title_card(theme.currentText(), True))
        button(b, '+ Outro at the end', lambda: self.title_card(theme.currentText(), False))
        b.addStretch()

    # ----- audio -----
    def music(self):
        picked = self.ed.audio.picked
        if any(s is picked for s in self.ed.sounds):
            return picked

    def volume_key(self, gain):
        ed, s = self.ed, self.music()
        c = ed.clip()
        item = s or c
        if not item:
            return
        t = ed.position() - s["at"] if s else ed.fx.now(c)
        if s and not 0 <= t <= s["dur"]:
            return ed.log('Move the playhead inside the selected audio.')
        ed.remember()
        item["vkeys"] = sorted([k for k in item.get("vkeys", []) if abs(k[0] - t) > .1] + [[t, gain]])
        ed.log(f"Volume keyframe: {gain:.0%} ({len(item['vkeys'])} already).")
        ed.timeline.update()

    def reset_audio(self):
        """Back to normal: ducking, and the selected audio (or clip) volume, fades and keyframes."""
        ed, s = self.ed, self.music()
        item = s or ed.clip()
        if item:
            ed.remember()
            if s:
                music = s["kind"] == "music"
                s.update(vkeys=[], vol=.3 if music else 1.0, fadein=1.0 if music else 0.0, fadeout=1.5 if music else 0.0)
            else:
                item.update(vkeys=[], vol=1.0, voice=False)
        self.duck.setValue(75)
        ed.sync_inspector(); ed.timeline.update()
        ed.log("Audio is back to default." + (" Ctrl+Z to undo." if item else ""))

    def clear_keys(self):
        item = self.music() or self.ed.clip()
        if item:
            self.ed.remember(); item["vkeys"] = []; self.ed.timeline.update()

    def beats(self, every):
        ed = self.ed
        s = self.music() or next((s for s in ed.sounds if s["kind"] == "music"), None)
        if not s:
            return ed.log('Add music to the timeline first.')
        samples = pcm(s["path"])
        if not len(samples):
            return ed.log('Could not read the music.')
        part = samples[int(s["start"] * 8000):]
        need = int(s["dur"] * s["speed"] * 8000)
        part = np.tile(part, need // max(len(part), 1) + 1)[:need]          # music loops
        found = [s["at"] + t / s["speed"] for t in beat_times(part)][::every]
        ed.remember()
        ed.markers[:] = sorted(set(ed.markers) | set(found))
        ed.log(f"{len(found)} beat marker(s) added.")
        ed.timeline.update()

    def split(self):
        ed = self.ed
        if not ed.clips or not ed.markers:
            return ed.log('A video and markers are required.')
        ed.remember()
        for m in sorted(ed.markers, reverse=True):
            for _, _, c_start, c_end, speed, at in project.layout(ed):
                src = c_start + (m - at) * speed
                if c_start + .2 < src < c_end - .2 and at <= m:
                    c = next(c for c, r in zip(ed.clips, project.layout(ed)) if r[5] == at)
                    engine.apply_step(ed.clips, "split", dict(uid=c["uid"], at=src, new=next(engine._uid)))
                    break
        ed.select(0)

    def load_peaks(self, path):
        if path not in self.peaks:
            self.peaks[path] = None

            def work():
                x = np.abs(pcm(path))
                self.peaks[path] = np.maximum.reduceat(x, np.arange(0, len(x), 400)) if len(x) else x
            threading.Thread(target=work, daemon=True).start()
        return self.peaks[path]

    def peak(self, path, t):
        p = self.load_peaks(path)
        return float(p[int(t * 20) % len(p)]) if p is not None and len(p) else 0.0

    def talking(self, position):
        c = self.ed.clip()
        if c and not c["mute"] and c["media"]["audio"] and self.peak(c["path"], self.ed.fx.now(c)) > .08:
            return True
        return any(s["kind"] == "voice" and 0 <= position - s["at"] < s["dur"]
                   and self.peak(s["path"], s["start"] + (position - s["at"]) * s["speed"]) > .08 for s in self.ed.sounds)

    def tick(self, position, playing):
        """Estimated peak of everything that sounds now, shown on the meter."""
        total, c = 0.0, self.ed.clip()
        if playing:
            if c and not c["mute"] and c["media"]["audio"]:
                t = self.ed.fx.now(c)
                total += self.peak(c["path"], t) * c["vol"] * volume_at(c, t)
            for s in self.ed.sounds:
                t = position - s["at"]
                if 0 <= t < s["dur"]:
                    gain = s["vol"] * volume_at(s, t)
                    if s["kind"] == "music" and not s.get("noduck") and self.talking(position):
                        gain *= 1 - self.ed.duck
                    total += self.peak(s["path"], s["start"] + t * s["speed"]) * gain
            for l in self.ed.layers:
                t = position - l["start"]
                if l["kind"] == "video" and 0 <= t < l["dur"] and l.get("vol", 1.0):
                    total += self.peak(l["path"], l.get("src", 0.0) + t * l.get("speed", 1.0)) * l.get("vol", 1.0)
        db = 20 * math.log10(total) if total > .004 else -48
        self.level = max(db, self.level - 1.5) if playing else -48
        m = self.ed.meter
        m.setValue(int(min(0, self.level)))
        m.setFormat("SOBRA!" if self.level > -1 else f"{self.level:.0f} dB")
        color = "#e5604d" if self.level > -1 else "#f2a93b" if self.level > -9 else "#3fb8a6"
        m.setStyleSheet(f"QProgressBar::chunk{{background:{color}}}")

    # ----- looks -----
    def put(self, **values):
        c = target.current(self.ed)
        if c and all(target.supports(c, k) for k in values):
            self.ed.remember(); c.update(values); self.ed.sync_inspector(); self.ed.stage.refresh()

    def look(self, name):
        if not self.ed.busy():
            self.put(**dict(zip(("bright", "contrast", "sat", "warmth"), LOOKS[name])))

    def load_lut(self):
        path = QFileDialog.getOpenFileName(self.ed, "LUT", "", "LUT (*.cube)")[0]
        if not path:
            return
        try:
            read_cube(path)
        except (ValueError, OSError) as error:
            return self.ed.log(str(error))
        kept = effects.new_file(".cube"); shutil.copyfile(path, kept)
        self.put(lut=kept)

    def graded(self, c, image):
        for key in ("lut", "gradecube"):
            if c.get(key):
                image = self.apply_cube(c[key], image)
        return image

    def apply_cube(self, path, image):
        if path not in self.luts:
            try:
                self.luts[path] = read_cube(path)
            except (ValueError, OSError):
                self.luts[path] = None
        table = self.luts[path]
        if table is None:
            return image
        image = image.convertToFormat(QImage.Format_RGBA8888)
        h, w = image.height(), image.width()
        a = np.frombuffer(image.constBits(), np.uint8, h * w * 4).reshape(h, w, 4).copy()
        i = (a[..., :3].astype(np.uint16) * (len(table) - 1) + 127) // 255
        a[..., :3] = table[i[..., 2], i[..., 1], i[..., 0]]
        return QImage(a.data, w, h, w * 4, QImage.Format_RGBA8888).copy()

    def shape(self, name):
        color = QColor("#f2a93b")
        if "Arrow" in name or name in ("Kahon", 'Circle', "Linya"):
            color = QColorDialog.getColor(color, self.ed)
        if color.isValid():
            self.ed.extra.add("image", path=shape_file(name, color.name()), scale=.18)

    def text(self, name):
        ed = self.ed
        font, color, outline, bg, anim, scale, y = TEXTS[name]
        l = ed.extra.current()
        if not l or l["kind"] != "text":
            ed.extra.add("text", text='New text')
            l = ed.extra.current()
        else:
            ed.remember()
        l.pop("fx", None)
        l.update(font=font, color=color, outline=outline, bg=bg, anim=anim, scale=scale, x=0.0, y=float(y))
        ed.extra.sync(); ed.stage.refresh()

    def title_card(self, theme, intro, words=None):
        ed, ok = self.ed, True
        if words is None:
            words, ok = QInputDialog.getText(ed, "Intro" if intro else "Outro", "Text:", text="" if intro else 'Thanks for watching!')
        if not ok or not words.strip():
            return
        W, H = ed.canvas
        img = QImage(W, H, QImage.Format_RGB888)
        p = QPainter(img); g = QLinearGradient(0, 0, 0, H)
        g.setColorAt(0, QColor(THEMES[theme][0])); g.setColorAt(1, QColor(THEMES[theme][1]))
        p.fillRect(img.rect(), g); p.end()
        path = effects.new_file(".png"); img.save(path)
        media = engine.load_media(path)
        ed.remember()
        n = 0 if intro else len(ed.clips)
        ed.clips.insert(n, engine.new_clip(media, end=3.0) | dict(fadein=.5, fadeout=.5))
        project.follow(ed)
        at = sum(map(engine.length, ed.clips[:n]))
        ed.layers.append(dict(kind="text", path="", text=words.strip(), start=at, dur=3.0, x=0.0, y=-H * .38,
                              scale=1.6, anim="fade", outline="#000000"))
        ed.extra.sync(); ed.select(n); ed.timeline.fit()
