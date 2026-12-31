"""What the Frame, Color, Text and Effects controls (and the AI chat) work on:
the layer that was clicked, otherwise the current main-video clip."""
import os

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter

import hulma_engine as engine

VISUAL = ("image", "video")
DEFAULTS = dict(x=0.0, y=0.0, scale=1.0, rot=0.0, opacity=1.0, speed=1.0, bright=0.0, contrast=1.0, sat=1.0,
                warmth=0.0, stab=False, voice=False, mute=False, vol=1.0, fadein=0.0, fadeout=0.0, text="",
                flip=False, flipv=False, blurbg=False, cl=0.0, cr=0.0, ct=0.0, cb=0.0, chroma="", sim=0.18,
                trans="", bgimg="", keys=())
FRAME = {"x", "y", "scale", "rot", "opacity", "fadein", "fadeout"}
PICTURE = FRAME | {"cl", "cr", "ct", "cb", "bright", "contrast", "sat", "warmth", "flip", "flipv", "chroma", "sim",
                   "lut", "grade", "gradecube"}
SUPPORTED = {"text": FRAME | {"text"}, "image": PICTURE | {"blurbg"},
             "video": PICTURE | {"blurbg", "vol", "mute", "speed", "stab", "voice"}, "blur": {"x", "y", "scale"}}
# what goes along when a clip is dragged up to a layer, or a layer down to the main video
CARRIED = ("bright", "contrast", "sat", "warmth", "lut", "gradecube", "grade", "flip", "flipv", "blurbg",
           "stab", "voice", "speed", "rot", "opacity", "vol", "mute", "aid")


def is_layer(item):
    return item is not None and "kind" in item


def supports(item, key):
    """Main-video clips take everything; a layer takes what can be shown and exported for it."""
    if item is None:
        return False
    return not is_layer(item) or key in SUPPORTED.get(item["kind"], ())


def view(item):
    return dict(DEFAULTS, **item) if item is not None else dict(DEFAULTS)


def current(ed):
    focus = getattr(ed, "focus", None)
    if focus is not None and any(focus is l for l in ed.layers):
        return focus
    clip = ed.clip()
    if clip is not None or ed.clips:
        return clip
    # no main video at all: the picture or video that is showing on the upper tracks
    shown = [l for l in ed.layers if l["kind"] in VISUAL and not l.get("capbg")]
    at = ed.position()
    return next((l for l in reversed(shown) if 0 <= at - l["start"] < l["dur"]), shown[0] if shown else None)


def set_speed(l, speed):
    """A faster layer shows the same stretch of its video in less time."""
    l["dur"] = max(.2, l["dur"] * l.get("speed", 1.0) / speed)
    l["speed"] = speed


def why_not(item):
    if item is not None and item.get("kind") == "image":
        return "Only video has this; a picture is selected."
    return "Not available for this selection."


def focus(ed, item):
    ed.focus = item if is_layer(item) else None
    if getattr(ed, "fx", None):
        ed.sync_inspector()
    ed.stage.update()


def name(ed, item):
    if item is None:
        return ""
    if not is_layer(item):
        n = next((i for i, c in enumerate(ed.clips) if c is item), 0)
        return f"clip {n + 1} ({item['media']['name']})"
    if item["kind"] == "text":
        return f"text “{item['text'][:24]}”"
    if item["kind"] == "blur":
        return "blur"
    return f"layer {os.path.basename(item['path'])}"


def fade_level(l, position):
    """1 is fully visible; less while the layer fades in or out."""
    inside, level = position - l["start"], 1.0
    if l.get("fadein") and inside < l["fadein"]:
        level = max(0.0, inside / l["fadein"])
    if l.get("fadeout") and l["dur"] - inside < l["fadeout"]:
        level = min(level, max(0.0, (l["dur"] - inside) / l["fadeout"]))
    return level


def styled(ed, l, image):
    """Colour, LUT, mirror and crop of a picture or video layer, the same as the export does."""
    v = view(l)
    look = (v["bright"], v["contrast"], v["sat"], v["warmth"])
    lut = (l.get("lut", ""), l.get("gradecube", ""))
    crop = (v["cl"], v["cr"], v["ct"], v["cb"])
    if look == (0, 1, 1, 0) and lut == ("", "") and not any(crop) and not v["flip"] and not v["flipv"]:
        return image
    cache = ed.__dict__.setdefault("layer_cache", {})
    key = (image.cacheKey(), look, lut, crop, v["flip"], v["flipv"])
    if key not in cache:
        if len(cache) >= 24:
            cache.pop(next(iter(cache)))
        out = image.convertToFormat(QImage.Format_RGBA8888).mirrored(v["flip"], v["flipv"])
        if look != (0, 1, 1, 0):
            np = engine.np
            h, w = out.height(), out.width()
            a = np.frombuffer(out.constBits(), np.uint8, h * w * 4).reshape(h, w, 4).copy()
            tables = engine.tone_table(v)
            rgb = np.stack([tables[i][a[..., i]] for i in range(3)], axis=-1).astype(np.float32)
            if v["sat"] != 1:
                rgb = np.clip(rgb @ engine.saturation_matrix(v["sat"]).T.astype(np.float32), 0, 255)
            a[..., :3] = rgb.astype(np.uint8)
            out = QImage(a.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
        out = ed.style_tools.graded(l, out)
        if any(crop):                       # cut edges become clear, so nothing moves
            w, h = out.width(), out.height()
            keep = QRectF(w * v["cl"], h * v["ct"], w * (1 - v["cl"] - v["cr"]), h * (1 - v["ct"] - v["cb"]))
            clear = QImage(w, h, QImage.Format_ARGB32_Premultiplied); clear.fill(0)
            p = QPainter(clear); p.drawImage(keep, out, keep); p.end()
            out = clear
        cache[key] = out
    return cache[key]
