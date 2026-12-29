"""Auto Tidy: take every silent or empty stretch out of the whole timeline and pack the lanes.

A moment stays when something can be heard, or when a silent video or picture is all there is to show.
Everything after a removed stretch moves left together, so captions stay with their words."""
from PySide6.QtCore import QObject, Signal

import hulma_engine as engine
import hulma_link as link
import hulma_project as project
from hulma_deadair import silences
from hulma_jobs import Job
from hulma_smart import cut

SHORTEST, BLINK = 0.15, 0.2          # smallest gap worth cutting; smallest sound worth keeping


def merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1e-3:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def minus(a, b, holes):
    """What is left of a..b once the holes (sorted) are taken out."""
    kept = []
    for x, y in holes:
        if x > a:
            kept.append((a, min(x, b)))
        a = max(a, y)
        if a >= b:
            break
    if a < b:
        kept.append((a, b))
    return [(x, y) for x, y in kept if y - x > 1e-3]


def plan(clips, sounds, layers, with_sound, listen):
    """The stretches of timeline seconds to remove.
    listen(path, a, b) -> silent ranges in the file. with_sound: video layer paths that have audio."""
    alive, spans, at = [], [], 0.0
    separated = {s["link"] for s in sounds if s.get("link")}

    def heard(path, a, b, start, speed):
        for x, y in minus(a, b, listen(path, a, b)):
            alive.append((start + (x - a) / speed, start + (y - a) / speed))

    for c in clips:
        end = at + engine.length(c)
        if c.get("gap"):                            # empty space on V1 is what gets removed
            at = end
            continue
        spans.append((at, end))
        if c["media"]["audio"] and not c["mute"]:
            heard(c["path"], c["start"], c["end"], at, c["speed"])
        elif c.get("aid") not in separated:         # silent footage is still something to watch
            alive.append((at, end))
        at = end
    for s in sounds:
        spans.append((s["at"], s["at"] + s["dur"]))
        a = s.get("start", 0.0)
        heard(s["path"], a, a + s["dur"] * s["speed"], s["at"], s["speed"])
    for l in layers:
        if l["kind"] == "video" and l["path"] in with_sound and not l.get("mute"):
            a = l.get("src", 0.0)
            heard(l["path"], a, a + l["dur"] * l.get("speed", 1.0), l["start"], l.get("speed", 1.0))
    spans = merge(spans)
    for l in layers:                                # a title or picture on its own stays
        if not l.get("capbg"):
            alive += minus(l["start"], l["start"] + l["dur"], spans)
    alive = [(a, b) for a, b in merge(alive) if b - a > BLINK]
    if not alive:
        return []
    end = max([b for _, b in spans] + [l["start"] + l["dur"] for l in layers])
    return [(a, b) for a, b in minus(0.0, end, alive) if b - a > SHORTEST]


def shift(t, holes):
    """Where the moment t is once the holes are gone."""
    return t - sum(min(t, b) - a for a, b in holes if a < t)


def apply(clips, sounds, layers, holes):
    """(clips, sounds, layers) with the holes removed. Linked sounds are left for hulma_link."""
    cuts, at = {}, 0.0
    for c in clips:
        end = at + engine.length(c)
        cuts[c["uid"]] = [(c["start"] + (max(a, at) - at) * c["speed"], c["start"] + (min(b, end) - at) * c["speed"])
                          for a, b in holes if a < end and b > at]
        at = end
    new_sounds = []
    for s in sounds:
        if s.get("link"):
            new_sounds.append(s)
            continue
        kept = minus(s["at"], s["at"] + s["dur"], holes)
        for n, (a, b) in enumerate(kept):
            piece = dict(s, at=shift(a, holes), dur=b - a, start=s.get("start", 0.0) + (a - s["at"]) * s["speed"])
            if n:
                piece["fadein"] = 0.0
            if n < len(kept) - 1:
                piece["fadeout"] = 0.0
            new_sounds.append(piece)
    new_layers = []
    for l in layers:
        start, end = l["start"], l["start"] + l["dur"]
        if l.get("song"):
            path, when = l["song"].rsplit("|", 1)
            l = dict(l, song=f"{path}|{shift(float(when), holes):.2f}")
        if l["kind"] == "video":                    # its own picture has to skip the same stretch
            for a, b in minus(start, end, holes):
                new_layers.append(dict(l, start=shift(a, holes), dur=b - a, src=l.get("src", 0.0) + (a - start) * l.get("speed", 1.0)))
        else:
            a, b = shift(start, holes), shift(end, holes)
            if b - a > .05:
                new_layers.append(dict(l, start=a, dur=b - a))
    return cut(clips, cuts), new_sounds, new_layers


def pack(layers):
    """Drop empty lanes without changing what is drawn over what."""
    placed = []
    for l in sorted(layers, key=lambda l: l.get("lane", len(layers))):
        under = [o["lane"] for o in placed
                 if o["start"] < l["start"] + l["dur"] - .01 and l["start"] < o["start"] + o["dur"] - .01]
        l["lane"] = max(under, default=-1) + 1
        placed.append(l)
    layers[:] = placed


class Tidy(QObject):
    planned = Signal(object, str)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed = ed
        self.planned.connect(self.finish)

    def start(self):
        ed = self.ed
        if ed.busy() or ed.pending:
            return
        if not (ed.clips or ed.sounds or ed.layers):
            return ed.log("The timeline is empty.")
        ed.lanes.assign()
        clips, sounds, layers = list(ed.clips), [dict(s) for s in ed.sounds], [dict(l) for l in ed.layers]
        media = [ed.library.item(i).media for i in range(ed.library.count())]
        silent = {m["path"] for m in media if not m["audio"]}
        with_sound = {l["path"] for l in layers if l["kind"] == "video" and l["path"] not in silent}
        stop = Job()
        ed.exporting = True
        ed.freeze(True)

        def cancel():
            stop.set()
            ed.exporting = False
            ed.freeze(False)
            ed.log("Auto Tidy cancelled.")

        def listen(path, a, b):
            stop.check()
            return silences(path, a, b)

        def work():
            try:
                stop.post(self.planned.emit, plan(clips, sounds, layers, with_sound, listen), "")
            except Exception as error:
                stop.post(self.planned.emit, [], str(error))

        ed.tasks.start("tidy", "Tidying the timeline", cancel=cancel)
        stop.start(work)

    def finish(self, holes, error):
        ed = self.ed
        ed.tasks.finish("tidy", not error)
        ed.exporting = False
        ed.freeze(False)
        if error:
            return ed.log(f"Auto Tidy failed. {error}")
        ed.remember()
        ed.clips[:], ed.sounds[:], ed.layers[:] = apply(ed.clips, ed.sounds, ed.layers, holes)
        ed.markers[:] = [shift(t, holes) for t in ed.markers]
        for scene in ed.scenes:
            scene["at"] = shift(float(scene.get("at", 0)), holes)
        pack(ed.layers)
        ed.layout_ = project.layout(ed)             # everything is already in place
        link.sync(ed)
        ed.keys.clear()
        ed.lanes.spare = 0
        ed.current = -1
        ed.extra.sync()
        ed.select(0) if ed.clips else ed.refresh()
        ed.lanes.fit()
        ed.timeline.fit()
        ed.stage.refresh()
        removed = sum(b - a for a, b in holes)
        ed.log(f"Auto Tidy removed {removed:.1f}s of silence and gaps. Ctrl+Z to restore." if holes
               else "No silence or gaps were found. Empty lanes were removed.")
