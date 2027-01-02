"""Per-word formatting: different bold, colour, size... inside one text box.

item["spans"] = [[start, end, {"bold": True, "color": "#ff0000"}], ...] over item["spans_text"].
If the words change later, the styles are moved along with them."""
import difflib

KEYS = ("bold", "italic", "underline", "strike", "color", "size", "font")


def chars(i):
    """One override dictionary per character of the current text."""
    text, old = i.get("text", ""), i.get("spans_text", i.get("text", ""))
    styles = [{} for _ in old]
    for a, b, style in i.get("spans", []):
        for n in range(max(0, a), min(len(old), b)):
            styles[n].update(style)
    if text == old:
        return styles
    out = []
    for op, a, b, c, d in difflib.SequenceMatcher(None, old, text, autojunk=False).get_opcodes():
        if op == "equal":
            out += styles[a:b]
        elif d > c:                                    # new words take the style next to them
            near = styles[a] if op == "replace" else out[-1] if out else {}
            out += [dict(near) for _ in range(d - c)]
    return out


def store(i, styles):
    spans = []
    for n, style in enumerate(styles):
        if spans and spans[-1][1] == n and spans[-1][2] == style:
            spans[-1][1] = n + 1
        elif style:
            spans.append([n, n + 1, dict(style)])
    if spans:
        i["spans"], i["spans_text"] = spans, i["text"]
    else:
        i.pop("spans", None)
        i.pop("spans_text", None)


def value_at(i, n, key):
    styles = chars(i)
    return styles[n].get(key, i.get(key)) if n < len(styles) else i.get(key)


def apply(i, a, b, key, value):
    styles = chars(i)
    for n in range(a, min(b, len(styles))):
        if value == i.get(key):
            styles[n].pop(key, None)
        else:
            styles[n][key] = value
    store(i, styles)


def clear(i, key):
    """The whole box gets one value again."""
    if i.get("spans"):
        styles = chars(i)
        for style in styles:
            style.pop(key, None)
        store(i, styles)


def segments(i):
    """Paragraphs, each a list of (words, full style)."""
    base = {k: i.get(k) for k in KEYS}
    lines = [[]]
    for ch, extra in zip(i["text"], chars(i)):
        if ch == "\n":
            lines.append([])
            continue
        style = {**base, **extra}
        if lines[-1] and lines[-1][-1][1] == style:
            lines[-1][-1][0] += ch
        else:
            lines[-1].append([ch, style])
    return lines


def layer(i, k, ink):
    """Same result as deck_extras.text_layer, for a box with mixed styles."""
    from PIL import Image, ImageDraw, ImageFilter
    import deck_extras
    faces = {}

    def face(s):
        key = (s.get("font") or "Calibri", max(2, int((s.get("size") or 24) * k)), bool(s.get("bold")), bool(s.get("italic")))
        if key not in faces:
            faces[key] = deck_extras.font_for(*key)
        return faces[key], key[1]

    w, h = max(1, int(i["w"] * k)), max(1, int(i["h"] * k))
    lines = []                                          # (pieces, last line of its paragraph)
    for paragraph in segments(i):
        words, word = [], []
        for text, style in paragraph:
            for n, part in enumerate(text.split(" ")):
                if n:
                    words.append(word + [(" ", style)])
                    word = []
                if part:
                    word.append((part, style))
        words.append(word)
        line, width = [], 0
        for word in words:
            size = sum(face(s)[0].getlength(t) for t, s in word)
            trail = face(word[-1][1])[0].getlength(" ") if word and word[-1][0] == " " else 0
            if line and width + size - trail > w:
                lines.append((line, False))
                line, width = [], 0
            line += word
            width += size
        lines.append((line, True))
    base_px = max(2, int(i["size"] * k))
    heights = [max([face(s)[1] for _, s in line] or [base_px]) for line, _ in lines]
    spacing = i.get("spacing", 1)
    tall = sum(px * 1.2 * spacing for px in heights)
    pad = max(heights)
    top = pad + max(0, h - tall) * {"middle": .5, "bottom": 1}.get(i.get("valign"), 0)
    size = (w + 2 * pad, int(max(h, tall)) + 2 * pad)
    back, front = (Image.new("RGBA", size, (0, 0, 0, 0)) for _ in range(2))
    b, f = ImageDraw.Draw(back), ImageDraw.Draw(front)
    y = top
    for (line, last), px in zip(lines, heights):
        while line and line[-1][0] == " ":
            line = line[:-1]
        length = sum(face(s)[0].getlength(t) for t, s in line)
        spaces = sum(t == " " for t, _ in line)
        gap = (w - length) / spaces if i["align"] == "justify" and not last and spaces else 0
        x = pad + (w - length) * {"left": 0, "justify": 0, "right": 1}.get(i["align"], .5)
        baseline = y + px * .95
        if i.get("mark") and line:
            b.rectangle((x, y, x + (w if gap else length), y + px * 1.2), fill=i["mark"])
        for text, s in line:
            font, fpx = face(s)
            wide = font.getlength(text) + (gap if text == " " else 0)
            color = s.get("color") or ink
            stroke = max(1, round(fpx * .04)) if i.get("t_outline") else 0
            f.text((x, baseline), text, font=font, fill=color, anchor="ls", stroke_width=stroke,
                   stroke_fill=i.get("t_outline"))
            for on, at in ((s.get("underline"), fpx * .12), (s.get("strike"), -fpx * .28)):
                if on:
                    f.line((x, baseline + at, x + wide, baseline + at), fill=color, width=max(1, fpx // 14))
            x += wide
        y += px * 1.2 * spacing
    if i.get("t_shadow"):
        shade = Image.new("RGBA", size, (0, 0, 0, 0))
        off = max(1, base_px // 14)
        shade.paste((0, 0, 0, 170), (off, off), front.getchannel("A"))
        back.alpha_composite(shade.filter(ImageFilter.GaussianBlur(base_px * .04)))
    back.alpha_composite(front)
    if i.get("fill") or i.get("outline"):
        frame = Image.new("RGBA", size, (0, 0, 0, 0))
        ImageDraw.Draw(frame).rectangle((pad, pad, pad + w, pad + h), fill=i.get("fill") or None,
                                        outline=i.get("outline") or None, width=max(1, int(i.get("line_w", 2) * k)))
        frame.alpha_composite(back)
        back = frame
    return back, -pad, -pad


def export(shp, i, ink, rgb, Pt):
    """Split each PowerPoint paragraph into one run per style."""
    from copy import deepcopy
    if not i.get("spans"):
        return
    for p, pieces in zip(shp.text_frame.paragraphs, segments(i)):
        if not pieces or not p.runs:
            continue
        model = deepcopy(p.runs[0]._r)
        for run in p.runs:
            p._p.remove(run._r)
        for text, s in pieces:
            node = deepcopy(model)
            p._p.append(node)
            end = p._p.find("{http://schemas.openxmlformats.org/drawingml/2006/main}endParaRPr")
            if end is not None:
                p._p.append(end)
            run = p.runs[-1]
            run.text = text
            font = run.font
            font.size, font.name = Pt(s["size"]), s["font"]
            font.bold, font.italic, font.underline = bool(s["bold"]), bool(s["italic"]), bool(s["underline"])
            font.color.rgb = rgb(s["color"] or ink)
            if s["strike"]:
                run._r.get_or_add_rPr().set("strike", "sngStrike")
            else:
                run._r.get_or_add_rPr().attrib.pop("strike", None)


class RunTools:
    """Methods of DeckStudio: formatting just the highlighted words."""
    last_span = None

    def format_words(self, key, value):
        """True if only part of one text box was formatted."""
        span = None
        if self.editing is not None and self.selection():
            span = (self.editing, *self.selection())
        elif self.editing is None and self.last_span and len(self.sel) == 1 and self.picked()[0] is self.last_span[0]:
            span = self.last_span
        if not span or key not in KEYS:
            if key in KEYS:
                for item in self.picked():
                    clear(item, key)
            return False
        item, a, b = span
        new = value(dict(item, **{key: value_at(item, a, key)})) if callable(value) else value
        if key in ("bold", "italic", "underline", "strike") and callable(value):
            new = not all(value_at(item, n, key) for n in range(a, b))
        self.keep()
        apply(item, a, b, key, new)
        self.stop_edit()                               # the slide now shows the mixed styles
        self.last_span = span                          # so the next button works on the same words
        self.changed()
        self.status.config(text="Applied to the highlighted words. Click anywhere on the slide when done.")
        return True
