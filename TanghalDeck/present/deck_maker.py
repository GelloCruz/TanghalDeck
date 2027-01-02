"""Deck Studio: TanghalDeck's own slide maker. Slides are 960x540 points (16:9)."""
import json, sys, tempfile, time, tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, font as tkfont, messagebox, ttk

import deck_extras, deck_fx, deck_media, deck_tabs, deck_tools
import os
import deck_import, deck_package, deck_pptx_edit, deck_recent, deck_runs, deck_select, deck_show, deck_templates

ACCENT = "#7c6cf0"
THEMES = {"Clean": ("#ffffff", "#1d2233"), "Midnight": ("#111a33", "#f4f6ff"), "Forest": ("#12352c", "#eefaf4"),
          "Wine": ("#3d1226", "#fff1f5"), "Sand": ("#f3ead9", "#3b2f20")}
THEMES.update(deck_templates.THEMES)

PLACEHOLDERS = ("Title", "Subtitle", "Heading", "New text", "• First point\n• Second point")
SIZES = [10, 12, 14, 18, 24, 26, 28, 32, 40, 48, 54, 66, 80, 96]
# shapes: outline points on a 0..1 square, and the matching PowerPoint autoshape number
POLYGONS = {"triangle": (.5, 0, 1, 1, 0, 1),
            "arrow": (0, .25, .6, .25, .6, 0, 1, .5, .6, 1, .6, .75, 0, .75),
            "star": (.5, 0, .618, .382, 1, .382, .691, .618, .809, 1, .5, .764, .191, 1, .309, .618, 0, .382, .382, .382)}
PPT_SHAPES = {"rect": 1, "line": 1, "round": 5, "oval": 9, "triangle": 7, "arrow": 33, "star": 92}
SHAPES = (("rect", "Rectangle"), ("round", "Rounded"), ("oval", "Circle"), ("triangle", "Triangle"),
          ("arrow", "Arrow"), ("star", "Star"), ("line", "Line"))
HANDLES = {"nw": (0, 0), "n": (.5, 0), "ne": (1, 0), "e": (1, .5), "se": (1, 1), "s": (.5, 1), "sw": (0, 1), "w": (0, .5)}
HANDLE_CURSORS = {"nw": "top_left_corner", "n": "sb_v_double_arrow", "ne": "top_right_corner", "e": "sb_h_double_arrow",
                  "se": "bottom_right_corner", "s": "sb_v_double_arrow", "sw": "bottom_left_corner", "w": "sb_h_double_arrow", "rot": "exchange"}

def icon_image(master, name, color, px):
    """Small line icons drawn in the theme's text colour, so no icon files or icon fonts are needed."""
    from PIL import Image, ImageDraw, ImageTk
    n = 96                                      # drawn large on a 24-unit grid, then scaled down
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = n / 24

    def line(*p, w=1.8):
        d.line([v * u for v in p], fill=color, width=int(w * u), joint="curve")

    def box(x0, y0, x1, y1, r=1.5, fill=None, w=1.8):
        d.rounded_rectangle((x0 * u, y0 * u, x1 * u, y1 * u), r * u, fill=fill,
                            outline=color, width=int(w * u))

    def poly(*p):
        d.polygon([v * u for v in p], fill=color)

    def oval(x0, y0, x1, y1, fill=None):
        d.ellipse((x0 * u, y0 * u, x1 * u, y1 * u), fill=fill, outline=color, width=int(1.8 * u))

    if name == "new":
        box(2, 5, 18, 17); line(19, 14, 19, 23); line(14.5, 18.5, 23.5, 18.5)
    elif name == "copy":
        box(8, 8, 20, 21); line(16, 4, 4, 4, 4, 17)
    elif name == "delete":
        line(4, 7, 20, 7); line(9, 7, 9, 4, 15, 4, 15, 7); line(6, 7, 7, 21, 17, 21, 18, 7); line(10, 11, 10, 17); line(14, 11, 14, 17)
    elif name in ("up", "down"):
        y0, y1 = (20, 5) if name == "up" else (4, 19)
        tip = 5 if name == "up" else -5
        line(12, y0, 12, y1); line(6, y1 + tip, 12, y1, 18, y1 + tip)
    elif name == "text":
        line(4, 7, 4, 4, 20, 4, 20, 7, w=2); line(12, 4, 12, 20, w=2); line(8, 20, 16, 20, w=2)
    elif name == "picture":
        box(2, 4, 22, 20); oval(6, 7, 10, 11); line(3, 19, 10, 13, 14, 16, 17, 12, 21, 17)
    elif name == "video":
        box(2, 4, 22, 20); poly(9, 8, 17, 12, 9, 16)
    elif name == "rect":
        box(3, 6, 21, 18)
    elif name == "oval":
        oval(3, 3, 21, 21)
    elif name == "fill":
        line(5, 12, 12, 5, 19, 12, 12, 19, 5, 12); poly(6, 12.5, 18, 12.5, 12, 18.5); oval(19, 16, 22, 21, fill=color)
    elif name == "front":
        box(3, 3, 15, 15); box(9, 9, 21, 21, fill=color)
    elif name == "justify":
        for y in (5, 10, 15, 20):
            line(3, y, 21, y)
    elif name in ("left", "center", "right"):
        for y, w in ((5, 18), (10, 11), (15, 18), (20, 11)):
            x = {"left": 3, "center": 12 - w / 2, "right": 21 - w}[name]
            line(x, y, x + w, y)
    elif name == "color":
        line(6, 15, 12, 3, 18, 15, w=2); line(8.5, 11, 15.5, 11); box(3, 18.5, 21, 22, r=1, fill=color)
    elif name == "undo":
        line(9, 4, 4, 9, 9, 14); line(4, 9, 15, 9, 19, 11, 20, 15, 19, 18, 15, 20, 10, 20)
    elif name == "redo":
        line(15, 4, 20, 9, 15, 14); line(20, 9, 9, 9, 5, 11, 4, 15, 5, 18, 9, 20, 14, 20)
    elif name == "open":
        line(3, 19, 3, 5, 9, 5, 11, 8, 20, 8, 20, 11); line(3, 19, 6, 11, 23, 11, 20, 19, 3, 19)
    elif name == "save":
        box(3, 3, 21, 21); box(7, 3, 16, 9, r=0); box(7, 13, 17, 21, r=0)
    elif name == "export":
        line(5, 11, 5, 21, 19, 21, 19, 11); line(12, 15, 12, 3); line(7.5, 7.5, 12, 3, 16.5, 7.5)
    elif name == "present":
        poly(6, 3, 21, 12, 6, 21)
    elif name == "paste":
        box(5, 5, 19, 22); box(9, 2, 15, 7, r=1, fill=color); line(9, 12, 15, 12); line(9, 16, 15, 16)
    elif name == "cut":
        oval(3, 14, 9, 20); oval(15, 14, 21, 20); line(8, 15, 17, 3); line(16, 15, 7, 3)
    elif name == "round":
        box(3, 6, 21, 18, r=5)
    elif name == "triangle":
        line(12, 4, 21, 20, 3, 20, 12, 4, 21, 20)
    elif name == "arrow":
        line(3, 9, 13, 9, 13, 4, 21, 12, 13, 20, 13, 15, 3, 15, 3, 9, 13, 9)
    elif name == "star":
        line(*(v * 18 + 3 for v in POLYGONS["star"]), 12, 3, w=1.6)
    elif name == "line":
        line(3, 20, 21, 4, w=2.4)
    elif name == "backward":
        box(9, 9, 21, 21); box(3, 3, 15, 15, fill=color)
    elif name == "align":
        line(3, 3, 3, 21); box(6, 5, 20, 10, r=1); box(6, 14, 15, 19, r=1)
    elif name == "outline":
        box(3, 3, 21, 21, w=2.8)
    elif name == "bullets":
        for y in (6, 12, 18):
            oval(3, y - 1.5, 6, y + 1.5, fill=color); line(10, y, 21, y)
    elif name == "saveas":
        box(3, 3, 17, 17); line(11, 21, 21, 11, w=3)
    elif name == "brush":
        box(5, 3, 19, 10); line(12, 10, 12, 14); box(9, 14, 15, 22, fill=color)
    elif name == "crop":
        line(7, 2, 7, 17, 22, 17, w=2); line(2, 7, 17, 7, 17, 22, w=2)
    elif name == "rotate":
        d.arc((4 * u, 4 * u, 20 * u, 20 * u), -60, 230, fill=color, width=int(2 * u)); poly(13, 2, 20, 6, 13, 10)
    elif name == "group":
        box(3, 3, 13, 13); box(11, 11, 21, 21); line(18, 3, 21, 3, 21, 6); line(3, 18, 3, 21, 6, 21)
    elif name == "ungroup":
        box(2, 2, 11, 11); box(13, 13, 22, 22)
    elif name == "audio":
        poly(3, 9, 7, 9, 13, 4, 13, 20, 7, 15, 3, 15); line(16, 8, 18, 12, 16, 16); line(18, 5, 22, 12, 18, 19)
    elif name == "back":
        line(15, 4, 7, 12, 15, 20, w=2.2)
    return ImageTk.PhotoImage(im.resize((px, px), Image.LANCZOS), master=master)

def text_box(text, y, h, size, bold=False):
    return {"type": "text", "x": 80, "y": y, "w": 800, "h": h, "text": text, "size": size, "bold": bold,
            "italic": False, "align": "center", "font": "Calibri", "color": ""}

LAYOUTS = {"Title slide": lambda: [text_box("Title", 160, 110, 54, True), text_box("Subtitle", 300, 60, 24)],
           "Title and content": lambda: [text_box("Heading", 30, 80, 40, True),
                                         dict(text_box("• First point\n• Second point", 140, 340, 26), align="left")],
           "Blank": lambda: []}

def open_studio(app, mon):
    import workspace
    space = workspace.get(app)
    space.deck_open = True
    page = space.pages.get("powerpoint:deck")
    if page is not None and page.winfo_exists():
        page.studio.mon = mon
        space.show("powerpoint:deck")
    else:
        DeckStudio(app, mon, workspace.host(app, "powerpoint:deck", mon))

class DeckStudio(deck_tools.EditTools, deck_tabs.RibbonTabs, deck_media.MediaTools,
                 deck_extras.ExtraTools, deck_runs.RunTools, deck_select.SelectTools,
                 deck_templates.TemplateTools):
    THEMES, POLYGONS = THEMES, POLYGONS

    def __init__(self, app, mon, page):
        self.app, self.mon, self.win, page.studio = app, mon, page, self
        u = self.u = sys.modules[type(app).__module__]      # the app's active theme
        self.slides = [{"theme": "Midnight", "items": LAYOUTS["Title slide"](), "notes": ""}]
        self.at, self.sel, self.history, self.future, self.clip = 0, [], [], [], []
        self.sources, self.cache, self.job, self.grab = {}, {}, None, None
        self.editing, self.typed, self.thumb_job, self.fresh = None, False, None, False
        self.picks, self.film_grab, self.clip_kind, self.clip_mark = {0}, None, None, None
        self.path, self.autosaved = None, None
        self.disk = self.disk_pending = None        # last seen state of the .pptx on disk
        self.deck_id, self.deck_name = None, None
        self.player = self.playing = self.play_job = self.tune = self.props = None
        self.shift, self.target, self.anim_job, self.tuned = {}, {}, None, False
        self.autosave_file = Path(u.DATA_DIR) / "deck_autosave.json"
        self.init_tools()
        self.recover()
        self.icons, self.marks, self.theme_cards, self.page = {}, {}, {}, page
        px = self.px = max(1.0, page.winfo_fpixels("1i") / 96)      # Windows display scaling

        self.build_top(page)
        self.build_ribbon(page)

        strip = self.frame(page, u.PANEL, side="left", fill="y")
        self.btn(strip, "New slide", self.add_slide, True, "new", "left").pack(fill="x", padx=10, pady=10)
        self.thumb_w = int(150 * px)
        self.thumb_h = self.thumb_w * 9 // 16
        self.row_h = self.thumb_h + int(14 * px)
        self.film = tk.Canvas(strip, width=self.thumb_w + int(36 * px), height=10, bg=u.PANEL, highlightthickness=0)
        self.film.pack(fill="y", expand=True)
        self.film.bind("<Configure>", lambda e: self.fit_film())
        self.film.bind("<Button-1>", self.film_press)
        self.film.bind("<B1-Motion>", self.film_drag)
        self.film.bind("<ButtonRelease-1>", self.film_release)
        self.film.bind("<Button-3>", self.film_menu)
        self.film.bind("<MouseWheel>", lambda e: (self.film.yview_scroll(-1 if e.delta > 0 else 1, "units"), "break")[1])

        self.status = tk.Label(page, bg=u.PANEL, fg=u.MUTED, anchor="w", padx=14, pady=3, font=(u.UI_FONT, 9), width=10)
        self.status.pack(side="bottom", fill="x")
        notes = self.frame(page, u.BG, side="bottom", fill="x", padx=16, pady=(0, 8))
        tk.Label(notes, text="Speaker notes", bg=u.BG, fg=u.MUTED, anchor="w",
                 font=(u.UI_FONT, 9)).pack(fill="x")
        self.notes = tk.Text(notes, height=2, width=10, bg=u.INPUT, fg=u.FG, insertbackground=u.FG,
                             relief="flat", padx=10, pady=6, undo=True, font=(u.UI_FONT, 10),
                             highlightthickness=1, highlightbackground=u.BORDER, highlightcolor=u.ACCENT_TXT)
        self.notes.pack(fill="x")
        self.notes.bind("<KeyRelease>", lambda e: self.slides[self.at].update(notes=self.notes.get("1.0", "end-1c")))
        self.notes.bind("<FocusIn>", lambda e: self.stop_edit())
        self.cv = tk.Canvas(page, bg=u.BG, highlightthickness=0, width=10, height=10,
                            insertwidth=max(2, int(2 * px)), selectborderwidth=0)
        self.cv.pack(fill="both", expand=True)
        self.start_time_bar()
        self.cv.bind("<Configure>", lambda e: self.later(self.draw))
        self.cv.bind("<Button-1>", self.press)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", self.release)
        self.cv.bind("<Double-Button-1>", self.double)
        self.cv.bind("<Motion>", self.hover)
        self.cv.bind("<Key>", self.type_key)
        self.cv.bind("<Button-3>", self.canvas_menu)
        keys = {"z": self.undo, "y": self.redo, "a": self.select_all, "c": self.copy, "x": self.cut,
                "v": self.paste, "d": self.duplicate, "s": self.save, "m": self.add_slide, "o": self.open,
                "n": self.new_deck, "b": lambda: self.toggle("bold"), "i": lambda: self.toggle("italic"),
                "u": lambda: self.toggle("underline")}
        for key, fn in keys.items():
            for k in (key, key.upper()):
                self.shortcut(f"<Control-{k}>", fn)
        for key, value in (("l", "left"), ("e", "center"), ("r", "right"), ("j", "justify")):
            for k in (key, key.upper()):
                self.shortcut(f"<Control-{k}>", lambda v=value: self.set("align", v))
        self.shortcut("<Delete>", self.remove)
        self.shortcut("<BackSpace>", self.remove)
        self.shortcut("<F2>", self.edit_selected)
        self.shortcut("<F5>", self.present)
        self.shortcut("<Shift-F5>", lambda: self.present(True))
        self.shortcut("<Return>", self.edit_selected)
        self.shortcut("<Escape>", self.deselect)
        self.shortcut("<space>", self.play_selected)
        for name, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            self.shortcut(f"<{name}>", lambda dx=dx, dy=dy: self.arrow(dx, dy))
            self.shortcut(f"<Shift-{name}>", lambda dx=dx, dy=dy: self.arrow(dx * 10, dy * 10))
        for k in "fFhH":
            self.shortcut(f"<Control-{k}>", self.find_dialog)
        self.build_zoom()
        self.enable_drop()
        self.cv.focus_set()
        self.refresh()
        self.autosave()
        self.follow_file()

    # ----- layout -----
    def build_top(self, page):
        u = self.u
        top = self.frame(page, u.CARD, side="top", fill="x")
        bar = self.frame(top, u.CARD, fill="x", padx=12, pady=(14, 8))
        self.square(bar, self.back, "back").pack(side="left", padx=(0, 6), fill="y")
        self.title_label = tk.Label(bar, text="Deck Studio", bg=u.CARD, fg=u.FG, font=(u.UI_FONT, 13, "bold"))
        self.title_label.pack(side="left", padx=(4, 14))
        for icon, fn in (("undo", self.undo), ("redo", self.redo)):
            self.square(bar, fn, icon).pack(side="left", padx=2, fill="y")
        self.btn(bar, "▾", lambda: self.popup((
            ("From the beginning        F5", self.present),
            ("From this slide     Shift+F5", lambda: self.present(True)),
            None, ("In Microsoft PowerPoint (if installed)", self.present_powerpoint))),
            True).pack(side="right", padx=(1, 0), fill="y")
        self.btn(bar, "Present", self.present, True, "present").pack(side="right", padx=(6, 0))
        labelled = []
        for text, icon, fn in (("Export ▾", "export", lambda: self.popup(self.export_entries())), ("Save as", "saveas", self.save_as),
                               ("Save", "save", self.save), ("Open", "open", self.open), ("New", "new", self.new_deck)):
            b = self.btn(bar, text, fn, icon=icon)
            b.pack(side="right", padx=2, fill="y")
            labelled.append((b, f" {text}"))
        full, narrow = [0], [False]

        def fit(e):
            full[0] = full[0] or bar.winfo_reqwidth()
            small = e.width < full[0]
            if small != narrow[0]:
                narrow[0] = small
                for b, text in labelled:
                    b.config(text="" if small else text, compound="center" if small else "left",
                             width=int(34 * self.px) if small else 0, padx=0 if small else 10)
        bar.bind("<Configure>", fit)

    def build_ribbon(self, page):
        """Office-style ribbon: tabs on top, labelled groups underneath. Groups wrap on narrow windows."""
        u = self.u
        holder = self.frame(page, u.CARD, side="top", fill="x")
        tabs = self.frame(holder, u.CARD, fill="x", padx=8)
        self.tabs, self.ribbons = {}, {}
        for name in ("Home", "Insert", "Draw", "Theme", "Transitions", "Animations"):
            cell = self.frame(tabs, u.CARD, side="left", padx=2)
            label = tk.Label(cell, text=name, bg=u.CARD, fg=u.MUTED, font=(u.UI_FONT, 10), padx=12, pady=3, cursor="hand2")
            label.pack()
            bar = tk.Frame(cell, bg=u.CARD, height=3)
            bar.pack(fill="x")
            label.bind("<Button-1>", lambda e, n=name: self.show_tab(n))
            self.tabs[name] = (label, bar)
        tk.Frame(holder, bg=u.BORDER, height=1).pack(fill="x")
        area = self.area = self.frame(holder, u.PANEL, fill="x")
        tk.Frame(holder, bg=u.BORDER, height=1).pack(fill="x")
        for name in self.tabs:
            self.ribbons[name] = tk.Frame(area, bg=u.PANEL)
        home, insert = self.ribbons["Home"], self.ribbons["Insert"]

        def column(parent):
            return self.frame(parent, u.PANEL, side="left", fill="y")

        g = self.group(home, "Clipboard")
        self.big(g, "Paste", "paste", self.paste).pack(side="left", fill="y")
        col = column(g)
        self.small(col, "Cut", "cut", self.cut, 0, 0)
        self.small(col, "Copy", "copy", self.copy, 1, 0)
        self.painter = self.flat(col, " Format Painter", self.format_painter, u.PANEL, "brush")
        self.painter.config(anchor="w")
        self.painter.grid(row=2, column=0, sticky="ew", padx=1, pady=1)

        g = self.group(home, "Slides")
        self.big(g, "New\nslide", "new", self.add_slide).pack(side="left", fill="y")
        col = column(g)
        self.small(col, "Duplicate", "copy", self.copy_slide, 0, 0)
        self.small(col, "Delete", "delete", self.drop_slide, 1, 0)
        self.small(col, "Move up", "up", lambda: self.move_slide(-1), 0, 1)
        self.small(col, "Move down", "down", lambda: self.move_slide(1), 1, 1)
        self.small(col, "Hide slide", "back", self.hide_slides, 2, 0)
        self.small(col, "Find / Replace", "text", self.find_dialog, 2, 1)

        g = self.group(home, "Font")
        row = self.frame(g, u.PANEL, side="top", fill="x", pady=(2, 1))
        self.font = self.combo(row, sorted(set(tkfont.families())), lambda v: self.set("font", v))
        self.font.config(width=18)
        self.font.pack(side="left", fill="x", expand=True, padx=1)
        self.size = self.combo(row, SIZES, lambda v: self.set("size", int(v)))
        self.size.config(width=4)
        self.size.pack(side="left", padx=1)
        for text, d in (("A▲", 1), ("A▼", -1)):
            self.flat(row, text, lambda d=d: self.grow(d), u.PANEL).pack(side="left", padx=1)
        row = self.frame(g, u.PANEL, side="top", fill="x")

        def mini(text, fn, icon=None):
            b = self.flat(row, text, fn, u.PANEL, icon)
            b.config(padx=7)
            b.pack(side="left", padx=1, fill="y")
            return b
        for key, text, style in (("bold", "B", "bold"), ("strike", "S", "overstrike"), ("italic", "I", "italic"), ("underline", "U", "underline")):
            b = self.marks[key] = mini(text, lambda k=key: self.toggle(k))
            b.config(font=("Georgia", 11, style), width=2)
        for value in ("left", "center", "right", "justify"):
            self.marks[value] = mini("", lambda v=value: self.set("align", v), value)
        mini("", self.bullets, "bullets")
        mini("1.", self.numbering)
        mini("", lambda: self.pick("color"), "color")
        mini("AA", lambda: self.case(str.upper))
        mini("aa", lambda: self.case(str.lower))

        g = self.group(home, "Paragraph / Effects")
        self.big(g, "Spacing ▾", "left", lambda: self.popup(self.paragraph_entries())).pack(side="left", fill="y")
        self.big(g, "Text FX ▾", "text", lambda: self.popup(self.text_effects())).pack(side="left", fill="y")
        self.big(g, "Shape FX ▾", "rect", lambda: self.popup(self.shape_effects())).pack(side="left", fill="y")

        g = self.group(home, "Arrange")
        col = column(g)
        self.small(col, "To front", "front", self.front, 0, 0)
        self.small(col, "To back", "backward", self.to_back, 1, 0)
        self.small(col, "Forward", "up", lambda: self.layer(1), 0, 1)
        self.small(col, "Backward", "down", lambda: self.layer(-1), 1, 1)
        self.big(g, "Align ▾", "align", lambda: self.popup(self.align_entries())).pack(side="left", fill="y")

        col = column(g)
        self.small(col, "Group", "group", self.group_objects, 0, 0)
        self.small(col, "Ungroup", "ungroup", self.ungroup_objects, 1, 0)

        g = self.group(home, "Picture / Video")
        self.big(g, "Crop", "crop", self.start_crop).pack(side="left", fill="y")
        self.big(g, "Rotate ▾", "rotate", lambda: self.popup(self.rotate_entries())).pack(side="left", fill="y")
        self.big(g, "Trim", "cut", self.trim_dialog).pack(side="left", fill="y")

        g = self.group(home, "Object")
        self.big(g, "Fill ▾", "fill", lambda: self.popup(
            (("Choose colour…", lambda: self.pick("fill")), ("No fill", lambda: self.set("fill", ""))))).pack(side="left", fill="y")
        self.big(g, "Outline ▾", "outline", lambda: self.popup(
            (("Choose colour…", lambda: self.pick("outline")), ("Thin", lambda: self.set("line_w", 2)),
             ("Medium", lambda: self.set("line_w", 5)), ("Thick", lambda: self.set("line_w", 10)),
             ("No outline", lambda: self.set("outline", ""))))).pack(side="left", fill="y")
        col = column(g)
        self.small(col, "Duplicate", "copy", self.duplicate, 0, 0)
        self.small(col, "Delete", "delete", self.remove, 1, 0)

        g = self.group(insert, "Text")
        self.big(g, "Text box", "text", self.add_text).pack(side="left", fill="y")
        g = self.group(insert, "Table")
        self.big(g, "Table", "group", self.add_table).pack(side="left", fill="y")
        g = self.group(insert, "Media")
        self.big(g, "Picture", "picture", lambda: self.media("image")).pack(side="left", fill="y")
        self.big(g, "Video", "video", lambda: self.media("video")).pack(side="left", fill="y")
        self.big(g, "Audio ▾", "audio", lambda: self.popup(self.audio_entries())).pack(side="left", fill="y")
        g = self.group(insert, "Shapes")
        for kind, label in SHAPES:
            self.big(g, label, kind, lambda k=kind: self.shape(k)).pack(side="left", fill="y")

        self.build_tabs()
        area.bind("<Configure>", lambda e: self.flow())
        self.show_tab("Home")

    def group(self, ribbon, title):
        u = self.u
        outer = tk.Frame(ribbon, bg=u.PANEL)
        tk.Frame(outer, bg=u.BORDER, width=1).pack(side="right", fill="y", pady=6)
        tk.Label(outer, text=title, bg=u.PANEL, fg=u.MUTED, font=(u.UI_FONT, 8)).pack(side="bottom")
        body = tk.Frame(outer, bg=u.PANEL)
        body.pack(side="top", padx=6, pady=(4, 0), fill="both", expand=True)
        ribbon.__dict__.setdefault("groups", []).append(outer)
        return body

    def show_tab(self, name):
        self.tab = name
        for other, (label, bar) in self.tabs.items():
            on = other == name
            label.config(fg=self.u.FG if on else self.u.MUTED, font=(self.u.UI_FONT, 10, "bold" if on else "normal"))
            bar.config(bg=self.u.ACCENT_TXT if on else self.u.CARD)
            self.ribbons[other].pack_forget()
        self.ribbons[name].pack(fill="x")
        self.flow()
        if hasattr(self, "cv"):
            if name != "Draw" and self.tool:
                self.use_tool(None)
            self.later(self.draw)

    def flow(self):
        ribbon = self.ribbons[self.tab]
        width = self.area.winfo_width()
        x = y = tall = 0
        ribbon.update_idletasks()
        for group in ribbon.groups:
            w, h = group.winfo_reqwidth(), group.winfo_reqheight()
            if x and width > 1 and x + w > width:
                x, y, tall = 0, y + tall, 0
            group.place(x=x, y=y, height=h)
            x, tall = x + w, max(tall, h)
        ribbon.config(height=max(y + tall, 1), width=1)
        ribbon.pack_propagate(False)

    # ----- widgets and keys -----
    def frame(self, parent, bg, **pack):
        f = tk.Frame(parent, bg=bg)
        f.pack(**pack)
        return f

    def icon(self, name, color=None, size=18):
        color, size = color or self.u.FG, int(size * self.px)
        if (name, color, size) not in self.icons:
            self.icons[name, color, size] = icon_image(self.win, name, color, size)
        return self.icons[name, color, size]

    def btn(self, parent, text, fn, primary=False, icon=None, compound="left"):
        b = self.app.btn(parent, text, fn, small=True, primary=primary)
        if icon:
            b.config(image=self.icon(icon, self.u.ON_ACCENT if primary else None, 16),
                     compound=compound, text=f" {text}" if text else "", pady=5, padx=10 if text else 5)
        return b

    def square(self, parent, fn, icon):
        b = self.btn(parent, "", fn)
        b.config(image=self.icon(icon, size=18), width=int(32 * self.px), height=int(24 * self.px), padx=0)
        return b

    def flat(self, parent, text, fn, bg, icon=None):
        """A ribbon button: no box until the mouse is on it."""
        u = self.u
        b = tk.Button(parent, text=text, command=fn, bg=bg, fg=u.FG, activebackground=u.BTN_HOVER,
                      activeforeground=u.FG, relief="flat", bd=0, highlightthickness=0, cursor="hand2",
                      font=(u.UI_FONT, 9), padx=6, pady=2, takefocus=0)
        if icon:
            b.config(image=self.icon(icon, size=16), compound="left")
        b.tones = (bg, u.BTN_HOVER)
        b.bind("<Enter>", lambda e: b.config(bg=b.tones[1]))
        b.bind("<Leave>", lambda e: b.config(bg=b.tones[0]))
        return b

    def big(self, parent, text, icon, fn):
        b = self.flat(parent, text, fn, self.u.PANEL)
        b.config(image=self.icon(icon, size=26), compound="top", padx=8)
        return b

    def small(self, parent, text, icon, fn, row, column):
        b = self.flat(parent, f" {text}", fn, self.u.PANEL, icon)
        b.config(anchor="w")
        b.grid(row=row, column=column, sticky="ew", padx=1, pady=1)

    def combo(self, parent, values, fn):
        c = ttk.Combobox(parent, values=values, width=8, state="readonly")
        c.bind("<<ComboboxSelected>>", lambda e: (self.cv.focus_set(), fn(c.get())))
        return c

    def shortcut(self, sequence, fn):
        def run(e):
            if isinstance(e.widget, (tk.Text, tk.Entry, ttk.Entry)):
                return None                 # typing keeps its normal keys
            if e.widget is self.film and self.film_key(e):
                return "break"
            fn()
            return "break"
        self.win.bind(sequence, run)

    def popup(self, entries, x=None, y=None):
        u = self.u
        menu = self.menu = tk.Menu(self.win, tearoff=0, bg=u.CARD, fg=u.FG, activebackground=u.BTN_HOVER,
                                   activeforeground=u.FG, relief="flat", bd=1, font=(u.UI_FONT, 10))
        for entry in entries:
            if entry is None:
                menu.add_separator()
            else:
                menu.add_command(label=entry[0], command=entry[1])
        menu.tk_popup(x or self.win.winfo_pointerx(), y or self.win.winfo_pointery())

    def canvas_menu(self, e):
        x, y = self.point(e)
        hit = self.hit(x, y, 4 / self.k)
        if hit is None:
            self.stop_edit()
            self.sel = []
        elif hit not in self.sel:
            self.stop_edit()
            self.sel = self.members(hit)
        self.cv.focus_set()
        self.outline()
        self.sync()
        if self.editing is not None:
            entries = [("Cut", lambda: self.clip_text(True)), ("Copy", lambda: self.clip_text(False)),
                       ("Paste", self.paste_text), ("Select all", lambda: self.select_range(0, len(self.editing["text"])))]
        elif hit is None:
            entries = [("Paste", self.paste), ("Select all", self.select_all), None,
                       ("New slide", self.add_slide), ("Add text box", self.add_text)]
        else:
            entries = [("Cut", self.cut), ("Copy", self.copy), ("Paste", self.paste), ("Duplicate", self.duplicate),
                       ("Delete", self.remove), None, ("Bring to front", self.front), ("Bring forward", lambda: self.layer(1)),
                       ("Send backward", lambda: self.layer(-1)), ("Send to back", self.to_back)]
            entries += [None, ("Group", self.group_objects), ("Ungroup", self.ungroup_objects),
                        ("Format Painter", self.format_painter)]
            if self.items()[hit]["type"] == "text":
                entries = [("Edit text", self.edit_selected), None] + entries
            elif self.items()[hit]["type"] in ("image", "video", "audio"):
                item = self.items()[hit]
                extra = [("Properties…", lambda: self.open_props(item))]
                if item["type"] != "image":
                    extra.insert(0, ("Play / Pause", lambda: self.play(item)))
                if item["type"] != "audio":
                    extra.insert(0, ("Crop", self.start_crop))
                    if any(item.get("crop", ())):
                        extra.insert(1, ("Reset crop", self.reset_crop))
                if item["type"] != "audio":
                    extra += [("Rotate right 90°", lambda: self.rotate_by(90)),
                              ("Flip vertical", lambda: self.flip_by("flipv"))]
                entries = extra + [None] + entries
                if item["type"] == "video":
                    entries.insert(0, ("Trim video…", lambda: self.trim_dialog(item)))
            elif self.items()[hit]["type"] == "table":
                entries = self.table_entries(self.items()[hit], x, y) + [None] + entries
        self.popup(entries, e.x_root, e.y_root)

    def adjust_background(self):
        if not self.slides[self.at].get("bgimage"):
            return self.background_picture()
        self.stop_edit()
        self.sel = []
        self.draw()
        self.open_props(None)

    def play_selected(self):
        if len(self.sel) == 1 and self.picked()[0]["type"] in ("video", "audio"):
            self.play(self.picked()[0])

    def back(self):
        self.stop_edit()
        self.record()
        self.stop_play()
        self.close_props()
        self.close_gallery()
        self.stop_preview()
        self.win.space.deck_open = False
        self.win.space.open("powerpoint")

    # ----- editing -----
    def keep(self):
        self.history = self.history[-49:] + [json.dumps(self.slides)]
        self.future, self.typed = [], False

    def step(self, take, give):
        if take:
            give.append(json.dumps(self.slides))
            self.slides = json.loads(take.pop())
            self.at, self.sel = min(self.at, len(self.slides) - 1), []
            self.picks = {self.at}
            self.refresh()

    def undo(self):
        self.time_travel(self.history, self.future)

    def redo(self):
        self.time_travel(self.future, self.history)

    def time_travel(self, take, give):
        n = self.edit_index()
        self.stop_edit()
        self.step(take, give)
        if n is not None and n < len(self.items()) and self.items()[n]["type"] == "text":
            self.start_edit(n)              # stay in the text box while undoing typing

    def items(self):
        return self.slides[self.at]["items"]

    def picked(self):
        return [self.items()[n] for n in self.sel]

    def changed(self):
        self.draw()
        self.thumb(self.at)

    def deselect(self):
        self.stop_preview()
        if self.tool:
            return self.use_tool(None)
        if self.cropping:
            return self.end_crop(cancel=True)
        if self.brush:
            return self.format_painter()
        self.sel = []
        self.draw()

    def set(self, key, value):
        if self.sel:
            if self.format_words(key, value):
                return
            self.keep()
            for it in self.picked():
                it[key] = value(it) if callable(value) else value
            self.changed()

    def toggle(self, key):
        self.set(key, lambda it: not it.get(key))

    def case(self, fn):
        self.set("text", lambda it: fn(it.get("text", "")))

    def grow(self, d):
        def step(it):
            size = it.get("size", 24)
            return (next((v for v in SIZES if v > size), size) if d > 0
                    else next((v for v in reversed(SIZES) if v < size), size))
        self.set("size", step)

    def bullets(self):
        texts = [i for i in self.picked() if i["type"] == "text"]
        for i in texts:
            i["text"] = "\n".join(deck_extras.NUMBER.sub("", line) for line in i["text"].split("\n"))
        if not texts:
            return
        on = not all(line.startswith("• ") for i in texts for line in i["text"].split("\n"))
        self.keep()
        for i in texts:
            lines = [line[2:] if line.startswith("• ") else line for line in i["text"].split("\n")]
            i["text"] = "\n".join(("• " if on else "") + line for line in lines)
            if on:
                i["align"] = "left"
        self.changed()

    def align_entries(self):
        def to(axis, where):
            def run():
                if not self.sel:
                    return
                self.keep()
                for unit in self.units(self.expand(self.sel)):       # a group moves as one
                    things = [self.items()[n] for n in unit]
                    boxes = [deck_media.bounds(i) for i in things]
                    low, high = min(b[axis] for b in boxes), max(b[axis + 2] for b in boxes)
                    move = ((960, 540)[axis] - (high - low)) * where - low
                    for i in things:
                        i["xy"[axis]] += move
                self.changed()
            return run
        return (("Left", to(0, 0)), ("Center", to(0, .5)), ("Right", to(0, 1)),
                None, ("Top", to(1, 0)), ("Middle", to(1, .5)), ("Bottom", to(1, 1)))

    def reorder(self, order):
        chosen = self.picked()
        self.keep()
        self.items()[:] = order
        self.sel = [n for n, i in enumerate(self.items()) if any(i is c for c in chosen)]
        self.changed()

    def to_back(self):
        if self.sel:
            self.sel = self.expand(self.sel)
            self.reorder(self.picked() + [i for n, i in enumerate(self.items()) if n not in self.sel])

    def layer(self, d):
        """One step forward or back; a group moves, and is jumped over, as one."""
        if self.sel:
            self.sel = self.expand(self.sel)
            units = self.units(range(len(self.items())))
            chosen = {m for m, unit in enumerate(units) if unit[0] in self.sel}
            for m in sorted(chosen, reverse=d > 0):
                to = m + d
                if 0 <= to < len(units) and to not in chosen:
                    units[m], units[to] = units[to], units[m]
                    chosen.remove(m)
                    chosen.add(to)
            self.reorder([self.items()[n] for unit in units for n in unit])

    def add_text(self):
        self.add(text_box("New text", 220, 80, 28))
        self.start_edit(self.sel[0])

    def pick(self, key):
        color = colorchooser.askcolor(parent=self.win)[1]
        if color:
            self.set(key, color)

    def add(self, *new):
        self.stop_edit()
        self.regroup(new)
        self.keep()
        self.items().extend(new)
        self.sel = list(range(len(self.items()) - len(new), len(self.items())))
        self.cv.focus_set()
        self.changed()

    def shape(self, kind):
        w, h = (400, 8) if kind == "line" else (240, 160) if kind not in ("oval", "star", "triangle") else (180, 180)
        self.add({"type": kind, "x": (960 - w) / 2, "y": (540 - h) / 2, "w": w, "h": h, "fill": ACCENT})

    def media(self, kind):
        types = "*.mp4 *.mov *.avi *.wmv *.mkv" if kind == "video" else "*.png *.jpg *.jpeg *.bmp *.gif"
        path = filedialog.askopenfilename(parent=self.win, filetypes=[(kind.title(), types)])
        if path:
            item = {"type": kind, "x": 280, "y": 135, "w": 480, "h": 270, "path": path}
            if kind == "video":
                item["autoplay"] = False            # plays only when asked
            self.add(item)

    def to_clipboard(self, kind, data, text):
        """Remember the copy here, and put its words on the Windows clipboard so other apps can paste them."""
        self.clip, self.clip_kind = json.loads(json.dumps(data)), kind
        self.clip_mark = text or f"[TanghalDeck {kind}]"
        self.cv.clipboard_clear()
        self.cv.clipboard_append(self.clip_mark)

    def copy(self):
        if self.editing is not None:
            return self.clip_text(False)
        if self.sel:
            self.to_clipboard("items", self.picked(), "\n".join(i["text"] for i in self.picked() if i["type"] == "text"))

    def clip_text(self, cut):
        span = self.selection()
        if span:
            self.cv.clipboard_clear()
            self.cv.clipboard_append(self.editing["text"][span[0]:span[1]])
            if cut:
                self.replace("")

    def paste_text(self):
        try:
            self.replace(self.cv.clipboard_get().replace("\r\n", "\n"))
        except tk.TclError:
            pass                                  # nothing to paste

    def outside_picture(self):
        """A screenshot or picture copied in another program, saved beside the app's data."""
        try:
            from PIL import Image, ImageGrab
            picture = ImageGrab.grabclipboard()
            if not isinstance(picture, Image.Image):
                return None
            folder = Path(self.u.DATA_DIR) / "deck_images"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"pasted_{time.time_ns()}.png"
            picture.save(path)
            return str(path), picture.size
        except Exception:
            return None

    def cut(self):
        if self.editing is not None:
            return self.clip_text(True)
        if self.sel:
            self.copy()
            self.remove()

    def paste(self):
        if self.editing is not None:
            return self.paste_text()
        try:
            text = self.cv.clipboard_get().replace("\r\n", "\n")
        except tk.TclError:
            text = None
        if self.clip_mark and text == self.clip_mark:
            if self.clip_kind == "slides":
                return self.paste_slides(self.clip)
            new = json.loads(json.dumps(self.clip))
            taken = {(i["x"], i["y"]) for i in self.items()}
            for i in new:                       # same spot on another slide, nudged if it would hide one
                while (i["x"], i["y"]) in taken:
                    i["x"], i["y"] = i["x"] + 20, i["y"] + 20
            return self.add(*new)
        picture = self.outside_picture()
        if picture:
            path, (w, h) = picture
            k = min(1, 720 / w, 420 / h)
            self.add({"type": "image", "x": (960 - w * k) / 2, "y": (540 - h * k) / 2, "w": w * k, "h": h * k, "path": path})
        elif text and text.strip():
            self.add(dict(text_box(text, 180, 180, 28), align="left"))

    def duplicate(self):
        if self.sel:
            self.add(*[dict(i, x=i["x"] + 20, y=i["y"] + 20) for i in json.loads(json.dumps(self.picked()))])

    def select_all(self):
        self.sel = list(range(len(self.items())))
        self.draw()

    def arrow(self, dx, dy):
        if self.sel:
            self.keep()
            for it in self.picked():
                it["x"] += dx
                it["y"] += dy
            self.changed()
        else:
            self.go(self.at + (1 if dx + dy > 0 else -1))

    def front(self):
        if self.sel:
            self.sel = self.expand(self.sel)
            self.keep()
            top = self.picked()
            self.items()[:] = [i for n, i in enumerate(self.items()) if n not in self.sel] + top
            self.sel = list(range(len(self.items()) - len(top), len(self.items())))
            self.changed()

    def remove(self):
        if self.sel:
            self.keep()
            self.items()[:] = [i for n, i in enumerate(self.items()) if n not in self.sel]
            self.sel = []
            self.changed()

    def theme(self, name):
        if self.slides[self.at]["theme"] == name:
            return
        self.keep()
        self.slides[self.at]["theme"] = name
        self.changed()

    def background(self, **values):
        self.keep()
        self.slides[self.at].update(values)
        self.changed()

    def background_colour(self):
        color = colorchooser.askcolor(parent=self.win)[1]
        if color:
            self.background(bg=color, bgimage="", bgadjust={})

    def background_picture(self):
        path = filedialog.askopenfilename(parent=self.win, filetypes=[("Image", "*.png *.jpg *.jpeg *.bmp *.gif")])
        if path:
            self.background(bgimage=path, bgadjust={})
            self.adjust_background()

    def background_reset(self):
        self.background(bg="", bgimage="", bgadjust={})

    def apply_to_all(self):
        """This slide's theme and background on every slide."""
        self.keep()
        source = self.slides[self.at]
        for slide in self.slides:
            slide.update(theme=source["theme"], bg=source.get("bg", ""), bgimage=source.get("bgimage", ""),
                         bgadjust=dict(source.get("bgadjust", {})))
        self.refresh()

    def layout(self, name):
        if not self.items() or messagebox.askyesno("Layout", "Replace this slide's content?", parent=self.win):
            self.keep()
            self.slides[self.at]["items"], self.sel = LAYOUTS[name](), []
            self.changed()

    def add_slide(self, slide=None):
        self.paste_slides([slide or {"theme": self.slides[self.at]["theme"], "bg": self.slides[self.at].get("bg", ""),
                                     "bgimage": self.slides[self.at].get("bgimage", ""),
                                     "bgadjust": dict(self.slides[self.at].get("bgadjust", {})),
                                     "items": LAYOUTS["Title and content"](), "notes": ""}])

    def paste_slides(self, slides):
        self.stop_edit()
        self.keep()
        new = json.loads(json.dumps(slides))
        at = max(self.chosen_slides()) + 1
        self.slides[at:at] = new
        self.at, self.sel, self.picks = at, [], set(range(at, at + len(new)))
        self.refresh()

    def chosen_slides(self):
        return sorted({n for n in self.picks if n < len(self.slides)} | {self.at})

    def copy_slides(self):
        data = [self.slides[n] for n in self.chosen_slides()]
        self.to_clipboard("slides", data, "")

    def cut_slides(self):
        if len(self.chosen_slides()) < len(self.slides):
            self.copy_slides()
            self.drop_slide()

    def copy_slide(self):
        self.paste_slides([self.slides[n] for n in self.chosen_slides()])

    def drop_slide(self):
        gone = self.chosen_slides()
        if len(gone) >= len(self.slides):
            gone = gone[1:]                     # a deck always keeps one slide
        if gone:
            self.stop_edit()
            self.keep()
            self.slides = [s for n, s in enumerate(self.slides) if n not in gone]
            self.at, self.sel = min(gone[0], len(self.slides) - 1), []
            self.picks = {self.at}
            self.refresh()

    def move_slide(self, d):
        chosen = self.chosen_slides()
        if 0 <= chosen[0] + d and chosen[-1] + d < len(self.slides):
            self.drop_at(chosen[0] + d if d < 0 else chosen[-1] + 2)

    def drop_at(self, gap):
        """Move the chosen slides so they sit before the slide that is now at position gap."""
        chosen = self.chosen_slides()
        moving = [self.slides[n] for n in chosen]
        rest = [s for n, s in enumerate(self.slides) if n not in chosen]
        to = gap - sum(n < gap for n in chosen)
        order = rest[:to] + moving + rest[to:]
        if any(a is not b for a, b in zip(order, self.slides)):
            self.stop_edit()
            before = self.spots()
            current = self.slides[self.at]
            self.keep()
            self.slides = order
            self.at = next(n for n, s in enumerate(order) if s is current)
            self.picks, self.sel = set(range(to, to + len(moving))), []
            self.refresh()
            self.reveal()
            self.glide(before)
            return True

    def reveal(self):
        """Scroll the thumbnail list only when the current slide is out of sight."""
        total = max(len(self.slides) * self.row_h + 8, self.film.winfo_height())
        top, height = self.film.canvasy(0), self.film.winfo_height()
        y = self.at * self.row_h
        if y < top:
            self.film.yview_moveto(y / total)
        elif y + self.row_h > top + height:
            self.film.yview_moveto((y + self.row_h + 8 - height) / total)

    def go(self, n):
        if 0 <= n < len(self.slides):
            old, self.picks = self.chosen_slides(), {n}
            if n != self.at:
                self.stop_edit()
                self.at, self.sel = n, []
                self.show_notes()
                self.draw()
            for i in set(old) | {n}:
                if i < len(self.slides):
                    self.thumb(i)
            self.reveal()

    def row_at(self, e):
        return int(self.film.canvasy(e.y) // self.row_h)

    def film_press(self, e):
        self.stop_edit()
        self.film.focus_set()
        self.sel = []
        self.outline()
        n = self.row_at(e)
        if not 0 <= n < len(self.slides):
            return
        old = set(self.chosen_slides())
        if e.state & 0x4:                                   # Ctrl picks several
            self.picks = old ^ {n} or {n}
            self.at = n if n in self.picks else min(self.picks)
        elif e.state & 0x1:                                 # Shift picks a run
            self.picks = set(range(min(self.at, n), max(self.at, n) + 1))
        else:
            if n not in old:
                self.picks = {n}
            self.at = n
        self.film_grab = dict(y=e.y, at=e.y, n=n, gap=None, plain=not e.state & 0x5,
                              hold=self.film.canvasy(e.y) - n * self.row_h)
        self.show_notes()
        self.draw()
        for i in old | self.picks:
            self.thumb(i)

    def film_drag(self, e):
        g = self.film_grab
        if not g or (g["gap"] is None and abs(e.y - g["y"]) < 8):
            return
        g["at"] = e.y
        self.film.config(cursor="fleur")
        self.place_drag()

    def film_release(self, e):
        g, self.film_grab = self.film_grab, None
        self.film.config(cursor="")
        if not g:
            return
        if g["gap"] is not None:
            if not self.drop_at(g["gap"]):              # same order as before: slide back
                self.target.update({n: 0 for n in self.shift})
                self.animate()
        elif g["plain"]:
            self.go(g["n"])

    def film_menu(self, e):
        n = self.row_at(e)
        if 0 <= n < len(self.slides) and n not in self.chosen_slides():
            self.go(n)
        self.film.focus_set()
        self.popup((("New slide", self.add_slide), ("Hide / Unhide slide", self.hide_slides), None, ("Cut", self.cut_slides), ("Copy", self.copy_slides),
                    ("Paste", self.paste), ("Duplicate", self.copy_slide), ("Delete", self.drop_slide), None,
                    ("Move up", lambda: self.move_slide(-1)), ("Move down", lambda: self.move_slide(1))), e.x_root, e.y_root)

    def film_key(self, e):
        """With the thumbnail list active, the usual keys act on slides."""
        key, ctrl = e.keysym.lower(), e.state & 0x4
        actions = {"delete": self.drop_slide, "backspace": self.drop_slide, "return": self.add_slide,
                   "up": lambda: self.go(self.at - 1), "down": lambda: self.go(self.at + 1)}
        if ctrl:
            actions = {"c": self.copy_slides, "x": self.cut_slides, "d": self.copy_slide,
                       "a": self.all_slides, "up": lambda: self.move_slide(-1), "down": lambda: self.move_slide(1)}
        if key in actions:
            actions[key]()
            return True
        return False

    def all_slides(self):
        self.picks = set(range(len(self.slides)))
        self.refresh()

    # ----- drawing -----
    def source(self, i):
        """Each picture, or first video frame, is read from disk only once."""
        path, start = i["path"], i.get("start", 0) if i["type"] == "video" else 0
        key = (path, start) if start else path
        if key not in self.sources:
            from PIL import Image
            if i["type"] == "video":
                import imageio_ffmpeg
                reader = imageio_ffmpeg.read_frames(path, input_params=["-ss", str(start)] if start else None)
                size = next(reader)["size"]
                picture = Image.frombytes("RGB", size, next(reader))
                reader.close()
            else:
                picture = Image.open(path).convert("RGBA")
            picture.thumbnail((1600, 1600))
            self.sources[key] = picture
        return self.sources[key]

    def render(self, cv, slide, k, ox, oy, fast=None, only=None, group=""):
        bg, ink = THEMES[slide["theme"]]
        bg = slide.get("bg") or bg
        if only is None:
            cv.create_rectangle(ox, oy, ox + 960 * k, oy + 540 * k, fill=bg, outline="", tags=group)
            if slide.get("bgimage"):
                self.picture(cv, dict(slide.get("bgadjust", {}), type="image", path=slide["bgimage"]),
                             ox, oy, 960 * k, 540 * k,
                             ("bg", group), ink, False)
        for n, i in enumerate(slide["items"]):
            if only is not None and n not in only:
                continue
            if cv is self.cv and self.cropping and i is self.cropping["item"]:
                continue                                    # draw_crop shows it instead
            x, y, w, h, tag = ox + i["x"] * k, oy + i["y"] * k, i["w"] * k, i["h"] * k, (f"o{n}", group)
            edge = i.get("outline", "")
            paint = dict(fill=i.get("fill", ""), outline=edge, width=max(1, i.get("line_w", 2) * k) if edge else 0, tags=tag)
            if i["type"] == "table":
                self.show_table(cv, i, x, y, k, tag, ink)
            elif deck_extras.rich(i) and not (cv is self.cv and i is self.editing):
                self.show_rich(cv, i, x, y, k, tag, ink)
            elif i["type"] == "ink":
                points = [c for a, b in i["points"] for c in (x + a * w, y + b * h)]
                cv.create_line(*(points if len(points) > 2 else points * 2), fill=i["color"], capstyle="round",
                               joinstyle="round", width=max(1, i["line_w"] * k),
                               stipple="gray50" if i.get("marker") else "", tags=tag)
            elif i["type"] == "text":
                if paint["fill"] or edge:
                    cv.create_rectangle(x, y, x + w, y + h, **paint)
                side = "left" if i["align"] == "justify" else i["align"]      # Tk has no justify
                ax = {"left": x, "right": x + w}.get(side, x + w / 2)
                style = " ".join(name for name in ("bold", "italic", "underline") if i.get(name))
                style += " overstrike" if i.get("strike") else ""
                words = cv.create_text(ax, y, text=i["text"], width=w, justify=side, fill=i["color"] or ink,
                               tags=tag + ("txt",), anchor={"left": "nw", "right": "ne"}.get(side, "n"),
                               font=(i["font"], -max(2, int(i["size"] * k)), style))
                part = {"middle": .5, "bottom": 1}.get(i.get("valign"), 0)
                if part:
                    bx = cv.bbox(words)
                    cv.move(words, 0, max(0, h - (bx[3] - bx[1])) * part if bx else 0)
            elif i["type"] in ("image", "video"):
                self.picture(cv, i, x, y, w, h, tag, ink, n == fast)
            elif i["type"] == "audio":
                cv.create_oval(x, y, x + w, y + h, fill=ACCENT, outline="#ffffff", width=2, tags=tag)
                speaker = (.24, .38, .36, .38, .52, .24, .52, .76, .36, .62, .24, .62)
                cv.create_polygon([x + v * w if j % 2 == 0 else y + v * h for j, v in enumerate(speaker)],
                                  fill="#ffffff", tags=tag)
                for r in (.14, .24):
                    cv.create_arc(x + w * (.52 - r), y + h * (.5 - r), x + w * (.52 + r), y + h * (.5 + r),
                                  start=-50, extent=100, style="arc", outline="#ffffff", width=2, tags=tag)
            elif i["type"] in POLYGONS:
                cv.create_polygon([x + v * w if j % 2 == 0 else y + v * h for j, v in enumerate(POLYGONS[i["type"]])], **paint)
            elif i["type"] == "round":
                r = min(w, h) * .17
                cv.create_polygon(x + r, y, x + r, y, x + w - r, y, x + w - r, y, x + w, y, x + w, y + r, x + w, y + r,
                                  x + w, y + h - r, x + w, y + h - r, x + w, y + h, x + w - r, y + h, x + w - r, y + h,
                                  x + r, y + h, x + r, y + h, x, y + h, x, y + h - r, x, y + h - r,
                                  x, y + r, x, y + r, x, y, smooth=True, **paint)
            else:
                make = cv.create_oval if i["type"] == "oval" else cv.create_rectangle
                make(x, y, x + w, y + h, **paint)

    def picture(self, cv, i, x, y, w, h, tag, ink, quick):
        # a playing video is redrawn (resize, move, adjust) with its current frame, not the first one
        angle = i.get("angle", 0)
        spot = dict(image=None, anchor="center" if angle else "nw", tags=tag + ("pic",))
        at = (x + w / 2, y + h / 2) if angle else (x, y)
        if cv is self.cv and i is self.playing and self.frame_now is not None:
            spot["image"] = self.live_photo(i, w, h)
            cv.create_image(*at, **spot)
            return
        try:
            from PIL import Image, ImageTk
            key = (i["path"], max(1, int(w)), max(1, int(h)), quick, deck_media.adjusted(i),
                   tuple(i.get("crop", ())), angle, i.get("start", 0))
            if key not in self.cache:
                if len(self.cache) > 60:
                    self.cache.clear()
                small = deck_media.cropped(self.source(i), i).resize(key[1:3], Image.NEAREST if quick else Image.LANCZOS)
                self.cache[key] = ImageTk.PhotoImage(deck_media.rotated(deck_media.apply(small, i), i), master=cv)
            spot["image"] = self.cache[key]
            cv.create_image(*at, **spot)
            cv.images = getattr(cv, "images", {})
            cv.images[tag] = self.cache[key]         # tag holds (object, slide group)
            if i["type"] == "video":
                cv.create_text(x + w / 2, y + h / 2, text="▶", fill="#ffffff", tags=tag + ("playmark",),
                               font=("Segoe UI", -max(8, int(h * .18))))
        except Exception:
            cv.create_rectangle(x, y, x + w, y + h, outline=ink, tags=tag)
            cv.create_text(x + 4, y + 4, text="Cannot preview", anchor="nw", fill=ink, tags=tag)

    def outline(self):
        self.cv.delete("sel")
        k, (ox, oy), editing = self.k, self.origin, self.edit_index()
        # a grey app accent would vanish on the slide, so then mix one from the slide's own text colour
        ink = THEMES[self.slides[self.at]["theme"]][1]
        accent = self.u.ACCENT if self.u.ACCENT.lower() != "#4d4d4d" else self.u.mix(ink, "#808080", 0.5)
        if self.cropping:
            return
        for n in self.sel:
            i = self.items()[n]
            corners = [(ox + a * k, oy + b * k) for a, b in deck_media.corners(i)]
            self.cv.create_polygon(corners, outline=accent, fill="", width=2, tags="sel",
                                   dash=(6, 4) if n == editing else ())
            if len(self.sel) == 1:
                r = int(5 * self.px)
                spots = [deck_media.turn(i["x"] + i["w"] * fx, i["y"] + i["h"] * fy, i) for fx, fy in HANDLES.values()]
                if i["type"] in deck_tools.TURNABLE:
                    top = deck_media.turn(i["x"] + i["w"] / 2, i["y"], i)
                    stem = self.rotate_spot(i)
                    self.cv.create_line(ox + top[0] * k, oy + top[1] * k, ox + stem[0] * k, oy + stem[1] * k,
                                        fill=accent, tags="sel")
                    spots.append(stem)
                for a, b in spots:
                    cx, cy = ox + a * k, oy + b * k
                    self.cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#ffffff", outline=accent, width=2, tags="sel")

    def draw(self):
        cv = self.cv
        n = self.edit_index()
        if n is None:
            self.editing = None
        selected = None
        if n is not None and cv.find_withtag(f"o{n}&&txt") and cv.select_item():
            selected = (cv.index(cv.select_item(), "sel.first"), cv.index(cv.select_item(), "sel.last"))
        cursor = self.cursor() if n is not None and cv.find_withtag(f"o{n}&&txt") else None
        cv.select_clear()
        self.stop_preview()
        cv.delete("all")
        W, H = cv.winfo_width(), cv.winfo_height()
        k, self.origin = self.view(W, H)
        self.k, (ox, oy) = k, self.origin
        if self.cropping and not (len(self.sel) == 1 and self.sel[0] < len(self.items())
                                  and self.picked()[0] is self.cropping["item"]):
            self.cropping = None                            # deleted, undone or another slide
        cv.create_rectangle(ox + 5, oy + 6, ox + 960 * k + 5, oy + 540 * k + 6, fill=self.u.BORDER, outline="")
        self.render(cv, self.slides[self.at], k, ox, oy)
        if n is not None:
            item = self.text_item()
            ink = self.editing["color"] or THEMES[self.slides[self.at]["theme"]][1]
            cv.config(insertbackground=ink, selectbackground=self.u.mix(ink, THEMES[self.slides[self.at]["theme"]][0], 0.65),
                      selectforeground=ink)
            cv.focus(item)
            cv.icursor(item, cursor if cursor is not None else "end")
            if selected:
                cv.select_from(item, selected[0])
                cv.select_to(item, selected[1])
        else:
            cv.focus("")
        self.outline()
        self.badges()
        if self.cropping:
            self.draw_crop()
        self.sync()

    def sync(self):
        """The ribbon and side panel show what is selected now."""
        u = self.u
        text = next((i for i in reversed(self.picked()) if i["type"] == "text"), None)
        self.font.set(text["font"] if text else "Calibri")
        self.size.set(text["size"] if text else "")
        for key, button in self.marks.items():
            on = bool(text) and (text["align"] == key if key in ("left", "center", "right", "justify") else text.get(key))
            button.tones = (u.ROW_CUR if on else u.PANEL, u.BTN_HOVER)
            button.config(bg=button.tones[0])
        self.painter.tones = (u.ROW_CUR if self.brush else u.PANEL, u.BTN_HOVER)
        self.painter.config(bg=self.painter.tones[0])
        theme = self.slides[self.at]["theme"]
        for name, card in self.theme_cards.items():
            color = u.ACCENT_TXT if name == theme else u.BORDER
            card.config(highlightbackground=color, highlightcolor=color)
        self.status.config(text=f"Slide {self.at + 1} of {len(self.slides)}      " + (
            "Cropping: drag the black handles. Enter or click outside to finish, Esc to cancel."
            if self.cropping else
            "Format Painter: click the object to give it the copied style. Esc to cancel."
            if self.brush else
            "Typing: Esc to finish, Enter for a new line. Drag the dashed border to move the box."
            if self.editing is not None else
            "Click the words to type. Click elsewhere on a box to select it (Ctrl+C, Backspace). "
            "Right-click for more."))
        self.sync_tabs()
        self.retitle()
        self.follow_props()

    def thumb(self, n):
        film, px = self.film, self.px
        tag, x, y = f"s{n}", int(26 * px), n * self.row_h + int(7 * px)
        film.delete(tag)
        self.shift.pop(n, None)
        self.target.pop(n, None)
        if hasattr(film, "images"):
            for key in [k for k in film.images if k[1] == tag]:
                del film.images[key]
        current = n == self.at or n in self.picks
        self.render(film, self.slides[n], self.thumb_w / 960, x, y, group=tag)
        if self.slides[n].get("hidden"):
            film.create_rectangle(x, y, x + self.thumb_w, y + self.thumb_h, fill="#000000", stipple="gray50",
                                  outline="", tags=tag)
            film.create_text(x + self.thumb_w / 2, y + self.thumb_h / 2, text="HIDDEN", fill="#ffffff",
                             font=(self.u.UI_FONT, 10, "bold"), tags=tag)
        film.create_rectangle(x - 3, y - 3, x + self.thumb_w + 2, y + self.thumb_h + 2, width=3 if current else 1,
                              outline=self.u.ACCENT_TXT if current else self.u.BORDER, tags=tag)
        if self.slides[n].get("transition", {}).get("name", "None") != "None" or deck_fx.steps_of(self.slides[n]["items"]):
            film.create_text(int(12 * px), y + int(24 * px), text="★", tags=tag, fill=self.u.ACCENT_TXT)
        film.create_text(int(12 * px), y + int(8 * px), text=str(n + 1), tags=tag,
                         fill=self.u.FG if current else self.u.MUTED, font=(self.u.UI_FONT, 9))
        self.retitle()

    def show_notes(self):
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", self.slides[self.at]["notes"])
        self.notes.edit_reset()

    def refresh(self):
        self.film.delete("all")
        self.shift.clear()
        self.target.clear()
        for n in range(len(self.slides)):
            self.thumb(n)
        self.fit_film()
        self.show_notes()
        self.draw()

    def fit_film(self):
        tall = max(len(self.slides) * self.row_h + 8, self.film.winfo_height())
        self.film.configure(scrollregion=(0, 0, 0, tall), yscrollincrement=self.row_h // 2)

    def later(self, fn):
        if not self.job:            # at most one redraw per frame
            def run():
                self.job = None
                fn()
            self.job = self.cv.after(16, run)

    # ----- mouse: move existing canvas objects instead of redrawing the slide -----
    def point(self, e):
        return (e.x - self.origin[0]) / self.k, (e.y - self.origin[1]) / self.k

    def hit(self, x, y, pad=0):
        return next((n for n, i in reversed(list(enumerate(self.items())))
                     if deck_media.contains(i, x, y, pad)), None)

    def handle_at(self, x, y):
        """Name of the resize handle under the mouse (one object selected)."""
        if len(self.sel) != 1:
            return None
        i, r = self.items()[self.sel[0]], 9 * self.px / self.k
        if i["type"] in deck_tools.TURNABLE:
            a, b = self.rotate_spot(i)
            if abs(x - a) < r and abs(y - b) < r:
                return "rot"
        for name, (fx, fy) in HANDLES.items():
            a, b = deck_media.turn(i["x"] + i["w"] * fx, i["y"] + i["h"] * fy, i)
            if abs(x - a) < r and abs(y - b) < r:
                return name
        return None

    def on_words(self, n, e):
        """Is the mouse on the letters of text box n (not just somewhere inside the box)?"""
        if self.items()[n]["type"] != "text" or not self.items()[n]["text"].strip():
            return False
        found = self.cv.find_withtag(f"o{n}&&(txt||rich)")
        if not found:
            return False
        x0, y0, x1, y1 = self.cv.bbox(found[0])
        i = self.items()[n]
        left, top = self.origin[0] + i["x"] * self.k, self.origin[1] + i["y"] * self.k
        right, bottom, m = left + i["w"] * self.k, top + i["h"] * self.k, 7
        return max(x0, left + m) <= e.x <= min(x1, right - m) and max(y0, top + m) <= e.y <= min(y1, bottom - m)

    def inside_editor(self, x, y):
        """Inside the text box being typed in, away from its border (the border moves the box)."""
        i, m = self.editing, 7 / self.k
        return i is not None and i["x"] + m < x < i["x"] + i["w"] - m and i["y"] + m < y < i["y"] + i["h"] - m

    def hover(self, e):
        if self.tool:
            return
        x, y = self.point(e)
        if self.cropping:
            spot = self.crop_handle(*self.crop_point(e))
            self.cv.config(cursor="crosshair" if spot else "fleur")
            return
        if self.brush:
            self.cv.config(cursor="spraycan")
            return
        handle = self.handle_at(x, y)
        if handle:
            shape = HANDLE_CURSORS[handle]
        elif self.inside_editor(x, y):
            shape = "xterm"
        else:
            n = self.hit(x, y, 4 / self.k)
            shape = "" if n is None else "xterm" if self.on_words(n, e) and len(self.sel) < 2 else "fleur"
        self.cv.config(cursor=shape)

    def press(self, e):
        self.stop_preview()
        if self.tool:
            return self.tool_press(e)
        self.close_cell()
        self.cv.focus_set()
        if self.cropping:
            return self.crop_press(e)
        if self.brush:
            return self.paint_on(e)
        x, y = self.point(e)
        self.last_span = None
        handle = self.handle_at(x, y)
        if not handle and self.hit(x, y, 4 / self.k) is None and not self.inside_editor(x, y):
            return self.marquee_press(e, x, y)
        if not handle and self.inside_editor(x, y):
            self.fresh = False
            item = self.text_item()
            index = self.cv.index(item, f"@{e.x},{e.y}")
            self.cv.select_clear()
            self.cv.icursor(item, index)
            self.grab = dict(text=index)
            return
        open_text = play = False
        if not handle:
            hit = self.hit(x, y, 4 / self.k)
            if e.state & 0x5 and hit is not None:       # Shift or Ctrl adds to the selection
                group = set(self.members(hit))
                self.sel = sorted(set(self.sel) - group if hit in self.sel else set(self.sel) | group)
            else:
                open_text = hit is not None and self.on_words(hit, e)
                play = hit is not None and self.media_at_centre(hit, e)
                if hit not in self.sel or (len(self.sel) == 1 and self.editing is None):
                    self.sel = [] if hit is None else self.members(hit)
        if self.editing is not None and self.sel != [self.edit_index()]:
            self.stop_edit()
        self.grab = dict(x=e.x, y=e.y, handle=handle, moved=False, applied=(0, 0),
                         old=[dict(i) for i in self.picked()],
                         open=open_text and len(self.sel) == 1 and self.editing is None,
                         frame=self.editing is not None,
                         play=self.picked()[0] if play and len(self.sel) == 1 else None)
        self.outline()
        self.sync()

    def drag(self, e):
        if self.tool:
            return self.tool_drag(e)
        if self.cropping:
            return self.crop_drag(e)
        g = self.grab
        if g and "marquee" in g:
            return self.marquee_drag(e)
        if g and "text" in g:                       # selecting words with the mouse
            item = self.text_item()
            index = self.cv.index(item, f"@{e.x},{e.y}")
            self.select_range(g["text"], index)
            self.cv.icursor(item, index)
            return
        if not g or not self.sel or (not g["moved"] and abs(e.x - g["x"]) + abs(e.y - g["y"]) < 3):
            return
        if not g["moved"]:
            self.keep()
            g["moved"] = True
        dx, dy = (e.x - g["x"]) / self.k, (e.y - g["y"]) / self.k
        if g["handle"] == "rot":
            self.turn_to(e)
        elif g["handle"]:
            self.resize(g, dx, dy, e.state & 0x1)
        else:
            dx, dy = self.snap(g["old"], dx, dy)
            for it, old in zip(self.picked(), g["old"]):
                it.update(x=old["x"] + dx, y=old["y"] + dy)
            mx, my = (dx - g["applied"][0]) * self.k, (dy - g["applied"][1]) * self.k
            for tag in [f"o{n}" for n in self.sel] + ["sel"]:
                self.cv.move(tag, mx, my)
            g["applied"] = (dx, dy)

    def resize(self, g, dx, dy, shift):
        it, old, (fx, fy) = self.picked()[0], g["old"][0], HANDLES[g["handle"]]
        least = 4 if it["type"] == "line" else 20
        angle = old.get("angle", 0)
        ratio = it["type"] in ("image", "video", "audio") and .5 not in (fx, fy) and not shift   # Shift stretches freely
        if angle:
            dx, dy = deck_media.spin(dx, dy, 0, 0, -angle)              # along the object's own sides
        else:
            dx, dy = self.snap_edges(old, fx, fy, dx, dy, ratio)
        w = max(least, old["w"] + (dx if fx == 1 else -dx if fx == 0 else 0))
        h = max(least, old["h"] + (dy if fy == 1 else -dy if fy == 0 else 0))
        if ratio:
            h = old["h"] * w / old["w"]
        # the side opposite the handle stays where it is
        ax, ay = deck_media.turn(old["x"] + old["w"] * (1 - fx), old["y"] + old["h"] * (1 - fy), old)
        ox, oy = deck_media.spin((.5 - fx) * w, (.5 - fy) * h, 0, 0, angle)
        it.update(w=w, h=h, x=ax - ox - w / 2, y=ay - oy - h / 2)
        self.later(self.resize_draw)

    def resize_draw(self):
        if not self.grab or not self.sel:
            return
        n = self.sel[0]
        self.cv.delete(f"o{n}")
        self.render(self.cv, self.slides[self.at], self.k, *self.origin, fast=n, only=[n])
        if n + 1 < len(self.items()) and self.cv.find_withtag(f"o{n + 1}"):
            self.cv.tag_lower(f"o{n}", f"o{n + 1}")
        self.outline()

    def release(self, e):
        if self.tool:
            return self.tool_release(e)
        if self.cropping:
            self.cropping["drag"] = None
            return
        g, self.grab = self.grab, None
        if g and "marquee" in g:
            return self.marquee_release()
        if not g or "text" in g:
            return
        self.cv.delete("guide")
        if g["moved"]:
            self.changed()
        elif g["play"] is not None:                 # the ▶ in the middle of a video
            self.play(g["play"])
        elif g["open"]:                             # a click on the words starts typing right there
            self.start_edit(self.sel[0], e.x, e.y)
        elif g["frame"]:                            # a click on the border selects the box itself
            self.stop_edit()

    def double(self, e):
        if self.tool:
            return self.tool_press(e)
        x, y = self.point(e)
        if self.cropping:
            return self.end_crop()
        if self.editing is None:
            n = self.hit(x, y)
            if n is None:
                if self.slides[self.at].get("bgimage"):
                    self.adjust_background()
            elif self.items()[n]["type"] == "text":
                self.start_edit(n, e.x, e.y)
            elif self.items()[n]["type"] == "table":
                self.edit_cell(self.items()[n], *self.cell_at(self.items()[n], x, y))
            elif self.items()[n]["type"] in ("image", "video", "audio"):
                if self.grab:
                    self.grab["play"] = None
                self.sel = [n]
                self.outline()
                self.sync()
                self.open_props(self.items()[n])
        elif self.inside_editor(x, y):              # double-click picks a word
            text = self.editing["text"]
            a = b = self.cursor()
            while a and not text[a - 1].isspace():
                a -= 1
            while b < len(text) and not text[b].isspace():
                b += 1
            self.select_range(a, b)
            self.cv.icursor(self.text_item(), b)

    # ----- typing straight on the slide -----
    def edit_index(self):
        return next((n for n, i in enumerate(self.items()) if i is self.editing), None)

    def text_item(self):
        return self.cv.find_withtag(f"o{self.edit_index()}&&txt")[0]

    def cursor(self):
        return self.cv.index(self.text_item(), "insert")

    def start_edit(self, n, px=None, py=None):
        self.editing, self.sel, self.typed, self.anchor = self.items()[n], [n], False, None
        self.cv.focus_set()
        self.draw()
        item = self.text_item()
        self.fresh = self.editing["text"] in PLACEHOLDERS      # typing replaces the sample words, unhighlighted
        if px is not None:
            self.cv.icursor(item, self.cv.index(item, f"@{px},{py}"))
        else:
            self.cv.icursor(item, "end")

    def edit_selected(self):
        if self.cropping:
            return self.end_crop()
        if len(self.sel) == 1 and self.picked()[0]["type"] == "text":
            self.start_edit(self.sel[0])

    def stop_edit(self):
        if self.cropping:
            self.end_crop()
        if self.editing is not None:
            self.editing = None
            self.cv.select_clear()
            self.cv.focus("")
            self.outline()
            self.sync()
            self.draw()

    def selection(self):
        item = self.text_item()
        if str(self.cv.select_item()) == str(item):
            return self.cv.index(item, "sel.first"), self.cv.index(item, "sel.last") + 1
        return None

    def select_range(self, a, b):
        self.cv.select_clear()
        if a != b:
            item = self.text_item()
            self.cv.select_from(item, min(a, b))
            self.cv.select_to(item, max(a, b) - 1)

    def replace(self, new, a=None, b=None):
        """Swap text[a:b] (or the selection) for new, updating the slide and thumbnail as you type."""
        text, span = self.editing["text"], self.selection()
        if span:
            a, b = span
        elif a is None:
            a = b = self.cursor()
            if self.fresh and new.strip():               # first words typed over the sample
                a, b = 0, len(text)
                if text.startswith("• "):
                    new = "• " + new
        self.fresh = False
        lump = bool(span) or len(new) > 1             # paste, cut and overwrite are their own Undo step
        if not self.typed or lump:
            self.keep()
            self.typed = True
        self.editing["text"] = text[:a] + new + text[b:]
        if lump or new in (" ", "\n"):
            self.typed = False                        # Undo steps back a word at a time
        item = self.text_item()
        self.cv.select_clear()
        self.cv.itemconfig(item, text=self.editing["text"])
        self.cv.icursor(item, a + len(new))
        bounds = self.cv.bbox(item)
        if bounds:                                    # the box grows with its words
            needed = (bounds[3] - self.origin[1]) / self.k - self.editing["y"]
            if needed > self.editing["h"] + 2:
                self.editing["h"] = needed
                self.outline()
        if not self.thumb_job:
            self.thumb_job = self.cv.after(60, self.refresh_thumb)

    def refresh_thumb(self):
        self.thumb_job = None
        self.thumb(self.at)

    def line_of(self, index):
        """Wrapped lines of the text being typed: (line number, [(start, end, y), ...])."""
        item, i = self.text_item(), self.editing
        tall = tkfont.Font(font=self.cv.itemcget(item, "font")).metrics("linespace")
        x0, y0, x1, y1 = self.cv.bbox(item)
        top = y0 + 1
        rows = []
        for row in range(max(1, round((y1 - y0) / tall))):
            y = int(top + (row + 0.5) * tall)
            rows.append((self.cv.index(item, f"@{-100000},{y}"), self.cv.index(item, f"@{100000},{y}"), y))
        return next((n for n, (a, b, _) in enumerate(rows) if a <= index <= b), len(rows) - 1), rows

    def column_x(self, index, y):
        """Screen x of a cursor position: the middle of the stretch that points at it."""
        item = self.text_item()
        left, right = int(self.cv.bbox(item)[0]) - 2, int(self.cv.bbox(item)[2]) + 2

        def first(target):
            low, high = left, right
            while low < high:
                mid = (low + high) // 2
                if self.cv.index(item, f"@{mid},{y}") < target:
                    low = mid + 1
                else:
                    high = mid
            return low
        return (first(index) + first(index + 1)) // 2

    def move_cursor(self, to, shift):
        self.fresh = False                                # moved on purpose: edit the words as they are
        now = self.cursor()
        span = self.selection()
        anchor = None
        if shift:
            anchor = (span[0] if now >= span[1] else span[1]) if span else now
        to = max(0, min(len(self.editing["text"]), to))
        self.cv.icursor(self.text_item(), to)
        self.select_range(to if anchor is None else anchor, to)

    def type_key(self, e):
        if self.editing is None or self.edit_index() is None:
            return None                              # the page shortcuts handle it
        key, ctrl = e.keysym, bool(e.state & 0x4) and not e.state & 0x20000     # AltGr is not Ctrl
        shift = bool(e.state & 0x1)
        text, at, span = self.editing["text"], self.cursor(), self.selection()
        if key == "Escape":
            self.stop_edit()
        elif ctrl and key.lower() in ("z", "y", "b", "i", "u", "s", "m", "n", "o"):
            {"z": self.undo, "y": self.redo, "b": lambda: self.toggle("bold"), "i": lambda: self.toggle("italic"),
             "u": lambda: self.toggle("underline"), "s": self.save, "m": self.add_slide,
             "n": self.new_deck, "o": self.open}[key.lower()]()
        elif ctrl and key.lower() in ("l", "e", "r", "j"):
            self.set("align", {"l": "left", "e": "center", "r": "right", "j": "justify"}[key.lower()])
        elif ctrl and key.lower() == "a":
            self.select_range(0, len(text))
        elif ctrl and key.lower() in ("c", "x"):
            self.clip_text(key.lower() == "x")
        elif ctrl and key.lower() == "v":
            self.paste_text()
        elif key == "F5":
            self.present(shift)
        elif key == "BackSpace":
            if span or at:
                self.replace("", max(0, at - 1), at)
        elif key == "Delete":
            if span or at < len(text):
                self.replace("", at, at + 1)
        elif key in ("Return", "KP_Enter"):
            line = text[:at].rsplit("\n", 1)[-1]
            number = deck_extras.NUMBER.match(line)
            if number and not shift:
                self.replace(f"\n{int(number[1]) + 1}. ")
                here = self.cursor()
                self.editing["text"] = deck_extras.renumber(self.editing["text"])
                self.cv.itemconfig(self.text_item(), text=self.editing["text"])
                self.cv.icursor(self.text_item(), here)
            else:
                self.replace("\n• " if line.startswith("• ") and not shift else "\n")
        elif key in ("Left", "Right"):
            step = -1 if key == "Left" else 1
            self.move_cursor(at + step if shift or not span else span[key == "Right"], shift)
        elif key in ("Home", "End", "Up", "Down"):
            row, rows = self.line_of(at)
            if key in ("Home", "End"):
                self.move_cursor(rows[row][key == "End"], shift)
            else:
                to = row + (-1 if key == "Up" else 1)
                if 0 <= to < len(rows):
                    x = self.column_x(at, rows[row][2])
                    self.move_cursor(self.cv.index(self.text_item(), f"@{x},{rows[to][2]}"), shift)
        elif e.char and e.char.isprintable() and not ctrl:
            self.replace(e.char)
        elif key == "Tab":
            self.replace("    ")
        else:
            return None
        return "break"                                # keep page shortcuts away from typing

    # ----- files -----
    def retitle(self):
        if hasattr(self, "title_label"):
            name = f"Deck Studio  ·  {Path(self.path).stem}" if self.path else "Deck Studio"
            self.title_label.config(text=name)

    def dirty(self):
        now = json.dumps(self.slides)
        return now != self.saved

    def recover(self):
        """Bring back the deck that was open last time, even if it was never saved."""
        self.saved = json.dumps(self.slides)
        try:
            data = json.loads(self.autosave_file.read_text(encoding="utf-8"))
            assert data["slides"] and all(s["theme"] in THEMES for s in data["slides"])
            self.slides, self.path, self.saved = data["slides"], data.get("path"), data.get("saved")
            self.deck_id, self.deck_name = data.get("id"), data.get("name")
        except Exception:
            pass

    def autosave(self):
        if not self.win.winfo_exists():
            return
        data = json.dumps({"path": self.path, "saved": self.saved, "slides": self.slides,
                           "id": self.deck_id, "name": self.deck_name})
        if data != self.autosaved:
            self.record()                   # gives a new deck its id, which must be saved with it
            data = json.dumps({"path": self.path, "saved": self.saved, "slides": self.slides,
                               "id": self.deck_id, "name": self.deck_name})
            try:
                self.autosave_file.parent.mkdir(parents=True, exist_ok=True)
                temp = self.autosave_file.with_suffix(".tmp")
                temp.write_text(data, encoding="utf-8")
                temp.replace(self.autosave_file)
                self.autosaved = data
            except OSError:
                pass                            # try again on the next round
        self.win.after(3000, self.autosave)

    def follow_file(self):
        """Take in changes saved from the PowerPoint program to the .pptx being edited."""
        if not self.win.winfo_exists():
            return
        try:
            path = self.path
            if deck_pptx_edit.can_edit(path):
                now = deck_pptx_edit.stamp(path)
                if self.disk is None or self.disk[0] != path:
                    self.disk = (path, now)
                elif now and now != self.disk[1]:
                    if now != self.disk_pending:    # wait until the file stops changing
                        self.disk_pending = now
                    else:
                        self.read_file_changes(path, now)
        except Exception as exc:
            print("Follow file:", exc)
        self.win.after(700, self.follow_file)

    def read_file_changes(self, path, now):
        slides = deck_import.read(path, Path(self.u.DATA_DIR) / "deck_imports")  # fails: tried again
        self.disk = (path, now)
        if self.dirty() and not messagebox.askyesno(
                "Deck Studio", f"{Path(path).name} was changed in PowerPoint, but you also have unsaved "
                "changes here.\n\nLoad the PowerPoint version? (Undo brings yours back.)", parent=self.win):
            return
        self.stop_edit()
        self.keep()
        # not load(): that would cut the live link to a running show
        self.slides, self.at, self.sel = slides, min(self.at, len(slides) - 1), []
        self.picks, self.saved = {self.at}, json.dumps(slides)
        self.refresh()
        self.status.config(text=f"Updated from {Path(path).name}")

    def keep_changes(self):
        """Before the deck is replaced: False means the user cancelled."""
        if not self.dirty():
            return True
        answer = messagebox.askyesnocancel("Deck Studio", "Save the changes to this deck first?", parent=self.win)
        if answer is None:
            return False
        return self.save() if answer else True

    def untouched(self):
        """A new deck nobody has typed in is not worth listing."""
        words = [i.get("text") for s in self.slides for i in s["items"]]
        start = [i.get("text") for i in LAYOUTS["Title slide"]()]
        return not self.path and not self.deck_name and len(self.slides) == 1 and words == start

    def record(self):
        if not self.untouched():
            self.deck_id = deck_recent.store(self.u.DATA_DIR, self.deck_id, self.path, self.slides,
                                             self.saved, self.deck_name)

    def open_recent(self, record):
        if record["id"] == self.deck_id:
            return                                  # already open: keep its undo steps
        slides, saved, path = record["slides"], record.get("saved"), record["path"]
        if deck_pptx_edit.can_edit(path):
            # changed in PowerPoint since then, and nothing pending here: read the file again
            newer = os.path.exists(path) and os.path.getmtime(path) > record.get("modified", 0) + 2
            if newer and saved == json.dumps(slides):
                try:
                    slides = deck_import.read(path, Path(self.u.DATA_DIR) / "deck_imports")
                except Exception as exc:
                    return messagebox.showerror("Open recent", f"Could not read {Path(path).name}. It may be damaged "
                                                f"or still being saved.\n\n{exc}", parent=self.win)
                saved = json.dumps(slides)
        elif path and saved == json.dumps(slides):    # no pending edits: the file itself is newest
            try:
                slides = deck_package.read(path, self.u.DATA_DIR)
                saved = json.dumps(slides)
            except Exception:
                pass
        self.stop_edit()
        self.load(slides, path, record["id"], None if path else record["name"])
        self.saved, self.history = saved, []

    def fresh_deck(self):
        self.stop_edit()
        if not self.untouched():
            self.load([{"theme": "Midnight", "items": LAYOUTS["Title slide"](), "notes": ""}], None)
            self.history = []

    def load(self, slides, path, deck_id=None, name=None):
        self.record()
        self.keep()
        self.deck_id, self.deck_name = deck_id, name
        self.loads = getattr(self, "loads", 0) + 1
        self.slides, self.at, self.sel, self.picks, self.path = slides, 0, [], {0}, path
        self.saved = json.dumps(slides)
        self.disk = (path, deck_pptx_edit.stamp(path))
        self.refresh()

    def new_deck(self):
        self.stop_edit()
        if self.keep_changes():
            self.load([{"theme": "Midnight", "items": LAYOUTS["Title slide"](), "notes": ""}], None)
            self.history = []

    def save(self):
        if not self.path:
            return self.save_as()
        if deck_pptx_edit.can_edit(self.path):
            return deck_pptx_edit.save(self)
        try:
            data = json.dumps(self.slides)
            self.win.config(cursor="watch")             # videos take a moment to pack
            self.win.update_idletasks()
            missing = deck_package.write(self.path, self.slides)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Save", str(exc), parent=self.win)
            return False
        finally:
            self.win.config(cursor="")
        if missing:
            messagebox.showwarning("Save", "Saved, but these files were not found and are not included:\n\n"
                                   + "\n".join(missing[:8]), parent=self.win)
        self.saved = data
        self.record()
        self.retitle()
        return True

    def save_as(self):
        path = filedialog.asksaveasfilename(parent=self.win, defaultextension=".tdeck", filetypes=[("Deck", "*.tdeck")])
        if not path:
            return False
        old, self.path = self.path, path
        if self.save():
            return True
        self.path = old
        return False

    def open(self):
        self.stop_edit()
        if not self.keep_changes():
            return
        path = filedialog.askopenfilename(parent=self.win, filetypes=[
            ("Presentations", "*.tdeck *.pptx *.ppsx *.potx"), ("TanghalDeck", "*.tdeck"), ("PowerPoint", "*.pptx *.ppsx *.potx")])
        if path:
            self.open_file(path)

    def open_file(self, path):
        pptx = Path(path).suffix.lower() != ".tdeck"
        try:
            self.win.config(cursor="watch")
            self.win.update_idletasks()
            if pptx:
                slides = deck_import.read(path, Path(self.u.DATA_DIR) / "deck_imports")
            else:
                slides = deck_package.read(path, self.u.DATA_DIR)
                assert slides[0]["theme"] in THEMES
        except Exception as exc:
            messagebox.showerror("Open", f"Could not open this presentation.\n{exc}", parent=self.win)
            return
        finally:
            self.win.config(cursor="")
        self.load(slides, None if pptx else path, name=Path(path).stem if pptx else None)  # a .pptx is never overwritten
        if pptx:
            self.status.config(text=f"Opened {Path(path).name}. Save keeps it as .tdeck; Export makes a new .pptx.")

    def export_as(self):
        self.stop_edit()
        self.export()

    def write_pptx(self, path):
        from pptx import Presentation
        from pptx.dml.color import RGBColor
        from pptx.util import Pt

        def rgb(c):
            return RGBColor.from_string(c.lstrip("#").upper())
        prs = Presentation()
        prs.slide_width, prs.slide_height = Pt(960), Pt(540)
        for s in self.slides:
            shapes = []
            page = prs.slides.add_slide(prs.slide_layouts[6])
            bg, ink = THEMES[s["theme"]]
            page.background.fill.solid()
            page.background.fill.fore_color.rgb = rgb(s.get("bg") or bg)
            if s.get("bgimage"):
                page.shapes.add_picture(self.picture_file(dict(s.get("bgadjust", {}), path=s["bgimage"])),
                                        0, 0, prs.slide_width, prs.slide_height)
            for i in s["items"]:
                box = [Pt(i[key]) for key in ("x", "y", "w", "h")]
                if i["type"] == "image":
                    shp = page.shapes.add_picture(self.picture_file(i), *box)
                elif i["type"] == "video":
                    poster = str(Path(tempfile.mkdtemp()) / "poster.png")
                    deck_media.apply(deck_media.cropped(self.source(i), i), i).save(poster)
                    shp = page.shapes.add_movie(self.video_file(i, s.get("bg") or bg), *box,
                                                  poster_frame_image=poster, mime_type="video/mp4")
                elif i["type"] == "audio":
                    shp = self.audio_shape(page, i, box)
                elif i["type"] == "table":
                    shp = deck_extras.export_table(page, i, box, ink, rgb, Pt)
                elif i["type"] == "ink":
                    shp = self.ink_shape(page, i, rgb, Pt)
                elif i["type"] == "text":
                    shp = page.shapes.add_textbox(*box)
                    self.paint(shp, i, rgb, Pt)
                    frame = shp.text_frame
                    frame.word_wrap = True
                    frame.text = i["text"]
                    for p in frame.paragraphs:
                        p.alignment = {"left": 1, "center": 2, "right": 3, "justify": 4}[i["align"]]
                        p.font.size, p.font.name = Pt(i["size"]), i["font"]
                        p.font.bold, p.font.italic = i["bold"], i["italic"]
                        p.font.underline = bool(i.get("underline"))
                        p.font.color.rgb = rgb(i["color"] or ink)
                    deck_extras.export_text(shp, i)
                    deck_runs.export(shp, i, ink, rgb, Pt)
                else:
                    shp = page.shapes.add_shape(PPT_SHAPES[i["type"]], *box)
                    self.paint(shp, i, rgb, Pt)
                    deck_extras.export_shape(shp, i, rgb)
                if i.get("angle") and i["type"] in ("image", "video"):
                    shp.rotation = i["angle"]
                shapes.append(shp)
            self.group_shapes(page, shapes, s["items"])
            if s.get("hidden"):
                page._element.set("show", "0")
            deck_fx.transition_xml(page, s.get("transition", {}))
            deck_fx.timing_xml(page, shapes, s["items"])
            if s["notes"]:
                page.notes_slide.notes_text_frame.text = s["notes"]
        prs.save(path)

    def audio_shape(self, page, i, box):
        """python-pptx only adds movies, so add one and mark it as sound."""
        from pptx.opc.constants import RELATIONSHIP_TYPE as RT
        from pptx.oxml.ns import qn
        folder = Path(tempfile.mkdtemp())
        deck_media.speaker_image(ACCENT).save(folder / "speaker.png")
        kind = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac",
                ".wma": "audio/x-ms-wma"}.get(Path(i["path"]).suffix.lower(), "audio/mpeg")
        shp = page.shapes.add_movie(i["path"], *box, poster_frame_image=str(folder / "speaker.png"), mime_type=kind)
        node = shp._element.find(".//" + qn("a:videoFile"))
        old = node.get(qn("r:link"))
        new = page.part.relate_to(page.part.related_part(old), RT.AUDIO)
        node.tag = qn("a:audioFile")
        node.set(qn("r:link"), new)
        page.part.drop_rel(old)
        return shp

    def group_shapes(self, page, shapes, items):
        """Real PowerPoint groups. Animated objects and media stay loose: PowerPoint cannot play them in a group."""
        groups = {}
        for n, i in enumerate(items):
            if i.get("group"):
                groups.setdefault(i["group"], []).append(n)
        for numbers in groups.values():
            if (len(numbers) < 2 or numbers[-1] - numbers[0] != len(numbers) - 1
                    or any(items[n]["type"] in ("video", "audio") or "anim_in" in items[n] or "anim_out" in items[n]
                           for n in numbers)):
                continue
            first = shapes[numbers[0]]._element
            mark = first.makeelement("mark", {})
            first.addprevious(mark)                          # remember the layer position
            group = page.shapes.add_group_shape([shapes[n] for n in numbers])
            mark.addprevious(group._element)
            mark.getparent().remove(mark)

    def ink_shape(self, page, i, rgb, Pt):
        from pptx.oxml.ns import qn
        points = [((i["x"] + a * i["w"]) * 100, (i["y"] + b * i["h"]) * 100) for a, b in i["points"]]
        if len(points) == 1:
            points.append((points[0][0] + 50, points[0][1]))
        builder = page.shapes.build_freeform(*points[0], scale=127)          # units of 1/100 point
        builder.add_line_segments(points[1:], close=False)
        shp = builder.convert_to_shape()
        shp.fill.background()
        shp.shadow.inherit = False
        shp.line.color.rgb = rgb(i["color"])
        shp.line.width = Pt(i["line_w"])
        line = shp.line._get_or_add_ln()
        line.set("cap", "rnd")
        if i.get("marker"):
            color = line.find(qn("a:solidFill"))[0]
            color.append(color.makeelement(qn("a:alpha"), {"val": "40000"}))
        return shp

    def paint(self, shp, i, rgb, Pt):
        if i.get("fill"):
            shp.fill.solid()
            shp.fill.fore_color.rgb = rgb(i["fill"])
        else:
            shp.fill.background()
        if i.get("outline"):
            shp.line.color.rgb = rgb(i["outline"])
            shp.line.width = Pt(i.get("line_w", 2))
        else:
            shp.line.fill.background()

    def export(self, path=None):
        path = path or filedialog.asksaveasfilename(parent=self.win, defaultextension=".pptx",
                                                    filetypes=[("PowerPoint", "*.pptx")])
        if not path:
            return None
        try:
            self.write_pptx(path)
        except Exception as exc:
            messagebox.showerror("Export", str(exc), parent=self.win)
            return None
        return path

    def export_entries(self):
        return (("PowerPoint (.pptx)…", self.export_as), ("PDF…", self.export_pdf),
                ("PNG pictures…", lambda: self.export_pictures("png")),
                ("JPEG pictures…", lambda: self.export_pictures("jpg")))

    def export_pdf(self):
        self.stop_edit()
        path = filedialog.asksaveasfilename(parent=self.win, defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if path:
            self.busy_export(lambda: deck_show.export_pdf(self, self.slides, path), path)

    def export_pictures(self, kind):
        self.stop_edit()
        folder = filedialog.askdirectory(parent=self.win, title="Folder for the slide pictures")
        if folder:
            stem = Path(self.path).stem if self.path else "Deck"
            target = Path(folder) / f"{stem} slides"
            n = 2
            while target.exists():                       # never overwrite an earlier export
                target, n = Path(folder) / f"{stem} slides ({n})", n + 1

            def work():
                target.mkdir()
                return deck_show.export_images(self, self.slides, target, kind)
            self.busy_export(work, target)

    def busy_export(self, work, where):
        try:
            self.win.config(cursor="watch")
            self.win.update_idletasks()
            count = work()
            self.status.config(text=f"Exported {count} slide(s) to {where}")
        except Exception as exc:
            messagebox.showerror("Export", str(exc), parent=self.win)
        finally:
            self.win.config(cursor="")

    def display(self):
        """The display chosen in "Present to" right now, not the one from when the studio was opened."""
        try:
            import workspace
            self.mon = workspace.get(self.app).mon() or self.mon
        except Exception as exc:
            print("Present to:", exc)
        return self.mon

    def present(self, from_here=False):
        """Send the slides to the chosen display; the PowerPoint Remote controls them."""
        self.stop_edit()
        self.stop_play()
        self.stop_preview()
        start = self.at if from_here else next((n for n, s in enumerate(self.slides) if not s.get("hidden")), 0)
        mon = self.display()
        if mon is None:
            return deck_show.SlideShow(self.app, None, self, self.slides, start)
        copy = Path(self.u.DATA_DIR) / "presented.tdeck"   # lets Restore and Scenes bring the show back
        try:
            copy.write_text(json.dumps(self.slides), encoding="utf-8")
        except OSError as exc:
            print("Present:", exc)
        deck = getattr(self, "loads", 0)            # New or Open ends the live link to the show

        def live():
            same = self.win.winfo_exists() and getattr(self, "loads", 0) == deck
            return self.slides if same else None
        if deck_show.present(self.app, mon, self.slides, str(copy), start, live):
            self.status.config(text=f"Presenting on {self.app.display_name(mon)}")

    def present_powerpoint(self):
        self.stop_edit()
        self.stop_play()
        path = self.export(str(Path(tempfile.mkdtemp()) / "Deck Studio.pptx"))
        if path:
            self.app.show_powerpoint(self.display(), path)
