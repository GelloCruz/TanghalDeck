"""Sounds on the timeline, dragging on the preview, text fonts and animation."""
import hulma_music
import time
import os, re
import numpy as np
from PySide6.QtCore import Qt, QUrl, QRectF, QRect, QPointF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
import hulma_engine as engine
import hulma_target as target
import hulma_link as link
import hulma_project as project

ANIMS = [('No animation', ""), ("Fade", "fade"), ('Slide up', "up"), ('Slide right', "right")]


def text_box(l, W, H):
    """Where a text or picture layer sits on the canvas."""
    f = QFont(l.get("font", "Arial")); f.setBold(True); f.setPixelSize(64)
    r = QFontMetrics(f).boundingRect(QRect(60, 0, W - 120, H - 80), int(Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap), l["text"])
    s = l["scale"]
    return QRectF(W / 2 + l["x"] + (r.x() - W / 2) * s, H / 2 + l["y"] + (r.y() - H / 2) * s, r.width() * s, r.height() * s)


# ---------------------------------------------------------------- sounds
def file_length(path):
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", engine.ffmpeg("-i", path).stderr.decode("utf-8", "replace"))
    return int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3]) if found else 0.0


def sound(kind, path, at, dur, **kw):
    return dict(dict(kind=kind, path=path, at=at, start=0.0, dur=dur, speed=1.0, vol=.3 if kind == "music" else 1.0,
                     fadein=1.0 if kind == "music" else 0.0, fadeout=1.5 if kind == "music" else 0.0), **kw)


class Sounds:
    ROW = {"music": 0, "voice": 1, "sfx": 2, "custom": 3}

    def __init__(self, ed):
        self.ed, self.players, self.drag, self.picked = ed, {}, None, None
        self.marks = {}

    def add(self, kind, at=None):
        ed = self.ed
        path = QFileDialog.getOpenFileName(ed, "Audio", "", "Audio (*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.mp4)")[0]
        full = file_length(path) if path else 0
        if not full:
            return
        at = (0.0 if kind == "music" else ed.position()) if at is None else at
        ed.remember()
        ed.sounds.append(sound(kind, path, at, full))          # the whole song, never trimmed
        ed.autocap.placed(ed.sounds[-1])
        ed.timeline.update()

    def detach(self):
        ed, c = self.ed, self.ed.clip()
        if not c or not c["media"]["audio"] or c["mute"]:
            return ed.log('This clip has no audio to detach.')
        ed.remember()
        at = sum(map(engine.length, ed.clips[:ed.current]))
        ed.sounds.append(dict(sound("voice", c["path"], at, engine.length(c), start=c["start"], speed=c["speed"]),
                              link=link.tag(c), shift=0.0, lo=c["start"], hi=c["end"]))
        c["mute"] = True
        ed.timeline.update()

    def box(self, s):
        tl = self.ed.timeline
        y = tl.VIDEO_TOP + tl.VIDEO_H + 6 + self.ROW.get(s.get("kind", "sfx"), 2) * (tl.AUDIO_H + 6)
        return QRectF(tl.x_of(s["at"]), y, max(6, s["dur"] * tl.scale()), tl.AUDIO_H)

    def paint(self, p):
        for s in self.ed.sounds:
            box = self.box(s)
            colors = {"music": "#6d5a9c", "voice": "#8a5c3a", "sfx": "#2f7d72", "custom": "#397a9b"}
            p.setPen(QPen(QColor("#f2a93b" if s is self.picked else "#f1ebe2"), 2 if s is self.picked else 1)); p.setBrush(QColor(colors.get(s.get("kind"), "#2f7d72")))
            p.drawRoundedRect(box, 5, 5)
            p.drawText(box.adjusted(8, 0, -4, 0), Qt.AlignVCenter, hulma_music.label(hulma_music.name_of(s["path"])) or os.path.basename(s["path"]))

    def press(self, x, y, button):
        self.picked = None
        for s in reversed(self.ed.sounds):
            box = self.box(s)
            if not box.contains(x, y):
                continue
            self.picked = s
            if button == Qt.RightButton:
                self.menu(s)
            else:
                mode = "left" if x - box.left() < 7 else "right" if box.right() - x < 7 else "move"
                self.ed.remember()
                self.drag = (s, mode, x, dict(s))
            return True
        return False

    def move(self, x, y=None):
        if not self.drag:
            return False
        s, mode, x0, old = self.drag
        d = (x - x0) / self.ed.timeline.scale()
        ed = self.ed
        if abs(x - x0) > 3:
            s.pop("link", None)          # moved or trimmed by hand: it stays where you put it
        points = [0.0, ed.position()] + [row[5] for row in project.layout(ed)] + [project.total(project.layout(ed))]
        points += [t for o in ed.sounds if o is not s for t in (o["at"], o["at"] + o["dur"])]
        edge = old["at"] + (old["dur"] if mode == "right" else 0)
        hit = project.snap(ed, edge + d, points)
        if mode == "move" and hit == edge + d:          # start did not catch, so try the end
            tail = old["at"] + old["dur"] + d
            hit += project.snap(ed, tail, points) - tail
        d = hit - edge
        if mode == "move":
            s["at"] = max(0.0, old["at"] + d)
            if y is not None:
                self.change_track(s, old, y)
        elif mode == "right":
            limit = 36000 if s["kind"] == "music" else (file_length_cache(s["path"]) - old["start"]) / old["speed"]
            s["dur"] = max(.2, min(limit, old["dur"] + d))
        else:
            d = max(-old["at"], -old["start"] / old["speed"], min(d, old["dur"] - .2))
            s.update(at=old["at"] + d, start=old["start"] + d * old["speed"], dur=old["dur"] - d)
        self.ed.timeline.update()
        return True

    def change_track(self, s, old, y):
        tl = self.ed.timeline
        row = int((y - tl.VIDEO_TOP - tl.VIDEO_H - 6) // (tl.AUDIO_H + 6))
        if not 0 <= row < len(tl.AUDIO_ROWS):
            return
        kind = tl.AUDIO_ROWS[row][1]
        headers = getattr(self.ed, "headers", None)
        if headers and kind in headers.state["lock"]:
            return
        s["kind"], s["dur"] = kind, old["dur"]
        if kind != "music":                 # only music repeats
            s["dur"] = min(old["dur"], max(.2, (file_length_cache(s["path"]) - s["start"]) / s["speed"]))

    def menu(self, s):
        m = QMenu(self.ed)
        acts = {m.addAction(f"{name}: {s[key]:.2f}"): (key, name, top) for key, name, top in
                (("fadein", "Fade in (s)", 30), ("fadeout", "Fade out (s)", 30), ("vol", 'Volume (0–2)', 2))}
        move_voice = m.addAction("Move to Voiceover track")
        move_sfx = m.addAction("Move to Sound Effects track")
        move_music = m.addAction("Move to Music track")
        move_custom = m.addAction("Move to Custom Audio track")
        delete = m.addAction('Delete')
        script = m.addAction("Add script / lyrics…")
        auto = m.addAction("Auto Caption")
        picked = m.exec(self.ed.cursor().pos())
        if picked == script:
            import hulma_script
            return hulma_script.audio(self.ed, s)
        if picked == auto:
            import hulma_script
            return hulma_script.audio(self.ed, s, hulma_script.run)
        if picked == delete:
            self.ed.remember(); self.ed.sounds.remove(s)
        elif picked in (move_voice, move_sfx, move_music, move_custom):
            self.ed.remember()
            s["kind"] = {move_voice: "voice", move_sfx: "sfx", move_music: "music", move_custom: "custom"}[picked]
            self.ed.timeline.update()
        elif picked:
            key, name, top = acts[picked]
            value, ok = QInputDialog.getDouble(self.ed, "Audio", name, s[key], 0, top, 2)
            if ok:
                self.ed.remember(); s[key] = value
        self.ed.timeline.update()

    def tick(self, position, playing):
        active = set()
        for s in self.ed.sounds:
            t = position - s["at"]
            if not playing or not 0 <= t < s["dur"]:
                continue
            key = (id(s), s["path"])          # id alone can be reused by a new sound
            active.add(key)
            if key not in self.players:
                player, out = QMediaPlayer(self.ed), QAudioOutput(self.ed)
                player.setAudioOutput(out); player.setSource(QUrl.fromLocalFile(s["path"]))
                player.setLoops(QMediaPlayer.Infinite if s["kind"] == "music" else 1)
                player.errorOccurred.connect(lambda _code, text: self.ed.log(f"Audio error: {text}"))
                self.players[key] = (player, out)
            player, out = self.players[key]
            gain = min(1, t / s["fadein"] if s["fadein"] else 1, (s["dur"] - t) / s["fadeout"] if s["fadeout"] else 1)
            gain *= float(np.interp(t, [k[0] for k in s["vkeys"]], [k[1] for k in s["vkeys"]])) if s.get("vkeys") else 1
            if s["kind"] == "music" and not s.get("noduck") and self.ed.style_tools.talking(position):
                gain *= 1 - self.ed.duck
            out.setVolume(min(1.0, s["vol"] * gain))
            player.setPlaybackRate(s["speed"])
            line = (s["start"] + t * s["speed"]) * 1000      # where the timeline says we are
            want = line % player.duration() if player.duration() > 0 else line
            now, last = time.monotonic(), self.marks.get(key)
            jumped = last is None or abs(line - last[0] - (now - last[1]) * 1000 * s["speed"]) > 500
            sought = now if last is None else last[2]
            far = abs(player.position() - want)
            if (jumped and far > 150) or (far > 1500 and now - sought > 3):
                player.setPosition(int(want))
                sought = now
            self.marks[key] = (line, now, sought)
            if player.playbackState() != QMediaPlayer.PlayingState and (jumped or player.mediaStatus() != QMediaPlayer.EndOfMedia):
                player.play()
        for key, (player, _) in self.players.items():
            if key not in active:
                self.marks.pop(key, None)
                player.pause()


_lengths = {}


def file_length_cache(path):
    if path not in _lengths:
        _lengths[path] = file_length(path)
    return _lengths[path]


# ---------------------------------------------------------------- dragging on the preview
class Drag:
    def __init__(self, stage):
        self.stage, self.ed, self.state, self.picked = stage, stage.ed, None, None

    def canvas(self):
        W, H = self.ed.canvas
        unit = min(self.stage.width() / W, self.stage.height() / H)
        return W, H, unit

    def point(self, e):
        W, H, unit = self.canvas()
        return QPointF((e.position().x() - (self.stage.width() - W * unit) / 2) / unit,
                       (e.position().y() - (self.stage.height() - H * unit) / 2) / unit)

    def box(self, item):
        W, H, _ = self.canvas()
        if item is self.ed.clip():
            f = self.stage.frame
            if f is None:
                return QRectF()
            fills = self.ed.vertical and not item["blurbg"]
            fit = (max if fills else min)(W / f.width(), H / f.height())
            w, h = min(f.width() * fit, W) if fills else f.width() * fit, min(f.height() * fit, H)
            s = item["scale"]
            return QRectF(W / 2 + item["x"] - w * s * (.5 - item["cl"]), H / 2 + item["y"] - h * s * (.5 - item["ct"]),
                          w * s * (1 - item["cl"] - item["cr"]), h * s * (1 - item["ct"] - item["cb"]))
        if item["kind"] == "text":
            return text_box(item, W, H)
        if item["kind"] == "blur":
            w, h = W * item["scale"], W * item["scale"] * item["ratio"]
            return QRectF((W - w) / 2 + item["x"], (H - h) / 2 + item["y"], w, h)
        holder = self.ed.extra.players.get(item["path"])
        image = holder and holder["image"]
        ratio = image.height() / image.width() if image is not None and not image.isNull() else 9 / 16
        w = W * item["scale"]
        return QRectF((W - w) / 2 + item["x"], (H - w * ratio) / 2 + item["y"], w, w * ratio)

    def press(self, e):
        ed = self.ed
        if ed.busy() or not (ed.clips or ed.layers):
            return
        ed.player.pause()
        ed.tail_run = False
        main = ed.clip() if ed.tail is None else None       # the V1 picture, only when it is showing
        at, unit = self.point(e), self.canvas()[2]
        item = self.picked
        visible = lambda l: 0 <= ed.position() - l["start"] < l["dur"]
        alive = item is not None and (item is main and main is not None or any(item is l and visible(l) for l in ed.layers))
        resize = alive and (self.box(item).bottomRight() - at).manhattanLength() * unit < 24
        if not resize:
            item = next((l for l in reversed(ed.layers) if visible(l) and self.box(l).contains(at)), None)
            if item is None and main and self.box(main).contains(at):
                item = main
        self.picked = item
        target.focus(ed, item)
        if item is not None:
            ed.remember()
            if item is not ed.clip():
                ed.extra.list.setCurrentRow(next(i for i, l in enumerate(ed.layers) if l is item))
            center = QPointF(self.canvas()[0] / 2 + item["x"], self.canvas()[1] / 2 + item["y"])
            self.state = (resize, at, item["x"], item["y"], item["scale"], center)
        self.stage.update()

    def move(self, e):
        if not self.state:
            return
        resize, start, x, y, scale, center = self.state
        at, item = self.point(e), self.picked
        if resize:
            ratio = (at - center).manhattanLength() / max(1, (start - center).manhattanLength())
            item["scale"] = min(3.0, max(.05, scale * ratio))
        else:
            item["x"], item["y"] = x + at.x() - start.x(), y + at.y() - start.y()
        self.ed.sync_inspector(); self.stage.update()

    def release(self, e):
        if self.state:
            self.state = None
            if self.picked is not self.ed.clip():
                self.ed.pip.edited(self.picked)
            self.ed.extra.show_fields()

    def paint(self, p, unit):
        item = self.picked
        if item is None or self.ed.playing() or not (item is self.ed.clip() or any(item is l for l in self.ed.layers)):
            return
        box, k = self.box(item), 7 / max(unit, .01)
        p.setOpacity(1); p.setPen(QPen(QColor("#f2a93b"), 2 / max(unit, .01))); p.setBrush(Qt.NoBrush)
        p.drawRect(box)
        p.fillRect(QRectF(box.right() - k, box.bottom() - k, 2 * k, 2 * k), QColor("#f2a93b"))
