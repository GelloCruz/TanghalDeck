"""Deck Studio extras: tables, numbering, text and shape effects, Find and Replace, hidden slides, video trim."""
import json, re, sys, tkinter as tk
from copy import deepcopy
from tkinter import colorchooser, simpledialog

import deck_fx, deck_runs

NUMBER = re.compile(r"^(\d+)\. ")
SPACINGS = (1.0, 1.15, 1.5, 2.0, 2.5, 3.0)
GRADIENTS = (("Top to bottom", "down"), ("Left to right", "right"), ("Diagonal", "diag"))
TABLE_KEYS = ("font", "size", "color", "bold", "italic", "fill", "outline")


# ----- numbering -----
def unmarked(line):
    return line[2:] if line.startswith("• ") else NUMBER.sub("", line)


def renumber(text):
    """Make numbered lines count up from the first number."""
    n, out = None, []
    for line in text.split("\n"):
        found = NUMBER.match(line)
        if found:
            n = int(found[1]) if n is None else n + 1
            line = f"{n}. {line[found.end():]}"
        out.append(line)
    return "\n".join(out)


# ----- drawing with PIL (the Tk canvas cannot do these effects) -----
def rich(i):
    if i["type"] == "text":
        return bool(i.get("t_shadow") or i.get("t_outline") or i.get("mark") or i.get("spacing", 1) != 1
                    or i["align"] == "justify" or i.get("spans"))
    return i["type"] != "table" and bool(i.get("grad") or i.get("shadow") or i.get("clear"))


def font_for(name, px, bold, italic):
    """Any installed Windows font; otherwise deck_fx's short list."""
    if sys.platform == "win32":
        import winreg
        from PIL import ImageFont
        style = " ".join(w for w, on in (("Bold", bold), ("Italic", italic)) if on)
        wanted = f"{name} {style}".strip().lower() + " (truetype)"
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
                    for n in range(winreg.QueryInfoKey(key)[1]):
                        label, file, _ = winreg.EnumValue(key, n)
                        if label.lower() == wanted:
                            return ImageFont.truetype(file, px)
            except OSError:
                pass
    return deck_fx.font(name, px, bold, italic)


def text_layer(i, k, ink):
    """(picture, dx, dy): the text box at scale k; dx, dy are from the box's corner."""
    from PIL import Image, ImageDraw, ImageFilter
    if i.get("spans"):
        return deck_runs.layer(i, k, ink)
    px = max(2, int(i["size"] * k))
    face = font_for(i["font"], px, i.get("bold"), i.get("italic"))
    w, h, pad = max(1, int(i["w"] * k)), max(1, int(i["h"] * k)), px
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines, ends = [], set()                             # ends: last line of each paragraph
    for block in i["text"].split("\n"):
        line = ""
        for word in block.split(" "):
            longer = f"{line} {word}" if line else word
            if line and probe.textlength(longer, font=face) > w:
                lines.append(line)
                line = word
            else:
                line = longer
        ends.add(len(lines))
        lines.append(line)
    single = px * 1.2
    step = single * i.get("spacing", 1)
    tall = single + step * (len(lines) - 1)
    top = pad + max(0, h - tall) * {"middle": .5, "bottom": 1}.get(i.get("valign"), 0)
    size = (w + 2 * pad, int(max(h, tall)) + 2 * pad)
    back, front = (Image.new("RGBA", size, (0, 0, 0, 0)) for _ in range(2))
    b, f = ImageDraw.Draw(back), ImageDraw.Draw(front)
    color = i.get("color") or ink
    stroke = max(1, round(px * .04)) if i.get("t_outline") else 0
    for n, line in enumerate(lines):
        length = probe.textlength(line, font=face)
        words = line.split(" ")
        spread = i["align"] == "justify" and n not in ends and len(words) > 1
        x = pad + (w - length) * {"left": 0, "justify": 0, "right": 1}.get(i["align"], .5)
        y = top + n * step
        gap = (w - sum(probe.textlength(v, font=face) for v in words)) / (len(words) - 1) if spread else 0
        length = w if spread else length
        if i.get("mark") and line:
            b.rectangle((x, y, x + length, y + single), fill=i["mark"])
        at_x = x
        for part in (words if spread else [line]):
            f.text((at_x, y), part, font=face, fill=color, stroke_width=stroke, stroke_fill=i.get("t_outline"))
            at_x += probe.textlength(part, font=face) + gap
        for on, at in ((i.get("underline"), 1.02), (i.get("strike"), .62)):
            if on and line:
                f.line((x, y + px * at, x + length, y + px * at), fill=color, width=max(1, px // 14))
    if i.get("t_shadow"):
        shade = Image.new("RGBA", size, (0, 0, 0, 0))
        shade.paste((0, 0, 0, 170), (max(1, px // 14), max(1, px // 14)), front.getchannel("A"))
        back.alpha_composite(shade.filter(ImageFilter.GaussianBlur(px * .04)))
    back.alpha_composite(front)
    if i.get("fill") or i.get("outline"):
        frame = Image.new("RGBA", size, (0, 0, 0, 0))
        ImageDraw.Draw(frame).rectangle((pad, pad, pad + w, pad + h), fill=i.get("fill") or None,
                                        outline=i.get("outline") or None, width=max(1, int(i.get("line_w", 2) * k)))
        frame.alpha_composite(back)
        back = frame
    return back, -pad, -pad


def shape_layer(i, k, polygons):
    from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter
    s = 2                                               # drawn twice as large for smooth edges
    w, h, pad = max(2, int(i["w"] * k * s)), max(2, int(i["h"] * k * s)), int(24 * k * s) + 2
    size, box = (w + 2 * pad, h + 2 * pad), (pad, pad, pad + w, pad + h)

    def draw(d, fill=None, outline=None, width=0):
        style = dict(fill=fill, outline=outline, width=width)
        if i["type"] in polygons:
            p = polygons[i["type"]]
            d.polygon([(pad + a * w, pad + b * h) for a, b in zip(p[::2], p[1::2])], **style)
        elif i["type"] == "oval":
            d.ellipse(box, **style)
        elif i["type"] == "round":
            d.rounded_rectangle(box, int(min(w, h) * .17), **style)
        else:
            d.rectangle(box, **style)

    mask = Image.new("L", size, 0)
    draw(ImageDraw.Draw(mask), fill=255)
    alpha = 1 - i.get("clear", 0) / 100
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    if i.get("shadow"):
        shade = Image.new("L", size, 0)
        shade.paste(mask, (int(6 * k * s), int(6 * k * s)))
        shade = shade.filter(ImageFilter.GaussianBlur(5 * k * s)).point(lambda v: int(v * .55 * alpha))
        out.paste((0, 0, 0, 255), (0, 0), shade)
    if i.get("fill"):
        paint = Image.new("RGBA", size, ImageColor.getrgb(i["fill"]))
        if i.get("grad"):
            ramp = Image.linear_gradient("L")           # black at the top, white at the bottom
            across = ramp.transpose(Image.ROTATE_90)
            way = i.get("grad_dir", "down")
            ramp = ramp if way == "down" else across if way == "right" else ImageChops.add(ramp, across, 2)
            blend = Image.new("L", size, 0)
            blend.paste(ramp.resize((w, h)), (pad, pad))
            paint = Image.composite(Image.new("RGBA", size, ImageColor.getrgb(i["grad"])), paint, blend)
        paint.putalpha(mask.point(lambda v: int(v * alpha)))
        out.alpha_composite(paint)
    if i.get("outline"):
        draw(ImageDraw.Draw(out), outline=i["outline"], width=max(1, int(i.get("line_w", 2) * k * s)))
    return out.resize((size[0] // s, size[1] // s), Image.LANCZOS), -(pad // s), -(pad // s)


def cells_of(i, k, ink):
    """Every table cell as (row, col, x0, y0, x1, y1, fill, text colour), measured from the table's corner."""
    rows, cols = len(i["cells"]), len(i["cells"][0])
    cw, rh = i["w"] * k / cols, i["h"] * k / rows
    for r in range(rows):
        for c in range(cols):
            head = i.get("header") and r == 0
            yield (r, c, c * cw, r * rh, (c + 1) * cw, (r + 1) * rh,
                   i.get("fill", "") if head else "", "#ffffff" if head and i.get("fill") else i.get("color") or ink)


# ----- searching -----
def text_fields(slides):
    """Every editable string: (slide number, object number, holder, key)."""
    for s, slide in enumerate(slides):
        for n, i in enumerate(slide["items"]):
            if i["type"] == "text":
                yield s, n, i, "text"
            elif i["type"] == "table":
                for row in i["cells"]:
                    for c in range(len(row)):
                        yield s, n, row, c


def matches(slides, what, case=False):
    if not what:
        return []
    pattern = re.compile(re.escape(what), 0 if case else re.IGNORECASE)
    return [(s, n, holder, key, m.start(), m.end()) for s, n, holder, key in text_fields(slides)
            for m in pattern.finditer(holder[key])]


def replace_all(slides, what, new, case=False):
    found = matches(slides, what, case)
    for _, _, holder, key, a, b in reversed(found):       # from the end, so positions stay right
        holder[key] = holder[key][:a] + new + holder[key][b:]
    return len(found)


# ----- PowerPoint export -----
def _xml(inner):
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls
    return parse_xml(re.sub(r"^<([\w:]+)", lambda m: f"<{m[1]} {nsdecls('a')}", inner))


def _shadow():
    return ('<a:outerShdw blurRad="63500" dist="76200" dir="2700000" algn="tl" rotWithShape="0">'
            '<a:srgbClr val="000000"><a:alpha val="55000"/></a:srgbClr></a:outerShdw>')


def export_text(shp, i):
    from pptx.enum.text import MSO_ANCHOR
    from pptx.oxml.ns import qn
    frame = shp.text_frame
    frame.vertical_anchor = {"middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}.get(i.get("valign"), MSO_ANCHOR.TOP)
    for p in frame.paragraphs:
        p.line_spacing = float(i.get("spacing", 1))
        if not any(i.get(k) for k in ("t_shadow", "t_outline", "mark", "strike")):
            continue
        base = p._p.get_or_add_pPr().find(qn("a:defRPr"))
        for run in p.runs:
            r = deepcopy(base)
            r.tag = qn("a:rPr")
            if i.get("strike"):
                r.set("strike", "sngStrike")
            after = r.find(qn("a:solidFill"))
            extra = []
            if i.get("t_shadow"):
                extra.append(_xml(f"<a:effectLst>{_shadow()}</a:effectLst>"))
            if i.get("mark"):
                extra.append(_xml(f'<a:highlight><a:srgbClr val="{i["mark"][1:]}"/></a:highlight>'))
            for node in extra:
                after.addnext(node)
                after = node
            if i.get("t_outline"):
                r.insert(0, _xml(f'<a:ln w="{int(i["size"] * .04 * 12700)}"><a:solidFill>'
                                 f'<a:srgbClr val="{i["t_outline"][1:]}"/></a:solidFill></a:ln>'))
            old = run._r.find(qn("a:rPr"))
            if old is not None:
                run._r.remove(old)
            run._r.insert(0, r)


def export_shape(shp, i, rgb):
    from pptx.oxml.ns import qn
    if i.get("grad") and i.get("fill"):
        shp.fill.gradient()
        for stop, color in zip(shp.fill.gradient_stops, (i["fill"], i["grad"])):
            stop.color.rgb = rgb(color)
        lin = shp._element.spPr.find(qn("a:gradFill")).find(qn("a:lin"))
        lin.set("ang", str({"down": 5400000, "right": 0, "diag": 2700000}[i.get("grad_dir", "down")]))
    if i.get("clear"):
        for fill in (qn("a:solidFill"), qn("a:gradFill")):
            node = shp._element.spPr.find(fill)
            if node is not None:
                for color in node.iter(qn("a:srgbClr")):
                    color.append(color.makeelement(qn("a:alpha"), {"val": str((100 - i["clear"]) * 1000)}))
    if i.get("shadow"):
        shp.shadow.inherit = False
        shp._element.spPr.find(qn("a:effectLst")).append(_xml(_shadow()))


def export_table(page, i, box, ink, rgb, Pt):
    rows, cols = len(i["cells"]), len(i["cells"][0])
    frame = page.shapes.add_table(rows, cols, *box)
    table = frame.table
    table.first_row = bool(i.get("header"))
    for r, c, *_, fill, color in cells_of(i, 1, ink):
        cell = table.cell(r, c)
        if fill:
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(fill)
        else:
            cell.fill.background()
        cell.text = i["cells"][r][c]
        for p in cell.text_frame.paragraphs:
            p.alignment = 2
            p.font.size, p.font.name = Pt(i["size"]), i["font"]
            p.font.bold, p.font.italic = bool(i.get("bold") or (i.get("header") and r == 0)), bool(i.get("italic"))
            p.font.color.rgb = rgb(color)
    _borders(table, i.get("outline") or ink)
    return frame


def _borders(table, color):
    from pptx.oxml.ns import qn
    for row in table.rows:
        for cell in row.cells:
            props = cell._tc.get_or_add_tcPr()
            for n, side in enumerate(("lnL", "lnR", "lnT", "lnB")):
                props.insert(n, _xml(f'<a:{side} w="12700"><a:solidFill><a:srgbClr val="{color[1:]}"/>'
                                     f'</a:solidFill></a:{side}>'))


class ExtraTools:
    """Methods of DeckStudio."""

    # ----- canvas -----
    def show_rich(self, cv, i, x, y, k, tag, ink):
        from PIL import ImageTk
        key = ("rich", json.dumps({a: b for a, b in i.items() if a not in ("x", "y")}, sort_keys=True), k, ink)
        if key not in self.cache:
            if len(self.cache) > 60:
                self.cache.clear()
            picture, dx, dy = (text_layer(i, k, ink) if i["type"] == "text" else shape_layer(i, k, self.POLYGONS))
            area = picture.getbbox() or (0, 0, 1, 1)      # so clicks follow what is visible
            self.cache[key] = (ImageTk.PhotoImage(picture.crop(area), master=cv), dx + area[0], dy + area[1])
        photo, dx, dy = self.cache[key]
        cv.create_image(x + dx, y + dy, image=photo, anchor="nw", tags=tag + (("rich",) if i["type"] == "text" else ()))
        cv.images = getattr(cv, "images", {})
        cv.images[tag] = photo

    def show_table(self, cv, i, x, y, k, tag, ink):
        style = " ".join(n for n in ("bold", "italic") if i.get(n))
        for r, c, x0, y0, x1, y1, fill, color in cells_of(i, k, ink):
            cv.create_rectangle(x + x0, y + y0, x + x1, y + y1, fill=fill, outline=i.get("outline") or ink, tags=tag)
            face = (i["font"], -max(2, int(i["size"] * k)), "bold" if i.get("header") and r == 0 else style)
            cv.create_text(x + (x0 + x1) / 2, y + (y0 + y1) / 2, text=i["cells"][r][c], width=max(1, x1 - x0 - 6),
                           fill=color, font=face, justify="center", tags=tag)

    # ----- tables -----
    def add_table(self):
        answer = simpledialog.askstring("Table", "Rows x columns (for example 3x4):",
                                        initialvalue="3x3", parent=self.win)
        found = re.fullmatch(r"\s*(\d+)\s*[x×*, ]\s*(\d+)\s*", answer or "")
        if not found:
            return
        rows, cols = (max(1, min(20, int(v))) for v in found.groups())
        cells = [[f"Column {c + 1}" if r == 0 else "" for c in range(cols)] for r in range(rows)]
        h = min(420, rows * 48)
        self.add({"type": "table", "x": 80, "y": (540 - h) / 2, "w": 800, "h": h, "cells": cells, "header": True,
                  "size": 18, "font": "Calibri", "color": "", "fill": "#7c6cf0", "outline": "", "bold": False,
                  "italic": False})

    def cell_at(self, i, x, y):
        rows, cols = len(i["cells"]), len(i["cells"][0])
        return (max(0, min(rows - 1, int((y - i["y"]) / i["h"] * rows))),
                max(0, min(cols - 1, int((x - i["x"]) / i["w"] * cols))))

    def edit_cell(self, i, r, c):
        self.close_cell()
        u, k, (ox, oy) = self.u, self.k, self.origin
        rows, cols = len(i["cells"]), len(i["cells"][0])
        cw, rh = i["w"] * k / cols, i["h"] * k / rows
        box = self.cell_box = tk.Entry(self.cv, justify="center", bg=u.INPUT, fg=u.FG, insertbackground=u.FG,
                                       font=(i["font"], -max(10, int(i["size"] * k))))
        box.insert(0, i["cells"][r][c])
        box.select_range(0, "end")
        box.place(x=ox + i["x"] * k + c * cw, y=oy + i["y"] * k + r * rh, width=cw, height=rh)
        box.focus_set()

        def done(then=None, save=True):
            if self.cell_box is not box:
                return "break"
            text = box.get()
            self.cell_box = None
            box.destroy()
            if save and r < len(i["cells"]) and c < len(i["cells"][r]) and text != i["cells"][r][c]:
                self.keep()
                i["cells"][r][c] = text
                self.changed()
            self.cv.focus_set()
            if then is not None:
                at = (r * cols + c + then) % (rows * cols)
                self.edit_cell(i, *divmod(at, cols))
            return "break"
        box.bind("<Return>", lambda e: done())
        box.bind("<Escape>", lambda e: done(save=False))
        box.bind("<Tab>", lambda e: done(1))
        box.bind("<Shift-Tab>", lambda e: done(-1))
        box.bind("<FocusOut>", lambda e: done())
        self.cell_done = done

    def close_cell(self):
        if getattr(self, "cell_box", None) is not None:
            self.cell_done()

    def table_change(self, i, what, at):
        cells = i["cells"]
        if (what == "-row" and len(cells) < 2) or (what == "-col" and len(cells[0]) < 2):
            return
        self.keep()
        rows, cols = len(cells), len(cells[0])
        if what == "+row":
            cells.insert(at[0] + 1, [""] * cols)
            i["h"] += i["h"] / rows
        elif what == "-row":
            del cells[at[0]]
            i["h"] -= i["h"] / rows
        elif what == "+col":
            for row in cells:
                row.insert(at[1] + 1, "")
        else:
            for row in cells:
                del row[at[1]]
        self.changed()

    def table_entries(self, i, x, y):
        at = self.cell_at(i, x, y)
        return [("Edit cell", lambda: self.edit_cell(i, *at)),
                ("Insert row below", lambda: self.table_change(i, "+row", at)),
                ("Insert column right", lambda: self.table_change(i, "+col", at)),
                ("Delete row", lambda: self.table_change(i, "-row", at)),
                ("Delete column", lambda: self.table_change(i, "-col", at)),
                ("Header row on/off", lambda: self.set("header", lambda it: not it.get("header")))]

    # ----- numbering and effects -----
    def numbering(self):
        texts = [i for i in self.picked() if i["type"] == "text"]
        if not texts:
            return
        on = not all(NUMBER.match(line) for i in texts for line in i["text"].split("\n") if line)
        self.keep()
        for i in texts:
            lines = [unmarked(line) for line in i["text"].split("\n")]
            if on:
                lines = [f"1. {line}" for line in lines]
                i["align"] = "left"
            i["text"] = renumber("\n".join(lines))
        self.changed()

    def colour_of(self, key):
        color = colorchooser.askcolor(parent=self.win)[1]
        if color:
            self.set(key, color)

    def paragraph_entries(self):
        spacing = [(f"Line spacing {v:g}", lambda v=v: self.set("spacing", v)) for v in SPACINGS]
        return spacing + [None] + [(f"Align text {v}", lambda v=v: self.set("valign", v))
                                   for v in ("top", "middle", "bottom")]

    def text_effects(self):
        return (("Shadow on/off", lambda: self.toggle("t_shadow")),
                ("Outline colour…", lambda: self.colour_of("t_outline")), ("No outline", lambda: self.set("t_outline", "")),
                ("Highlight colour…", lambda: self.colour_of("mark")), ("No highlight", lambda: self.set("mark", "")))

    def gradient(self, way):
        color = colorchooser.askcolor(parent=self.win, title="Second gradient colour")[1]
        if color:
            self.set("fill", lambda it: it.get("fill") or "#7c6cf0")
            self.set("grad_dir", way)
            self.set("grad", color)

    def shape_effects(self):
        return ([(f"Gradient: {name}…", lambda w=way: self.gradient(w)) for name, way in GRADIENTS]
                + [("No gradient", lambda: self.set("grad", "")), None,
                   ("Shadow on/off", lambda: self.toggle("shadow")), None]
                + [(f"Transparency {v}%", lambda v=v: self.set("clear", v)) for v in (0, 25, 50, 75, 90)])

    # ----- hidden slides -----
    def hide_slides(self):
        self.stop_edit()
        self.keep()
        chosen = self.chosen_slides()
        hide = not all(self.slides[n].get("hidden") for n in chosen)
        for n in chosen:
            self.slides[n]["hidden"] = hide
            self.thumb(n)
        self.sync()

    # ----- Find and Replace -----
    def find_dialog(self):
        u = self.u
        if getattr(self, "finder", None) is not None and self.finder.winfo_exists():
            return self.finder.lift()
        self.stop_edit()
        box = self.finder = tk.Toplevel(self.win)
        box.title("Find and Replace")
        box.configure(bg=u.CARD, padx=12, pady=12)
        box.transient(self.win.winfo_toplevel())
        box.resizable(False, False)
        entries = []
        for row, label in enumerate(("Find", "Replace with")):
            tk.Label(box, text=label, bg=u.CARD, fg=u.FG).grid(row=row, column=0, sticky="w")
            e = tk.Entry(box, width=30, bg=u.INPUT, fg=u.FG, insertbackground=u.FG)
            e.grid(row=row, column=1, columnspan=3, padx=6, pady=3)
            entries.append(e)
        what, new = entries
        case = tk.BooleanVar(box)
        tk.Checkbutton(box, text="Match case", variable=case, bg=u.CARD, fg=u.FG, selectcolor=u.INPUT,
                       activebackground=u.CARD).grid(row=2, column=1, sticky="w")
        note = tk.Label(box, bg=u.CARD, fg=u.MUTED)
        note.grid(row=4, column=0, columnspan=4)
        state = {"at": None}

        def place(m):
            return m[0], m[1], m[3] if isinstance(m[3], int) else 0, m[4]

        def find():
            self.stop_edit()
            found = matches(self.slides, what.get(), case.get())
            if not found:
                state["at"] = None
                return note.config(text="No matches.")
            # by position: rows of one table come before the next column number restarts
            order = {id(h): n for n, (_, _, h, _) in enumerate(text_fields(self.slides))}
            spot = lambda m: (m[0], m[1], order[id(m[2])], place(m)[2], m[4])
            last = state.get("last")
            at = next((j for j, m in enumerate(found) if last is None or spot(m) > last), 0)
            m = state["at"] = found[at]
            state["last"] = spot(m)
            self.go(m[0])
            self.sel = [m[1]]
            if m[2] is self.items()[m[1]]:
                self.start_edit(m[1])
                self.select_range(m[4], m[5])
            else:
                self.draw()
            what.focus_set()
            note.config(text=f"Match {at + 1} of {len(found)} (slide {m[0] + 1})")

        def one():
            m = state["at"]
            if m not in matches(self.slides, what.get(), case.get()):
                return find()
            self.stop_edit()
            self.keep()
            _, _, holder, key, a, b = m
            holder[key] = holder[key][:a] + new.get() + holder[key][b:]
            state["last"] = (*state["last"][:-1], a + len(new.get()) - 1)
            self.refresh()
            find()

        def every():
            self.stop_edit()
            if not matches(self.slides, what.get(), case.get()):
                return note.config(text="No matches.")
            self.keep()
            count = replace_all(self.slides, what.get(), new.get(), case.get())
            self.refresh()
            note.config(text=f"Replaced {count}.")

        for column, (text, fn) in enumerate((("Find next", find), ("Replace", one), ("Replace all", every)), 1):
            self.btn(box, text, fn).grid(row=3, column=column, padx=3, pady=6)
        what.bind("<Return>", lambda e: find())
        box.bind("<Escape>", lambda e: box.destroy())
        what.focus_set()

    # ----- trim video -----
    def trim_dialog(self, item=None):
        import imageio_ffmpeg
        from PIL import Image, ImageTk
        item = item or next((i for i in self.picked() if i["type"] == "video"), None)
        if item is None:
            self.status.config(text="Select a video first.")
            return
        self.stop_play()
        try:
            reader = imageio_ffmpeg.read_frames(item["path"])
            length = round(next(reader)["duration"], 1)
            reader.close()
        except Exception as exc:
            self.status.config(text=f"Cannot read this video: {exc}")
            return
        u = self.u
        box = tk.Toplevel(self.win)
        box.title("Trim video")
        box.configure(bg=u.CARD, padx=12, pady=12)
        box.transient(self.win.winfo_toplevel())
        box.resizable(False, False)
        screen = tk.Label(box, bg="#000000")
        screen.pack()
        start = tk.DoubleVar(box, item.get("start", 0))
        end = tk.DoubleVar(box, item.get("end") or length)
        job = [None]

        def show(at):
            job[0] = None
            try:
                frames = imageio_ffmpeg.read_frames(item["path"], input_params=["-ss", str(min(at, length - .1))])
                size = next(frames)["size"]
                picture = Image.frombytes("RGB", size, next(frames))
                frames.close()
                picture.thumbnail((480, 270))
                screen.photo = ImageTk.PhotoImage(picture, master=box)
                screen.config(image=screen.photo)
            except Exception:
                pass

        def moved(var, other, sign):
            if (var.get() - other.get()) * sign > -.2:          # start stays before end
                var.set(round(max(0, min(length, other.get() - .2 * sign)), 1))
            if job[0]:
                box.after_cancel(job[0])
            job[0] = box.after(200, lambda: show(var.get()))

        for label, var, other, sign in (("Start (seconds)", start, end, 1), ("End (seconds)", end, start, -1)):
            tk.Label(box, text=label, bg=u.CARD, fg=u.FG).pack(anchor="w")
            tk.Scale(box, variable=var, from_=0, to=length, resolution=.1, orient="horizontal", length=480,
                     bg=u.CARD, fg=u.FG, highlightthickness=0,
                     command=lambda v, a=var, b=other, s=sign: moved(a, b, s)).pack()

        def apply(a, b):
            self.keep()
            for key, value, plain in (("start", a, a <= 0), ("end", b, b >= length)):
                if plain:
                    item.pop(key, None)
                else:
                    item[key] = value
            box.destroy()
            self.stop_play()
            self.changed()

        row = tk.Frame(box, bg=u.CARD)
        row.pack(pady=(8, 0))
        for text, fn in (("Apply", lambda: apply(start.get(), end.get())), ("Whole video", lambda: apply(0, length)),
                         ("Cancel", box.destroy)):
            self.btn(row, text, fn).pack(side="left", padx=4)
        show(start.get())
