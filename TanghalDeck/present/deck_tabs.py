"""Deck Studio's Draw, Theme, Transitions and Animations tabs. Methods of DeckStudio."""
import time, tkinter as tk
from tkinter import colorchooser

import deck_extras, deck_fx, deck_media

DURATIONS = ("0.25", "0.5", "0.75", "1.0", "1.5", "2.0", "3.0", "5.0")


class RibbonTabs:
    # ----- building -----
    def build_tabs(self):
        self.tool, self.ink_color, self.ink_width, self.stroke = None, "#ff3b30", 4, None
        self.preview_job = None
        self.build_draw(self.ribbons["Draw"])
        self.build_theme(self.ribbons["Theme"])
        self.build_transitions(self.ribbons["Transitions"])
        self.build_animations(self.ribbons["Animations"])

    def labelled_combo(self, parent, text, values, fn, row):
        u = self.u
        tk.Label(parent, text=text, bg=u.PANEL, fg=u.FG, font=(u.UI_FONT, 9)).grid(row=row, column=0, sticky="w")
        c = self.combo(parent, values, fn)
        c.config(width=13)
        c.grid(row=row, column=1, padx=4, pady=1)
        return c

    def build_draw(self, ribbon):
        g = self.group(ribbon, "Tools")
        self.tool_buttons = {}
        for tool, text, icon in ((None, "Select", "align"), ("pen", "Pen", "line"),
                                 ("marker", "Highlighter", "fill"), ("eraser", "Eraser", "delete")):
            b = self.tool_buttons[tool] = self.big(g, text, icon, lambda t=tool: self.use_tool(t))
            b.pack(side="left", fill="y")
        g = self.group(ribbon, "Ink colour")
        for n, color in enumerate(("#ff3b30", "#ff9500", "#ffd60a", "#34c759", "#0a84ff", "#af52de", "#ffffff", "#000000")):
            tk.Button(g, bg=color, activebackground=color, width=2, relief="flat", cursor="hand2",
                      command=lambda c=color: self.ink(color=c)).grid(row=n // 4, column=n % 4, padx=2, pady=2)
        self.big(g, "More…", "color", lambda: self.ink(color=colorchooser.askcolor(parent=self.win)[1])
                 ).grid(row=0, column=4, rowspan=2)
        g = self.group(ribbon, "Thickness")
        for text, width in (("Thin", 2), ("Medium", 4), ("Thick", 9), ("Extra thick", 16)):
            self.flat(g, text, lambda w=width: self.ink(width=w), self.u.PANEL).pack(side="left", fill="y")

    def build_theme(self, ribbon):
        u, px = self.u, self.px
        w, h = int(62 * px), int(36 * px)

        def card(group, name, fn, bg):
            cell = tk.Frame(group, bg=u.PANEL)
            cell.pack(side="left", padx=3)
            pic = tk.Canvas(cell, width=w, height=h, bg=bg, highlightthickness=2,
                            highlightbackground=u.BORDER, cursor="hand2")
            pic.pack()
            tk.Label(cell, text=name, bg=u.PANEL, fg=u.MUTED, font=(u.UI_FONT, 8)).pack()
            pic.bind("<Button-1>", lambda e: (self.cv.focus_set(), fn()))
            return pic

        g = self.group(ribbon, "Slide theme")
        self.big(g, "Designs &\nlayouts", "new", self.design_gallery).pack(side="left", fill="y")
        for name, (bg, ink) in list(self.THEMES.items())[:5]:      # the designs are in the gallery
            pic = self.theme_cards[name] = card(g, name, lambda n=name: self.theme(n), bg)
            pic.create_text(w // 2 + 2, h // 2 + 2, text="Aa", fill=ink, font=(u.UI_FONT, 12, "bold"))
        g = self.group(ribbon, "Background")
        for n, (text, fn) in enumerate((("Colour…", self.background_colour), ("Picture…", self.background_picture),
                                        ("Adjust…", self.adjust_background), ("Reset", self.background_reset),
                                        ("Apply to all", self.apply_to_all))):
            self.flat(g, text, fn, u.PANEL).grid(row=n % 3, column=n // 3, sticky="ew")
        g = self.group(ribbon, "Layout")
        bars = {"Title slide": ((.18, .3, .82, .52), (.3, .64, .7, .74)),
                "Title and content": ((.12, .14, .88, .3), (.12, .46, .74, .54), (.12, .66, .62, .74)), "Blank": ()}
        for name, rows in bars.items():
            pic = card(g, name.replace(" and ", " + "), lambda n=name: self.layout(n), u.INPUT)
            for x0, y0, x1, y1 in rows:
                pic.create_rectangle(2 + x0 * w, 2 + y0 * h, 2 + x1 * w, 2 + y1 * h, fill=u.MUTED, outline="")

    def build_transitions(self, ribbon):
        u = self.u
        g = self.group(ribbon, "Preview")
        self.big(g, "Preview", "present", self.preview_transition).pack(side="left", fill="y")
        g = self.group(ribbon, "Transition to this slide")
        self.transition_button = self.big(g, "None ▾", "front", lambda: self.gallery(
            f"Transitions ({len(deck_fx.TRANSITIONS) - 1})", deck_fx.TRANSITIONS,
            lambda n: self.set_transition(name=n)))
        self.transition_button.config(width=int(130 * self.px))
        self.transition_button.pack(side="left", fill="y")
        g = self.group(ribbon, "Timing")
        self.speed = self.labelled_combo(g, "Speed", list(deck_fx.SPEEDS), lambda v: self.set_transition(speed=v), 0)
        self.after_box = self.labelled_combo(
            g, "Next slide", ["On click", "2 s", "3 s", "5 s", "10 s", "15 s", "30 s"],
            lambda v: self.set_transition(after=None if v == "On click" else int(v.split()[0])), 1)
        self.big(g, "Apply to all", "copy", self.transition_all).grid(row=0, column=2, rowspan=2)

    def build_animations(self, ribbon):
        g = self.group(ribbon, "Preview")
        self.big(g, "Preview", "present", self.preview_animations).pack(side="left", fill="y")
        g = self.group(ribbon, "Add to selected object")
        names = {"None": None, **deck_fx.EFFECTS}
        self.anim_buttons = {}
        for way, title, icon in (("in", "In", "down"), ("out", "Out", "up")):
            b = self.anim_buttons[way] = self.big(g, f"{title}: None ▾", icon, lambda w=way, t=title: self.gallery(
                f"{'Entrance' if w == 'in' else 'Exit'} animations ({len(deck_fx.EFFECTS)})", names,
                lambda n: self.set_anim(w, n), w))
            b.config(width=int(150 * self.px))
            b.pack(side="left", fill="y")
        g = self.group(ribbon, "Timing")
        self.anim_start = self.labelled_combo(g, "Start", list(deck_fx.STARTS), lambda v: self.set_timing("start", v), 0)
        self.anim_dur = self.labelled_combo(g, "Duration (s)", DURATIONS,
                                            lambda v: self.set_timing("dur", float(v)), 1)
        self.anim_delay = self.labelled_combo(g, "Delay (s)", ("0", *DURATIONS),
                                              lambda v: self.set_timing("delay", float(v)), 2)
        g = self.group(ribbon, "Order")
        self.flat(g, "Play earlier", lambda: self.reorder_anim(-1), self.u.PANEL).pack(fill="x")
        self.flat(g, "Play later", lambda: self.reorder_anim(1), self.u.PANEL).pack(fill="x")

    def gallery(self, title, names, choose, way=None):
        """Every choice as a moving picture. way: None for transitions, "in" or "out" for animations."""
        from PIL import ImageTk
        u, px = self.u, self.px
        self.close_gallery()
        box = self.picker = tk.Toplevel(self.win)
        box.title(title)
        box.configure(bg=u.CARD)
        box.transient(self.win.winfo_toplevel())
        names = list(names)
        w, h = int(128 * px), int(72 * px)
        cw, ch, columns = w + int(12 * px), h + int(34 * px), 6
        rows = (len(names) + columns - 1) // columns
        tall = min(rows * ch, int(box.winfo_screenheight() * .6))
        cv = tk.Canvas(box, width=columns * cw, height=tall, bg=u.CARD, highlightthickness=0,
                       scrollregion=(0, 0, columns * cw, rows * ch), yscrollincrement=ch // 3)
        bar = tk.Scrollbar(box, orient="vertical", command=cv.yview)
        cv.config(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        samples = self.samples(w, h)
        pictures, frames = [], {}
        for n, name in enumerate(names):
            x, y, tag = (n % columns) * cw + int(6 * px), (n // columns) * ch + int(4 * px), f"c{n}"
            frame = cv.create_rectangle(x - 2, y - 2, x + w + 1, y + h + 1, outline=u.BORDER, width=2, tags=tag)
            cv.create_rectangle(x, y, x + w, y + h, fill="#26304d", outline="", tags=tag)
            pictures.append(cv.create_image(x, y, anchor="nw", tags=tag))
            cv.create_text(x + w / 2, y + h + int(3 * px), text=name, anchor="n", width=cw, fill=u.FG,
                           font=(u.UI_FONT, 8), tags=tag)
            cv.tag_bind(tag, "<Button-1>", lambda e, n=name: (self.close_gallery(), choose(n)))
            cv.tag_bind(tag, "<Enter>", lambda e, f=frame: (cv.itemconfig(f, outline=u.ACCENT_TXT),
                                                           cv.config(cursor="hand2")))
            cv.tag_bind(tag, "<Leave>", lambda e, f=frame: (cv.itemconfig(f, outline=u.BORDER),
                                                           cv.config(cursor="")))
        step = [0]

        def tick():
            if not box.winfo_exists():
                return
            top = cv.canvasy(0)
            first = max(0, int(top // ch)) * columns
            shown = range(first, min(len(names), int((top + cv.winfo_height()) // ch + 1) * columns))
            made = 0
            for n in shown:
                if n not in frames:
                    if made == 3:                   # a few per round, so the window never freezes
                        continue
                    made += 1
                    frames[n] = [ImageTk.PhotoImage(f, master=cv) for f in self.clip_of(samples, names[n], way)]
                cv.itemconfig(pictures[n], image=frames[n][step[0] % len(frames[n])])
            step[0] += 1
            box.after(70, tick)

        def wheel(e):
            cv.yview_scroll(-1 if e.delta > 0 or e.num == 4 else 1, "units")
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            box.bind(event, wheel)
        box.bind("<Escape>", lambda e: self.close_gallery())
        box.update_idletasks()
        left = max(0, (box.winfo_screenwidth() - box.winfo_reqwidth()) // 2)
        top = self.area.winfo_rooty() + self.area.winfo_height()
        top = max(0, min(top, box.winfo_screenheight() - box.winfo_reqheight() - 60))
        box.geometry(f"+{left}+{top}")
        box.focus_set()
        tick()

    def samples(self, w, h):
        """Small pictures to demonstrate on: slide A, slide B, an empty slide and one object."""
        from PIL import Image, ImageDraw
        face = deck_fx.font("Calibri", int(h * .5), True, False)

        def slide(bg, letter):
            im = Image.new("RGB", (w, h), bg)
            ImageDraw.Draw(im).text((w / 2, h / 2), letter, font=face, fill="white", anchor="mm")
            return im
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        area = (w // 4, h // 4, w // 2, h // 2)               # x, y, width, height
        d.rounded_rectangle((area[0], area[1], area[0] + area[2], area[1] + area[3]), h // 12, fill="#ffb020")
        d.text((w / 2, h / 2), "Aa", font=deck_fx.font("Calibri", int(h * .3), True, False),
               fill="#1d2233", anchor="mm")
        return slide("#4a5578", "A"), slide("#7c6cf0", "B"), Image.new("RGB", (w, h), "#26304d"), layer, area

    def clip_of(self, samples, name, way, count=14):
        """The frames of one demonstration, with a short pause on the result."""
        old, new, base, layer, area = samples
        if name == "None":
            if way is None:
                return [new]
            still = base.copy()
            still.paste(layer, (0, 0), layer)
            return [still]
        try:
            times = [n / (count - 1) for n in range(count)]
            if way is None:
                out = [deck_fx.transition_frame(old, new, name, t) for t in times]
            else:
                out = [deck_fx.effect_frame(base, layer, area, name, way, t) for t in times]
        except Exception:
            out = [new]
        return out[:1] * 3 + out + out[-1:] * 7

    def close_gallery(self):
        if getattr(self, "picker", None) is not None and self.picker.winfo_exists():
            self.picker.destroy()
        self.picker = None

    # ----- transitions -----
    def set_transition(self, **values):
        self.keep()
        spec = self.slides[self.at].setdefault("transition", {"name": "None", "speed": "Medium", "after": None})
        spec.update(values)
        self.changed()
        self.sync()
        if "name" in values or "speed" in values:
            self.preview_transition()

    def transition_all(self):
        self.keep()
        spec = self.slides[self.at].get("transition", {})
        for slide in self.slides:
            slide["transition"] = dict(spec)
        self.refresh()

    # ----- animations -----
    def set_anim(self, way, name):
        if not self.sel:
            self.status.config(text="Select an object on the slide first, then choose an animation.")
            return
        self.stop_preview()
        self.keep()
        key = f"anim_{way}"
        for item in self.picked():
            if name == "None":
                item.pop(key, None)
                continue
            old = item.get(key)
            order = old["order"] if old else 1 + max(
                (i[k]["order"] for i in self.items() for k in ("anim_in", "anim_out") if k in i), default=0)
            item[key] = {"dur": .5, "delay": 0, "start": "On click", **(old or {}), "name": name, "order": order}
        self.changed()
        if name != "None":
            n = self.sel[0]
            self.preview_steps([(n, way, self.items()[n][key])])

    def set_timing(self, key, new):
        keys = [(i, k) for i in self.picked() for k in ("anim_in", "anim_out") if k in i]
        if keys:
            self.keep()
            for item, k in keys:
                item[k][key] = new
            self.changed()

    def reorder_anim(self, step):
        steps = deck_fx.steps_of(self.items())
        mine = [m for m, s in enumerate(steps) if s[0] in self.sel]
        if not mine:
            return
        self.keep()
        for m in (mine if step < 0 else mine[::-1]):
            to = m + step
            if 0 <= to < len(steps) and steps[to][0] not in self.sel:
                steps[m], steps[to] = steps[to], steps[m]
        for order, (_, _, a) in enumerate(steps, 1):
            a["order"] = order
        self.changed()

    def sync_tabs(self):
        """Show the current choices in the Transitions, Animations and Draw tabs."""
        spec = self.slides[self.at].get("transition", {})
        self.transition_button.config(text=f"{spec.get('name', 'None')} ▾")
        self.speed.set(spec.get("speed", "Medium"))
        self.after_box.set(f"{spec['after']} s" if spec.get("after") else "On click")
        item = self.picked()[0] if self.sel else {}
        for way, title in (("in", "In"), ("out", "Out")):
            self.anim_buttons[way].config(text=f"{title}: {item.get(f'anim_{way}', {}).get('name', 'None')} ▾")
        a = item.get("anim_in") or item.get("anim_out") or {}
        self.anim_start.set(a.get("start", "On click"))
        self.anim_dur.set(a.get("dur", .5))
        self.anim_delay.set(a.get("delay", 0))
        for tool, button in self.tool_buttons.items():
            button.tones = (self.u.ROW_CUR if tool == self.tool else self.u.PANEL, self.u.BTN_HOVER)
            button.config(bg=button.tones[0])

    def badges(self):
        """Numbers on animated objects while the Animations tab is open, as in PowerPoint."""
        self.cv.delete("badge")
        if self.tab != "Animations":
            return
        places = {}
        for m, (n, way, _) in enumerate(deck_fx.steps_of(self.items()), 1):
            places.setdefault(n, []).append(f"{m}{'▲' if way == 'in' else '▼'}")
        for n, words in places.items():
            i = self.items()[n]
            x, y = self.origin[0] + i["x"] * self.k, self.origin[1] + i["y"] * self.k
            t = self.cv.create_text(x + 3, y + 2, text=" ".join(words), anchor="nw", fill="#111111",
                                    font=(self.u.UI_FONT, 8, "bold"), tags="badge")
            back = self.cv.create_rectangle(*self.cv.bbox(t), fill="#ffd60a", outline="", tags="badge")
            self.cv.tag_lower(back, t)

    # ----- preview -----
    def picture_of(self, slide, w, only=None, clear=False):
        """The slide as a PIL image; `only` limits the objects, `clear` leaves the background out."""
        from PIL import Image, ImageDraw
        k, h = w / 960, int(w * 9 / 16)
        bg, ink = self.THEMES[slide["theme"]]
        bg = slide.get("bg") or bg
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0) if clear else bg)
        things = [(n, i) for n, i in enumerate(slide["items"]) if only is None or n in only]
        if not clear and slide.get("bgimage"):
            things.insert(0, (-1, dict(slide.get("bgadjust", {}), type="image", path=slide["bgimage"],
                                       x=0, y=0, w=960, h=540)))
        for _, i in things:
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            x, y, iw, ih = (int(i[key] * k) for key in ("x", "y", "w", "h"))
            paint = dict(fill=i.get("fill") or None, outline=i.get("outline") or None,
                         width=max(1, int(i.get("line_w", 2) * k)))
            kind = i["type"]
            if kind == "table":
                face = deck_extras.font_for(i["font"], max(2, int(i["size"] * k)), i.get("bold"), i.get("italic"))
                for r, c, x0, y0, x1, y1, fill, color in deck_extras.cells_of(i, k, ink):
                    d.rectangle((x + x0, y + y0, x + x1, y + y1), fill=fill or None, outline=i.get("outline") or ink)
                    d.text((x + (x0 + x1) / 2, y + (y0 + y1) / 2), i["cells"][r][c], font=face, fill=color, anchor="mm")
            elif kind == "text" or deck_extras.rich(i):
                part, dx, dy = (deck_extras.text_layer(i, k, ink) if kind == "text"
                                else deck_extras.shape_layer(i, k, self.POLYGONS))
                layer.paste(part, (x + dx, y + dy))
            elif kind in ("image", "video"):
                try:
                    part = deck_media.cropped(self.source(i), i).resize((max(1, iw), max(1, ih))).convert("RGBA")
                    part = deck_media.rotated(deck_media.apply(part, i), i)
                    layer.paste(part, (x + (iw - part.width) // 2, y + (ih - part.height) // 2))
                except Exception:
                    d.rectangle((x, y, x + iw, y + ih), outline=ink)
            elif kind == "audio":
                layer.paste(deck_media.speaker_image("#7c6cf0").resize((max(1, iw), max(1, ih))), (x, y))
            elif kind == "ink":
                points = [(x + a * iw, y + b * ih) for a, b in i["points"]]
                color = i["color"] + ("66" if i.get("marker") else "ff")
                d.line(points * (2 if len(points) == 1 else 1), fill=color,
                       width=max(1, int(i["line_w"] * k)), joint="curve")
            elif kind in self.POLYGONS:
                d.polygon([(x + a * iw, y + b * ih) for a, b in zip(self.POLYGONS[kind][::2],
                                                                    self.POLYGONS[kind][1::2])], **paint)
            elif kind == "oval":
                d.ellipse((x, y, x + iw, y + ih), **paint)
            elif kind == "round":
                d.rounded_rectangle((x, y, x + iw, y + ih), int(min(iw, ih) * .17), **paint)
            else:
                d.rectangle((x, y, x + iw, y + ih), **paint)
            out.alpha_composite(layer)
        return out

    def stop_preview(self):
        if self.preview_job:
            self.cv.after_cancel(self.preview_job)
            self.preview_job = None
        self.cv.delete("preview")

    def run_preview(self, clips):
        """clips: list of (seconds, function of 0..1 returning a frame)."""
        from PIL import ImageTk
        self.stop_preview()
        self.stop_play()
        started = [time.monotonic(), 0]
        slide = self.slides[self.at]

        def tick():
            self.preview_job = None
            seconds, draw = clips[started[1]]
            t = min(1, (time.monotonic() - started[0]) / seconds)
            if self.slides[self.at] is not slide or not self.cv.winfo_viewable():
                return self.stop_preview()
            self.preview_photo = ImageTk.PhotoImage(draw(t), master=self.cv)
            self.cv.delete("preview")
            self.cv.create_image(*self.origin, image=self.preview_photo, anchor="nw", tags="preview")
            if t >= 1:
                started[0], started[1] = time.monotonic() + .15, started[1] + 1
                if started[1] >= len(clips):
                    self.preview_job = self.cv.after(500, self.stop_preview)
                    return
            self.preview_job = self.cv.after(20, tick)
        tick()

    def preview_transition(self):
        spec = self.slides[self.at].get("transition", {})
        name = spec.get("name", "None")
        if name == "None":
            return
        w = max(2, int(960 * self.k))
        new = self.picture_of(self.slides[self.at], w).convert("RGB")
        old = (self.picture_of(self.slides[self.at - 1], w).convert("RGB") if self.at
               else new.point(lambda v: 0))
        seconds = deck_fx.SPEEDS[spec.get("speed", "Medium")][1]
        self.run_preview([(seconds, lambda t: deck_fx.transition_frame(old, new, name, max(0, t)))])

    def preview_animations(self):
        self.preview_steps(deck_fx.steps_of(self.items()))

    def preview_steps(self, steps):
        if not steps:
            return
        slide, w = self.slides[self.at], max(2, int(960 * self.k))
        k = w / 960
        shown = set(range(len(slide["items"])))
        for n in {s[0] for s in steps}:                    # waiting to come in: not there yet
            if next(way for m, way, _ in steps if m == n) == "in":
                shown.discard(n)
        clips = []
        for n, way, a in steps:
            i = slide["items"][n]
            base = self.picture_of(slide, w, only=shown - {n})
            layer = self.picture_of(slide, w, only={n}, clear=True)
            x0, y0, x1, y1 = (int(v * k) for v in deck_media.bounds(i))
            box = (x0, y0, max(1, x1 - x0), max(1, y1 - y0))
            clips.append((a.get("dur", .5), lambda t, b=base, l=layer, r=box, e=a["name"], way=way:
                          deck_fx.effect_frame(b, l, r, e, way, max(0, t))))
            shown = shown | {n} if way == "in" else shown - {n}
        self.run_preview(clips)

    # ----- drawing with the mouse -----
    def use_tool(self, tool):
        self.stop_edit()
        self.tool, self.sel = tool, []
        self.cv.config(cursor={"pen": "pencil", "marker": "pencil", "eraser": "X_cursor"}.get(tool, ""))
        self.draw()

    def ink(self, color=None, width=None):
        if not color and not width:
            return
        self.ink_color, self.ink_width = color or self.ink_color, width or self.ink_width
        chosen = [i for i in self.picked() if i["type"] == "ink"]
        if chosen:
            self.keep()
            for i in chosen:
                i.update({"color": color} if color else {"line_w": width})
            self.changed()
        elif self.tool not in ("pen", "marker"):
            self.use_tool("pen")

    def erase(self, e):
        x, y = self.point(e)
        r = 10 / self.k
        for i in reversed(self.items()):
            if i["type"] == "ink" and any(abs(x - i["x"] - a * i["w"]) < r + i["line_w"] / 2 and
                                          abs(y - i["y"] - b * i["h"]) < r + i["line_w"] / 2
                                          for a, b in self.dense(i)):
                if not self.stroke:
                    self.keep()
                    self.stroke = True
                self.items().remove(i)
                self.changed()
                return

    def dense(self, i):
        """Points along the whole stroke, so the eraser also catches long straight parts."""
        p = i["points"]
        yield p[0]
        for (a, b), (c, d) in zip(p, p[1:]):
            steps = int(max(abs(c - a) * i["w"], abs(d - b) * i["h"]) / 5) + 1
            for s in range(1, steps + 1):
                yield a + (c - a) * s / steps, b + (d - b) * s / steps

    def tool_press(self, e):
        self.cv.focus_set()
        if self.tool == "eraser":
            self.stroke = False
            self.erase(e)
        else:
            self.stroke = [self.point(e)]

    def tool_drag(self, e):
        if self.tool == "eraser":
            return self.erase(e)
        if not isinstance(self.stroke, list):
            return
        last, now = self.stroke[-1], self.point(e)
        self.stroke.append(now)
        scale = lambda p: (self.origin[0] + p[0] * self.k, self.origin[1] + p[1] * self.k)
        marker = self.tool == "marker"
        self.cv.create_line(*scale(last), *scale(now), fill=self.ink_color, capstyle="round", tags="stroke",
                            width=max(1, self.ink_width * (4 if marker else 1) * self.k),
                            stipple="gray50" if marker else "")

    def tool_release(self, e):
        points, self.stroke = self.stroke, None
        if self.tool == "eraser" or not isinstance(points, list):
            return
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        x, y = min(xs), min(ys)
        w, h = max(max(xs) - x, 1), max(max(ys) - y, 1)
        marker = self.tool == "marker"
        self.keep()
        self.items().append({"type": "ink", "x": x, "y": y, "w": w, "h": h, "color": self.ink_color,
                             "line_w": self.ink_width * (4 if marker else 1), "marker": marker,
                             "points": [[round((a - x) / w, 4), round((b - y) / h, 4)] for a, b in points]})
        self.changed()
