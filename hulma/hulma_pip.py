"""PiP tab (layer order, sound, green screen, keyframes), timeline markers and voiceover recording."""
from PySide6.QtCore import Qt, QUrl, QPointF
from PySide6.QtGui import QColor, QPolygonF, QKeySequence, QShortcut
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaCaptureSession, QAudioInput, QMediaRecorder, QMediaDevices, QMediaFormat
import hulma_engine as engine
import hulma_effects as effects
import hulma_more as more


class Pip:
    def __init__(self, ed):
        self.ed, self.seen, self.recorder, self.at, self.audible = ed, {}, None, 0.0, {}
        tab = QWidget(); box = QVBoxLayout(tab)
        self.name = QLabel(); self.name.setWordWrap(True); box.addWidget(self.name)

        def row(*pairs):
            line = QHBoxLayout(); box.addLayout(line)
            for text, fn in pairs:
                line.addWidget(ed.button(text, fn, edits=True))

        def spin(text, key, low, high, default):
            box.addWidget(QLabel(text))
            s = QDoubleSpinBox(); s.setRange(low, high); s.setSingleStep(.05); s.setValue(default)
            s.setKeyboardTracking(False)
            s.valueChanged.connect(lambda v: self.put(**{key: v}))
            box.addWidget(s)
            return s, key, default

        row(('To the very front', lambda: self.order(10**6)), ('To the very back', lambda: self.order(-10**6)))
        row(('Up one lane', lambda: self.order(1)), ('Down one lane', lambda: self.order(-1)))
        self.spins = [spin('Volume (0 = silent)', "vol", 0, 1, 1.0),
                      spin('Green screen strength', "sim", .02, .5, .18)]
        row(('Color to remove', self.pick), ('Remove green screen', lambda: self.put(chroma="")))
        row(('◆ Keyframe here', self.add_key), ('Delete keyframes', lambda: self.put(keys=[])))
        box.addStretch()
        ed.tabs.addTab(tab, "PiP")
        self.button = ed.record_button
        for keys, fn in (("M", self.marker), ("Up", lambda: self.jump(-1)), ("Down", lambda: self.jump(1)), ("R", self.record)):
            QShortcut(QKeySequence(keys), ed, lambda f=fn: ed.busy() or f())

    def layer(self, media_only=True):
        l = self.ed.extra.current()
        return l if l and (not media_only or l["kind"] in ("image", "video")) else None

    def show(self):
        l = self.layer(False)
        name = (l["text"] or l["path"].replace("\\", "/").split("/")[-1]) if l else 'none (select one on the timeline)'
        text = f"Selected layer: {name}\nKeyframes: {len(l.get('keys', [])) if l else 0}"
        if text == self.name.text():
            return
        self.name.setText(text)
        for s, key, default in self.spins:
            s.blockSignals(True); s.setValue(l.get(key, default) if l else default); s.blockSignals(False)

    def put(self, **values):
        l = self.layer()
        if not l or self.ed.busy():
            return self.ed.log('Select a video or picture layer first.')
        self.ed.remember(); l.update(values); self.ed.stage.refresh()

    def pick(self):
        color = QColorDialog.getColor(Qt.green, self.ed)
        if color.isValid():
            self.put(chroma=color.name())

    def order(self, step):
        l, layers = self.layer(False), self.ed.layers
        if not l:
            return self.ed.log('Select a layer first.')
        self.ed.remember()
        lanes = [o.get("lane", 0) for o in layers]
        if step > 1:
            l["lane"] = max(lanes) + 1
        elif step < -1:
            for o in layers:
                o["lane"] = o.get("lane", 0) + 1
            l["lane"] = 0
        else:
            l["lane"] = max(0, l.get("lane", 0) + step)
        self.ed.lanes.assign(); self.ed.lanes.fit(); self.ed.timeline.update(); self.ed.stage.refresh()

    def write(self, l):
        t = min(max(self.ed.position() - l["start"], 0.0), l["dur"])
        others = [k for k in l.get("keys", []) if abs(k[0] - t) > .1]
        l["keys"] = sorted(others + [[t, l["scale"], l["x"], l["y"]]])
        self.seen[id(l)] = (round(t, 2), len(l["keys"]))

    def add_key(self):
        l = self.layer()
        if not l:
            return self.ed.log('Select a video or picture layer first.')
        self.ed.remember(); self.write(l); self.ed.stage.refresh()

    def edited(self, l):
        if l and l.get("keys"):
            self.write(l)

    def follow(self, l, position):
        """Take size and place from the keyframes, but only after the playhead has moved."""
        if l.get("keys"):
            seen = (round(min(max(position - l["start"], 0.0), l["dur"]), 2), len(l["keys"]))
            if self.seen.get(id(l)) != seen:
                l["scale"], l["x"], l["y"] = engine.at_key(l, seen[0])
                self.seen[id(l)] = seen

    def picture(self, l, image):
        return effects.keyed(image, dict(chroma=l["chroma"], sim=l.get("sim", .18))) if l.get("chroma") else image

    def export_sounds(self):
        """Video layers that have sound, to be mixed into the export."""
        out = []
        for l in self.ed.layers:
            if l["kind"] != "video" or l.get("mute") or not l.get("vol", 1.0):
                continue
            if l["path"] not in self.audible:
                self.audible[l["path"]] = b"Audio:" in engine.ffmpeg("-i", l["path"]).stderr
            if self.audible[l["path"]]:
                out.append(more.sound("sfx", l["path"], l["start"], l["dur"], vol=l.get("vol", 1.0), start=l.get("src", 0.0),
                                      speed=l.get("speed", 1.0), voice=l.get("voice", False)))
        return out

    # ----- markers -----
    def marker(self):
        ed = self.ed
        t = ed.position()
        near = [m for m in ed.markers if abs(m - t) < .2]
        ed.remember()
        ed.markers[:] = sorted([m for m in ed.markers if m not in near] + ([] if near else [t]))
        ed.timeline.update()

    def jump(self, way):
        t = self.ed.position()
        found = [m for m in self.ed.markers if (m - t) * way > .05]
        if found:
            self.ed.go(min(found) if way > 0 else max(found))

    def paint(self, p):
        tl = self.ed.timeline
        p.setPen(Qt.NoPen); p.setBrush(QColor("#3fb8a6"))
        for t in self.ed.markers:
            x = tl.x_of(t)
            p.drawPolygon(QPolygonF([QPointF(x - 5, 16), QPointF(x + 5, 16), QPointF(x, 28)]))

    # ----- voiceover -----
    def recording(self):
        return bool(self.recorder) and self.recorder.recorderState() == QMediaRecorder.RecordingState

    def record(self):
        ed = self.ed
        if self.recording():
            ed.player.pause()
            return self.recorder.stop()
        if QMediaDevices.defaultAudioInput().isNull():
            return ed.log('No microphone found.')
        if not self.recorder:
            self.session, self.mic = QMediaCaptureSession(ed), QAudioInput(ed)
            self.recorder = QMediaRecorder(ed)
            self.session.setAudioInput(self.mic); self.session.setRecorder(self.recorder)
            kind = QMediaFormat(QMediaFormat.Mpeg4Audio); kind.setAudioCodec(QMediaFormat.AudioCodec.AAC)
            self.recorder.setMediaFormat(kind)
            self.recorder.recorderStateChanged.connect(self.stopped)
            self.recorder.errorOccurred.connect(lambda _, text: ed.log(f"Could not record: {text}"))
        self.mic.setDevice(QMediaDevices.defaultAudioInput())
        self.at = ed.position()
        self.recorder.setOutputLocation(QUrl.fromLocalFile(effects.new_file(".m4a")))
        self.recorder.record()
        self.button.setText("■ Itigil")
        ed.log('Recording… Use headphones. Press R to stop.')
        if ed.clip() and not ed.playing():
            ed.toggle_play()

    def stopped(self, state):
        if state != QMediaRecorder.StoppedState:
            return
        self.button.setText("● Voiceover")
        path = self.recorder.actualLocation().toLocalFile()
        full = more.file_length(path) if path else 0
        if full:
            self.ed.remember()
            self.ed.sounds.append(more.sound("voice", path, self.at, full))
            self.ed.timeline.update()
