"""Design templates (colours + decoration + font) and slide layouts."""
import math, queue, threading, tkinter as tk
from pathlib import Path

# name: (background, text, accent, second accent, panel, heading font, body font, background style)
DESIGNS = {
    "Aurora": ("#0b1023", "#f5f7ff", "#7c5cff", "#21d4b4", "#171e3a", "Segoe UI", "Segoe UI", "corner"),
    "Sunrise": ("#fff8f0", "#2b1d16", "#f4692a", "#ffb627", "#ffffff", "Georgia", "Segoe UI", "bar"),
    "Worship": ("#140c1f", "#fdf6e3", "#d9a441", "#8e5bd9", "#241636", "Georgia", "Segoe UI", "frame"),
    "Corporate": ("#ffffff", "#14213d", "#1d5fd1", "#f2a900", "#eef3fb", "Segoe UI", "Segoe UI", "side"),
    "Emerald": ("#062a23", "#effaf5", "#2fbf8a", "#d9b44a", "#0d3d33", "Trebuchet MS", "Segoe UI", "bottom"),
    "Blush": ("#fdf0f3", "#3a1c28", "#d6456b", "#f29e8e", "#ffffff", "Georgia", "Segoe UI", "dots"),
    "Neon": ("#08080c", "#f2f2f7", "#00e5ff", "#ff2e88", "#15151f", "Trebuchet MS", "Segoe UI", "bar"),
    "Paper": ("#f5f0e6", "#262320", "#9b3d24", "#3f6b5c", "#fffdf8", "Georgia", "Georgia", "frame"),
    "School": ("#fefcf4", "#17324d", "#0f8b8d", "#ec6b56", "#ffffff", "Trebuchet MS", "Segoe UI", "corner"),
    "Studio Gold": ("#090d16", "#e8edf5", "#ddaa36", "#168bdb", "#151d2b", "Segoe UI", "Segoe UI", "side"),
    "Midnight Blue": ("#07142e", "#f2f6ff", "#4d8dff", "#63e6ff", "#11234a", "Segoe UI", "Segoe UI", "rings"),
    "Royal Purple": ("#1b0b33", "#f8f1ff", "#b57bff", "#ffcf5c", "#2d1650", "Georgia", "Segoe UI", "frame"),
    "Crimson": ("#24070c", "#fff3f1", "#ff4d5e", "#ffb454", "#3d1018", "Georgia", "Segoe UI", "diagonal"),
    "Ocean": ("#032b3a", "#edfcff", "#27c4d9", "#8ef0c9", "#07445a", "Segoe UI", "Segoe UI", "bar"),
    "Forest Night": ("#0b2016", "#f0f8ec", "#7ac74f", "#e6c35c", "#14331f", "Trebuchet MS", "Segoe UI", "bottom"),
    "Sunset": ("#2a1033", "#fff4ea", "#ff7a45", "#ff3f81", "#4b1c48", "Trebuchet MS", "Segoe UI", "bar"),
    "Charcoal": ("#151618", "#f4f4f2", "#ffd23f", "#ff6b35", "#24262a", "Segoe UI", "Segoe UI", "stripe"),
    "Slate": ("#1f2a37", "#f1f5f9", "#38bdf8", "#a78bfa", "#2e3c4f", "Segoe UI", "Segoe UI", "grid"),
    "Chocolate": ("#23140d", "#fdf1e4", "#d98e4a", "#f2c98a", "#3a2317", "Georgia", "Segoe UI", "frame"),
    "Wine": ("#2b0a1e", "#fcebf3", "#e0558c", "#d9a441", "#45152f", "Georgia", "Segoe UI", "dots"),
    "Galaxy": ("#0a0820", "#eeeaff", "#8b6dff", "#ff5fc4", "#191440", "Segoe UI", "Segoe UI", "rings"),
    "Carbon": ("#0c0c0d", "#f7f7f7", "#ff3b30", "#ffffff", "#1b1b1e", "Segoe UI", "Segoe UI", "blocks"),
    "Deep Teal": ("#04302f", "#ecfffb", "#f4b942", "#2dd4bf", "#0a4a47", "Trebuchet MS", "Segoe UI", "diagonal"),
    "Electric": ("#0a0f2c", "#f5f8ff", "#2f6bff", "#c6ff3d", "#141d4d", "Segoe UI", "Segoe UI", "blocks"),
    "Volcano": ("#1c0f0a", "#fff0e6", "#ff6a00", "#ffd000", "#331a10", "Trebuchet MS", "Segoe UI", "bottom"),
    "Northern Lights": ("#061a24", "#e9fff6", "#3ef2a0", "#8a7dff", "#0d2f3b", "Segoe UI", "Segoe UI", "bar"),
    "Gospel": ("#101a3a", "#fff8e7", "#f5c451", "#e4572e", "#1b2a58", "Georgia", "Segoe UI", "rings"),
    "Easter": ("#f7f3ff", "#2d1f4a", "#7b52c9", "#f2b632", "#ffffff", "Georgia", "Segoe UI", "corner"),
    "Christmas": ("#0e2a1d", "#fff8ef", "#d7263d", "#e8b84a", "#173d2b", "Georgia", "Segoe UI", "frame"),
    "Harvest": ("#fff4df", "#3b2508", "#c7641a", "#7a8b2c", "#fffbf2", "Georgia", "Segoe UI", "bottom"),
    "Clean White": ("#ffffff", "#1b1b1f", "#2563eb", "#10b981", "#f1f5f9", "Segoe UI", "Segoe UI", "stripe"),
    "Minimal": ("#fafafa", "#111111", "#111111", "#e11d48", "#eeeeee", "Segoe UI", "Segoe UI", "plain"),
    "Sky": ("#eef8ff", "#0d2c4a", "#0284c7", "#f59e0b", "#ffffff", "Segoe UI", "Segoe UI", "corner"),
    "Mint": ("#effcf6", "#123d2f", "#0e9f6e", "#3b82f6", "#ffffff", "Trebuchet MS", "Segoe UI", "dots"),
    "Lavender": ("#f5f1ff", "#2a2150", "#6d4dd1", "#e06c9f", "#ffffff", "Segoe UI", "Segoe UI", "rings"),
    "Peach": ("#fff3ec", "#47220f", "#e8663d", "#2a9d8f", "#ffffff", "Georgia", "Segoe UI", "diagonal"),
    "Lemon": ("#fffde8", "#33300c", "#b58900", "#2f855a", "#ffffff", "Trebuchet MS", "Segoe UI", "blocks"),
    "Coral": ("#fff1f0", "#43151a", "#ef4e5e", "#277da1", "#ffffff", "Segoe UI", "Segoe UI", "bar"),
    "Sand": ("#f3ead9", "#35291a", "#9c6b30", "#557a6e", "#fbf6ec", "Georgia", "Segoe UI", "side"),
    "Ice": ("#f0fbff", "#11323f", "#0891b2", "#6366f1", "#ffffff", "Segoe UI", "Segoe UI", "grid"),
    "Newsprint": ("#f2f1ec", "#17171a", "#b91c1c", "#374151", "#ffffff", "Georgia", "Segoe UI", "stripe"),
    "Kids": ("#fff9e6", "#25215b", "#ff5d8f", "#00b4d8", "#ffffff", "Trebuchet MS", "Segoe UI", "dots"),
    "Science": ("#eef6f7", "#0f2a33", "#007f8c", "#7c3aed", "#ffffff", "Segoe UI", "Segoe UI", "grid"),
    "Academic": ("#fbfaf6", "#1c2742", "#7a1f2b", "#b8902f", "#ffffff", "Georgia", "Segoe UI", "side"),
    "Tech Grid": ("#07110f", "#e6fff4", "#00e08a", "#00a3ff", "#10211d", "Trebuchet MS", "Segoe UI", "grid"),
    "Retro": ("#f6e7c8", "#3a2a22", "#d1495b", "#00798c", "#fff3da", "Trebuchet MS", "Segoe UI", "stripe"),
    "Blueprint": ("#0d3b72", "#f3f9ff", "#8fd3ff", "#ffd166", "#15508f", "Segoe UI", "Segoe UI", "grid"),
    "Monochrome": ("#111111", "#fafafa", "#d4d4d4", "#737373", "#222222", "Georgia", "Segoe UI", "diagonal"),
    "Rose Gold": ("#221619", "#fff0ec", "#e8a598", "#d4af7a", "#362328", "Georgia", "Segoe UI", "corner"),
    "Youth": ("#170b3b", "#ffffff", "#ffe600", "#ff2fb3", "#2a1566", "Trebuchet MS", "Segoe UI", "blocks"),
}
THEMES = {name: (d[0], d[1]) for name, d in DESIGNS.items()}


def shape(kind, x, y, w, h, role, deco=False, **extra):
    return dict(type=kind, x=x, y=y, w=w, h=h, fill="", fill_role=role, **({"deco": True} if deco else {}), **extra)


def text(words, x, y, w, h, size, head=False, align="left", role="", valign="top", bold=None):
    return {"type": "text", "x": x, "y": y, "w": w, "h": h, "text": words, "size": size,
            "bold": head if bold is None else bold, "italic": False, "align": align, "font": "Segoe UI",
            "head": head, "color": "", "color_role": role, "valign": valign}


def art(design, folder):
    """The design's background picture, painted once with PIL: gradient, soft light and ornaments."""
    path = Path(folder) / f"{design.replace(' ', '_')}-v1.png"
    if path.exists():
        return str(path)
    from PIL import Image, ImageColor, ImageDraw, ImageFilter
    bg, _, accent, second, panel, _, _, style = DESIGNS[design]
    W, H = 1920, 1080
    base = Image.new("RGB", (W, H), bg)
    ramp = Image.linear_gradient("L").resize((W, H)).point(lambda v: v * 3 // 4)
    im = Image.composite(Image.new("RGB", (W, H), panel), base, ramp).convert("RGBA")

    def rgba(color, alpha):
        return ImageColor.getrgb(color) + (alpha,)

    def layer(paint, blur=0):
        top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        paint(ImageDraw.Draw(top))
        if blur:                                        # blur small, then enlarge: far quicker
            top = top.resize((W // 8, H // 8)).filter(ImageFilter.GaussianBlur(blur / 8)).resize((W, H), Image.BICUBIC)
        im.alpha_composite(top)

    def glow(x, y, r, color, alpha):
        layer(lambda d: d.ellipse((x - r, y - r, x + r, y + r), fill=rgba(color, alpha)), blur=r // 2)

    glow(1780, 60, 520, accent, 105)
    glow(80, 1080, 460, second, 75)
    if style == "corner":
        for n, r in enumerate((170, 270, 370, 470)):
            layer(lambda d: d.ellipse((1920 - r, -r, 1920 + r, r), outline=rgba(accent, 130 - n * 25), width=5))
        layer(lambda d: d.rounded_rectangle((-20, 1044, 620, 1100), 24, fill=rgba(accent, 255)))
        layer(lambda d: d.rounded_rectangle((640, 1044, 860, 1100), 24, fill=rgba(second, 255)))
    elif style == "bar":
        for n, (color, alpha) in enumerate(((accent, 55), (second, 60), (accent, 120))):
            top = 920 + n * 52
            points = [(x, top + 44 * math.sin(x / 260 + n * 1.7)) for x in range(0, W + 41, 40)]
            layer(lambda d: d.polygon(points + [(W, H), (0, H)], fill=rgba(color, alpha)))
    elif style == "frame":
        layer(lambda d: d.rectangle((38, 38, W - 39, H - 39), outline=rgba(accent, 255), width=4))
        layer(lambda d: d.rectangle((56, 56, W - 57, H - 57), outline=rgba(accent, 110), width=2))
        for x, y in ((38, 38), (W - 38, 38), (38, H - 38), (W - 38, H - 38)):
            layer(lambda d: d.polygon([(x, y - 24), (x + 24, y), (x, y + 24), (x - 24, y)], fill=rgba(accent, 255)))
    elif style == "side":
        layer(lambda d: d.rectangle((0, 0, 30, H), fill=rgba(accent, 255)))
        layer(lambda d: d.rectangle((30, 0, 42, H), fill=rgba(second, 255)))
        layer(lambda d: [d.ellipse((x, y, x + 7, y + 7), fill=rgba(accent, 120))
                         for x in range(1610, 1867, 32) for y in range(830, 1023, 32)])
    elif style == "bottom":
        for n, alpha in enumerate((40, 70, 255)):
            left = 1360 + n * 190
            layer(lambda d: d.polygon([(left, H), (left + 330, H - 300 + n * 90), (W, H - 340 + n * 130), (W, H)],
                                      fill=rgba(accent if n < 2 else second, alpha)))
        layer(lambda d: d.rectangle((0, H - 14, W, H), fill=rgba(accent, 255)))
    elif style == "rings":
        for x, y, color in ((1920, 1080, accent), (0, 0, second)):
            layer(lambda d: [d.ellipse((x - r, y - r, x + r, y + r), outline=rgba(color, 110), width=10)
                             for r in (110, 180, 250)])
    elif style == "diagonal":
        layer(lambda d: d.polygon([(1560, 0), (1700, 0), (1920, 220), (1920, 360)], fill=rgba(accent, 235)))
        layer(lambda d: d.polygon([(1780, 0), (1840, 0), (1920, 80), (1920, 140)], fill=rgba(second, 235)))
        layer(lambda d: d.polygon([(0, 930), (150, 1080), (0, 1080)], fill=rgba(accent, 235)))
    elif style == "stripe":
        layer(lambda d: d.rectangle((0, 0, W, 16), fill=rgba(accent, 255)))
        layer(lambda d: d.rectangle((0, 1046, W, H), fill=rgba(accent, 255)))
        layer(lambda d: d.rectangle((0, 1030, W, 1040), fill=rgba(second, 255)))
    elif style == "grid":
        layer(lambda d: [d.line((x, 0, x, H), fill=rgba(accent, 28), width=2) for x in range(0, W, 96)]
                        + [d.line((0, y, W, y), fill=rgba(accent, 28), width=2) for y in range(0, H, 96)])
        layer(lambda d: d.rectangle((0, 1060, 720, H), fill=rgba(second, 255)))
    elif style == "blocks":
        for box, color in (((1800, 0, 1920, 120), accent), ((1680, 0, 1790, 60), second),
                           ((1860, 130, 1920, 240), second), ((0, 1040, 420, 1080), accent)):
            layer(lambda d: d.rectangle(box, fill=rgba(color, 255)))
    elif style == "plain":
        layer(lambda d: d.rectangle((140, 1010, 420, 1022), fill=rgba(accent, 255)))
    else:                                               # soft circles
        for x, y, r, color, alpha in ((1800, 90, 120, accent, 230), (1650, 210, 48, second, 255),
                                      (1870, 320, 26, accent, 160), (90, 1000, 72, second, 210),
                                      (230, 1040, 26, accent, 200)):
            layer(lambda d: d.ellipse((x - r, y - r, x + r, y + r), fill=rgba(color, alpha)))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.stem}.{threading.get_ident()}.tmp")
    im.convert("RGB").save(temp, "PNG")
    temp.replace(path)
    return str(path)


def heading(words="Heading"):
    return [text(words, 70, 44, 780, 66, 40, True), shape("rect", 72, 118, 90, 6, "accent")]


def cards(labels):
    out, w = [], (820 - 28 * (len(labels) - 1)) / len(labels)
    for n, (top, body) in enumerate(labels):
        x = 70 + n * (w + 28)
        out += [shape("round", x, 165, w, 290, "panel", shadow=True), shape("rect", x + 26, 192, 56, 7, "accent"),
                text(top, x + 20, 218, w - 40, 60, 28, True), text(body, x + 20, 290, w - 40, 140, 19)]
    return out


def steps():
    out = [shape("rect", 130, 268, 700, 5, "panel")]
    for n in range(4):
        x = 130 + n * 233
        out += [shape("oval", x - 34, 236, 68, 68, "accent" if n % 2 == 0 else "second"),
                text(str(n + 1), x - 34, 236, 68, 68, 26, True, "center", "on_accent", "middle"),
                text(f"Step {n + 1}", x - 90, 326, 180, 40, 24, True, "center"),
                text("Short description", x - 90, 370, 180, 80, 17, align="center")]
    return out


LAYOUTS = {
    "Title": lambda: [text("Title", 90, 140, 780, 150, 60, True, "center", valign="bottom"),
                      shape("rect", 420, 310, 120, 7, "accent"),
                      text("Subtitle", 130, 340, 700, 60, 24, align="center")],
    "Section": lambda: [shape("rect", 70, 150, 12, 220, "accent"),
                        text("01", 112, 140, 300, 90, 66, True, role="accent"),
                        text("Section title", 112, 232, 730, 80, 48, True),
                        text("What this part is about", 114, 320, 700, 50, 22)],
    "Title + content": lambda: heading() + [text("• First point\n• Second point\n• Third point", 70, 160, 820, 320, 28)],
    "Two columns": lambda: heading() + [text("• Point one\n• Point two\n• Point three", 70, 160, 390, 310, 24),
                                        text("• Point four\n• Point five\n• Point six", 500, 160, 390, 310, 24)],
    "Comparison": lambda: heading("Compare") + cards((("Before", "• Detail\n• Detail"), ("After", "• Detail\n• Detail"))),
    "Three cards": lambda: heading() + cards((("One", "Short description"), ("Two", "Short description"),
                                              ("Three", "Short description"))),
    "Timeline": lambda: heading("Our process") + steps(),
    "Big number": lambda: [text("85%", 90, 90, 780, 220, 150, True, "center", "accent", "bottom"),
                           text("What this number means", 130, 330, 700, 60, 32, True, "center"),
                           text("Source or short explanation", 130, 400, 700, 40, 18, align="center")],
    "Quote": lambda: [text("“", 80, 40, 150, 150, 150, True, role="accent"),
                      text("Write the quote or Bible verse here.", 130, 160, 700, 200, 36, True, "center", valign="middle", bold=False),
                      text("— Name / Reference", 130, 390, 700, 40, 20, align="center", role="second")],
    "Agenda": lambda: heading("Agenda") + [x for n, words in enumerate(("Opening", "Main topic", "Activity", "Closing"))
                                           for x in (shape("round", 70, 152 + n * 84, 820, 68, "panel"),
                                                     text(f"0{n + 1}", 92, 152 + n * 84, 80, 68, 26, True, "left", "accent", "middle"),
                                                     text(words, 180, 152 + n * 84, 680, 68, 24, valign="middle"))],
    "Picture + text": lambda: [shape("round", 60, 70, 400, 400, "panel"),
                               text("Drag a picture here", 60, 70, 400, 400, 20, align="center", valign="middle"),
                               text("Heading", 500, 120, 400, 70, 38, True), shape("rect", 502, 202, 80, 6, "accent"),
                               text("Describe the picture or explain the idea here.", 500, 232, 390, 200, 22)],
    "Announcement": lambda: [shape("round", 100, 80, 760, 380, "panel", shadow=True),
                             text("ANNOUNCEMENT", 130, 115, 700, 40, 20, True, "center", "accent"),
                             text("Event name", 130, 175, 700, 90, 52, True, "center"),
                             text("Date  •  Time  •  Venue", 130, 300, 700, 50, 26, align="center", role="second"),
                             text("Everyone is invited", 130, 370, 700, 40, 20, align="center")],
    "Thank you": lambda: [text("Thank you!", 90, 150, 780, 130, 72, True, "center", valign="bottom"),
                          shape("rect", 420, 305, 120, 7, "accent"),
                          text("Questions?", 130, 335, 700, 50, 26, align="center")],
}


def colour(design, item):
    """Give every object that follows the design its colours and fonts."""
    bg, ink, accent, second, panel, head, body, _ = DESIGNS[design]
    roles = {"accent": accent, "second": second, "panel": panel, "on_accent": bg}
    if "fill_role" in item:
        item["fill"] = roles[item["fill_role"]]
    if "grad_role" in item:
        item["grad"] = roles[item["grad_role"]]
    if "color_role" in item:
        item["color"] = roles.get(item["color_role"], "")
        item["font"] = head if item.get("head") else body
    return item


def slide(design, layout, folder, notes=""):
    items = LAYOUTS[layout]() if layout != "Blank" else []
    return {"theme": design, "layout": layout, "bg": "", "bgimage": art(design, folder), "bgadjust": {},
            "items": [colour(design, i) for i in items], "notes": notes}


def restyle(old, design, folder):
    """The same slide in another design."""
    for i in old["items"]:
        colour(design, i)
    old.update(theme=design, bg="", bgimage=art(design, folder), bgadjust={})


def missing_layouts(slides):
    """Layouts the deck does not have yet (known by their name, or by their untouched words)."""
    def words(items):
        return sorted(i.get("text", "") for i in items if i["type"] == "text")
    have = {s.get("layout") for s in slides}
    texts = [words(s["items"]) for s in slides]
    return [name for name, make in LAYOUTS.items() if name not in have and words(make()) not in texts]


class TemplateTools:
    """Methods of DeckStudio: the design gallery."""

    def design_gallery(self):
        from PIL import ImageTk
        self.stop_edit()
        u, px = self.u, self.px
        folder = Path(u.DATA_DIR) / "design_art"
        top = tk.Toplevel(self.win)
        top.title("Designs and layouts")
        top.configure(bg=u.CARD)
        top.geometry(f"{int(900 * px)}x{int(620 * px)}")
        top.transient(self.win.winfo_toplevel())
        current = self.slides[self.at]["theme"]
        view = {"design": None, "round": 0, "cols": 0}          # design None = the list of themes
        thumbs = self.__dict__.setdefault("design_thumbs", {})     # kept for the next opening
        w = int(256 * px)
        h, gap = w * 9 // 16, int(20 * px)

        bar = tk.Frame(top, bg=u.CARD)
        bar.pack(fill="x", padx=12, pady=10)
        title = tk.Label(bar, bg=u.CARD, fg=u.FG, font=(u.UI_FONT, 11, "bold"))

        def restyle_all():
            self.keep()
            new = [slide(view["design"], n, folder) for n in missing_layouts(self.slides)]
            for s in self.slides:
                restyle(s, view["design"], folder)
            self.slides.extend(new)                     # every slide of the theme, after your own
            self.sel = []
            self.refresh()
            top.destroy()

        def starter():
            if self.keep_changes():
                names = ("Title", "Agenda", "Section", "Title + content", "Three cards", "Thank you")
                self.load([slide(view["design"], n, folder) for n in names], None)
                top.destroy()
        back = self.btn(bar, "← All themes", lambda: show(None))
        apply_all = self.btn(bar, "Apply design to all slides", restyle_all, True)
        new_deck = self.btn(bar, "New starter deck", starter)
        hint = tk.Label(top, bg=u.CARD, fg=u.MUTED, font=(u.UI_FONT, 9))
        hint.pack(anchor="w", padx=12)

        cv = tk.Canvas(top, bg=u.BG, highlightthickness=0, yscrollincrement=1)
        glide = {"goal": None, "job": None}

        def stop_glide():
            if glide["job"]:
                cv.after_cancel(glide["job"])
            glide.update(goal=None, job=None)

        def step():
            here = cv.canvasy(0)
            left = glide["goal"] - here
            if abs(left) < 1:
                return glide.update(goal=None, job=None)
            cv.yview_scroll(int(left * .3) or (1 if left > 0 else -1), "units")
            if cv.canvasy(0) == here:                   # at the end of the list
                return glide.update(goal=None, job=None)
            glide["job"] = cv.after(12, step)

        def wheel(e):
            bottom = max(0, float(cv.cget("scrollregion").split()[3]) - cv.winfo_height())
            start = cv.canvasy(0) if glide["goal"] is None else glide["goal"]
            glide["goal"] = min(bottom, max(0, start - e.delta / 120 * 110 * px))
            if not glide["job"]:
                step()

        def drag(*args):
            stop_glide()
            cv.yview(*args)
        scroll = tk.Scrollbar(top, command=drag)
        scroll.pack(side="right", fill="y")
        cv.pack(fill="both", expand=True, padx=(12, 0), pady=8)
        cv.configure(yscrollcommand=scroll.set)
        top.bind("<MouseWheel>", wheel)

        def insert(name):
            self.add_slide(slide(view["design"], name, folder))
            top.destroy()

        def card(n, label, action):
            """Place of card n, with its name and click action."""
            x, y = gap + n % view["cols"] * (w + gap), gap // 2 + n // view["cols"] * (h + gap + 18)
            tag = f"t{n}"
            cv.create_text(x + w / 2, y + h + 10, text=label, fill=u.FG, font=(u.UI_FONT, 9), tags=tag)
            cv.tag_bind(tag, "<Button-1>", lambda e: action())
            return x, y, tag

        def theme_card(n, name):
            bg, ink, accent, _, _, head, _, _ = DESIGNS[name]
            x, y, tag = card(n, name + ("  ✓" if name == current else ""), lambda: show(name))
            cv.create_rectangle(x, y, x + w, y + h, fill=bg, outline="", tags=(tag, f"box{n}"))
            cv.create_text(x + w / 2, y + h * .42, text="Title", fill=ink, font=(head, 18, "bold"), tags=(tag, f"word{n}"))
            cv.create_rectangle(x + w / 2 - 22, y + h * .6, x + w / 2 + 22, y + h * .6 + 4, fill=accent,
                                outline="", tags=(tag, f"word{n}"))

        def place(n, picture):
            photo = ImageTk.PhotoImage(picture, master=cv)
            cv.photos.append(photo)
            x, y = gap + n % view["cols"] * (w + gap), gap // 2 + n // view["cols"] * (h + gap + 18)
            cv.create_image(x, y, image=photo, anchor="nw", tags=f"t{n}")
            cv.delete(f"box{n}")
            cv.tag_raise(f"word{n}")

        def paint_themes(turn, names):
            """Background pictures are made off the window's thread, so scrolling never waits."""
            done = queue.Queue()

            def work():
                from PIL import Image
                for n, name in enumerate(names):
                    if turn != view["round"]:
                        return
                    try:
                        if (name, w) not in thumbs:
                            with Image.open(art(name, folder)) as picture:
                                thumbs[name, w] = picture.convert("RGB").resize((w, h), Image.BILINEAR)
                        done.put((n, thumbs[name, w]))
                    except Exception as exc:
                        print("Theme preview:", exc)
                done.put(None)

            def collect():
                if turn != view["round"] or not top.winfo_exists():
                    return
                for _ in range(3):                      # a few at a time keeps the wheel responsive
                    try:
                        ready = done.get_nowait()
                    except queue.Empty:
                        break
                    if ready is None:
                        return
                    place(*ready)
                cv.after(30, collect)
            threading.Thread(target=work, daemon=True).start()
            collect()

        def paint_layouts(turn, design, names, n=0):
            if turn != view["round"] or not top.winfo_exists() or n >= len(names):
                return
            key = (design, names[n], w)
            if key not in thumbs:
                picture = self.picture_of(slide(design, names[n], folder), w * 2)
                thumbs[key] = picture.resize((w, h), 1).convert("RGB")   # see-through pictures scroll slowly
            place(n, thumbs[key])
            cv.after(15, paint_layouts, turn, design, names, n + 1)

        def fill():
            view["round"] += 1
            stop_glide()
            cv.delete("all")
            cv.photos = []
            view["cols"] = max(1, (max(cv.winfo_width(), w + 2 * gap) - gap) // (w + gap))
            design = view["design"]
            names = list(DESIGNS) if design is None else list(LAYOUTS) + ["Blank"]
            for n, name in enumerate(names):
                if design is None:
                    theme_card(n, name)
                else:
                    x, y, tag = card(n, name, lambda name=name: insert(name))
                    cv.create_rectangle(x, y, x + w, y + h, fill=DESIGNS[design][0], outline="", tags=(tag, f"box{n}"))
            rows = (len(names) + view["cols"] - 1) // view["cols"]
            cv.configure(scrollregion=(0, 0, gap + view["cols"] * (w + gap), gap + rows * (h + gap + 18)))
            if design is None:
                paint_themes(view["round"], names)
            else:
                paint_layouts(view["round"], design, names)

        def show(design):
            view["design"] = design
            for widget in (title, back, apply_all, new_deck):
                widget.pack_forget()
            if design is None:
                title.config(text=f"Choose a theme  ({len(DESIGNS)})")
                hint.config(text="Click a theme to see all its slides.")
                title.pack(side="left")
            else:
                title.config(text=design)
                hint.config(text="Click a layout to add it as a new slide.")
                back.pack(side="left")
                title.pack(side="left", padx=10)
                apply_all.pack(side="right", padx=4)
                new_deck.pack(side="right", padx=4)
            fill()
            cv.yview_moveto(0)

        def resized(event):
            if max(1, (max(event.width, w + 2 * gap) - gap) // (w + gap)) != view["cols"]:
                fill()
        show(None)
        cv.bind("<Configure>", resized)
