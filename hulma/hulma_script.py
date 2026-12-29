"""Right-click > Add script / lyrics: your own words, timed to where they are heard."""
import difflib, os, re

from PySide6.QtWidgets import QInputDialog

import hulma_engine as engine
from hulma_jobs import Job
from hulma_more import file_length

MOST_WORDS, MOST_LETTERS = 7, 38          # one caption on screen
LABEL = re.compile(r"^\s*(\[[^\]]*\]|\(?(verse|chorus|bridge|intro|outro|pre-?chorus|refrain|koro)\s*\d*\)?\s*:?)\s*$", re.I)


def lines(text):
    """The pasted text as short captions, keeping your own line breaks. Labels like [Chorus] are skipped."""
    out = []
    for line in text.splitlines():
        if LABEL.match(line):
            continue
        group = []
        for word in line.split():
            if group and (len(group) >= MOST_WORDS or len(" ".join(group + [word])) > MOST_LETTERS):
                out.append(group)
                group = []
            group.append(word)
        if group:
            out.append(group)
    return out


def plain(word):
    return re.sub(r"[^\w]", "", word.casefold())


def align(script, heard, length):
    """Time every word of the script. heard: [(start, end, word)] in order.
    Returns ([(start, end)] for each word, share of the words that were really heard)."""
    mine, theirs = [plain(w) for w in script], [plain(w) for _, _, w in heard]
    times, hits = [None] * len(mine), 0
    for tag, a, b, c, d in difflib.SequenceMatcher(None, mine, theirs, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(b - a):
                times[a + k] = heard[c + k][:2]
            hits += b - a
        elif tag == "replace":                  # misheard or spelled differently: pair those that look alike
            at = c
            for i in range(a, b):
                for j in range(at, d):
                    if difflib.SequenceMatcher(None, mine[i], theirs[j]).ratio() >= .6:
                        times[i], at, hits = heard[j][:2], j + 1, hits + 1
                        break
    i = 0
    while i < len(times):                       # words that were not caught share the gap around them
        if times[i]:
            i += 1
            continue
        j = i
        while j < len(times) and not times[j]:
            j += 1
        sizes = [len(w) + 1 for w in script[i:j]]
        need = .06 * sum(sizes)
        lo = times[i - 1][1] if i else max(0.0, (times[j][0] if j < len(times) else length) - need)
        hi = times[j][0] if j < len(times) else min(length, lo + need)
        if hi - lo < .1 * (j - i):              # no room: overlap the neighbour a little
            hi = min(length, lo + .25 * (j - i))
        for k in range(i, j):
            end = lo + (hi - lo) * sizes[k - i] / sum(sizes[k - i:])
            times[k] = (lo, end)
            lo = end
        i = j
    return times, hits / max(1, len(mine))


def captions(groups, heard, length):
    """[(start, length, text)] in seconds of the piece that was listened to."""
    times, share = align([w for g in groups for w in g], heard, length)
    spans, at = [], 0
    for g in groups:
        spans.append([times[at][0], times[at + len(g) - 1][1], " ".join(g)])
        at += len(g)
    out = []
    for n, (start, end, text) in enumerate(spans):
        start = min(max(0.0, start), max(0.0, length - .3))
        following = spans[n + 1][0] if n + 1 < len(spans) else length
        if following - end < .6:                # no blink between captions
            end = following
        end = max(start + .3, end)
        if n + 1 < len(spans) and following > start + .1:
            end = min(end, following)
        out.append((start, min(end, length) - start, text))
    return out, share


def ask(ed, what):
    """what: dict(path, a, b, at, speed, extra) - source seconds a..b shown on the timeline from 'at'."""
    if ed.busy():
        return
    text, ok = QInputDialog.getMultiLineText(ed, "Add script / lyrics",
                                             "Paste the words. One line = one caption.")
    groups = lines(text) if ok else []
    if groups:
        run(ed, what, text, groups)


def run(ed, what, text="", groups=None):
    """Listen to the sound, then caption it: with your own words if given, else with what was heard."""
    if ed.busy():
        return
    language = ed.autocap.language.currentData()
    stop = Job()
    ed.exporting = True
    ed.freeze(True)

    def release():
        ed.exporting = False
        ed.freeze(False)

    def cancel():
        stop.set()
        release()
        ed.log("Script captions cancelled.")

    def done(found, share, error):
        ed.tasks.finish("script", not error)
        release()
        if error:
            return ed.log(f"No captions were made. {error}")
        place(ed, what, found)
        ed.log(f"{len(found)} caption(s) added.")
        if groups and share < .5:
            ed.log(f"Only {share:.0%} of your words were clearly heard, so check the timing.")

    def work():
        try:
            import hulma_hear
            heard = hulma_hear.words(what["path"], what["a"], what["b"], ed.tmp,
                                     prompt=text[:200], language=language, vad=False)
            if not heard:
                raise RuntimeError("No voice was heard in this clip.")
            if groups:
                found, share = captions(groups, heard, what["b"] - what["a"])
            else:
                import hulma_smart
                found, share = [(s, max(.3, e - s), t) for s, e, t in hulma_smart.units(heard, most=6)], 1
            stop.post(done, found, share, "")
        except Exception as error:
            stop.post(done, [], 0, str(error))

    ed.tasks.start("script", "Matching your script" if groups else "Auto captioning", cancel=cancel)
    stop.start(work)


def place(ed, what, found):
    ed.remember()
    at, speed = what["at"], what["speed"]
    end = at + (what["b"] - what["a"]) / speed
    # captions made earlier for this same stretch are replaced; titles you typed yourself stay
    ed.layers[:] = [l for l in ed.layers
                    if not (l["kind"] == "text" and l.get("auto") and at - .05 <= l["start"] < end - .05)]
    for start, dur, text in found:
        ed.layers.append(dict(kind="text", path="", text=text, start=at + start / speed, dur=dur / speed,
                              x=0.0, y=0.0, scale=1.0, auto=True, color="#ffffff",
                              bg="#000000", **what["extra"]))
    ed.lanes.fit(); ed.extra.sync(); ed.timeline.fit(); ed.stage.refresh()


# ----- what was right-clicked -----
def clip(ed, n, do=ask):
    c = ed.clips[n]
    do(ed, dict(path=c["path"], a=c["start"], b=c["end"], speed=c["speed"],
                 at=sum(map(engine.length, ed.clips[:n])), extra={}))


def layer(ed, l, do=ask):
    a = l.get("src", 0.0)
    speed = l.get("speed", 1.0)
    do(ed, dict(path=l["path"], a=a, b=min(a + l["dur"] * speed, file_length(l["path"])), speed=speed,
                 at=l["start"], extra=dict(pin=True) if l.get("pin") else {}))


def audio(ed, s, do=ask):
    speed, a = s.get("speed") or 1.0, s.get("start", 0.0)
    do(ed, dict(path=s["path"], a=a, b=min(a + s["dur"] * speed, file_length(s["path"])), speed=speed,
                 at=s["at"], extra=dict(song=f"{s['path']}|{s['at']:.2f}")))
