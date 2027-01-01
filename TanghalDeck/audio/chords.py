"""Realistic keys, one-key chords, song chord detection and the Default button."""
import os
import random
import re
import threading
import time
from collections import deque

import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QLinearGradient
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QCheckBox, QLabel, QFileDialog, QMessageBox, QVBoxLayout, QComboBox, QSpinBox, QSlider
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaDevices

from song_player import SongPlayer

NAMES = "C C# D D# E F F# G G# A A# B".split()
tk_busy = lambda: False    # set by instrument_qt while Tk is updating
STYLES = {     # one bar of eighth notes
    "Ballad": ["L0 C", "L1", "L2", "R2", "L3", "R1", "L2", "R2"],
    "Pop": ["L0 C", "", "C", "L2", "L1", "C", "", "C"],
    "Block": ["L0 L2 C", "", "", "", "C", "", "", ""]}
EFFECTS = {    # reverb room, reverb level, echo level, chorus level
    "Worship Ambient": (.85, .35, .22, .25),
    "Warm": (.55, .22, .08, .15),
    "Praise Bright": (.3, .14, .05, 0),
    "Ballad": (.65, .25, .14, .12),
    "Acoustic": (.35, .15, 0, 0),
    "Small Room": (.2, .12, 0, 0),
    "Concert Hall": (.75, .32, .06, 0),
    "Cathedral": (.95, .45, .1, 0),
    "Dreamy Chorus": (.7, .28, .18, .5),
    "Echo Space": (.5, .18, .4, 0),
    "Pop Shine": (.4, .16, .12, .18),
    "Dry Punch": (.1, .05, 0, 0)}


def effect_board(name, bpm):
    from pedalboard import Pedalboard, Compressor, Chorus, Delay, Reverb
    room, wet, echo, chorus = EFFECTS[name]
    chain = [Compressor(threshold_db=-18, ratio=2.5)]
    if chorus:
        chain.append(Chorus(rate_hz=.6, depth=.2, mix=chorus))
    chain.append(Delay(delay_seconds=45 / bpm, feedback=.25, mix=echo))    # dotted eighth
    chain.append(Reverb(room_size=room, wet_level=wet, dry_level=.8))
    return Pedalboard(chain)


LOW = -12    # the drawn keyboard starts one octave below the selected octave


def themed(sheet, t):
    """Recolour the style sheet from TanghalDeck's Default, Dark Mode or Light colours."""
    if not t:
        return sheet
    bg, card, fg = QColor(t["BG"]), QColor(t["CARD"]), QColor(t["FG"])
    mix = lambda k: QColor(*(round(a + (b - a) * k) for a, b in zip(card.getRgb()[:3], fg.getRgb()[:3]))).name()
    table = {}
    for colour, names in ((bg.name(), "0E131C 05070A"), (card.name(), "151D2B 131A27 19233A 1D2941 1D2A3F 121927"),
                          (mix(.08), "202B3C 222831 27344A"), (mix(.2), "2C3950 33425C 2A3750"),
                          (fg.name(), "E8EDF5 E5E7EB"), (mix(.65), "8C9BB3 9FB0C9 C3C8D0")):
        table.update({"#" + n: colour for n in names.split()})
    return re.sub("#[0-9A-Fa-f]{6}", lambda m: table.get(m[0].upper(), m[0]), sheet)


def paint(keys):
    p = QPainter(keys)
    p.setRenderHint(QPainter.Antialiasing)
    accent = QColor(keys.accent)
    for step, x, w, h, black in keys.rects():
        note, down = step + LOW, step + LOW in keys.lit
        sink = 2 if down else 0
        shade = QLinearGradient(0, 0, 0, h)
        if down:
            stops = (accent.darker(150), accent, accent.lighter(130))
        elif black:
            stops = (QColor("#050505"), QColor("#242428"), QColor("#3a3a40"))
        else:
            stops = (QColor("#cfcdc6"), QColor("#fbfaf5"), QColor("#ffffff"))
        for at, colour in zip((0, .25, 1), stops):
            shade.setColorAt(at, colour)
        p.setPen(QPen(QColor("#15151a"), 1))
        p.setBrush(shade)
        p.drawRoundedRect(QRectF(x, -4, w, h + 3 + sink), 4, 4)
        # front lip gives each key its depth
        lip = (3 if down else 8) if black else (3 if down else 7)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 38) if black else QColor(0, 0, 0, 45))
        p.drawRoundedRect(QRectF(x + 2, h - lip - 3 + sink, w - 4, lip), 2, 2)
        if note in keys.cue:
            p.setPen(QPen(accent, 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(x + 2, 6, w - 4, h - 12), 3, 3)
        if not black and note % 12 == 0:
            p.setPen(QColor("#55555c"))
            p.drawText(QRectF(x, h - 26, w, 16), Qt.AlignCenter, "C")
    p.fillRect(QRectF(0, 0, keys.width(), 4), QColor("#8e1b2a"))    # red felt


def track_beats(audio, rate):
    """Follow the real hits beat by beat, so tempo changes do not build up into drift."""
    size, hop = 512, 128
    window = np.hanning(size)
    level = np.array([np.log1p(10 * np.abs(np.fft.rfft(audio[i:i + size] * window)))
                      for i in range(0, len(audio) - size, hop)], dtype=np.float32)
    onset = np.maximum(np.diff(level, axis=0), 0).sum(axis=1)
    onset = onset / (onset.std() + 1e-9)
    step = hop / rate
    flux = onset - onset.mean()
    lags = np.arange(int(60 / 180 / step), int(60 / 60 / step) + 1)
    strength = [np.dot(flux[l:], flux[:-l]) * np.exp(-.5 * np.log2(60 / (l * step) / 110) ** 2) for l in lags]
    period = int(lags[int(np.argmax(strength))])
    gaps = np.arange(period // 2, period * 2)
    cost = 100 * np.log(gaps / period) ** 2
    score, back = onset.astype(float), np.full(len(onset), -1)
    for t in range(gaps[-1], len(onset)):
        options = score[t - gaps] - cost
        best = int(options.argmax())
        score[t] += options[best]
        back[t] = t - gaps[best]
    marks = [len(score) - period + int(score[-period:].argmax())]
    while back[marks[-1]] >= 0:
        marks.append(int(back[marks[-1]]))
    times = ((np.array(marks[::-1]) + 1) * hop + .75 * size) / rate
    return times, float(60 / np.median(np.diff(times)))


def chroma_of(audio, rate, size, hop):
    """Two note profiles per frame (bass and everything) from the spectral peaks, with drums removed."""
    window = np.hanning(size)
    top = int(2000 * size / rate) + 2
    spec = np.array([np.abs(np.fft.rfft(audio[i:i + size] * window))[:top]
                     for i in range(0, len(audio) - size, hop)], dtype=np.float32)
    # a drum hit is short, a note is held: the median over time keeps the notes
    held = np.pad(spec, ((4, 4), (0, 0)), mode="edge")
    spec = np.minimum(spec, np.median(np.lib.stride_tricks.sliding_window_view(held, 9, axis=0), axis=-1))
    left, mid, right = spec[:, :-2], spec[:, 1:-1], spec[:, 2:]
    peak = (mid > left) & (mid >= right) & (mid > .02 * spec.max(axis=1, keepdims=True))
    frame, place = np.nonzero(peak)
    a, b, c = (np.log(x[frame, place] + 1e-9) for x in (left, mid, right))
    shift = np.clip(.5 * (a - c) / np.minimum(a - 2 * b + c, -1e-9), -.5, .5)   # between the bins
    freq = (place + 1 + shift) * rate / size
    weight = np.sqrt(mid[frame, place])
    use = (freq >= 55) & (freq <= 1760)
    frame, freq, weight = frame[use], freq[use], weight[use]
    note = 69 + 12 * np.log2(freq / 440)
    tune = np.angle(np.sum(weight * np.exp(2j * np.pi * note))) / (2 * np.pi)   # song not tuned to A440
    pitch = np.round(note - tune).astype(int) % 12
    full, bass = np.zeros((len(spec), 12)), np.zeros((len(spec), 12))
    np.add.at(full, (frame, pitch), weight)
    low = freq < 220
    np.add.at(bass, (frame[low], pitch[low]), weight[low])
    return full, bass


def analyse(path, audio=None):
    """Estimate beats and major/minor chords. Returns (bpm, [(seconds, root, minor)])."""
    rate, size, hop = 11025, 4096, 512
    if audio is None:
        from pedalboard.io import AudioFile
        with AudioFile(path).resampled_to(rate) as f:
            audio = f.read(rate * 600).mean(axis=0)
    times, bpm = track_beats(audio, rate)
    full, bass = chroma_of(audio, rate, size, hop)
    centre = (np.arange(len(full)) * hop + size / 2) / rate
    edges = np.minimum(np.searchsorted(centre, times), len(full) - 1)
    unit = lambda x: x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-9)
    per_beat = lambda x: unit(np.array([x[a:max(b, a + 1)].mean(axis=0) for a, b in zip(edges[:-1], edges[1:])]))
    beats, low = per_beat(full), per_beat(bass)
    shapes = unit(np.array([np.roll([1 if i in (0, third, 7) else 0 for i in range(12)], root)
                            for third in (4, 3) for root in range(12)], dtype=float))
    score = beats @ shapes.T + .25 * np.tile(low, 2)        # the bass note usually names the chord
    # the key of the song: its own chords are a little more likely than outside ones
    profile = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    total_notes = full.sum(axis=0)
    key = max(range(12), key=lambda k: np.corrcoef(np.roll(profile, k), total_notes)[0, 1])
    minor_profile = np.array([6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    other = max(range(12), key=lambda k: np.corrcoef(np.roll(minor_profile, k), total_notes)[0, 1])
    if np.corrcoef(np.roll(minor_profile, other), total_notes)[0, 1] > \
            np.corrcoef(np.roll(profile, key), total_notes)[0, 1]:
        key = (other + 3) % 12
    for degree, kind in ((0, 0), (5, 0), (7, 0), (2, 1), (4, 1), (9, 1)):
        score[:, (key + degree) % 12 + 12 * kind] += .04
    # best chord sequence over the whole song: changing chords has a small cost
    total, back = score[0].copy(), []
    for row in score[1:]:
        top = int(total.argmax())
        stay = total >= total[top] - .12
        back.append(np.where(stay, np.arange(24), top))
        total = np.where(stay, total, total[top] - .12) + row
    path_ = [int(total.argmax())]
    for links in reversed(back):
        path_.append(int(links[path_[-1]]))
    chords = [(float(times[i]), c % 12, c >= 12) for i, c in enumerate(reversed(path_))]
    return bpm, chords


class Bar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.w, self.app = window, window.app
        self.last, self.beats, self.index, self.result, self.tokens = None, [], -1, None, {}
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        line, extra = QHBoxLayout(), QHBoxLayout()
        rows.addLayout(line)
        rows.addLayout(extra)
        self.queue, self.incoming, self.active = [], deque(), False
        self.style, self.tempo, self.key = QComboBox(), QSpinBox(), QComboBox()
        self.style.addItems(STYLES)
        self.tempo.setRange(50, 180)
        self.tempo.setValue(76)
        self.tempo.setSuffix(" BPM")
        self.key.addItems([f"Key of {n}" for n in NAMES])
        for widget in (self.style, self.tempo, self.key):
            widget.setFocusPolicy(Qt.NoFocus)
            extra.addWidget(widget)
        self.bpm, self.seen, self.at = None, -1, 0.0
        self.offset = QSpinBox()
        self.offset.setRange(-500, 500)
        self.offset.setSingleStep(20)
        self.offset.setPrefix("Timing ")
        self.offset.setSuffix(" ms")
        self.offset.setToolTip("Plus kung nahuhuli ang chords, minus kung nauuna")
        self.offset.setFocusPolicy(Qt.NoFocus)
        extra.addWidget(self.offset)
        self.effect = QComboBox()
        self.effect.addItems(["Effects: Off", "Auto (ayon sa kanta)", *EFFECTS])
        self.effect.setFocusPolicy(Qt.NoFocus)
        self.effect.currentIndexChanged.connect(lambda _: self.apply_effect())
        extra.addWidget(self.effect)
        self.sliders = []
        for title, start in (("Music", 60), ("Keyboard", self.app.value("master"))):
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(start)
            slider.setFocusPolicy(Qt.NoFocus)
            extra.addWidget(QLabel(title))
            extra.addWidget(slider, 1)
            self.sliders.append(slider)
        self.music, self.keyboard = self.sliders
        self.music.valueChanged.connect(lambda v: self.output.setVolume(v / 100))
        self.keyboard.valueChanged.connect(lambda v: self.app.vars["master"].set(v))
        self.app.chord_hook = self.midi_in
        self.mode = QCheckBox("Chord mode")
        self.mode.setToolTip("C D E F G A B = chord, Shift = minor. Click any piano key for # chords.")
        self.auto = QCheckBox("Auto-play chords")
        self.auto.setChecked(True)
        self.info = QLabel("C–B = chord, Shift = minor")
        for widget in (self.mode, self.auto):
            widget.setFocusPolicy(Qt.NoFocus)
            line.addWidget(widget)
        def button(text, action, tip=""):
            b = QPushButton(text)
            b.setFocusPolicy(Qt.NoFocus)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False: action())
            return b
        line.addWidget(button("♫ Pumili ng kanta", self.choose))
        line.addWidget(button("Default", self.defaults))
        line.addWidget(self.info, 1)
        self.mode.toggled.connect(lambda on: (setattr(self, "active", on), self.release_all()))
        self.output = QAudioOutput(self)
        self.output.setVolume(.6)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.output)
        self.devices = QMediaDevices(self)          # follow headphones being plugged or unplugged
        self.devices.audioOutputsChanged.connect(self.follow_device)
        # the song player, shown once a song is ready
        self.path, self.wanted, self.peaks, self.autoplay = "", "", [], False
        self.transport = SongPlayer(self.seek, self.skip, self.toggle, self.step_song)
        rows.insertWidget(0, self.transport)
        self.transport.hide()
        self.player.durationChanged.connect(lambda _: self.show_time())
        self.player.positionChanged.connect(lambda _: self.show_time())
        self.player.playbackStateChanged.connect(
            lambda state: self.transport.set_playing(state == QMediaPlayer.PlayingState))
        self.transport.repeat.toggled.connect(
            lambda on: self.player.setLoops(QMediaPlayer.Infinite if on else 1))
        self.player.mediaStatusChanged.connect(self.ended)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(15)

    # L0-L3: left hand root, fifth, octave, tenth. C: right-hand chord. R0-R2: one chord note.
    def strike(self, source, root, minor, velocity=None, clocked=False):
        self.release(source)
        a = self.app
        base = (a.value("octave") + 1) * 12
        tones = [(root + i) % 12 for i in (0, 3 if minor else 4, 7)]
        shapes = [sorted(low + (t - low) % 12 for t in tones) for low in range(base + 7, base + 19)]
        centre = self.last or base + 16
        right = min(shapes, key=lambda s: abs(sum(s) / 3 - centre))    # smooth voice leading
        self.last = sum(right) / 3
        bass = base - 12 + root
        self.tokens[source] = voice = {
            "L": [bass, bass + 7, bass + 12, bass + (15 if minor else 16)], "R": right, "step": -1,
            "start": time.monotonic(), "clocked": clocked, "channel": max(0, a.value("channel") - 1),
            "velocity": velocity or a.value("velocity")}
        if not clocked:
            self.advance(source, voice, 0)

    def advance(self, source, voice, step):
        """Queue what both hands play on this eighth note."""
        if step == voice["step"]:
            return
        voice["step"], now = step, time.monotonic()
        for token in STYLES[self.style.currentText()][step % 8].split():
            hand, index = token[0], int(token[1:] or 0)
            if token == "C":
                notes = voice["R"]
            else:
                notes = [voice[hand][index]]
            accent = {0: 1.0, 4: .9}.get(step % 8, .72) * (.85 if hand == "R" else 1)
            for i, note in enumerate(notes):     # a slight roll, never two hands exactly together
                self.queue.append((now + i * .014 + (.008 if hand != "L" else 0), source, voice, hand,
                                   max(0, min(127, note)), accent))

    def flush(self):
        now, a = time.monotonic(), self.app
        for event in [e for e in self.queue if e[0] <= now]:
            self.queue.remove(event)
            _, source, voice, hand, note, accent = event
            if self.tokens.get(source) is not voice:
                continue
            slot = f"{source}:{'L' if hand == 'L' else 'R'}{note}"
            a.release(slot)
            v = max(1, min(127, int(voice["velocity"] * accent) + random.randint(-6, 6)))
            a.held[slot] = (voice["channel"], note)
            a.rack.feed(0x90 | voice["channel"] | note << 8 | v << 16)

    def release(self, source):
        self.tokens.pop(source, None)
        for slot in [k for k in list(self.app.held) if k.startswith(source + ":")]:
            self.app.release(slot)

    def release_all(self):
        for source in list(self.tokens):
            self.release(source)

    def midi_in(self, packed):
        """Runs on the MIDI thread: only queue the key, never touch Tk or Qt here."""
        if not self.active or packed & 0xF0 not in (0x80, 0x90):
            return False
        self.incoming.append(packed)
        return True

    def play_midi(self):
        while self.incoming:
            packed = self.incoming.popleft()
            note, velocity = (packed >> 8) & 0x7F, (packed >> 16) & 0x7F
            source = f"midi{note}"
            if packed & 0xF0 == 0x90 and velocity:
                for other in [s for s in self.tokens if s.startswith("midi")]:
                    self.release(other)
                minor = (note - self.key.currentIndex()) % 12 in (2, 4, 9, 11)    # ii, iii, vi of the key
                self.strike(source, note % 12, minor, velocity)
            else:
                self.release(source)

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Pumili ng kanta", os.path.dirname(self.path),
                                              "Audio (*.mp3 *.wav *.flac *.ogg)")
        if path:
            self.load_song(path)

    def load_song(self, path, play=False):
        self.halt()
        self.beats, self.wanted, self.autoplay = [], path, play
        self.info.setText("Inaanalisa ang kanta…")

        def work(box):
            try:
                from pedalboard.io import AudioFile
                with AudioFile(path).resampled_to(11025) as f:
                    audio = f.read(11025 * 600).mean(axis=0)
                loud = np.array([np.abs(part).mean() for part in np.array_split(audio, 400)])
                found, error = analyse(path, audio), None
                peaks = (loud / (loud.max() + 1e-9)).tolist()
            except Exception as exc:
                found, error, peaks = None, str(exc), []
            if box.wanted == path:           # another song may have been picked meanwhile
                box.peaks, box.result = peaks, (path, found, error)
        threading.Thread(target=work, args=(self,), daemon=True).start()

    def step_song(self, direction):
        """Next or previous song in the same folder. Previous first goes back to the start."""
        if direction < 0 and self.player.position() > 3000:
            return self.seek(0)
        current = self.wanted or self.path
        folder = os.path.dirname(current)
        try:
            songs = sorted((os.path.join(folder, n) for n in os.listdir(folder)
                            if n.lower().endswith((".mp3", ".wav", ".flac", ".ogg"))), key=str.casefold)
        except OSError:
            songs = []
        here = os.path.basename(current)
        names = [os.path.basename(s) for s in songs]
        if len(songs) < 2 or here not in names:
            return self.seek(0)
        i = names.index(here)
        if self.transport.shuffle.isChecked():
            path = random.choice(songs[:i] + songs[i + 1:])
        else:
            path = songs[(i + direction) % len(songs)]
        self.load_song(path, play=self.autoplay or self.player.playbackState() == QMediaPlayer.PlayingState)

    def ended(self, status):
        if status == QMediaPlayer.EndOfMedia and self.transport.shuffle.isChecked():
            self.autoplay = True
            self.step_song(1)

    def apply_effect(self):
        name, bpm = self.effect.currentText(), self.bpm or self.tempo.value()
        if self.effect.currentIndex() == 1:      # slow songs get more space, fast songs stay clear
            sad = bool(self.beats) and sum(b[2] for b in self.beats) / len(self.beats) > .4   # mostly minor
            if bpm < 72:
                name = "Cathedral" if sad else "Worship Ambient"
            elif bpm < 90:
                name = "Dreamy Chorus" if sad else "Ballad"
            elif bpm < 115:
                name = "Concert Hall" if sad else "Warm"
            else:
                name = "Pop Shine" if bpm < 135 else "Praise Bright"
        try:
            self.app.rack.fx_bus = effect_board(name, bpm) if name in EFFECTS else None
        except Exception as exc:
            self.info.setText(f"Hindi gumana ang effects: {exc}")
            return
        if self.effect.currentIndex() == 1:
            self.info.setText(f"Recommended sa {bpm:.0f} BPM: {name}")

    def follow_device(self):
        device = QMediaDevices.defaultAudioOutput()
        if self.output.device() != device:
            self.output.setDevice(device)

    def seek(self, ms):
        self.release("song")                 # the chord belongs to the old position
        self.index, self.seen = -1, -1
        self.player.setPosition(max(0, min(int(ms), self.player.duration())))

    def skip(self, seconds):
        self.seek(self.player.position() + seconds * 1000)

    def show_time(self):
        self.transport.set_time(self.player.position(), self.player.duration())

    def toggle(self):
        self.follow_device()
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            self.release("song")
            self.index = -1
        elif self.beats:
            self.player.play()

    def halt(self):
        self.player.stop()
        self.release_all()
        self.index = -1
        self.w.keys.cue = set()

    def tick(self):
        if tk_busy():
            return
        self.play_midi()
        for source, voice in list(self.tokens.items()):
            if not voice["clocked"]:
                self.advance(source, voice, int((time.monotonic() - voice["start"]) * self.tempo.value() / 30))
        self.flush()
        if not self.keyboard.isSliderDown() and self.keyboard.value() != self.app.value("master"):
            self.keyboard.blockSignals(True)
            self.keyboard.setValue(self.app.value("master"))
            self.keyboard.blockSignals(False)
        if self.result:
            path, found, error = self.result
            self.result = None
            if error or not found[1]:
                self.info.setText(f"Hindi nabasa ang kanta: {error}")
                return
            bpm, self.beats = found
            self.bpm = bpm
            self.player.setSource(QUrl.fromLocalFile(path))
            self.path = path
            self.transport.set_song(path, self.peaks)
            self.transport.show()
            if self.autoplay:
                self.player.play()
            self.info.setText(f"Handa na: {bpm:.0f} BPM. Pindutin ang ▶")
            self.apply_effect()
        if self.player.playbackState() != QMediaPlayer.PlayingState:
            if self.player.playbackState() == QMediaPlayer.StoppedState and "song" in self.tokens:
                self.release("song")         # the song ended: do not hold its last chord
            return
        position = self.player.position()     # updates in jumps, so fill in between them
        if position != self.seen:
            self.seen, self.at = position, time.monotonic()
        lead = self.app.stream.latency if self.app.stream else 0     # the instrument's own delay
        now = position / 1000 + min(time.monotonic() - self.at, .2) + lead + self.offset.value() / 1000
        i = int(np.searchsorted([b[0] for b in self.beats], now, side="right")) - 1
        if i < 0:
            return
        _, root, minor = self.beats[i]
        first = i
        while first and self.beats[first - 1][1:] == (root, minor):
            first -= 1
        if self.auto.isChecked():
            end = self.beats[i + 1][0] if i + 1 < len(self.beats) else self.beats[i][0] + .5
            half = now >= (self.beats[i][0] + end) / 2
            voice = self.tokens.get("song")
            if voice is None or voice.get("chord") != first:
                self.strike("song", root, minor, clocked=True)
                voice = self.tokens["song"]
                voice["chord"] = first
            self.advance("song", voice, (i - first) * 2 + half)
        else:
            self.release("song")
        if i == self.index:
            return
        self.index = i
        self.w.keys.cue = {LOW + root}
        name = lambda r, m: NAMES[r] + ("m" if m else "")
        coming = next((j for j in range(i + 1, len(self.beats)) if self.beats[j][1:] != (root, minor)), None)
        then = f"  |  SUNOD: {name(*self.beats[coming][1:])} pagkatapos ng {coming - i} beat" if coming else ""
        self.info.setText(f"NGAYON: {name(root, minor)}{then}")

    def defaults(self):
        w, a = self.w, self.app
        if QMessageBox.question(self, "Default", "Ibalik sa default ang settings?") != QMessageBox.Yes:
            return
        import instrument_qt as qt
        self.halt()
        self.mode.setChecked(False)
        self.auto.setChecked(True)
        self.style.setCurrentIndex(0)
        self.tempo.setValue(76)
        self.key.setCurrentIndex(0)
        self.effect.setCurrentIndex(0)
        self.offset.setValue(0)
        self.music.setValue(60)
        for key, value in {"octave": 4, "velocity": 100, "master": 100, **type(a.track)({}).settings}.items():
            if key in a.vars:
                a.vars[key].set(value)
        w.prefs = dict(qt.DEFAULT_LAYOUT)
        w.layout_file.unlink(missing_ok=True)
        w.apply_layout()
