"""Remove Dead Air: cut every silent stretch out of the clips on the timeline."""
import re
import threading

from PySide6.QtCore import QObject, Signal

import hulma_engine as engine
from hulma_jobs import Job
import hulma_project as project
from hulma_smart import cut

NOISE, SHORTEST, PAD = "-35dB", 0.3, 0.06   # quieter than this, this long; keep a little around words


def silences(path, start, end, report=lambda percent: None):
    """Silent ranges inside start..end, in the source file's seconds."""
    out = engine.ffmpeg_progress(["-ss", str(start), "-t", str(end - start), "-i", path, "-vn",
                                  "-af", f"silencedetect=noise={NOISE}:d={SHORTEST}", "-f", "null", "-"], end - start, report)
    text = out.stderr.decode("utf-8", "replace")
    found, opened = [], None
    for kind, value in re.findall(r"silence_(start|end): (-?[\d.]+)", text):
        if kind == "start":
            opened = max(0.0, float(value))
        elif opened is not None:
            found.append((opened, float(value))); opened = None
    if opened is not None:
        found.append((opened, end - start))
    # no padding at the clip edges, so silence right at a cut goes away completely
    ranges = [(start + a + (PAD if a > .05 else 0), start + b - (PAD if b < end - start - .05 else 0))
              for a, b in found]
    return [(a, b) for a, b in ranges if b - a > .1]


class DeadAir(QObject):
    found = Signal(object, str)
    stepped = Signal(int)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.running = ed, False
        self.button = ed.button("Remove dead air", self.start)
        layout = ed.auto_button.parentWidget().layout()
        layout.insertWidget(layout.indexOf(ed.auto_button) + 1, self.button)
        self.found.connect(self.apply)
        self.stepped.connect(lambda percent: ed.tasks.set("deadair", percent))

    def start(self):
        ed = self.ed
        jobs = [(c["uid"], c["path"], c["start"], c["end"]) for c in ed.clips if c["media"]["audio"]]
        if self.running or ed.busy() or not jobs:
            return ed.log("Add a video with sound to the timeline first.")
        self.running = True
        self.button.setEnabled(False)
        ed.log("Looking for dead air…")

        stop = Job()

        def cancel():
            stop.set()
            self.running = False
            self.button.setEnabled(True)
            ed.log("Remove dead air cancelled.")
        ed.tasks.start("deadair", "Removing dead air", cancel=cancel)

        def work():
            try:
                total, done, holes = sum(b - a for _, _, a, b in jobs), 0.0, {}
                for uid, path, a, b in jobs:
                    report = lambda p: stop.post(self.stepped.emit, int((done + (b - a) * p / 100) * 100 / total))
                    holes[uid] = silences(path, a, b, report)
                    done += b - a
                stop.post(self.found.emit, holes, "")
            except Exception as error:
                stop.post(self.found.emit, {}, str(error))
        stop.start(work)

    def apply(self, holes, error):
        ed = self.ed
        self.running = False
        self.button.setEnabled(True)
        ed.tasks.finish("deadair", not error)
        count = sum(map(len, holes.values()))
        if error or not count or ed.busy():
            return ed.log(error or "No dead air was found.")
        ed.remember()
        ed.clips[:] = cut(ed.clips, holes)
        project.follow(ed)
        ed.current = -1
        ed.select(0) if ed.clips else ed.refresh()
        ed.timeline.fit(); ed.stage.refresh()
        ed.log(f"Removed {count} silent part(s). Ctrl+Z to restore.")
