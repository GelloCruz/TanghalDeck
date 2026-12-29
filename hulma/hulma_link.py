"""Audio that was separated or cleaned from a video stays tied to it, wherever the video goes."""
import uuid

import hulma_engine as engine


def tag(owner):
    """Give a clip or video layer an id its audio can follow. Copies and split halves keep it."""
    return owner.setdefault("aid", uuid.uuid4().hex)


def owners(ed):
    """id -> [(timeline start, source from, source to, speed)] for every place that video now is."""
    found, at = {}, 0.0
    for c in ed.clips:
        if c.get("aid"):
            found.setdefault(c["aid"], []).append((at, c["start"], c["end"], c["speed"]))
        at += engine.length(c)
    for l in ed.layers:
        if l.get("aid"):
            a = l.get("src", 0.0)
            speed = l.get("speed", 1.0)
            found.setdefault(l["aid"], []).append((l["start"], a, a + l["dur"] * speed, speed))
    return found


def sync(ed):
    """Put every linked sound where its video is now. True when something changed."""
    groups = {}
    for s in ed.sounds:
        if s.get("link"):
            groups.setdefault((s["link"], s["path"]), []).append(s)
    if not groups:
        return False
    where, changed = owners(ed), False
    drop, add = [], []
    for (link, _path), parts in groups.items():
        first = parts[0]
        if link not in where:                       # the video was removed
            if first.get("cleaned"):
                drop += parts
            continue
        wanted = []
        for at, a, b, speed in where[link]:
            low, high = max(a, first["lo"]), min(b, first["hi"])
            if high - low > .02:
                wanted.append(dict(at=at + (low - a) / speed, dur=(high - low) / speed,
                                   start=max(0.0, low - first["shift"]), speed=speed))
        if not wanted:
            continue
        for n, values in enumerate(wanted):
            if n >= len(parts):
                add.append(dict(first, **values))
            elif any(abs(parts[n][k] - v) > 1e-6 for k, v in values.items()):
                parts[n].update(values); changed = True
        drop += parts[len(wanted):]
    if drop or add:
        ed.sounds[:] = [s for s in ed.sounds if not any(s is d for d in drop)] + add
    return changed or bool(drop or add)
