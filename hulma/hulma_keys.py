"""Keyboard shortcuts and selecting several things on the timeline."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPen, QKeySequence, QShortcut
from PySide6.QtWidgets import QMessageBox
import hulma_engine as engine
import hulma_project as project

HELP = """Space or K\tPlay / pause
J / L\t\tBack / forward 5 seconds
← / →\t\tOne frame (with Shift: 1 second)
Home / End\tStart / end
S\t\tCut at playhead
Delete\t\tDelete selection
Ctrl+A\t\tSelect all
Ctrl+click\tAdd or remove from selection
Shift+click\tSelect a range of clips
Esc\t\tClear selection
Ctrl+C / X / V\tCopy / Cut / Paste
Ctrl+D\t\tDuplicate
Ctrl+Z / Y\tUndo / Redo
Ctrl+S / O\tSave / Open
Ctrl+I / E\tImport / Export
M\t\tAdd or remove a marker
↑ / ↓\t\tPrevious / next marker
R\t\tRecord voiceover
F1\t\tThis list"""


class Keys:
    def __init__(self, ed):
        self.ed, self.uids, self.items, self.board = ed, set(), [], None

    def bind(self):
        ed = self.ed
        step = lambda d: ed.clips and ed.go(min(max(0.0, ed.position() + d), ed.duration() - .05))
        for keys, fn in (("Ctrl+A", self.all), ("Ctrl+C", self.copy), ("Ctrl+X", self.cut), ("Ctrl+V", self.paste),
                         ("Ctrl+D", self.duplicate), ("K", ed.toggle_play), ("J", lambda: step(-5)), ("L", lambda: step(5)),
                         ("Left", lambda: step(-1 / 30)), ("Right", lambda: step(1 / 30)), ("Shift+Left", lambda: step(-1)),
                         ("Shift+Right", lambda: step(1)), ("Home", lambda: step(-1e9)), ("End", lambda: step(1e9)),
                         ("Ctrl+I", ed.import_media), ("Ctrl+E", ed.export),
                         ("F1", lambda: QMessageBox.information(ed, 'Shortcuts', HELP))):
            QShortcut(QKeySequence(keys), ed, lambda f=fn: ed.busy() or f())

    # ----- choosing -----
    def clear(self):
        self.uids, self.items = set(), []
        self.ed.audio.picked = None
        self.ed.timeline.update()

    def all(self):
        self.uids = {c["uid"] for c in self.ed.clips}
        self.items = self.ed.layers + self.ed.sounds
        self.ed.timeline.update()

    def has(self, item):
        return any(item is other for other in self.items)

    def click(self, x, y, mods, button):
        """True when the click was only for choosing."""
        ed, tl = self.ed, self.ed.timeline
        if button != Qt.LeftButton:
            return False
        ctrl, shift = mods & Qt.ControlModifier, mods & Qt.ShiftModifier
        if not (ctrl or shift):
            self.clear()
            return False
        item = next((l for l, box in ed.lanes.blocks() if box.contains(x, y)), None)
        item = item or next((s for s in ed.sounds if ed.audio.box(s).contains(x, y)), None)
        n = next((n for n, c, left, w, _ in tl.blocks()
                  if left <= x <= left + w and tl.VIDEO_TOP <= y <= tl.VIDEO_TOP + tl.VIDEO_H), None)
        if item is not None:
            if self.has(item):
                self.items = [other for other in self.items if other is not item]
            else:
                self.items.append(item)
        elif n is not None:
            if shift and ed.clip():
                a, b = sorted((ed.current, n))
                self.uids |= {c["uid"] for c in ed.clips[a:b + 1]}
            else:
                self.uids ^= {ed.clips[n]["uid"]}
        tl.update()
        return True

    def paint(self, p):
        ed, tl = self.ed, self.ed.timeline
        boxes = [QRectF(x + 1, tl.VIDEO_TOP, max(w - 2, 2), tl.VIDEO_H) for _, c, x, w, _ in tl.drawn() if c["uid"] in self.uids]
        boxes += [box for l, box in ed.lanes.blocks() if self.has(l)]
        boxes += [ed.audio.box(s) for s in ed.sounds if self.has(s)]
        p.setPen(QPen(QColor("#4da3ff"), 2)); p.setBrush(QColor(77, 163, 255, 70))
        for box in boxes:
            p.drawRoundedRect(box, 5, 5)

    # ----- copy, paste, delete -----
    def gather(self):
        """What is chosen, or the current clip, with times counted from the earliest one."""
        ed = self.ed
        uids = self.uids or ({ed.clip()["uid"]} if ed.clip() and not self.items else set())
        clips = [(row[5], dict(c)) for row, c in zip(project.layout(ed), ed.clips) if c["uid"] in uids]
        layers = [dict(l) for l in ed.layers if self.has(l)]
        sounds = [dict(s) for s in ed.sounds if self.has(s)]
        times = [t for t, _ in clips] + [l["start"] for l in layers] + [s["at"] for s in sounds]
        return (min(times), [c for _, c in clips], layers, sounds) if times else None

    def copy(self):
        self.board = self.gather()
        if self.board:
            self.ed.log(f"Copied the {sum(map(len, self.board[1:]))} item.")

    def cut(self):
        self.copy()
        if self.board and not self.delete_selected():
            self.ed.delete()

    def paste(self, board=None, after=None):
        ed, board = self.ed, board or self.board
        if not board:
            return
        base, clips, layers, sounds = board
        ed.remember()
        at = ed.position()
        if clips:
            n = ed.current + 1 if after is None else after
            at = sum(map(engine.length, ed.clips[:n]))
            new = [engine.copy_clip(c, trans=c["trans"]) for c in clips]
            ed.clips[n:n] = new
            project.follow(ed)                      # move what is already there before adding the copies
        layers = [dict(l, start=at + l["start"] - base, auto=False) for l in layers]
        sounds = [dict(s, at=at + s["at"] - base) for s in sounds]
        ed.layers.extend(layers); ed.sounds.extend(sounds)
        self.uids, self.items = {c["uid"] for c in new} if clips else set(), layers + sounds
        ed.extra.sync()
        if clips:
            ed.select(n)
        ed.stage.refresh(); ed.timeline.fit()

    def duplicate(self):
        board = self.gather()
        if not board:
            return
        last = max((i for i, c in enumerate(self.ed.clips) if c["uid"] in {x["uid"] for x in board[1]}), default=None)
        if board[1]:
            return self.paste(board, last + 1)
        base, _, layers, sounds = board             # layers and sounds only: put the copies right after
        end = max([l["start"] + l["dur"] for l in layers] + [s["at"] + s["dur"] for s in sounds])
        self.ed.remember()
        layers = [dict(l, start=l["start"] + end - base, auto=False) for l in layers]
        sounds = [dict(s, at=s["at"] + end - base) for s in sounds]
        self.ed.layers.extend(layers); self.ed.sounds.extend(sounds)
        self.items = layers + sounds
        self.ed.extra.sync()

    def delete_selected(self):
        """False when nothing is chosen, so that Delete removes the current clip as before."""
        ed = self.ed
        if not (self.uids or self.items):
            return False
        ed.remember()
        ed.layers[:] = [l for l in ed.layers if not self.has(l)]
        ed.sounds[:] = [s for s in ed.sounds if not self.has(s)]
        ed.clips[:] = [c for c in ed.clips if c["uid"] not in self.uids]
        project.follow(ed)
        self.clear()
        ed.extra.sync()
        ed.current = min(max(ed.current, 0), len(ed.clips) - 1)
        ed.select(ed.current) if ed.clips else ed.refresh()
        ed.stage.refresh(); ed.timeline.fit()
        return True
