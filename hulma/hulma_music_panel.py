"""The music library in the Audio tab, and the music that Auto Edit adds."""
import os
import random
from PySide6.QtCore import Qt, QSettings, QUrl
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
import hulma_engine as engine
import hulma_more
import hulma_music

MATCH, NONE = "Match the style", "No music"
# speech is the point of these styles: trimming to a beat could cut off a word
SPEECH = ("talking head", "tutorial", "podcast", "documentary")


class MusicPanel(QWidget):
    def __init__(self, ed):
        super().__init__()
        self.ed, self.last = ed, None
        self.store = QSettings("TanghalDeck", "Hulma")
        self.player, self.out = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.out); self.out.setVolume(.6)
        self.player.setLoops(QMediaPlayer.Infinite)
        box = QVBoxLayout(self); box.setContentsMargins(0, 0, 0, 0)

        box.addWidget(QLabel("Music for Auto Edit"))
        self.auto = QComboBox()
        for v in [MATCH, NONE] + list(hulma_music.MOODS):
            self.auto.addItem(hulma_music.MOOD_LABEL.get(v, v), v)
        saved = self.store.value("auto_music", MATCH)
        saved = {"Bagay sa style": MATCH, "Walang music": NONE}.get(saved, saved)
        self.auto.setCurrentIndex(max(0, self.auto.findData(saved)))
        self.auto.currentIndexChanged.connect(lambda _: self.store.setValue("auto_music", self.auto.currentData()))
        box.addWidget(self.auto)
        self.beat = QCheckBox("Match cuts to the beat")
        self.beat.setChecked(self.store.value("beat_cuts", "1") == "1")
        self.beat.toggled.connect(lambda on: self.store.setValue("beat_cuts", "1" if on else "0"))
        box.addWidget(self.beat)

        box.addWidget(QLabel("Music library"))
        self.mood = QComboBox()
        for v in ["All"] + list(hulma_music.MOODS):
            self.mood.addItem(hulma_music.MOOD_LABEL.get(v, v), v)
        self.mood.currentIndexChanged.connect(lambda _: self.fill(self.mood.currentData()))
        box.addWidget(self.mood)
        self.list = QListWidget(); box.addWidget(self.list, 1)
        self.list.itemDoubleClicked.connect(lambda _: self.add())
        row = QHBoxLayout(); box.addLayout(row)
        self.play = QPushButton("▶ Listen"); self.play.clicked.connect(self.preview)
        add = ed.button("+ Add", self.add, primary=True, edits=True)
        for b in (self.play, add):
            b.setFocusPolicy(Qt.NoFocus); row.addWidget(b)
        self.list.currentItemChanged.connect(lambda *_: self.stop())
        self.fill("All")

    def fill(self, mood):
        self.stop(); self.list.clear()
        for m, name in hulma_music.tracks(None if mood == "All" else mood):
            item = QListWidgetItem(f"♪  {hulma_music.label(name)}   ·   {hulma_music.MOOD_LABEL.get(m, m)}")
            item.setData(Qt.UserRole, name); self.list.addItem(item)
        self.list.setCurrentRow(0)

    def make(self, name):
        """File of a track; the first use takes a moment."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return hulma_music.path(name)
        except Exception as exc:
            self.ed.log(f"Could not make the music: {exc}")
        finally:
            QApplication.restoreOverrideCursor()

    def stop(self):
        self.player.stop()
        if hasattr(self, "play"):
            self.play.setText("▶ Listen")

    def preview(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            return self.stop()
        item = self.list.currentItem()
        path = item and self.make(item.data(Qt.UserRole))
        if path:
            self.player.setSource(QUrl.fromLocalFile(path)); self.player.play()
            self.play.setText("■ Stop")

    def hideEvent(self, event):
        self.stop(); super().hideEvent(event)

    def put(self, name, **kw):
        ed, path = self.ed, self.make(name)
        full = path and hulma_more.file_length(path)
        if not full:
            return
        total = sum(map(engine.length, ed.clips))
        ed.sounds.append(hulma_more.sound("music", path, 0.0, max(.2, total) if total else full, **kw))
        ed.timeline.update()
        ed.log(f"Music: {hulma_music.label(name)}")

    def add(self):
        item = self.list.currentItem()
        if not item or self.ed.busy():
            return
        self.stop(); self.ed.remember()
        # replaces the track Auto Edit chose, keeps songs you added yourself
        self.ed.sounds[:] = [s for s in self.ed.sounds if not s.get("auto_music")]
        self.put(item.data(Qt.UserRole))

    def auto_add(self, style):
        """Called after Auto Edit; the caller has already saved the undo step."""
        ed, choice = self.ed, self.auto.currentData()
        old = [s for s in ed.sounds if s.get("auto_music")]
        ed.sounds[:] = [s for s in ed.sounds if not s.get("auto_music")]
        ed.timeline.update()
        if choice == NONE or not ed.clips:
            return
        if any(s["kind"] == "music" for s in ed.sounds):
            return self.sync_cuts(style)
        self.stop()
        mood = hulma_music.mood_for(style) if choice == MATCH else choice
        names = [n for _, n in hulma_music.tracks(mood)]
        if not names:
            return
        used = {os.path.basename(s["path"]) for s in old} | {self.last}
        fresh = [n for n in names if os.path.basename(hulma_music.file_for(n)) not in used and n != self.last]
        self.last = random.choice(fresh or names)
        self.put(self.last, auto_music=True)
        self.sync_cuts(style)

    def sync_cuts(self, style):
        """Trim the clips so the cuts fall on the beat of the built-in track under them."""
        ed = self.ed
        if not self.beat.isChecked() or str(style).lower() in SPEECH:
            return
        song = next((s for s in ed.sounds if s["kind"] == "music" and hulma_music.name_of(s["path"])
                     and not s["at"] and not s["start"] and s["speed"] == 1), None)
        if not song or len(ed.clips) < 2:
            return
        # captions, voiceover and markers have fixed times, so moving the cuts would misplace them
        fixed = [l for l in ed.layers if not (ed.captions_after and l.get("auto"))]
        if fixed or ed.markers or any(s["kind"] != "music" for s in ed.sounds):
            return ed.log("Cuts left as they are: there are layers, markers or other audio on the timeline.")
        spans = [(engine.length(c), (c["media"]["dur"] - c["start"]) / c["speed"]) for c in ed.clips]
        old_total = sum(length for length, _ in spans)
        lengths = hulma_music.beat_cuts(spans, hulma_music.beat(hulma_music.name_of(song["path"])))
        for clip, length in zip(ed.clips, lengths):
            clip["end"] = clip["start"] + length * clip["speed"]
        if abs(song["dur"] - old_total) < .5:          # it covered the video, so it still does
            song["dur"] = sum(lengths)
        ed.timeline.update()
        ed.log("Cuts matched to the beat.")
