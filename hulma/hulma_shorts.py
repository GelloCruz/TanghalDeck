"""Long video to Shorts: the AI picks strong moments; each becomes its own 9:16 project with captions."""
import json, os, re, threading
from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QLabel, QListWidget, QListWidgetItem,
                               QVBoxLayout)
import hulma_agent as agent
import hulma_engine as engine
from hulma_jobs import Job
import hulma_pro
import hulma_text

SYSTEM = ("You pick short videos from a long recording (Tagalog, English or both). Lines are 'number (seconds): words'. "
          "Choose up to 5 self-contained moments, each 20 to 60 seconds, that open with a strong line and end on a "
          'complete thought. No overlaps. Reply with only a JSON array like [{"from": 3, "to": 14, "title": "..."}].')


def seconds(rows):
    return sum(r[2] - r[1] for r in rows)


def pick(rows):
    """[(first line, last line, title)] and who chose them."""
    for service in agent.services():
        try:
            found = []
            for at in range(0, len(rows), 120):
                part = "\n".join(f"{i} ({rows[i][2] - rows[i][1]:.1f}): {rows[i][3]}"
                                 for i in range(at, min(at + 120, len(rows))))
                for x in agent.ask(part, service, SYSTEM):
                    a, b = int(x["from"]), int(x["to"])
                    if 0 <= a <= b < len(rows) and 8 <= seconds(rows[a:b + 1]) <= 90:
                        found.append((a, b, str(x.get("title") or f"Short {len(found) + 1}")))
            if found:
                return found[:5], service[0]
        except Exception:
            continue
    blocks, start = [], 0                               # no AI: blocks of about 30 seconds
    for i in range(len(rows)):
        if seconds(rows[start:i + 1]) >= 30 or i == len(rows) - 1:
            blocks.append((start, i))
            start = i + 1
    blocks.sort(key=lambda x: -sum(len(r[3]) for r in rows[x[0]:x[1] + 1]))
    return [(a, b, f"Short {n + 1}") for n, (a, b) in enumerate(blocks[:3])], "simple rules (no AI replied)"


def project_text(clips, rows, title):
    """A saved-project file for one Short."""
    spans = {}
    for uid, a, b, _ in rows:
        lo, hi = spans.get(uid, (a, b))
        spans[uid] = (min(lo, a), max(hi, b))
    style = hulma_text.values(hulma_pro.CAPTIONS["Bold viral"], *engine.SIZES[1])
    del style["text"]
    out, layers, at = [], [], 0.0
    for c in clips:
        if c["uid"] not in spans:
            continue
        a, b = spans[c["uid"]]
        piece = {k: v for k, v in c.items() if k not in ("media", "uid")}
        piece.update(path=c["media"].get("source", c["path"]), start=a, end=b, text="", trans="", keys=[],
                     fadein=0.0, fadeout=0.0, blurbg=True)
        out.append(piece)
        for uid, s, e, words in rows:
            if uid == c["uid"]:
                layer = dict(style, kind="text", path="", text=words, auto=True,
                             start=at + (s - a) / c["speed"], dur=(e - s) / c["speed"])
                layers += hulma_pro.short_lines(layer)
        at += (b - a) / c["speed"]
    return json.dumps(dict(clips=out, layers=layers, sounds=[], music="", voiceover="", vertical=True,
                           markers=[], duck=.75, aspect=1, title=title))


class Shorts(QObject):
    done = Signal(object, object, str, str)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed = ed
        ed.auto_button.parentWidget().layout().insertWidget(
            3, ed.button("▶  Make Shorts (long video)", self.run, edits=True))
        self.done.connect(self.review)

    def run(self):
        ed = self.ed
        if not any(c["media"]["audio"] for c in ed.clips):
            return ed.log("Import a video with sound first.")
        ed.log("Listening to the video for Shorts…")
        jobs = [(c["uid"], c["path"], c["start"], c["end"]) for c in ed.clips if c["media"]["audio"]]
        ed.exporting = True; ed.freeze(True)
        stop = Job()

        def cancel():
            stop.set()
            ed.exporting = False; ed.freeze(False)
            ed.log("Shorts cancelled.")
        ed.tasks.start("shorts", "Listening for Shorts", None, cancel)
        stop.start(lambda: self.work(jobs, stop))

    def work(self, jobs, stop):
        try:
            rows = self.ed.smart.listen(jobs, stop)
            found, who = pick(rows) if rows else ([], "")
            stop.post(self.done.emit, rows, found, who, "")
        except Exception as error:
            stop.post(self.done.emit, [], [], "", str(error))

    def review(self, rows, found, who, error):
        ed = self.ed
        ed.exporting = False; ed.freeze(False)
        ed.tasks.finish("shorts", not error)
        if error or not found:
            return ed.log(f"No Short was made. {error or 'Not enough speech was heard.'}")
        box = QDialog(ed); box.setWindowTitle("Shorts"); box.resize(520, 360)
        layout = QVBoxLayout(box)
        layout.addWidget(QLabel(f"Picked by {who}. Untick the ones you don't want."))
        picks = QListWidget(); layout.addWidget(picks)
        for a, b, title in found:
            item = QListWidgetItem(f"{title}  ({seconds(rows[a:b + 1]):.0f}s): “{rows[a][3]}…”")
            item.setCheckState(Qt.Checked); picks.addItem(item)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Save Shorts")
        buttons.accepted.connect(box.accept); buttons.rejected.connect(box.reject); layout.addWidget(buttons)
        if box.exec() != QDialog.Accepted:
            return
        folder = QFileDialog.getExistingDirectory(ed, "Where should the Shorts go?")
        if folder:
            chosen = [x for i, x in enumerate(found) if picks.item(i).checkState() == Qt.Checked]
            self.save(folder, rows, chosen)

    def save(self, folder, rows, chosen):
        saved = []
        try:
            for a, b, title in chosen:
                name = re.sub(r"[^\w \-]", "", title).strip()[:50] or "Short"
                path, n = os.path.join(folder, f"{name}.hulma"), 2
                while os.path.exists(path):                 # never write over an earlier file
                    path, n = os.path.join(folder, f"{name} {n}.hulma"), n + 1
                with open(path, "w", encoding="utf-8") as f:
                    f.write(project_text(self.ed.clips, rows[a:b + 1], title))
                saved.append(path)
        except OSError as error:
            self.ed.log(f"Not saved: {error}")
        self.ed.log(f"{len(saved)} Short(s) in {folder}. Use Open, check them, then Export.")
        return saved
