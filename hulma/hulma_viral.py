"""Viral Talk: two-line hook, one word per caption, yellow badges, straight cuts and a closing call to action."""
import json
import re

from PIL import Image, ImageOps

import hulma_agent as agent
import hulma_ai_runtime as runtime
import hulma_engine as engine
import hulma_extras as extras
import hulma_text
from hulma_jobs import Job
from hulma_text import T

NAME = "Viral Talk"
engine.STYLES[NAME] = dict(gap=0.3, shot=6.0, zoom=1.10, sat=1.04, contrast=1.03, warmth=0.0, fade=0.0, target=0)


def design(color, size, cy, bg="", edge="#000000", font="Segoe UI Black"):
    return T("viral", "", font, color, outline=edge, bg=bg, scale=size, cy=cy, anim="", width=8)


WORD = design("#ffffff", .8, .76)
HOOK_TOP = design("#ffffff", 1.5, .13)
HOOK_BOTTOM = design("#ffe600", 1.7, .19)
BADGE = design("#111111", .75, .66, bg="#ffd60a", edge="")


PROMPT = ("You are a short-video editor. You get the numbered words of a talking video. Reply ONLY with a JSON array "
          'holding one object: [{"hook_top": "...", "hook_bottom": "...", "cta_top": "...", "cta_bottom": "...", '
          '"badges": [{"word": 12, "text": "..."}]}]. The hook is a curiosity opener (2-4 words per line). Each badge '
          "sums up a key point in 2-5 words, placed at the number of the word where the point is made, about one every "
          "8 to 12 seconds. Use the speaker's language. Never claim anything the speaker did not say.")


def plain(text):
    return re.sub(r"[^\w ]", "", text.lower()).split()


SKIP = set("""ang ng sa na at ay ko mo ka ako ikaw siya kami tayo kayo sila nila niya niyo nyo natin namin lang din rin
pa po ba naman talaga kasi yung iyong ito eto iyan yan 'yan nyan niyan dito diyan dyan doon para pero kung kapag pag
mga may wala hindi di huwag so eh ah uh um oo nga daw raw si ni kay the a an and or but to of in on is are it this
that you i we they he she for with so just like na yun yon""".split())
CALLS = ("dm", "comment", "follow", "subscribe", "share", "like")


def bare(word):
    return word.strip(" ,.?!:;\"'()").lower()


def phrase(words, most):
    """The first words with something to say, without filler at either end."""
    kept = list(words)
    while kept and bare(kept[0]) in SKIP:
        kept.pop(0)
    kept = kept[:most]
    while kept and bare(kept[-1]) in SKIP:
        kept.pop()
    return " ".join(w.strip(",.?!") for w in kept)


def offline(words):
    """Used when no AI is set up or it cannot be reached: everything comes from what was said."""
    said = [w["text"] for w in words]
    # a question near the start makes the best opener; otherwise the first words that carry meaning
    start, opener = 0, said
    for i, w in enumerate(said[:50]):
        if w.endswith(("?", ".", "!")):
            if w.endswith("?") and i + 1 - start >= 3:
                opener = said[start:i + 1]
                break
            start = i + 1
    meaty = [w for w in opener if bare(w) not in SKIP]
    top = " ".join(w.strip(",.?!") for w in meaty[:2])
    bottom = " ".join(w.strip(",.?!") for w in meaty[2:4])

    badges, due = [], 6.0
    while words and due < words[-1]["start"] - 4:
        best = None
        for i, w in enumerate(words):
            if not due <= w["start"] < due + 6:
                continue
            pair = [bare(x) for x in said[i:i + 2]]
            if any(x in SKIP or len(x) < 3 for x in pair):
                continue
            score = sum(map(len, pair))
            if best is None or score > best[0]:
                best = score, i
        if best:
            badges.append(dict(word=best[1], text=" ".join(w.strip(",.?!") for w in said[best[1]:best[1] + 2])))
        due += 10.0

    cta_top, cta_bottom = "Follow", "for more"
    late = len(said) * 3 // 4
    for i in range(len(said) - 1, late - 1, -1):          # what you asked viewers to do, if you did
        if bare(said[i]) in CALLS:
            rest = phrase(said[i + 1:i + 6], 2)
            if rest:
                cta_top, cta_bottom = bare(said[i]).upper(), rest
                break
    return dict(hook_top=top, hook_bottom=bottom, cta_top=cta_top, cta_bottom=cta_bottom, badges=badges)


def write(words):
    """(what to put on screen, who wrote it)"""
    numbered = " ".join(f"{i}:{w['text']}" for i, w in enumerate(words))[:12000]
    for service in agent.services():
        try:
            return dict(agent.ask(numbered, service, PROMPT)[0]), service[0]
        except Exception:
            continue
    try:
        reply, provider = runtime.ollama_chat(numbered, PROMPT)
        return json.loads(reply[reply.index("["):reply.rindex("]") + 1])[0], provider
    except Exception:
        return offline(words), ""


def finish(ed):
    """Called once the word captions are on the timeline. The writing happens away from the window."""
    words = sorted((l for l in ed.layers if l.get("auto")), key=lambda l: l["start"])
    for a, b in zip(words, words[1:]):                  # never two words on screen at once
        a["dur"] = max(.05, min(a["dur"], b["start"] - a["start"]))
    copy = [dict(text=l["text"], start=l["start"], dur=l["dur"]) for l in words]
    job = Job()
    ed.log("Writing the hook and badges…")

    def work():
        info, by = write(copy)
        job.post(lambda: apply(ed, copy, info, by))
    job.start(work)


def clip_spans(ed):
    at = 0.0
    for c in ed.clips:
        yield c, at, at + engine.length(c)
        at += engine.length(c)


def punch(ed, t):
    """A hard jump closer for a moment, then back: what an editor does on a key point."""
    for c, a, b in clip_spans(ed):
        if a <= t < b - .4:
            start = c["start"] + (t - a) * c["speed"]
            end = min(c["end"], start + 1.5 * c["speed"])
            x, y, base = c.get("x", 0.0), c.get("y", 0.0), c.get("scale", 1.0)
            c["keys"] = [[k, z, x, y] for k, z in ((c["start"], base), (max(c["start"], start - .001), base),
                         (start, base * 1.25), (end, base * 1.25), (end + .001, base))]
            return


def pictures(ed):
    """Pictures in Media that are not already on the timeline."""
    used = {c["path"] for c in ed.clips}
    found = []
    for i in range(ed.library.count()):
        media = getattr(ed.library.item(i), "media", None)
        if not media:
            continue
        source = str(media.get("source") or media.get("path") or "")
        if source.lower().endswith(engine.IMAGES) and media.get("path") not in used and source not in used:
            found.append(source)
    return found


def cutaways(ed, spots, total):
    """Show your pictures full screen, spread over the key points."""
    folder = extras.SAVE.parent / "library"; folder.mkdir(parents=True, exist_ok=True)
    W, H = ed.canvas
    shots = []
    spots = [t for t in spots if 6.0 <= t < total - 5.0]
    for n, (source, t) in enumerate(zip(pictures(ed), spots)):
        try:
            path = str(folder / f"viral {n} {abs(hash(source))} {W}x{H}.png")
            ImageOps.fit(ImageOps.exif_transpose(Image.open(source)).convert("RGB"), (W, H)).save(path)
        except OSError as error:
            ed.log(f"Picture skipped: {error}")
            continue
        shots.append(dict(kind="image", path=path, text="", start=t, dur=2.0, x=0.0, y=0.0, scale=1.0, viral=True))
    ed.layers[:0] = shots                               # underneath the words
    return len(shots)


def apply(ed, words, info, by):
    import hulma_templates                                   # it builds on this module
    name = getattr(ed, "template", NAME)
    hulma_templates.build(ed, words, info, name if name in hulma_templates.TEMPLATES else NAME, by)
