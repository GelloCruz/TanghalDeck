"""Free placement on V1. An empty stretch is held by a black filler clip, so playback and export
need nothing new. Moving a clip leaves the others where they are."""
import os

from PySide6.QtGui import QColor, QImage

import hulma_engine as engine

NAME = "hulma_gap.png"


def media(ed):
    if not getattr(ed, "gap_media", None):
        from hulma_autocaption import folder
        path = folder() / NAME
        if not path.exists():
            image = QImage(640, 640, QImage.Format_RGB32)
            image.fill(QColor("#000000"))
            image.save(str(path))
        ed.gap_media = engine.load_media(str(path))
    return ed.gap_media


def is_gap_file(m):
    return os.path.basename(m.get("source", m["path"])) == NAME


def fillers(ed, seconds, spare=()):
    """Black clips lasting 'seconds'. Old ones are used again so that what sits on them stays put."""
    spare, out, black = list(spare), [], media(ed)
    while seconds > .02:
        part = min(seconds, black["dur"])
        clip = spare.pop(0) if spare else engine.new_clip(black, 0.0, part)
        clip.update(end=part, start=0.0, speed=1.0, gap=True)
        out.append(clip)
        seconds -= part
    return out


def arrange(clips, moved, start, reach):
    """[(empty seconds before, clip)] after 'moved' is put at 'start'.
    reach: how close (seconds) to the clip before it counts as touching."""
    others, at = [], 0.0
    for c in clips:
        if c is not moved and not c.get("gap"):
            others.append((at, c))
        at += engine.length(c)
    middle = start + engine.length(moved) / 2
    where = sum(t + engine.length(c) / 2 < middle for t, c in others)
    others.insert(where, (start, moved))
    out, end = [], 0.0
    for want, c in others:
        empty = max(0.0, want - end)
        if c is moved and empty <= reach:
            empty = 0.0
        out.append((empty, c))
        end += empty + engine.length(c)
    return out


def place(ed, moved, start):
    """Put the clip at 'start' seconds. True when the timeline changed."""
    reach = 8 / ed.timeline.scale() if ed.snap_box.isChecked() else .02
    spare = [c for c in ed.clips if c.get("gap")]
    new = []
    for empty, clip in arrange(ed.clips, moved, max(0.0, start), reach):
        made = fillers(ed, empty, spare) if empty > .02 else []
        spare = [c for c in spare if not any(c is m for m in made)]
        new += made + [clip]
    ed.clips[:] = new
    return next(n for n, c in enumerate(new) if c is moved)
