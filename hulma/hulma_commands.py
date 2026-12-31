"""Everything Hulma can be told to do in the chat: one table of actions that really run and report
what changed, and a reader for plain Taglish / English commands that needs no AI model."""
import os
import re

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QAbstractButton, QTabWidget

import hulma_chatmore
import hulma_engine as engine
import hulma_extras as extras
import hulma_project as project
import hulma_shortcuts as shortcuts
import hulma_style
import hulma_target as target

LOOKS = {name.replace("&&", "&"): values for name, values in hulma_style.LOOKS.items()}
TRANSITIONS = {name: code for name, code in extras.TRANSITIONS if code}
# property: (lowest, highest, usual step, what to call it)
PROPS = {"bright": (-.25, .25, .06, "brightness"), "contrast": (.7, 1.4, .1, "contrast"),
         "sat": (0, 1.8, .25, "saturation"), "warmth": (-.12, .12, .04, "warmth"),
         "scale": (.05, 3, .2, "zoom/laki"), "x": (-1920, 1920, 150, "position X"),
         "y": (-1920, 1920, 150, "position Y"), "rot": (-180, 180, 15, "rotation"),
         "opacity": (0, 1, .25, "opacity"), "vol": (0, 2, .3, "volume"), "speed": (.25, 4, .25, "speed"),
         "fadein": (0, 2, .5, "fade in"), "fadeout": (0, 2, .5, "fade out"),
         "cl": (0, .45, .05, "crop kaliwa"), "cr": (0, .45, .05, "crop kanan"),
         "ct": (0, .45, .05, "crop taas"), "cb": (0, .45, .05, "crop baba")}
TOGGLES = {"flip": "mirror", "flipv": "flip pataas", "blurbg": "blurred background", "mute": "mute",
           "voice": "clean voice", "stab": "stabilize"}
GRADE = ("bright", "contrast", "sat", "warmth")
SOUND_WORDS = {"music": "music", "sfx": "sfx", "voiceover": "voice", "sounds": None}


# ---------------------------------------------------------------- finding what is meant
def names_of(item):
    """Every name a clip or layer can be called by."""
    if target.is_layer(item):
        if item["kind"] == "text":
            return []
        base = os.path.basename(item.get("path", ""))
    else:
        base = item["media"]["name"]
    return [base.lower(), os.path.splitext(base)[0].lower()]


def library(ed):
    """File name -> item in Media."""
    return {ed.library.item(i).media["name"]: ed.library.item(i) for i in range(ed.library.count())}


def library_key(ed, name):
    """The Media file meant by a name, with or without its extension."""
    wanted = str(name).strip().lower()
    found = library(ed)
    return (next((n for n in found if n.lower() == wanted), None)
            or next((n for n in found if os.path.splitext(n)[0].lower() == wanted), None))


def media_of(ed, item):
    path = item.get("path")
    return next((m.media for m in library(ed).values()
                 if path in (m.media["path"], m.media.get("source"))), None)


def visuals(ed):
    return list(ed.clips) + [l for l in ed.layers if l["kind"] in target.VISUAL and not l.get("capbg")]


def items(ed, wanted, grading=False):
    """The clips and layers that a target word or file name stands for."""
    word = str(wanted or "").strip().lower()
    if word in ("", "selected", "current"):
        if not word and grading and getattr(ed, "focus", None) is None:
            found = visuals(ed)                  # "make it cinematic" means the whole video
        else:
            one = target.current(ed)
            found = [one] if one is not None else []
    elif word in ("all", "video", "lahat"):
        found = visuals(ed)
    elif word == "captions":
        found = [l for l in ed.layers if l.get("auto")]
    elif word in ("text", "texts", "title"):
        found = [l for l in ed.layers if l["kind"] == "text" and not l.get("auto")] + [c for c in ed.clips if c["text"]]
    elif re.fullmatch(r"clip ?\d+", word):
        n = int(re.search(r"\d+", word).group()) - 1
        if not 0 <= n < len(ed.clips):
            raise ValueError(f"there is no clip {n + 1}; {len(ed.clips)} clip(s) in the main video")
        found = [ed.clips[n]]
    else:
        found = [i for i in visuals(ed) if word in names_of(i)]
        if not found:
            found = [l for l in ed.layers if l["kind"] == "text" and word in l["text"].lower()]
        if not found:
            key = library_key(ed, word)
            if key is None:
                raise ValueError(f"I can't find “{wanted}” on the timeline or in Media")
            found = [put_on_timeline(ed, key)]
    if not found:
        raise ValueError("there is no clip or layer to apply this to. Click one on the timeline first")
    return found


def put_on_timeline(ed, key):
    """A file that is only in Media goes on the main video first."""
    item = library(ed)[key]
    if item.media.get("kind") == "audio":
        raise ValueError(f"{key} is audio, not a picture or video")
    ed.add_again(item)
    return ed.clips[-1]


def described(ed, found):
    if len(found) == 1:
        return target.name(ed, found[0])
    return f"{len(found)} item(s)"


def redraw(ed):
    ed.extra.sync(); ed.lanes.fit(); ed.timeline.fit(); ed.sync_inspector(); ed.stage.refresh(); ed.timeline.update()


def clamp(key, value):
    low, high = PROPS[key][:2]
    return round(min(high, max(low, value)), 3)


# ---------------------------------------------------------------- the actions
def fresh_looks():
    """Filters added after this file was loaded must be known too."""
    LOOKS.update({name.replace("&&", "&"): values for name, values in hulma_style.LOOKS.items()})


def look(ed, step):
    fresh_looks()
    name = next((n for n in LOOKS if n.lower() == str(step.get("name", "")).lower()), None)
    if name is None:
        raise ValueError(f"there is no filter “{step.get('name')}”. Available: {', '.join(LOOKS)}")
    found = [i for i in items(ed, step.get("target"), True) if target.supports(i, "bright")]
    if not found:
        raise ValueError("text can't be given a color filter")
    ed.remember()
    for item in found:
        item.update(zip(GRADE, LOOKS[name]))
    redraw(ed)
    return f"{name} look on {described(ed, found)}"


def adjust(ed, step):
    key = {"volume": "vol", "brightness": "bright", "saturation": "sat", "zoom": "scale", "size": "scale",
           "rotation": "rot"}.get(step.get("prop"), step.get("prop"))
    if key not in PROPS:
        raise ValueError(f"I don't know the setting “{step.get('prop')}”")
    wanted = str(step.get("target") or "").lower()
    if key == "vol" and wanted in SOUND_WORDS:
        found = sounds_of(ed, wanted)
    else:
        found = [i for i in items(ed, step.get("target"), key in GRADE + ("vol",)) if target.supports(i, key)]
        if key == "vol" and not step.get("target") and getattr(ed, "focus", None) is None:
            found += ed.sounds
    if not found:
        raise ValueError(f"the selection has no {PROPS[key][3]} (pictures don't have it)")
    ed.remember()
    values = []
    for item in found:
        now = item.get(key, target.DEFAULTS.get(key, 0.0))
        if step.get("to") is not None:
            value = float(step["to"])
        elif step.get("percent") is not None:
            value = now * (1 + float(step["percent"]) / 100) if now else float(step["percent"]) / 100 * PROPS[key][1]
        else:
            value = now + (float(step["by"]) if step.get("by") is not None
                           else PROPS[key][2] * (-1 if step.get("down") else 1))
        if key == "speed" and target.is_layer(item):
            target.set_speed(item, clamp(key, value))
        else:
            item[key] = clamp(key, value)
        values.append(item[key])
        if key in ("scale", "x", "y") and target.is_layer(item):
            ed.pip.edited(item)
    redraw(ed)
    where = described(ed, found) if len(found) > 1 or "path" in found[0] and "at" not in found[0] else "audio"
    return f"{PROPS[key][3]} = {values[0]:g} on {where}"


def toggle(ed, step):
    key = step.get("prop")
    if key not in TOGGLES:
        raise ValueError(f"I don't know “{key}”")
    on = step.get("on", True) not in (False, "false", "off", 0)
    wanted = str(step.get("target") or "").lower()
    if key == "mute" and wanted in SOUND_WORDS:
        found = sounds_of(ed, wanted)
        ed.remember()
        for s in found:
            if on:
                s["unmuted"], s["vol"] = s["vol"] or s.get("unmuted", 1.0), 0.0
            else:
                s["vol"] = s.pop("unmuted", 1.0)
    else:
        found = [i for i in items(ed, step.get("target") or "all") if target.supports(i, key)]
        if not found:
            raise ValueError(f"there is no video to apply {TOGGLES[key]} to (pictures can't use it)")
        ed.remember()
        for item in found:
            item[key] = on
    redraw(ed)
    return f"{TOGGLES[key]} {'on' if on else 'off'} ({len(found)} item)"


def reset(ed, step):
    what = step.get("what") or "all"
    keys = {"color": GRADE + ("lut", "gradecube", "grade"), "frame": ("x", "y", "scale", "rot", "opacity", "cl", "cr", "ct", "cb", "speed", "keys"),
            "audio": ("vol", "mute", "voice")}
    wanted = keys.get(what, sum(keys.values(), ()) + ("flip", "flipv", "fadein", "fadeout", "chroma", "bgimg", "blurbg"))
    found = items(ed, step.get("target"), what == "color")
    ed.remember()
    for item in found:
        if target.is_layer(item) and "speed" in wanted and "speed" in item:
            target.set_speed(item, 1.0)
        for key in wanted:
            if key in ("lut", "gradecube", "grade"):
                item.pop(key, None)
            elif key == "scale" and target.is_layer(item):
                item[key] = 1.0
            elif key in item:
                item[key] = target.DEFAULTS[key]
    redraw(ed)
    return f"reset {what} to default on {described(ed, found)}"


def sounds_of(ed, word):
    kind = SOUND_WORDS[word]
    found = [s for s in ed.sounds if kind is None or s["kind"] == kind]
    if not found:
        raise ValueError(f"there is no {word} on the timeline")
    return found


def delete(ed, step):
    wanted = str(step.get("target") or "selected").strip().lower()
    if wanted in SOUND_WORDS:
        ed.remember()
        kind = SOUND_WORDS[wanted]
        gone = [s for s in ed.sounds if kind is None or s["kind"] == kind]
        count = len(gone)
        ed.sounds[:] = [s for s in ed.sounds if not any(s is g for g in gone)]
        for key in ("music", "voiceover"):                  # the older single audio tracks
            if (wanted in (key, "sounds")) and getattr(ed, key):
                setattr(ed, key, ""); ed.tracks[key].setSource(ed.tracks[key].source().__class__())
                count += 1
        if not count:
            raise ValueError(f"there is no {wanted} on the timeline")
        ed.keys.clear(); redraw(ed)
        return f"removed {count} {wanted}"
    if wanted in ("captions",):
        found = [l for l in ed.layers if l.get("auto")]
    elif wanted in ("text", "texts", "title"):
        found = [l for l in ed.layers if l["kind"] == "text" and not l.get("auto")] + [c for c in ed.clips if c["text"]]
    else:
        if wanted not in ("selected", "current", "all", "video", "lahat") and not re.fullmatch(r"clip ?\d+", wanted):
            if not any(wanted in names_of(i) or (i.get("kind") == "text" and wanted in i["text"].lower())
                       for i in ed.clips + ed.layers):
                raise ValueError(f"“{step.get('target')}” is not on the timeline")
        found = items(ed, wanted)
    if not found:
        raise ValueError(f"there is no {wanted} to remove")
    label = described(ed, found)
    ed.remember()
    for c in ed.clips:
        if wanted in ("text", "texts", "title"):
            c["text"] = ""
    if wanted not in ("text", "texts", "title"):
        ed.clips[:] = [c for c in ed.clips if not any(c is f for f in found)]
    ed.layers[:] = [l for l in ed.layers if not any(l is f for f in found)]
    project.follow(ed)
    ed.focus = None
    ed.keys.clear()
    ed.current = min(max(ed.current, 0), len(ed.clips) - 1)
    ed.select(ed.current) if ed.clips else ed.refresh()
    redraw(ed)
    return f"removed {label}"


def remove(ed, step):
    what, wanted = str(step.get("what") or "").lower(), step.get("target")
    if what in ("captions", "text", "title"):
        return delete(ed, dict(target="captions" if what == "captions" else "text"))
    if what in ("music", "sfx", "voiceover", "sounds"):
        return delete(ed, dict(target=what))
    if what == "markers":
        if not (ed.markers or ed.scenes):
            raise ValueError("there are no markers")
        ed.remember(); ed.markers.clear(); ed.scenes.clear(); redraw(ed)
        return "removed the markers"
    if what == "silence":
        return remove_silence(ed, step)
    fields = {"transition": dict(trans=""), "background": dict(bgimg="", blurbg=False), "greenscreen": dict(chroma="", bgimg=""),
              "fade": dict(fadein=0.0, fadeout=0.0), "keyframes": dict(keys=[], vkeys=[]),
              "filter": dict(zip(GRADE, (0.0, 1.0, 1.0, 0.0)), lut="", gradecube="", grade=None)}.get(what)
    if fields is None:
        raise ValueError(f"I don't know how to remove “{what}”")
    found = items(ed, wanted or "all")
    had = [i for i in found if any(i.get(k, target.DEFAULTS.get(k, v)) not in (v, (), None, "") for k, v in fields.items())]
    cover = [l for l in ed.layers if l.get("capbg")] if what == "background" else []
    if not had and not cover:
        raise ValueError(f"there is no {what} to remove")
    ed.remember()
    for item in had:
        item.update(fields)
    ed.layers[:] = [l for l in ed.layers if not any(l is c for c in cover)]
    redraw(ed)
    return f"removed {what} from {len(had) + len(cover)} item(s)"


def cut_range(ed, a, b):
    """Take the seconds a..b out of the whole project and close the gap."""
    ed.remember()
    gap = b - a
    if ed.clips:
        at, kept = 0.0, []
        for c in ed.clips:
            n = engine.length(c)
            lo, hi, at = max(a - at, 0.0), min(b - at, n), at + n
            if hi - lo <= .01:
                kept.append(c)
                continue
            if lo > .05:
                kept.append(dict(c, end=c["start"] + lo * c["speed"], fadeout=0.0))
            if n - hi > .05:
                kept.append(engine.copy_clip(c, start=c["start"] + hi * c["speed"], text="", fadein=0.0)
                            if lo > .05 else dict(c, start=c["start"] + hi * c["speed"]))
        ed.clips[:] = kept
        project.follow(ed)
    moved = lambda t: t if t <= a else max(a, t - gap)
    if not ed.clips:                                     # only layers: shorten them the same way
        layers = []
        for l in ed.layers:
            start, end = moved(l["start"]), moved(l["start"] + l["dur"])
            if end - start > .05:
                if l["kind"] == "video" and l["start"] >= a:
                    l["src"] = l.get("src", 0.0) + max(0.0, min(b, l["start"] + l["dur"]) - l["start"])
                l.update(start=start, dur=end - start)
                layers.append(l)
        ed.layers[:] = layers
    total = sum(map(engine.length, ed.clips)) if ed.clips else max((l["start"] + l["dur"] for l in ed.layers), default=0.0)
    sounds = []
    for s in ed.sounds:                                  # audio never runs past the new end
        if not ed.clips:
            start, end = moved(s["at"]), moved(s["at"] + s["dur"])
            if s["at"] >= a:
                s["start"] += max(0.0, min(b, s["at"] + s["dur"]) - s["at"]) * s.get("speed", 1.0)
            s.update(at=start, dur=end - start)
        if total and s["at"] + s["dur"] > total:
            s["dur"] = total - s["at"]
        if s["dur"] > .05:
            sounds.append(s)
    ed.sounds[:] = sounds
    ed.focus = None
    ed.current = min(max(ed.current, 0), len(ed.clips) - 1)
    ed.select(ed.current) if ed.clips else ed.refresh()
    redraw(ed)


def whole_length(ed):
    return max([ed.duration()] + [s["at"] + s["dur"] for s in ed.sounds])


def trim(ed, step):
    total = whole_length(ed)
    if total <= 0:
        raise ValueError("the timeline is empty")
    if step.get("seconds") is not None:                  # keep only this long
        a, b = float(step["seconds"]), total
    elif step.get("cut_start") is not None:
        a, b = 0.0, float(step["cut_start"])
    elif step.get("cut_end") is not None:
        a, b = total - float(step["cut_end"]), total
    else:
        a, b = float(step.get("from") or 0), float(step.get("to") or 0)
    a, b = max(0.0, a), min(total, b)
    if b - a < .05:
        raise ValueError(f"nothing to cut there; the video is {total:.1f}s long")
    if b - a >= total - .05:
        raise ValueError(f"that would remove the whole video; it is only {total:.1f}s long")
    cut_range(ed, a, b)
    return f"cut {b - a:.1f}s ({engine.clock(a)} to {engine.clock(b)}); {whole_length(ed):.1f}s left"


def split(ed, step):
    at = float(step["at"]) if step.get("at") is not None else ed.position()
    passed = 0.0
    for n, c in enumerate(ed.clips):
        long = engine.length(c)
        if passed + .2 < at < passed + long - .2:
            ed.remember()
            cut = c["start"] + (at - passed) * c["speed"]
            ed.clips.insert(n + 1, engine.copy_clip(c, start=cut, text="", fadein=0.0))
            c["end"], c["fadeout"] = cut, 0.0
            redraw(ed)
            return f"split at {engine.clock(at)}"
        passed += long
    raise ValueError("there is no main video clip to split at that time")


def duplicate(ed, step):
    found = items(ed, step.get("target") or "selected")
    ed.remember()
    for item in found:
        if target.is_layer(item):
            ed.layers.append(dict(item, start=item["start"] + item["dur"], auto=False))
        else:
            n = next(i for i, c in enumerate(ed.clips) if c is item)
            ed.clips.insert(n + 1, engine.copy_clip(item, trans=item["trans"]))
    redraw(ed)
    return f"duplicated {described(ed, found)}"


def place(ed, step):
    """When a layer (or clip) starts and how long it stays."""
    found = items(ed, step.get("target") or "selected")
    start, seconds = step.get("start"), step.get("seconds")
    if start is None and seconds is None:
        raise ValueError("a time or length is missing")
    ed.remember()
    for item in found:
        if target.is_layer(item):
            if start is not None:
                item["start"] = max(0.0, float(start))
            if seconds is not None:
                item["dur"] = max(.2, float(seconds))
        elif seconds is not None:
            end = item["start"] + max(.2, float(seconds)) * item["speed"]
            item["end"] = min(item["media"]["dur"], end)
        else:
            raise ValueError("main video clips run back to back; only layers can be moved to another time")
    redraw(ed)
    return f"retimed {described(ed, found)}"


def title(ed, step):
    words = str(step.get("text") or "Title")
    ed.extra.add("text", text=words, start=float(step.get("at") or 0), dur=float(step.get("seconds") or 4),
                 font="Arial", color="#ffffff", outline="#17120c", bg="#66000000")
    redraw(ed)
    return f"added title “{words}”"


def edit_text(ed, step):
    words = str(step.get("text") or "")
    if not words:
        raise ValueError("what should the new text be?")
    one = target.current(ed)
    found = items(ed, step.get("target")) if step.get("target") else [one] if one else []
    found = [i for i in found if i.get("kind") == "text"] or [i for i in found if target.supports(i, "text") and "path" in i and "kind" not in i]
    if len(found) != 1:
        raise ValueError("click the text you want to change first")
    ed.remember()
    found[0]["text"] = words
    redraw(ed)
    return f"changed the text to “{words}”"


def caption_style(ed, step):
    which = str(step.get("target") or "captions").lower()
    found = [l for l in ed.layers if l["kind"] == "text" and (which != "captions" or l.get("auto"))]
    if which not in ("captions", "text", "texts"):
        found = [l for l in found if which in l["text"].lower()]
    elif which == "captions" and not found:
        found = [l for l in ed.layers if l["kind"] == "text"]
    if which == "selected" and target.current(ed) is not None and target.current(ed).get("kind") == "text":
        found = [target.current(ed)]
    if not found:
        raise ValueError("there are no captions or text yet")
    changes = {k: step[k] for k in ("color", "outline", "bg", "font") if step.get(k) is not None}
    spot = {"top": -780.0, "taas": -780.0, "middle": -420.0, "gitna": -420.0, "bottom": 0.0, "baba": 0.0}.get(step.get("position"))
    if not changes and spot is None and not step.get("size") and step.get("bigger") is None:
        raise ValueError("anong babaguhin: kulay, laki, o posisyon?")
    ed.remember()
    for l in found:
        l.update(changes)
        if "color" in changes and l.get("fx"):
            l["fx"] = dict(l["fx"], color2="")
        if spot is not None:
            l["y"] = spot * ed.canvas[1] / 1080
        if step.get("size"):
            l["scale"] = min(3.0, max(.2, float(step["size"])))
        elif step.get("bigger") is not None:
            l["scale"] = round(min(3.0, max(.2, l["scale"] * (1.25 if step["bigger"] else .8))), 3)
    redraw(ed)
    return f"restyled {len(found)} text/caption"


def captions(ed, step):
    if not ed.clips:
        import hulma_assistant
        layers = [l for l in ed.layers if l["kind"] == "video"]
        if not any(s.get("kind") != "sfx" for s in ed.sounds) and layers:
            raise ValueError("for a video on an upper track: right-click it and choose Auto Caption")
        hulma_assistant.caption_sounds(ed)
    else:
        ed.extra.caption()
    return "making captions (watch the progress bar)"


def fade(ed, step):
    found = items(ed, step.get("target") or "all")
    long = float(step.get("seconds") or .5)
    ed.remember()
    first = [c for c in found if not target.is_layer(c)]
    if first and not step.get("target"):
        first[0]["fadein"], first[-1]["fadeout"] = long, long
    else:
        for item in found:
            item["fadein"] = item["fadeout"] = long
    redraw(ed)
    return f"added a {long:g}s fade"


def transition(ed, step):
    if len(ed.clips) < 2:
        raise ValueError("a transition needs 2 or more clips in the main video")
    name = str(step.get("name") or "Cross-dissolve").lower()
    code = next((c for n, c in TRANSITIONS.items() if name in (n.lower(), c)), None)
    if code is None:
        raise ValueError(f"there is no transition “{step.get('name')}”. Available: {', '.join(TRANSITIONS)}")
    ed.remember()
    for c in ed.clips[1:]:
        c["trans"], c["tdur"] = code, .45
    redraw(ed)
    return f"transition added to {len(ed.clips) - 1} cut(s)"


def background(ed, step):
    import hulma_assistant
    key = library_key(ed, step.get("name"))
    if key is None:
        path = shortcuts.find_file(step.get("name"), shortcuts.PICTURES)
        if not path:
            raise ValueError(f"I can't find “{step.get('name')}” in Media or your folders")
        ed.import_media([path])
        hulma_assistant.set_background(ed, path)
        return f"{os.path.basename(path)} is now the background"
    path = library(ed)[key].media.get("source") or library(ed)[key].media["path"]
    if not path.lower().endswith(engine.IMAGES):
        raise ValueError("only a picture can be the background")
    hulma_assistant.set_background(ed, path)
    return f"{key} is now the background"


def add_media(ed, step):
    key = library_key(ed, step.get("name"))
    if key is None:
        raise ValueError(f"“{step.get('name')}” is not in Media")
    ed.add_again(library(ed)[key])
    redraw(ed)
    return f"put {key} on the timeline"


def music(ed, step):
    import hulma_music
    import hulma_more as more
    wanted = str(step.get("name") or "").lower()
    key = library_key(ed, wanted) if wanted else None
    if key and library(ed)[key].media.get("kind") == "audio":
        ed.add_again(library(ed)[key])
        redraw(ed)
        return f"put {key} on the audio track"
    names = hulma_music.tracks()
    pick = next((n for m, n in names if wanted and wanted in (n.lower(), m.lower())), None if wanted else names[0][1])
    if pick is None:
        raise ValueError(f"no music called “{wanted}” in Media or built in")
    path = hulma_music.path(pick)
    ed.remember()
    long = whole_length(ed) or more.file_length(path)
    ed.sounds.append(more.sound("music", path, 0.0, long))
    redraw(ed)
    return f"added built-in music {hulma_music.label(pick)}"


def aspect(ed, step):
    ratio = str(step.get("ratio") or "16:9")
    index = {"16:9": 0, "9:16": 1, "1:1": 2, "4:5": 3}.get(ratio)
    if index is None or index >= ed.aspect.count():
        raise ValueError(f"there is no {ratio} size")
    ed.aspect.setCurrentIndex(index)
    return f"{ratio} is now the project size"


def remove_silence(ed, step):
    if not ed.clips:
        raise ValueError("removing silence needs a video on the main track (V1)")
    plan = engine.plan_auto_edit(ed.clips, ed.style_box.currentText(), target=0)
    ed.run_plan([s for s in plan if s[0] in ("scan", "remove") or (s[0] == "split" and not s[1].get("carry"))])
    ed.director.finish_now()
    return "removing the silent parts"


def auto_edit(ed, step):
    if not ed.clips:
        raise ValueError("auto edit needs a video on the main track (V1)")
    if step.get("action") == "highlights":
        ed.auto_edit("Highlights", int(step.get("seconds") or 30))
    else:
        ed.auto_edit()
    return "started auto edit"


def clip_tool(ed, step):
    """Freeze frame and reverse work on a clip or video layer; the other two on a main-video clip."""
    action = step["action"]
    if action in ("freeze", "reverse"):
        found = items(ed, step.get("target") or "selected")
        item = next((i for i in found if not target.is_layer(i) or i["kind"] == "video"), None)
        if item is None:
            raise ValueError("this needs a video; a picture is selected")
        if target.is_layer(item):
            target.focus(ed, item)
            if action == "freeze" and not 0 <= ed.position() - item["start"] <= item["dur"]:
                raise ValueError("put the playhead inside the video layer")
        else:
            ed.focus = None
            ed.select(next(i for i, c in enumerate(ed.clips) if c is item))
        ed.fx.freeze() if action == "freeze" else ed.fx.reverse()
        return "added a 3s freeze frame" if action == "freeze" else "reversing (watch the progress bar)"
    if step.get("target"):
        found = items(ed, step["target"])
        n = next((i for i, c in enumerate(ed.clips) if c is found[0]), None)
        if n is not None:
            ed.select(n)
    ed.focus = None
    if not ed.clip():
        raise ValueError("this needs a clip in the main video (V1)")
    if action == "speed_ramp":
        import hulma_adv
        wanted = str(step.get("name") or "slow").lower()
        name = next((n for n in hulma_adv.RAMPS if wanted in n.lower()), None)
        if name is None:
            raise ValueError(f"speed ramps: {', '.join(hulma_adv.RAMPS)}")
        ed.adv.ramp(name)
        return f"speed ramp: {name}"
    import importlib.util
    if any(importlib.util.find_spec(m) is None for m in ("rembg", "onnxruntime", "cv2")):
        raise ValueError("first run: pip install rembg onnxruntime opencv-python-headless")
    picture = ""
    if step.get("name"):
        picture = picture_path(ed, step["name"])
    ed.adv.cutout(picture)
    return "removing the background (watch the progress bar)"


def marker(ed, step):
    at = float(step["at"]) if step.get("at") is not None else ed.position()
    ed.remember()
    ed.markers[:] = sorted(set(ed.markers) | {at})
    redraw(ed)
    return f"marker at {engine.clock(at)}"


def history(ed, step):
    back = step["action"] == "undo"
    if not (ed.undo_stack if back else ed.redo_stack):
        raise ValueError("nothing to " + ("undo" if back else "redo"))
    ed.undo() if back else ed.redo()
    return "undone" if back else "redone"


def plain(text):
    return " ".join(re.sub(r"[^\w\s]", " ", text.replace("&&", "&")).lower().split())


def buttons(ed):
    """Label -> every button in the editor, so the chat can press anything that can be clicked."""
    found, chat = {}, getattr(ed, "chat", None)
    for b in ed.findChildren(QAbstractButton):
        if chat and chat.box.isAncestorOf(b):
            continue
        name = getattr(b, "name", "") or b.text()
        if len(plain(str(name))) <= 2:
            name = re.split(r"[:(.]", b.toolTip())[0]
        if len(plain(str(name))) > 2:
            found.setdefault(plain(str(name)), b)
    return found


class Choice:
    """A tab or menu item, pressed the same way as a button."""
    def __init__(self, name, click, enabled=True):
        self.name, self.click, self.enabled = name, click, enabled

    def isEnabled(self):
        return self.enabled

    def text(self):
        return self.name


def choices(ed):
    """Everything that can be opened or picked: buttons, cards, tabs and menu items."""
    found = buttons(ed)
    for tabs in ed.findChildren(QTabWidget):
        for i in range(tabs.count()):
            found.setdefault(plain(tabs.tabText(i)), Choice(tabs.tabText(i), lambda t=tabs, i=i: t.setCurrentIndex(i),
                                                           tabs.isTabEnabled(i)))
    for action in ed.findChildren(QAction):
        if len(plain(action.text())) > 2:
            found.setdefault(plain(action.text()), Choice(action.text(), action.trigger, action.isEnabled()))
    return found


OPEN = r"(?:buksan|open|pindutin|i-?click|click|press|show|ipakita|pakita|pumunta sa|punta sa|apply|gamitin|ilapat)"
FILLER = r"^(?:(?:mo|ang|ung|yung|the|nga|sa) )+|(?: (?:tab|window|panel|page|button|effect|transition|filter|nga|po))+$"


def open_named(ed, text):
    """"buksan ang color tab", "apply wipe up": only when the whole name matches something on screen."""
    asked = re.match(rf"(?:paki )?{OPEN} (.+)", plain(text))
    if not asked:
        return None
    found = choices(ed)
    name = re.sub(r"^(?:(?:mo|ang|ung|yung|the|nga|sa) )+", "", asked[1])
    for wanted in (name, re.sub(FILLER, "", name)):
        if wanted in found:
            return [dict(action="press", name=wanted)]
    return None


def press(ed, step):
    wanted = plain(str(step.get("name") or ""))
    found = choices(ed)
    b = found.get(wanted) or next((b for n, b in found.items() if wanted and re.search(rf"\b{re.escape(wanted)}\b", n)), None)
    if b is None:
        raise ValueError(f"there is no button called “{step.get('name')}”")
    if not b.isEnabled():
        raise ValueError(f"“{step.get('name')}” is disabled right now")
    b.click()
    label = str(getattr(b, "name", "") or b.text()).split("\n")[-1].replace("&&", "&")
    return f"opened “{label}”"


def videos_folder():
    home = os.path.expanduser("~")
    folder = next((p for p in (os.path.join(home, "Videos"), os.path.join(home, "Movies")) if os.path.isdir(p)), home)
    return folder


def new_path(folder, name, ext):
    """A file that does not exist yet, so nothing is ever overwritten."""
    stem = re.sub(r'[<>:"/\\|?*]+', " ", str(name)).strip() or "Hulma video"
    if stem.lower().endswith(ext):
        stem = stem[:-len(ext)]
    path, n = os.path.join(folder, stem + ext), 2
    while os.path.exists(path):
        path, n = os.path.join(folder, f"{stem} {n}{ext}"), n + 1
    return path


def export(ed, step):
    if ed.rendering:
        raise ValueError("an export is still running")
    if not (ed.clips or ed.layers):
        raise ValueError("the timeline is empty")
    height = int(step.get("resolution") or 1080)
    if height not in (720, 1080, 2160):
        raise ValueError("720, 1080 o 2160 are the only resolutions")
    kind = "." + str(step.get("format") or "mp4").lower().lstrip(".")
    if kind not in (".mp4", ".mp3", ".gif"):
        raise ValueError("only mp4, mp3 or gif")
    out = new_path(videos_folder(), step.get("name") or ed.name_box.text() or "Hulma video", kind)
    project.export(ed, out, ed.text_picture, dict(height=height, crf=18, fps=int(step.get("fps") or 30), gpu=False))
    return f"exporting to {out}"


def save(ed, step):
    if step.get("name") or not ed.project_path:
        ed.project_path = new_path(videos_folder(), step.get("name") or ed.name_box.text() or "Hulma project", ".hulma")
    if not project.save(ed):
        raise ValueError("it was not saved")
    return f"saved to {ed.project_path}"


def picture_path(ed, name):
    key = library_key(ed, name)
    path = key and (library(ed)[key].media.get("source") or library(ed)[key].media["path"])
    if not path or not path.lower().endswith(engine.IMAGES):
        raise ValueError(f"no picture called “{name}” in Media")
    return path


def color_of(value, usual):
    value = str(value or usual).lower()
    value = COLORS.get(value, value)
    if not re.fullmatch(r"#[0-9a-f]{6}", value):
        raise ValueError(f"I don't know the color “{value}”")
    return value


def title_card(ed, step):
    intro = step["action"] == "intro"
    theme = next((n for n in hulma_style.THEMES if str(step.get("theme") or "Simple").lower() in n.lower()), "Simple")
    words = str(step.get("text") or ("Welcome" if intro else "Thanks for watching!"))
    ed.style_tools.title_card(theme, intro, words)
    redraw(ed)
    return f"{step['action']} added “{words}”"


def sticker(ed, step):
    wanted = plain(str(step.get("name") or "arrow"))
    aliases = {"bilog": "circle", "linya": "linya", "box": "kahon", "heart": "❤️", "puso": "❤️", "star": "⭐",
               "bituin": "⭐", "fire": "🔥", "apoy": "🔥", "like": "👍", "check": "✅", "arrow": "arrow"}
    wanted = aliases.get(wanted, wanted or str(step.get("name")))
    name = next((n for n in hulma_style.SHAPES if wanted in n.lower()), None)
    if name is None:
        raise ValueError(f"stickers: {', '.join(hulma_style.SHAPES)}")
    ed.extra.add("image", path=hulma_style.shape_file(name, color_of(step.get("color"), "#f2a93b")), scale=.18)
    redraw(ed)
    return f"added sticker {name}"


def text_preset(ed, step):
    wanted = str(step.get("name") or "").lower()
    name = next((n for n in hulma_style.TEXTS if wanted and wanted in n.lower()), None)
    if name is None:
        raise ValueError(f"text presets: {', '.join(hulma_style.TEXTS)}")
    ed.style_tools.text(name)
    if step.get("text"):
        ed.extra.current()["text"] = str(step["text"])
    redraw(ed)
    return f"{name} text added"


def greenscreen(ed, step):
    color = color_of(step.get("color"), "#00ff00")
    found = [i for i in items(ed, step.get("target") or "selected") if target.supports(i, "chroma")]
    if not found:
        raise ValueError("select a video or picture")
    ed.remember()
    for item in found:
        item["chroma"] = color
    redraw(ed)
    return f"removed {color} from {described(ed, found)}"


def duck(ed, step):
    value = min(100, max(0, int(step.get("percent", 75))))
    ed.style_tools.duck.setValue(value)
    ed.duck = value / 100
    return f"music drops {value}% while someone is talking"


def beats(ed, step):
    if not any(s["kind"] == "music" for s in ed.sounds):
        raise ValueError("add some music first")
    before = len(ed.markers)
    ed.style_tools.beats(int(step.get("every") or 4))
    return f"{len(ed.markers) - before} beat marker"


def split_markers(ed, step):
    if not (ed.clips and ed.markers):
        raise ValueError("this needs a main video and a marker")
    before = len(ed.clips)
    ed.style_tools.split()
    return f"{len(ed.clips) - before} cut(s) at the markers"


def thumbnail(ed, step):
    from hulma_editor import Stage
    if not (ed.clips or ed.layers):
        raise ValueError("the timeline is empty")
    out = new_path(videos_folder(), step.get("name") or "thumbnail", ".jpg")
    stage = Stage(ed); stage.resize(*ed.canvas)
    stage.frame = ed.stage.frame
    saved = stage.grab().save(out)
    stage.deleteLater()
    if not saved:
        raise ValueError("the thumbnail was not saved")
    return f"thumbnail saved to {out}"


def import_file(ed, step):
    path = os.path.expanduser(str(step.get("path") or "").strip().strip('"'))
    if not os.path.isfile(path):
        path = shortcuts.find_file(path, shortcuts.MEDIA) or path
    if not os.path.isfile(path):
        raise ValueError(f"there is no file “{path}”")
    ed.import_media([path])
    return f"importing {os.path.basename(path)}"


ACTIONS = {"look": look, "adjust": adjust, "toggle": toggle, "reset": reset, "delete": delete, "remove": remove,
           "trim": trim, "split": split, "duplicate": duplicate, "place": place, "title": title, "edit_text": edit_text,
           "caption_style": caption_style, "captions": captions, "fade": fade, "transition": transition,
           "background": background, "add_media": add_media, "music": music, "aspect": aspect,
           "remove_silence": remove_silence, "auto_edit": auto_edit, "highlights": auto_edit, "freeze": clip_tool,
           "reverse": clip_tool, "speed_ramp": clip_tool, "remove_video_background": clip_tool, "marker": marker,
           "undo": history, "redo": history, "press": press, "export": export, "save": save,
           "intro": title_card, "outro": title_card, "sticker": sticker, "text_preset": text_preset,
           "greenscreen": greenscreen, "duck": duck, "beats": beats, "split_markers": split_markers,
           "thumbnail": thumbnail, "import": import_file}


def globe(ed, step):
    """One round part of a picture clip moves like a ball."""
    import hulma_globe
    found = items(ed, step.get("target") or "selected")
    clip = next((i for i in found if not target.is_layer(i)), None)
    if clip is None:
        raise ValueError("Globe needs a picture clip on the main video track (V1)")
    hulma_globe.ask(ed, clip, step.get("name") if step.get("name") in dict((k, t) for t, k in hulma_globe.MODES) else
                    hulma_globe.named(str(step.get("name") or "")) or "rock")
    return "making the 3D animation (watch the progress bar)"


ACTIONS["globe"] = globe


def run(ed, step):
    """Do one step and say what changed. Raises when nothing could be done."""
    action = step.get("action")
    step = dict(step)
    if action == "clean_voice":
        step.update(action="toggle", prop="voice")
    elif action == "stabilize":
        step.update(action="toggle", prop="stab")
    if step["action"] not in ACTIONS:
        raise ValueError(f"I don't know “{action}”")
    return ACTIONS[step["action"]](ed, step)


# ---------------------------------------------------------------- reading plain commands
REMOVE = r"\b(i-?)?(tanggal\w*|tanggl\w*|alis\w*|burahin|bura|delete|remove|burah\w*)\b"
LESS = r"\b(bawas\w*|babaan|hinaan|hinain|liitan|paliitin|decrease|lower|less|reduce)\b"
MORE = r"\b(dagdag\w*|taasan|itaas|lakasan|lakihan|palakihin|increase|more|raise)\b"
COLORS = {"puti": "#ffffff", "white": "#ffffff", "itim": "#111111", "black": "#111111", "pula": "#e5484d",
          "red": "#e5484d", "dilaw": "#f2d03b", "yellow": "#f2d03b", "asul": "#3b82f6", "blue": "#3b82f6",
          "berde": "#22c55e", "green": "#22c55e", "pink": "#ec4899", "orange": "#f2a93b"}
PROP_WORDS = (("bright", r"brightness|liwanag|exposure"), ("contrast", r"contrast"), ("sat", r"saturation|kulay|color"),
              ("warmth", r"warmth|init"), ("vol", r"volume|lakas|tunog|sound|audio|boses"),
              ("scale", r"zoom|laki|size"), ("opacity", r"opacity"), ("rot", r"rotation|ikot"),
              ("speed", r"speed|bilis"))
DIRECT = ((r"\b(paliwanag\w*|liwanagan|brighter)\b", "bright", False), (r"\b(padilim\w*|dilim\w*|darker)\b", "bright", True),
          (r"\b(lakasan|louder)\b", "vol", False), (r"\b(hinaan|hinain|quieter)\b", "vol", True),
          (r"\b(lakihan|palakihin|zoom in|bigger)\b", "scale", False), (r"\b(liitan|paliitin|zoom out|smaller)\b", "scale", True),
          (r"\b(bilisan|pabilisin|faster)\b", "speed", False), (r"\b(bagalan|pabagalin|slower)\b", "speed", True))
TIME = r"(\d+:\d\d(?:\.\d+)?|\d+(?:\.\d+)?)\s*(minutes?|mins?|minuto|seconds?|secs?|segundo|s)?(?![\w.%]|\s*(?:%|percent|porsyento))"


def when(number, unit):
    if ":" in number:
        m, s = number.split(":")
        return int(m) * 60 + float(s)
    return float(number) * (60 if unit and unit.startswith("m") else 1)


def find_names(words, names):
    """The file or layer mentioned, and the words without it."""
    for name in sorted({n.lower() for n in names}, key=len, reverse=True):
        for form in (name, os.path.splitext(name)[0]):
            pattern = rf"(?<![\w.]){re.escape(form)}(?![\w]|\.\w)"
            if len(form) > 1 and not form.isdigit() and re.search(pattern, words):
                return name, re.sub(pattern, " ", words)
    return "", words


def target_word(w):
    found = re.search(r"\bclip ?(?:no\.? ?|#)?(\d+)\b", w)
    if found:
        return f"clip {found[1]}"
    for word, pattern in (("captions", r"captions?|subtitles?"), ("music", r"music|musika|kanta|tugtog|bgm"),
                          ("sfx", r"sound effects?|sfx"), ("voiceover", r"voice ?over"),
                          ("all", r"lahat|buong video|whole video|all"),
                          ("selected", r"selected|napili|naka-?select|ito|nito|yan|yon|'?to")):
        if re.search(rf"(?<![\w-])({pattern})(?![\w-])", w):
            return word
    return ""


def clause(w, name, labels):
    """The steps one part of a sentence asks for; [] when it only names a thing; None when unsure."""
    t = name or target_word(w)
    with_target = lambda **step: dict(step, target=t) if t else step
    color_ = next((v for k, v in COLORS.items() if re.search(rf"\b{k}\b", w)), None)
    card = re.search(r"\b(intro|outro)\b", w)
    if card and not re.search(REMOVE, w):
        return [dict(action=card[1])]
    if re.search(r"\bgreen ?screen\b", w) and not re.search(REMOVE, w.replace("remove green", "green")):
        return [dict(action="greenscreen", color=color_)] if color_ else [dict(action="greenscreen")]
    if re.search(r"\b(sticker|arrow|emoji)\b", w) and not re.search(REMOVE, w):
        kind = re.search(r"\b(puso|heart|star|bituin|fire|apoy|like|check|bilog|circle|box|kahon|linya|arrow)\b", w)
        return [dict(action="sticker", name=kind[1] if kind else "arrow", **(dict(color=color_) if color_ else {}))]
    if re.search(r"\bthumbnail\b", w):
        return [dict(action="thumbnail")]
    if re.search(r"\bbeats?\b", w):
        return [dict(action="beats")]
    if re.search(r"\b(split|hatiin|cut|putulin)\b.*\bmarkers?\b", w):
        return [dict(action="split_markers")]
    if re.search(r"\bspeed ?ramp\b", w):
        return [dict(action="speed_ramp", name="fast" if "fast → slow" in w or "fast to slow" in w else "slow")]
    if re.search(r"\b(tanggal\w*|alis\w*|remove)\b.*\bbackground\b.*\b(tao|person|video|ko)\b", w):
        return [with_target(action="remove_video_background")]
    if re.search(r"\b(music|musika|kanta|tugtog|bgm)\b", w) and re.search(r"\b(lagay\w*|maglagay|lagyan|add|gamit\w*)\b", w):
        mood = name or ""
        return [dict(action="music", name=mood)]
    removing, less, more = re.search(REMOVE, w), re.search(LESS, w), re.search(MORE, w)
    pressed = re.search(r"\b(?:buksan|open|pindutin|i-?click|click|press)\b(?:\s+(?:mo|ang|ung|yung|the|nga))*\s+(.+)", w)
    if pressed:
        label = plain(pressed[1])
        hit = next((n for n in sorted(labels, key=len, reverse=True) if label == n), None) \
            or next((n for n in labels if re.search(rf"\b{re.escape(label)}\b", n)), None)
        return [dict(action="press", name=hit)] if hit else None
    if re.fullmatch(r"\W*(paki )?(undo|i-?undo|ibalik mo( ulit)?|ibalik)( mo| nga)*\W*", w):
        return [dict(action="undo")]
    if re.fullmatch(r"\W*(redo|i-?redo)( mo| nga)*\W*", w):
        return [dict(action="redo")]
    # time: cut seconds out
    times = [when(a, b) for a, b in re.findall(TIME, re.sub(r"\bclip ?\d+|\b\d+:\d+(?=\s*(ratio|aspect))|9:16|16:9|4:5|1:1", " ", w))]
    if times and (removing or less or re.search(r"\b(putul\w*|cut|trim|gupit\w*|paikli\w*|iklian)\b", w)):
        span = re.search(rf"(?:mula|from|sa)\s+{TIME}\s+(?:hanggang|to|-)\s+{TIME}", w)
        if span:
            return [dict(action="trim", **{"from": when(span[1], span[2]), "to": when(span[3], span[4])})]
        if re.search(r"\b(simula|umpisa|unahan|start|beginning|una)\b", w):
            return [dict(action="trim", cut_start=times[0])]
        if re.search(r"\b(dulo|huli|end|hulihan)\b", w):
            return [dict(action="trim", cut_end=times[0])]
        return None
    if times and re.search(r"\bhighlights?\b", w):
        return [dict(action="highlights", seconds=times[0])]
    if re.search(r"\b(silence|tahimik|patlang|dead air)\b", w):
        return [dict(action="remove_silence")]
    color = next((v for k, v in COLORS.items() if re.search(rf"\b{k}\b", w)), None)
    if not removing and t == "captions" or re.search(r"\b(text|title)\b", w) and not removing and (color or less or more):
        style = {}
        if color:
            style["color"] = color
        if re.search(r"\b(lakihan|palakihin|malaki|bigger)\b", w):
            style["bigger"] = True
        if re.search(r"\b(liitan|paliitin|maliit|smaller)\b", w):
            style["bigger"] = False
        place_ = re.search(r"\b(top|taas|middle|gitna|bottom|baba)\b", w)
        if place_:
            style["position"] = place_[1]
        if style:
            return [dict(action="caption_style", target="captions" if t == "captions" else "text", **style)]
        if re.search(r"\b(lagyan|add|gawa\w*|gumawa|lagay\w*|maglagay|auto)\b", w) or w.strip() in ("captions", "caption", "subtitle"):
            return [dict(action="captions")]
        return None
    if removing:
        steps = [dict(action="remove", what=what) for what, pattern in
                 (("captions", r"captions?|subtitles?"), ("music", r"music|musika|kanta|tugtog|bgm"),
                  ("sfx", r"sound effects?|sfx"), ("voiceover", r"voice ?over"), ("title", r"title|text|pamagat"),
                  ("transition", r"transitions?"), ("background", r"background|bg|backdrop"),
                  ("greenscreen", r"green ?screen"), ("fade", r"fades?"), ("markers", r"markers?"),
                  ("keyframes", r"keyframes?"), ("filter", r"filters?|color|kulay|effects?"))
                 if re.search(rf"(?<![\w-])({pattern.replace('effects?', 'effects?(?<!sound effects)(?<!sound effect)')})(?![\w-])", w)]
        if steps:
            if (name or re.match(r"clip", t)) and len(steps) == 1 and steps[0]["what"] in ("transition", "background", "greenscreen", "fade", "keyframes", "filter"):
                steps[0]["target"] = t
            return steps
        if t:
            return [dict(action="delete", target=t)]
        if re.search(r"\b(clip|picture|video|layer|litrato)\b", w):
            return [dict(action="delete", target="selected")]
        return None
    look_name = next((n for n in sorted(LOOKS, key=len, reverse=True)
                      if n != "Orihinal" and re.search(rf"\b{re.escape(n.lower())}\b", w)), None)
    if look_name:
        return [with_target(action="look", name=look_name)]
    for pattern, prop, down in DIRECT:
        if re.search(pattern, w):
            return [amount(w, with_target(action="adjust", prop=prop, down=down))]
    if less or more:
        prop = next((p for p, pattern in PROP_WORDS if re.search(rf"\b({pattern})\b", w)), None)
        if prop is None and t in ("music", "sfx", "voiceover"):
            prop = "vol"
        return [amount(w, with_target(action="adjust", prop=prop, down=bool(less)))] if prop else None
    exact = re.search(r"\b(volume|brightness|contrast|saturation|warmth|opacity|zoom|rotation|speed)\b\D{0,15}?(-?\d+(?:\.\d+)?)\s*(%|x)?", w)
    if exact:
        prop = {"volume": "vol", "brightness": "bright", "saturation": "sat", "zoom": "scale", "rotation": "rot"}.get(exact[1], exact[1])
        value = float(exact[2]) / (100 if exact[3] == "%" else 1)
        return [with_target(action="adjust", prop=prop, to=value)]
    if re.search(r"\bunmute\b|\b(ibalik|lagyan) .*tunog", w):
        return [with_target(action="toggle", prop="mute", on=False)]
    if re.search(r"\b(i-?mute|mute|walang (tunog|sound))\b", w):
        return [with_target(action="toggle", prop="mute", on=True)]
    for prop, pattern in (("flip", r"mirror|i-?flip|flip|baligtarin"), ("blurbg", r"blur(red)?( ng| na| the)? (background|bg)"),
                          ("stab", r"stabili[sz]e|i-?stabili[sz]e|alog"), ("voice", r"(clean|linis\w*|ayusin)( ang| ung| yung| the)? (voice|boses|audio)")):
        if re.search(rf"\b({pattern})\b", w):
            return [with_target(action="toggle", prop=prop, on=not re.search(r"\b(off|patayin)\b", w))]
    if re.search(r"\b(vertical|tiktok|reels|9:16)", w):
        return [dict(action="aspect", ratio="9:16")]
    if re.search(r"\blandscape\b|16:9", w):
        return [dict(action="aspect", ratio="16:9")]
    if re.search(r"\b(square|1:1)\b", w):
        return [dict(action="aspect", ratio="1:1")]
    if name and re.search(r"\b(background|bg|backdrop)\b", w):
        return [dict(action="background", name=name)]
    if re.search(r"\bfade", w):
        return [with_target(action="fade")]
    if re.search(r"\btransitions?\b", w):
        kind = next((n for n in TRANSITIONS if n.lower() in w), "Cross-dissolve")
        return [dict(action="transition", name=kind)]
    if re.search(r"\bfreeze\b", w):
        return [with_target(action="freeze")]
    if re.search(r"\b(reverse|i-?reverse|pabaliktad)\b", w):
        return [with_target(action="reverse")]
    if re.search(r"\b(duplicate|i-?duplicate|kopyahin|doblehin)\b", w):
        return [with_target(action="duplicate")]
    if re.search(r"\b(split|hatiin|i-?cut|cut)\b", w):
        return [dict(action="split", at=times[0]) if times else dict(action="split")]
    if re.search(r"\b(auto|pro).?edit\b", w):
        return [dict(action="auto_edit")]
    if re.search(r"\b(i-?export|export)\b", w):
        step = dict(action="export")
        size = re.search(r"\b(720|1080|2160|4k)p?\b", w)
        if size:
            step["resolution"] = 2160 if size[1] == "4k" else int(size[1])
        kind = re.search(r"\b(mp3|gif|mp4)\b", w)
        if kind:
            step["format"] = kind[1]
        return [step]
    if re.search(r"\b(i-?save|save)\b", w):
        return [dict(action="save")]
    if name and re.search(r"\b(ilagay|lagay|add|insert|isingit|idagdag)\b", w):
        return [dict(action="add_media", name=name)]
    rest = re.sub(r"\b(ung|yung|ang|na|ng|mga|picture|litrato|video|image|file|clip|ito|to|yan|sa|the|this|please|paki|naman|nga|mo|po|lang)\b|[\W\d]", "", w)
    return [] if t and (not rest or name and re.fullmatch(r"(yung|ung)?", rest)) else None


def amount(w, step):
    found = re.search(r"(\d+(?:\.\d+)?)\s*(%|percent|porsyento)", w)
    if found:
        step["percent"] = float(found[1]) * (-1 if step.get("down") else 1)
    return step


ACTIONS.update(hulma_chatmore.ACTIONS)
ACTIONS.update(shortcuts.ACTIONS)


def read(ed, text):
    """Steps for a plain command; a message that is exactly a button's name presses it."""
    steps = read_words(ed, text)
    if steps:
        return steps
    wanted = plain(text)
    if len(wanted) > 2 and wanted in buttons(ed):
        return [dict(action="press", name=wanted)]
    return None


def read_words(ed, text):
    """Steps for a plain command, or None when it needs the AI model to be understood."""
    w = " ".join(text.strip().lower().split())
    if not w or re.search(r"\b(paa?no|how|bakit|why|wag|huwag|don'?t|kung|kapag|pero|except|maliban)\b|\?$", w):
        return None
    raw = text.strip()
    fresh_looks()
    quick = shortcuts.read(ed, text)
    if quick:
        return quick
    more = hulma_chatmore.read(ed, text)
    if more:
        return more
    named_choice = open_named(ed, text)
    if named_choice:
        return named_choice
    imported = re.match(r"(?:i-?)?import\s+(.+)$", raw, re.I)
    if imported:
        return [dict(action="import", path=imported[1])]
    card = re.match(r"(?:maglagay ng |lagyan ng |add )?(intro|outro)\b\s*(?:na|:)?\s*[\"“](.+?)[\"”]$", raw, re.I)
    if card:
        return [dict(action=card[1].lower(), text=card[2])]
    named = re.match(r"(?:i-?)?(save|export)\b.*?\b(?:as|bilang|pangalan(?:g)?|named?)\s+[\"“]?(.+?)[\"”]?$", raw, re.I)
    if named:
        return [dict(action=named[1].lower(), name=named[2])]
    titled = re.match(r"(?:add |lagyan ng |maglagay ng |lagay mo (?:ang )?)?(?:title|pamagat)\s*[:\"“]\s*(.+?)[\"”]?$", text.strip(), re.I)
    if titled:
        return [dict(action="title", text=titled[1].strip())]
    changed = re.match(r"(?:palitan|change|edit)\b.*?\btext\b.*?(?:ng|to|into|na)\s*[:\"“]\s*(.+?)[\"”]?$", text.strip(), re.I)
    if changed:
        return [dict(action="edit_text", text=changed[1].strip())]
    names = [n for i in ed.clips + ed.layers for n in names_of(i)[:1]] + list(library(ed))
    labels = list(buttons(ed))
    if plain(w) in labels and " " in plain(w):
        return [dict(action="press", name=plain(w))]
    steps, context = [], ""
    for part in re.split(r"[,;]|\.\s+|\btapos\b|\bpagkatapos\b|\bthen\b|\bat saka\b|\bsaka\b|\band\b|\bat\b(?=\s+(?!\d))", w):
        if not part.strip():
            continue
        name, rest = find_names(part, names)
        found = clause(rest, name, labels)
        if found is None:
            return None
        if not found:                                # "yung t19, ..." names what the next part is about
            context = name or target_word(rest)
            continue
        for step in found:
            if context and not step.get("target") and step["action"] in (
                    "look", "adjust", "toggle", "reset", "delete", "fade", "duplicate", "freeze", "reverse"):
                step["target"] = context
        steps += found
    return steps or None


def describe(step):
    """One line of a plan, in words."""
    extra = ", ".join(f"{k}: {v}" for k, v in step.items() if k != "action" and v not in (None, ""))
    return step.get("action", "?").replace("_", " ") + (f" ({extra})" if extra else "")


def state(ed):
    """What is on the timeline, for the AI model."""
    lines = [f"clip {n + 1}: {c['media']['name']} {engine.length(c):.1f}s" for n, c in enumerate(ed.clips[:30])]
    lines += [f"layer: {os.path.basename(l['path'])} ({l['kind']}) {l['start']:.1f}s-{l['start'] + l['dur']:.1f}s"
              for l in ed.layers if l["kind"] in target.VISUAL]
    lines += [f"captions: {sum(bool(l.get('auto')) for l in ed.layers)}",
              f"audio: {', '.join(s['kind'] for s in ed.sounds) or 'none'}",
              f"media bin: {', '.join(library(ed)) or 'empty'}",
              f"selected: {target.name(ed, target.current(ed)) or 'nothing'}",
              f"total length: {whole_length(ed):.1f}s"]
    return "\n".join(lines)
