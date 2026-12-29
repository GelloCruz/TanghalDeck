"""Transcript cut: find fillers, repeats and bad takes, show them, cut only what the person approves."""
import os, re, threading
from difflib import SequenceMatcher
from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout
import hulma_agent as agent
import hulma_engine as engine
from hulma_jobs import Job
import hulma_project as project

FILLER = re.compile(r"^(u+h*m+|u+h+|a+h+|e+h*m+|h+m+|e+r+)\W*$", re.I)
SYSTEM = ("You are a professional video editor cutting a raw recording (Tagalog, English or both). Lines are "
          "'number: words'. Pick lines to remove: fillers, stutters, false starts, a take that is repeated better later "
          "(keep the later one), and talk meant for the camera operator. When unsure, keep it. Reply with only a JSON "
          'array like [{"id": 3, "why": "inulit"}], or [] if nothing should go.')


def units(words, most=12):
    """Group (start, end, word) into short phrases; every filler stands alone."""
    out, group = [], []

    def close():
        if group:
            out.append([group[0][0], group[-1][1], " ".join(w for _, _, w in group)])
            group.clear()
    for start, end, word in words:
        filler = FILLER.match(word)
        if filler or (group and (start - group[-1][1] > .5 or len(group) >= most)):
            close()
        group.append((start, end, word))
        if filler or word[-1:] in ".?!":
            close()
    close()
    return out


def rules(lines):
    found = {i: "filler" for i, t in enumerate(lines) if FILLER.match(t)}
    for i in range(len(lines) - 1):
        if len(lines[i]) > 8 and SequenceMatcher(None, lines[i].lower(), lines[i + 1].lower()).ratio() > .8:
            found[i] = "inulit"
    return found


def judge(lines):
    for service in agent.services():
        try:
            found = {}
            for at in range(0, len(lines), 120):
                part = "\n".join(f"{i}: {lines[i]}" for i in range(at, min(at + 120, len(lines))))
                for x in agent.ask(part, service, SYSTEM):
                    if 0 <= int(x["id"]) < len(lines):
                        found[int(x["id"])] = str(x.get("why", ""))
            return found, service[0]
        except Exception:
            continue
    return rules(lines), "simple rules (no AI replied)"


def cut(clips, remove):
    """remove = {clip uid: [(from, to), ...]} in the source file's seconds."""
    out = []
    for c in clips:
        holes = sorted(remove.get(c["uid"], []))
        if not holes:
            out.append(c)
            continue
        kept, at = [], c["start"]
        for a, b in [*holes, (c["end"], c["end"])]:
            if a - at > .15:
                kept.append((at, a))
            at = max(at, b)
        for n, (a, b) in enumerate(kept):
            piece = engine.copy_clip(c, start=a, end=b)
            if n:
                piece.update(text="", fadein=0.0, trans="")
            if n < len(kept) - 1:
                piece["fadeout"] = 0.0
            out.append(piece)
    return out


class Smart(QObject):
    done = Signal(object, str, str)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed = ed
        ed.auto_button.parentWidget().layout().insertWidget(
            2, ed.button("✂  Transcript Cut (uhm, inulit, maling take)", self.run, edits=True))
        self.done.connect(self.review)

    def run(self):
        ed = self.ed
        jobs = [(c["uid"], c["path"], c["start"], c["end"]) for c in ed.clips if c["media"]["audio"]]
        if not jobs:
            return ed.log("Import a video with sound first.")
        ed.log("Listening to the video…")
        ed.exporting = True; ed.freeze(True)
        stop = Job()

        def cancel():
            stop.set()
            ed.exporting = False; ed.freeze(False)
            ed.log("Transcript cut cancelled.")
        ed.tasks.start("cut", "Listening to the video", None, cancel)
        stop.start(lambda: self.work(jobs, stop))

    def listen(self, jobs, stop=None):
        """[(clip uid, from, to, words)] in the source file's seconds."""
        import hulma_hear
        rows = []
        for uid, path, a, b in jobs:
            if stop:
                stop.check()
            heard = hulma_hear.words(path, a, b, self.ed.tmp, "Uhm, ah, eh, so, ano…")
            rows += [(uid, a + s, a + e, t) for s, e, t in units(heard) if e > s]
        return rows

    def work(self, jobs, stop):
        try:
            rows = self.listen(jobs, stop)
            stop.check()
            found, who = judge([r[3] for r in rows]) if rows else ({}, "")
            stop.post(self.done.emit, [(*rows[i], why) for i, why in sorted(found.items())], who, "")
        except Exception as error:
            stop.post(self.done.emit, [], "", str(error))

    def review(self, found, who, error):
        ed = self.ed
        ed.exporting = False; ed.freeze(False)
        ed.tasks.finish("cut", not error)
        if error or not found:
            return ed.log(f"Nothing was cut. {error or 'Nothing to remove was found.'}")
        box = QDialog(ed); box.setWindowTitle("Transcript Cut"); box.resize(520, 460)
        layout = QVBoxLayout(box)
        layout.addWidget(QLabel(f"Suggested by {who}. Untick the parts you want to keep."))
        picks = QListWidget(); layout.addWidget(picks)
        for uid, a, b, text, why in found:
            item = QListWidgetItem(f"{engine.clock(a)}  “{text}”  ({why}, {b - a:.1f}s)")
            item.setCheckState(Qt.Checked); picks.addItem(item)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Putulin")
        buttons.accepted.connect(box.accept); buttons.rejected.connect(box.reject); layout.addWidget(buttons)
        if box.exec() != QDialog.Accepted:
            return ed.log("Not cut.")
        self.apply([row for i, row in enumerate(found) if picks.item(i).checkState() == Qt.Checked])

    def apply(self, rows):
        ed, remove = self.ed, {}
        if not rows:
            return
        for uid, a, b, *_ in rows:
            remove.setdefault(uid, []).append((a, b))
        ed.remember()
        ed.clips[:] = cut(ed.clips, remove)
        project.follow(ed)
        ed.current = -1
        ed.select(0) if ed.clips else ed.refresh()
        ed.timeline.fit(); ed.stage.refresh()
        ed.log(f"Cut {len(rows)} part(s). Ctrl+Z to restore.")
