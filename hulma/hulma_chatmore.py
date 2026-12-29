"""Chat commands for Media, elements, sounds, effects, filters, text, mosaic and PiP."""
import math
import os
import re
from types import SimpleNamespace

import hulma_fx
import hulma_music
import hulma_sfx
import hulma_studio
import hulma_style
import hulma_text

ADD = r"\b(add|apply|put|use|insert|lagay|ilagay|lagyan|maglagay|idagdag|dagdagan|gamitin)\b"
NOPE = r"\b(how|why|paa?no|bakit|don'?t|wag|huwag)\b|\?$"


def find(text, names):
    """The longest catalog name written as whole words in the text."""
    for name in sorted(names, key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(name.lower().replace('&&', '&'))}(?!\w)", text):
            return name
    return None


def media(ed):
    return {ed.library.item(i).media["name"]: ed.library.item(i) for i in range(ed.library.count())}


def pick_media(ed, w):
    found = media(ed)
    short = {os.path.splitext(n)[0]: n for n in found}
    name = find(w, found) or short.get(find(w, short))
    if not name and len(found) == 1:
        name = next(iter(found))
    return name


HUES = {"red": 0, "orange": 30, "warm": 30, "yellow": 60, "green": 120, "teal": 180, "cyan": 180,
        "blue": 240, "cool": 220, "purple": 270, "pink": 330}
SHAPES = {"brighten": [0, .34, .62, .82, 1], "darken": [0, .17, .38, .66, 1],
          "contrast": [0, .17, .5, .83, 1], "fade": [.12, .3, .5, .7, .9]}
CHANNELS = ("red", "green", "blue")


def combo_item(ed, w):
    """(box, row) of the dropdown choice named in the text."""
    from PySide6.QtWidgets import QComboBox
    found = {}
    for box in ed.findChildren(QComboBox):
        for row in range(box.count()):
            if len(box.itemText(row)) > 2:
                found.setdefault(box.itemText(row).lower(), (box, row))
    name = find(w, found)
    return (name, found[name]) if name else ("", None)


def advanced(ed, w):
    if re.search(r"\b(reset|remove|clear|alisin)\b.*\b(curve|color wheels?|wheels?)\b", w):
        return dict(action="grade_reset")
    if re.search(r"\b(motion track\w*|track (the )?(blur|face|plate))\b", w):
        return dict(action="track_blur")
    if "speed ramp" in w:
        import hulma_adv
        name = find(w, hulma_adv.RAMPS)
        if name:
            return dict(action="ramp", name=name)
    if "curve" in w:
        shape = next((s for s in SHAPES if s in w), None)
        if shape:
            return dict(action="curve", name=shape, channel=next((c for c in CHANNELS if c in w), "all"))
    part = re.search(r"\b(shadows?|midtones?|highlights?)\b", w)
    hue = find(w, HUES)
    if part and hue:
        return dict(action="wheel", part=part[1].rstrip("s"), name=hue)
    if re.search(r"^(set|choose|switch|piliin)\b", w):
        name, at = combo_item(ed, w)
        if at:
            return dict(action="choose", name=name)
    return None


def one(ed, w):
    found = advanced(ed, w)
    if found:
        return found
    if re.search(r"\b(remove|delete|tanggal\w*|alisin)\b", w) and re.search(r"\b(media|import\w*)\b", w):
        return dict(action="remove_media", name=pick_media(ed, w) or "")
    bare = re.search(r" (effect|motion|filter|backdrop|overlay)$", w)      # "zoom in effect"
    if not re.search(ADD, w) and not bare:
        return None
    if re.search(r"\b(pip|picture in picture)\b", w):
        return dict(action="pip", name=pick_media(ed, w) or "")
    hidden = re.search(r"\b(mosaic|blur)\b", w)
    if hidden and not re.search(r"background|filter|transition", w):
        return dict(action="mosaic", name=hidden[1].title())
    elements = {n: group for group, looks in hulma_studio.LOOKS.items() for n, _ in looks}
    if re.search(r"\b(backdrop|overlay|element)s?\b", w):
        return dict(action="element", name=find(w, elements) or "")
    if re.search(r"\b(sound effect|sfx|sound)\b", w):
        return dict(action="sfx", name=find(w, [n for g in hulma_sfx.SOUNDS.values() for n in g]) or "")
    if re.search(r"\b(music|song)\b", w):
        labels = {hulma_music.label(n).lower(): n for _, n in hulma_music.tracks()}
        labels.update({v.lower(): k for k, v in hulma_music.MOOD_LABEL.items()})
        name = find(w, labels)
        return dict(action="music", name=labels[name]) if name else None
    if re.search(r"\b(effect|motion)\b", w):
        colour = find(w, hulma_fx.EFFECTS)
        if colour:
            return dict(action="color_effect", name=colour)
        move = find(w, ed.fx.moves)
        return dict(action="motion", name=move) if move else None
    if re.search(r"\bfilter\b", w):
        name = find(w, hulma_style.LOOKS)
        return dict(action="look", name=name) if name else None
    if re.search(r"\b(text|title|design)\b", w):
        name = find(w, [d["name"] for g in hulma_text.CATEGORIES.values() for d in g])
        return dict(action="design", name=name) if name else None
    return None


def read(ed, text):
    w = " ".join(text.strip().lower().split())
    if not w or re.search(NOPE, w) or re.search(r"[\"“:]", w):
        return None
    steps = [one(ed, part) for part in re.split(r"[,;]|\btapos\b|\bthen\b|\band\b(?= +(?:add|apply|put|remove))", w) if part.strip()]
    return steps if steps and all(steps) else None


# ------------------------------------------------------------------ the actions
def need_clip(ed):
    if not ed.clips:
        raise ValueError("import a video first")


def known(step, names, what):
    name = next((n for n in names if n.lower() == str(step.get("name", "")).lower()), None)
    if name is None:
        some = ", ".join(list(names)[:8])
        raise ValueError(f"no {what} called “{step.get('name', '')}”. Examples: {some}")
    return name


def remove_media(ed, step):
    name = known(step, media(ed), "Media file (say its name)")
    for row in range(ed.library.count()):
        if ed.library.item(row).media["name"] == name:
            ed.library.takeItem(row)
            break
    return f"removed {name} from Media (the timeline was not changed)"


def element(ed, step):
    need_clip(ed)
    looks = {n: (group, n, draw) for group, items in hulma_studio.LOOKS.items() for n, draw in items}
    name = known(step, looks, "backdrop or overlay")
    ed.studio.use(SimpleNamespace(look=looks[name]), ed.position())
    return f"added the {name} element"


def sfx(ed, step):
    need_clip(ed)
    name = known(step, [n for g in hulma_sfx.SOUNDS.values() for n in g], "sound effect")
    ed.add_sfx(name)
    return f"added the {name} sound effect"


def color_effect(ed, step):
    need_clip(ed)
    name = known(step, hulma_fx.EFFECTS, "colour effect")
    ed.fx.put(lut=hulma_fx.lut(name))
    return f"applied the {name} effect"


def motion(ed, step):
    need_clip(ed)
    name = known(step, ed.fx.moves, "camera motion")
    ed.fx.move_camera(ed.fx.moves[name])
    return f"applied {name}"


def design(ed, step):
    need_clip(ed)
    designs = {d["name"]: d for g in hulma_text.CATEGORIES.values() for d in g}
    name = known(step, designs, "text design")
    ed.studio.text_panel.add(designs[name], ed.position())
    return f"added the {name} text"


def mosaic(ed, step):
    need_clip(ed)
    style = "Blur" if str(step.get("name", "")).lower() == "blur" else "Mosaic"
    ed.extra.add("blur", text=style, scale=.15, ratio=1.0)
    return f"added {style}. Drag it over the face or plate"


def pip(ed, step):
    need_clip(ed)
    name = known(step, media(ed), "Media file (say its name)")
    item = media(ed)[name].media
    path = item.get("source", item["path"])
    still = "source" in item or path.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp"))
    W, H = ed.canvas
    ed.extra.add("image" if still else "video", path=path, dur=4.0 if still else item["dur"],
                 scale=.35, x=W * .28, y=-H * .26)
    ed.lanes.fit(); ed.timeline.update()
    return f"added {name} as picture-in-picture"


def grade_reset(ed, step):
    need_clip(ed)
    ed.adv.reset()
    return "reset the curve and color wheels"


def grade(ed, curve=None, wheel=None):
    """Change the curve or one wheel of the current clip, keeping the rest."""
    need_clip(ed)
    ed.adv.shown = None
    ed.adv.tick()                                   # load what the clip already has
    if curve:
        ed.adv.curve.all[curve[0]] = list(curve[1])
        ed.adv.curve.update()
    if wheel:
        ed.adv.wheels[wheel[0]].value = wheel[1]
        ed.adv.wheels[wheel[0]].update()
    ed.adv.grade()


def curve(ed, step):
    shape = known(step, SHAPES, "curve (brighten, darken, contrast, fade)")
    channel = str(step.get("channel", "all")).lower()
    grade(ed, curve=(CHANNELS.index(channel) + 1 if channel in CHANNELS else 0, SHAPES[shape]))
    return f"applied the {shape} curve ({channel})"


def wheel(ed, step):
    hue = known(step, HUES, "color")
    part = str(step.get("part", "midtone")).lower().rstrip("s")
    row = {"shadow": 0, "midtone": 1, "highlight": 2}.get(part, 1)
    angle = math.radians(HUES[hue])
    grade(ed, wheel=(row, (.45 * math.cos(angle), .45 * math.sin(angle))))
    return f"tinted the {part}s {hue}"


def track_blur(ed, step):
    need_clip(ed)
    rows = [n for n, l in enumerate(ed.layers) if l["kind"] == "blur"]
    if not rows:
        raise ValueError("add a mosaic or blur first")
    now = ed.extra.current()
    if not now or now["kind"] != "blur":
        ed.extra.sync()
        ed.extra.list.setCurrentRow(rows[-1])
    ed.adv.track()
    return "started motion tracking. Check the journal for the result"


def ramp(ed, step):
    import hulma_adv
    need_clip(ed)
    name = known(step, hulma_adv.RAMPS, "speed ramp")
    ed.adv.ramp(name)
    return f"speed ramp: {name}"


def choose(ed, step):
    name, at = combo_item(ed, str(step.get("name", "")).lower())
    if not at:
        raise ValueError(f"no dropdown choice called “{step.get('name', '')}”")
    box, row = at
    box.setCurrentIndex(row)
    box.activated.emit(row)
    return f"set to {box.itemText(row)}"


ACTIONS = {f.__name__: f for f in (remove_media, element, sfx, color_effect, motion, design, mosaic, pip,
                                  grade_reset, curve, wheel, track_blur, ramp, choose)}
