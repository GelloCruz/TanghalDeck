"""Editing templates for talking videos: one video, many styles.

Every template is built from the same word-by-word transcript, so switching is instant: nothing is heard or
asked of the AI a second time. The words are kept inside the caption layers, so they survive save and reopen."""
import json
import os
import tempfile

from PIL import Image, ImageDraw, ImageOps
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QToolButton, QVBoxLayout

import hulma_engine as engine
import hulma_extras as extras
import hulma_smart
import hulma_text
import hulma_viral as viral
from hulma_text import T


def _t(font, color, size, cy, bg="", edge="#000000", glow="", width=8):
    return T("tpl", "", font, color, outline=edge, bg=bg, glow=glow, scale=size, cy=cy, anim="", width=width)


def _template(about, words, caption, top, bottom, badge, look=(0.0, 1.03, 1.04, 0.0), punch=True, upper=True,
              bars=False, cards=False):
    return dict(about=about, words=words, caption=caption, top=top, bottom=bottom, badge=badge, look=look,
                punch=punch, upper=upper, bars=bars, cards=cards)


TEMPLATES = {
    viral.NAME: _template("One word per beat, yellow badge", 1,
                          viral.WORD, viral.HOOK_TOP, viral.HOOK_BOTTOM, viral.BADGE),
    "Kard Pop": _template("Motion graphics: your cards and a big keyword", 1,
                          _t("Segoe UI Black", "#ffffff", .8, .80), _t("Segoe UI Black", "#ffffff", 1.4, .13),
                          _t("Segoe UI Black", "#4cc9ff", 1.7, .19), _t("Segoe UI Black", "#4cc9ff", 2.6, .50),
                          look=(0.0, 1.08, 1.06, -.02), cards=True),
    "Neon Gabi": _template("Neon glow, cool colors", 2,
                           _t("Segoe UI Black", "#3fe0c8", .95, .74, glow="#3fe0c8", width=6),
                           _t("Impact", "#ffffff", 1.5, .13, glow="#ff2d8d"),
                           _t("Impact", "#ff2d8d", 1.8, .20, glow="#ff2d8d"),
                           _t("Segoe UI Black", "#ffffff", .8, .64, bg="#c2185b", edge=""),
                           look=(-.02, 1.15, 1.25, -.08)),
    "Dyaryo": _template("Papel at serif, parang magazine", 3,
                        _t("Georgia", "#1d1a16", .85, .76, bg="#f4ecd8", edge=""),
                        _t("Georgia", "#1d1a16", 1.2, .12, bg="#f4ecd8", edge=""),
                        _t("Georgia", "#ffffff", 1.35, .20, bg="#b3261e", edge=""),
                        _t("Georgia", "#f4ecd8", .85, .64, bg="#1d1a16", edge=""),
                        look=(.03, .94, .82, .08), punch=False, upper=False),
    "Sine": _template("Film: black bars, calm", 4,
                      _t("Trebuchet MS", "#ffe9a8", .7, .83, width=5),
                      _t("Trebuchet MS", "#ffffff", 1.1, .14, width=4),
                      _t("Trebuchet MS", "#ffe9a8", 1.2, .19, width=4),
                      _t("Trebuchet MS", "#ffffff", .7, .70, width=4),
                      look=(-.04, 1.18, .86, .03), punch=False, upper=False, bars=True),
    "Malinis": _template("Simple and clear, three words", 3,
                         _t("Arial", "#ffffff", .85, .78, width=6), _t("Arial", "#111111", 1.1, .12, bg="#ffffff", edge=""),
                         _t("Arial", "#ffffff", 1.2, .19), _t("Arial", "#111111", .75, .66, bg="#ffffff", edge=""),
                         upper=False),
}


def copied_file():
    return extras.SAVE.parent / "copied_styles.json"


def load_copied():
    """Styles learned from other videos, kept between sessions."""
    try:
        saved = json.loads(copied_file().read_text("utf-8"))
        TEMPLATES.update({name: look for name, look in saved.items()
                          if set(TEMPLATES[viral.NAME]) <= set(look)})
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return [name for name in TEMPLATES if name.startswith("Kinopya")]


def keep_copied(style):
    """Add a copied style to the gallery and remember it. Returns its name."""
    import hulma_copystyle
    number = 1
    while f"Kinopya {number}" in TEMPLATES:
        number += 1
    name = f"Kinopya {number}"
    TEMPLATES[name] = hulma_copystyle.template_of(style)
    copied_file().parent.mkdir(parents=True, exist_ok=True)
    copied_file().write_text(json.dumps({n: t for n, t in TEMPLATES.items() if n.startswith("Kinopya")}), "utf-8")
    return name


def matching_look(ed, ref):
    """(exposure, contrast, saturation, warmth) that brings your footage near the copied video's colour."""
    import numpy as np
    import hulma_copystyle
    total = sum(map(engine.length, ed.clips))
    shots = [frame_at(ed, total * k) for k in (.2, .5, .8)]
    shots = [np.asarray(s.resize((160, 160))) for s in shots if s is not None]
    if not shots:
        return (0.0, 1.0, 1.0, 0.0)
    mine = hulma_copystyle.colour_of(np.stack(shots))

    def near(value, low, high):
        return round(float(min(high, max(low, value))), 3)
    return (near((ref[0] - mine[0]) * .5, -.08, .08), near(ref[1] / max(mine[1], .05), .85, 1.25),
            near(ref[2] / max(mine[2], .05), .75, 1.35), near((ref[3] - mine[3]) * .5, -.08, .08))


load_copied()


def fitted(design, text, canvas):
    """Layer settings for a design, made smaller if the words would not fit on one line."""
    font = QFont(design["font"]); font.setBold(True); font.setPixelSize(64)
    wide = QFontMetricsF(font).horizontalAdvance(text)
    room = 1080 * canvas[0] / min(canvas) - 170
    size = min(design["scale"], room / max(1.0, wide * 1.04))
    return hulma_text.values(dict(design, text=text, scale=size), *canvas)


def words_of(ed):
    """The transcript kept in the captions: [dict(text, start, dur)], oldest first."""
    said = []
    for layer in sorted((l for l in ed.layers if l.get("auto")), key=lambda l: l["start"]):
        said += [dict(text=w, start=s, dur=d) for s, d, w in layer.get("said") or
                 [[layer["start"], layer["dur"], layer["text"]]]]
    return said


def info_of(ed):
    return next((l["info"] for l in ed.layers if l.get("auto") and l.get("info")), None)


def undress(ed):
    """Take off what the last template did to the clips."""
    for c in ed.clips:
        before = c.pop("pre_look", None)
        if before:
            c.update(before)
        if c.pop("punched", False):
            c["keys"] = []


def dress(ed, look):
    bright, contrast, sat, warmth = look
    for c in ed.clips:
        c["pre_look"] = {k: c.get(k, 1.0 if k in ("contrast", "sat") else 0.0)
                         for k in ("bright", "contrast", "sat", "warmth")}
        c.update(bright=c["pre_look"]["bright"] + bright, warmth=c["pre_look"]["warmth"] + warmth,
                 contrast=c["pre_look"]["contrast"] * contrast, sat=c["pre_look"]["sat"] * sat)


def folder():
    path = extras.SAVE.parent / "library"
    path.mkdir(parents=True, exist_ok=True)
    return path


def frame_at(ed, t):
    """The picture of the main track at time t, as a PIL image (None if it cannot be read)."""
    for c, a, b in viral.clip_spans(ed):
        if a <= t < b:
            path = os.path.join(tempfile.gettempdir(), "hulma_frame.png")
            done = engine.ffmpeg("-ss", f"{c['start'] + (t - a) * c['speed']:.3f}", "-i", c["path"],
                                 "-frames:v", "1", path)
            if done.returncode:
                return None
            with Image.open(path) as image:
                return image.convert("RGB")


def _still(path, start, dur, x=0.0, y=0.0, scale=1.0):
    return dict(kind="image", path=path, text="", start=start, dur=dur, x=x, y=y, scale=scale, viral=True)


def kard(ed, t, number, total):
    """A dimmed screen with four small cards of the speaker that pop in one after another."""
    face = frame_at(ed, t)
    if face is None:
        return []
    W, H = ed.canvas
    dim = str(folder() / f"kard dim {W}x{H}.png")
    Image.new("RGBA", (W, H), (8, 10, 16, 205)).save(dim)
    w, h, edge = int(W * .27), int(W * .34), max(4, W // 180)
    card = ImageOps.fit(face, (w, h), centering=(.5, .4)).convert("RGBA")
    ImageDraw.Draw(card).rounded_rectangle((0, 0, w - 1, h - 1), radius=w // 10, outline="white", width=edge)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=w // 10, fill=255)
    card.putalpha(mask)
    path = str(folder() / f"kard {number} {W}x{H} {int(t * 100)}.png")
    card.save(path)
    end = min(total, t + 2.2)
    shots = [_still(dim, t, end - t)]
    for i, (x, y) in enumerate(((-.27, -.24), (.27, -.19), (-.25, .17), (.25, .22))):
        begins = t + .12 * i
        if end - begins > .1:
            shots.append(_still(path, begins, end - begins, x * W, y * H, w / W))
    return shots


def bars(ed, total):
    W, H = ed.canvas
    path = str(folder() / f"sine bars {W}x{H}.png")
    image = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw, high = ImageDraw.Draw(image), int(H * .09)
    draw.rectangle((0, 0, W, high), fill="black"); draw.rectangle((0, H - high, W, H), fill="black")
    image.save(path)
    return _still(path, 0.0, total)


def build(ed, words, info, name, by=None):
    """Put the captions, hook, badges, ending and effects of one template on the timeline."""
    look = TEMPLATES[name]
    total = sum(map(engine.length, ed.clips))
    undress(ed)
    ed.layers[:] = [l for l in ed.layers if not (l.get("viral") or l.get("auto"))]
    for c in ed.clips:
        c["trans"], c["tdur"] = "", 0.0                       # straight cuts only

    def text(design, words_, start, dur, **more):
        words_ = str(words_ or "").strip()
        if not words_ or dur <= 0:
            return None
        words_ = words_.upper() if look["upper"] else words_
        return dict(fitted(design, words_, ed.canvas), kind="text", path="", start=start, dur=dur, **more)

    def add(design, said, start, dur):
        layer = text(design, said, start, dur, viral=True)
        if layer:
            ed.layers.append(layer)

    captions = []
    heard = [(w["start"], w["start"] + w["dur"], w["text"]) for w in words]
    groups = hulma_smart.units(heard, most=look["words"])
    at = 0
    for n, (start, end, said) in enumerate(groups):
        count = len(said.split())
        part = [[w["start"], w["dur"], w["text"]] for w in words[at:at + count]]
        at += count
        later = groups[n + 1][0] if n + 1 < len(groups) else total
        layer = text(look["caption"], said, start, max(.05, min(end - start, later - start)), auto=True, said=part)
        if layer:
            captions.append(layer)
    if captions:
        captions[0]["info"] = info

    spots, gap = [], 8.0 if look["cards"] else 4.0
    for badge in info.get("badges") or []:
        try:
            when, label = words[int(badge["word"])]["start"], str(badge["text"]).strip()
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        if label and 5.0 <= when < total - 4.0 and (not spots or when - spots[-1][0] >= gap):
            spots.append((when, label))

    if look["bars"]:
        ed.layers.append(bars(ed, total))
    if look["cards"]:
        for n, (when, _) in enumerate(spots):
            ed.layers.extend(kard(ed, when, n, total))
    ed.layers.extend(captions)
    add(look["top"], info.get("hook_top"), 0.0, min(5.0, total))
    add(look["bottom"], info.get("hook_bottom"), 0.0, min(5.0, total))
    for when, label in spots:
        if look["cards"]:                                      # one big keyword, not the whole sentence
            label = max(label.split(), key=len)
        add(look["badge"], label, when, 2.2 if look["cards"] else 2.5)
    end = max(0.0, total - 3.0)
    add(look["top"], info.get("cta_top"), end, total - end)
    add(look["bottom"], info.get("cta_bottom"), end, total - end)

    times = [when for when, _ in spots]
    shown = 0
    if not look["cards"]:
        shown = viral.cutaways(ed, times[1::2] or times, total)
    if look["punch"] and not look["cards"]:
        for n, when in enumerate(times):
            if not (shown and n % 2):
                _punch(ed, when)
    if look.get("every"):                                   # punch in as often as the copied video cut
        length, when = look["every"], look["every"]
        while look["punch"] and when < total - 3:
            if all(abs(when - other) > 1.6 for other in times):
                _punch_more(ed, when)
            when += length
    dress(ed, matching_look(ed, look["ref"]) if look.get("ref") else look["look"])
    ed.template = name
    ed.extra.sync(); ed.lanes.fit(); ed.stage.refresh(); ed.timeline.update()
    if by is not None:
        ed.log(f"{name}: {len(spots)} badges, {shown} picture cutaway. " +
               (f"Isinulat ni {by}." if by else "No AI is connected, so the text comes from your own words.") +
               " You can switch styles in Templates.")


def _punch(ed, t):
    before = [c.get("keys") for c in ed.clips]
    viral.punch(ed, t)
    for c, old in zip(ed.clips, before):
        if c.get("keys") is not old:
            c["punched"] = True


def _punch_more(ed, t):
    """Like _punch, but keeps the zooms a clip already has."""
    for c, a, b in viral.clip_spans(ed):
        if a <= t < b - .6 and not c.get("punched"):
            return _punch(ed, t)


def switch(ed, name):
    """Change the style of an already captioned video. False when there is nothing to restyle yet."""
    words = words_of(ed)
    if not words or not ed.clips or not any(l.get("said") for l in ed.layers):
        return False
    info = info_of(ed) or viral.offline(words)
    ed.remember()
    build(ed, words, info, name)
    ed.log(f"Template: {name}. Ctrl+Z to go back.")
    return True


# ------------------------------------------------------------------ the gallery
def thumbnail(ed, name, face, text_picture, sample):
    """What this template looks like on your own footage."""
    look = TEMPLATES[name]
    W, H = ed.canvas
    source, graded = (os.path.join(tempfile.gettempdir(), f"hulma_{n}.png") for n in ("face", "graded"))
    ImageOps.fit(face, (W // 3, H // 3)).save(source)
    bright, contrast, sat, warmth = look["look"]
    filters = engine.colour_filters(dict(bright=bright, contrast=contrast, sat=sat, warmth=warmth))
    if not filters or engine.ffmpeg("-i", source, "-vf", ",".join(filters), "-frames:v", "1", graded).returncode:
        graded = source
    canvas = QImage(graded).scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32)
    p = QPainter(canvas); p.setRenderHint(QPainter.SmoothPixmapTransform)
    if look["cards"]:
        p.fillRect(canvas.rect(), QColor(8, 10, 16, 205))
        original = QImage(source).scaled(int(W * .27), int(H * .19), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        for x, y in ((-.27, -.20), (.27, -.16), (-.25, .17), (.25, .21)):
            p.drawImage(int(W / 2 + x * W - original.width() / 2), int(H / 2 + y * H - original.height() / 2), original)
    if look["bars"]:
        for y in (0, int(H * .91)):
            p.fillRect(0, y, W, int(H * .09), Qt.black)
    for design, said in ((look["top"], sample[0]), (look["bottom"], sample[1]),
                         (look["badge"], sample[2]), (look["caption"], sample[3])):
        layer = fitted(design, said.upper() if look["upper"] else said, (W, H))
        p.save(); p.translate(W / 2 + layer["x"], H / 2 + layer["y"]); p.scale(layer["scale"], layer["scale"])
        p.drawImage(-W // 2, -H // 2, text_picture(layer["text"], W, H, layer["font"], layer)); p.restore()
    p.end()
    return canvas


def gallery(ed, text_picture):
    """Pick a template by looking at it. Returns its name, or None."""
    total = sum(map(engine.length, ed.clips))
    face = frame_at(ed, total / 3) if ed.clips else None
    if face is None:
        face = Image.new("RGB", (ed.canvas[0], ed.canvas[1]), (60, 66, 82))
    info = info_of(ed) or {}
    sample = (info.get("hook_top") or "Your hook", info.get("hook_bottom") or "nandito",
              "Keyword" if not info.get("badges") else str(info["badges"][0].get("text", "Keyword")), "words")
    d = QDialog(ed); d.setWindowTitle("Templates")
    columns = 3 if len(TEMPLATES) <= 6 else 4
    d.setStyleSheet("QDialog{background:#171412;} QLabel{color:#f1ebe2;}"
                    "QToolButton{background:#221e1a;color:#f1ebe2;border:2px solid #3a332b;border-radius:10px;padding:6px;}"
                    "QToolButton:hover{border-color:#f2a93b;}")
    box = QVBoxLayout(d)
    box.addWidget(QLabel("One video, many styles. Pick a template; Ctrl+Z to go back."))
    grid = QGridLayout(); box.addLayout(grid)
    picked = []
    rows = (len(TEMPLATES) + 3) // 4 if len(TEMPLATES) > 6 else 2
    high = max(110, min(300, (ed.height() - 190) // rows))
    for n, name in enumerate(TEMPLATES):
        b = QToolButton(); b.setText(name); b.setToolTip(TEMPLATES[name]["about"])
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        image = thumbnail(ed, name, face, text_picture, sample)
        size = QSize(high * ed.canvas[0] // ed.canvas[1], high)
        b.setIcon(QIcon(QPixmap.fromImage(image.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))))
        b.setIconSize(size); b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, n=name: (picked.append(n), d.accept()))
        grid.addWidget(b, n // columns, n % columns)
    d.gallery_buttons = grid
    d.exec()
    return picked[0] if picked else None
