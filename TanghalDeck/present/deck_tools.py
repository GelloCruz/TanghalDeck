"""Deck Studio's editing tools: Format Painter, Group, Rotate, Crop, Zoom, Audio and smart guides.
Methods of DeckStudio."""
import math, tkinter as tk, uuid
from pathlib import Path
from tkinter import filedialog, simpledialog

import deck_media

TEXT_STYLE = ("font", "size", "color", "bold", "italic", "underline", "align", "fill", "outline", "line_w",
              "strike", "spacing", "valign", "t_shadow", "t_outline", "mark")
SHAPE_STYLE = ("fill", "outline", "line_w", "grad", "grad_dir", "shadow", "clear")
PICTURE_STYLE = ("opacity", "brightness", "contrast", "saturation", "blur", "sharpness")
TURNABLE = ("image", "video")
ZOOMS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0)
CROP_HANDLES = ((0, 0), (.5, 0), (1, 0), (1, .5), (1, 1), (.5, 1), (0, 1), (0, .5))


def style_keys(kind):
    return {"text": TEXT_STYLE, "ink": ("color", "line_w"), "image": PICTURE_STYLE,
            "video": PICTURE_STYLE, "audio": (),
            "table": ("font", "size", "color", "bold", "italic", "fill", "outline")}.get(kind, SHAPE_STYLE)


class EditTools:
    def init_tools(self):
        self.brush = self.cropping = None
        self.zoom, self.pan, self.pan_from = 1.0, [0, 0], None

    def build_zoom(self):
        """Zoom buttons at the right end of the status bar, plus the mouse and keyboard controls."""
        u = self.u
        bar = tk.Frame(self.status, bg=u.PANEL)
        bar.place(relx=1, rely=.5, anchor="e")
        for text, fn in (("−", lambda: self.step_zoom(-1)), ("100%", self.zoom_fit), ("+", lambda: self.step_zoom(1))):
            b = self.flat(bar, text, fn, u.PANEL)
            b.config(pady=0, width=5 if text == "100%" else 2)
            b.pack(side="left")
            if text == "100%":
                self.zoom_label = b
        self.cv.bind("<MouseWheel>", self.wheel)
        self.cv.bind("<Button-2>", self.pan_press)
        self.cv.bind("<B2-Motion>", self.pan_drag)
        for keys, fn in ((("plus", "equal", "KP_Add"), lambda: self.step_zoom(1)),
                         (("minus", "KP_Subtract"), lambda: self.step_zoom(-1)),
                         (("0", "KP_0"), self.zoom_fit), (("g",), self.group_objects)):
            for key in keys:
                self.shortcut(f"<Control-{key}>", fn)
        self.shortcut("<Control-G>", self.group_objects)            # Caps Lock
        self.shortcut("<Control-Shift-G>", self.ungroup_objects)
        self.shortcut("<Control-Shift-C>", self.pick_style)
        self.shortcut("<Control-Shift-V>", self.paste_style)

    # ----- zoom (100% = the whole slide fits the window) -----
    def view(self, W, H):
        k = max(0.1, min((W - 40) / 960, (H - 32) / 540)) * self.zoom
        for axis, (size, room) in enumerate(((960 * k, W), (540 * k, H))):
            most = max(0, (size - room) / 2 + 40) if size > room - 20 else 0
            self.pan[axis] = max(-most, min(most, self.pan[axis]))
        return k, (int((W - 960 * k) / 2 + self.pan[0]), int((H - 540 * k) / 2 + self.pan[1]))

    def set_zoom(self, zoom, at=None):
        """`at` is a spot on the canvas that should stay under the mouse."""
        zoom = max(ZOOMS[0], min(ZOOMS[-1], zoom))
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        x, y = at or (W / 2, H / 2)
        sx, sy = (x - self.origin[0]) / self.k, (y - self.origin[1]) / self.k
        self.zoom = zoom
        k = self.view(W, H)[0]
        self.pan = [x - sx * k - (W - 960 * k) / 2, y - sy * k - (H - 540 * k) / 2]
        self.zoom_label.config(text=f"{round(zoom * 100)}%")
        self.draw()

    def step_zoom(self, d, at=None):
        bigger = [z for z in ZOOMS if z > self.zoom + .001]
        smaller = [z for z in ZOOMS if z < self.zoom - .001]
        if bigger if d > 0 else smaller:
            self.set_zoom(bigger[0] if d > 0 else smaller[-1], at)

    def zoom_fit(self):
        self.pan = [0, 0]
        self.set_zoom(1.0)

    def wheel(self, e):
        d = 1 if e.delta > 0 else -1
        if e.state & 0x4:                                   # Ctrl + wheel zooms
            self.step_zoom(d, (e.x, e.y))
        else:                                               # wheel scrolls, Shift + wheel goes sideways
            self.pan[0 if e.state & 0x1 else 1] += 60 * d
            self.draw()
        return "break"

    def pan_press(self, e):
        self.pan_from = (e.x - self.pan[0], e.y - self.pan[1])

    def pan_drag(self, e):
        if self.pan_from:
            self.pan = [e.x - self.pan_from[0], e.y - self.pan_from[1]]
            self.later(self.draw)

    # ----- groups -----
    def members(self, n):
        """Object n together with everything grouped with it."""
        group = self.items()[n].get("group")
        return [m for m, i in enumerate(self.items()) if i.get("group") == group] if group else [n]

    def expand(self, sel):
        return sorted({m for n in sel for m in self.members(n)})

    def units(self, numbers):
        """The numbers bundled by group, in drawing order."""
        found = {}
        for n in numbers:
            found.setdefault(self.items()[n].get("group") or n, []).append(n)
        return list(found.values())

    @staticmethod
    def regroup(items):
        """Copies get groups of their own, so they do not move with the originals."""
        fresh = {}
        for i in items:
            if i.get("group"):
                i["group"] = fresh.setdefault(i["group"], uuid.uuid4().hex)

    def group_objects(self):
        self.stop_edit()
        sel = self.expand(self.sel)
        if len(self.units(sel)) < 2:
            self.status.config(text="Select two or more objects first (Shift+click), then Group.")
            return
        self.keep()
        chosen = [self.items()[n] for n in sel]
        name = uuid.uuid4().hex
        for i in chosen:
            i["group"] = name
        # keep the group together in the layer order, where its top object was
        below = [i for n, i in enumerate(self.items()) if n < sel[-1] and n not in sel]
        above = [i for n, i in enumerate(self.items()) if n > sel[-1]]
        self.items()[:] = below + chosen + above
        self.sel = list(range(len(below), len(below) + len(chosen)))
        self.changed()

    def ungroup_objects(self):
        self.stop_edit()
        sel = self.expand(self.sel)
        if not any(self.items()[n].get("group") for n in sel):
            return
        self.keep()
        for n in sel:
            self.items()[n].pop("group", None)
        self.sel = sel
        self.changed()

    # ----- Format Painter -----
    def style_of(self, item):
        return item["type"], {k: item[k] for k in style_keys(item["type"]) if k in item}

    def apply_style(self, brush, targets):
        kind, style = brush
        for item in targets:
            for key in set(style_keys(kind)) & set(style_keys(item["type"])):
                if item["type"] == "ink":                   # a pen stroke always needs a colour and width
                    if style.get(key):
                        item[key] = style[key]
                elif key in style:
                    item[key] = style[key]
                else:
                    item.pop(key, None)

    def format_painter(self):
        if self.brush:
            self.brush = None
        elif len(self.sel) == 1 or self.editing is not None:
            self.brush = self.style_of(self.picked()[0])
            self.stop_edit()
            self.cv.config(cursor="spraycan")
        else:
            self.status.config(text="Select the object whose style you want to copy, then click Format Painter.")
            return
        self.sync()

    def paint_on(self, e):
        """The click after Format Painter: put the style on what was clicked."""
        brush, self.brush = self.brush, None
        x, y = self.point(e)
        hit = self.hit(x, y, 4 / self.k)
        self.cv.config(cursor="")
        if hit is not None:
            self.keep()
            self.sel = self.members(hit)
            self.apply_style(brush, self.picked())
            self.changed()
        self.sync()

    def pick_style(self):
        if self.sel:
            self.copied_style = self.style_of(self.picked()[0])
            self.status.config(text="Style copied. Select other objects and press Ctrl+Shift+V.")

    def paste_style(self):
        if self.sel and getattr(self, "copied_style", None):
            self.keep()
            self.apply_style(self.copied_style, self.picked())
            self.changed()

    # ----- rotate and flip (pictures and videos) -----
    def turnable(self):
        found = [i for i in self.picked() if i["type"] in TURNABLE]
        if not found:
            self.status.config(text="Select a picture or video first.")
        return found

    def rotate_by(self, degrees=None, to=None):
        found = self.turnable()
        if found:
            self.stop_edit()
            self.keep()
            for i in found:
                i["angle"] = (to if degrees is None else i.get("angle", 0) + degrees) % 360
            self.changed()

    def flip_by(self, key):
        found = self.turnable()
        if found:
            self.stop_edit()
            self.keep()
            for i in found:
                i[key] = not i.get(key, False)
            self.changed()

    def ask_angle(self):
        found = self.turnable()
        if found:
            value = simpledialog.askfloat("Rotate", "Angle in degrees (clockwise):", parent=self.win,
                                          initialvalue=found[0].get("angle", 0))
            if value is not None:
                self.rotate_by(to=value)

    def rotate_entries(self):
        return (("Rotate right 90°", lambda: self.rotate_by(90)), ("Rotate left 90°", lambda: self.rotate_by(-90)),
                ("Flip horizontal", lambda: self.flip_by("flip")), ("Flip vertical", lambda: self.flip_by("flipv")),
                None, ("Custom angle…", self.ask_angle), ("Reset rotation", lambda: self.rotate_by(to=0)))

    def rotate_spot(self, i):
        """Where the round rotate handle sits, above the middle of the top edge."""
        return deck_media.turn(i["x"] + i["w"] / 2, i["y"] - 26 * self.px / self.k, i)

    def turn_to(self, e):
        item = self.picked()[0]
        x, y = self.point(e)
        angle = math.degrees(math.atan2(x - item["x"] - item["w"] / 2, item["y"] + item["h"] / 2 - y)) % 360
        if e.state & 0x1:                                   # Shift: steps of 15 degrees
            angle = round(angle / 15) * 15
        elif min(angle % 90, 90 - angle % 90) < 4:
            angle = round(angle / 90) * 90
        item["angle"] = round(angle % 360, 1)
        self.status.config(text=f"Rotation: {item['angle']:g}°   (Shift = 15° steps)")
        self.later(self.resize_draw)

    # ----- crop -----
    def start_crop(self):
        if self.cropping:
            return self.end_crop()
        if len(self.sel) != 1 or self.picked()[0]["type"] not in ("image", "video"):
            self.status.config(text="Select one picture or video first, then Crop.")
            return
        self.stop_edit()
        self.stop_play()
        item = self.picked()[0]
        l, t, r, b = item.get("crop", (0, 0, 0, 0))
        if item.get("flip"):
            l, r = r, l
        if item.get("flipv"):
            t, b = b, t
        x, y, w, h = (item[k] for k in "xywh")
        W, H = w / (1 - l - r), h / (1 - t - b)
        self.cropping = dict(item=item, full=(x - l * W, y - t * H, W, H), box=[x, y, w, h], drag=None,
                             centre=(x + w / 2, y + h / 2), angle=item.get("angle", 0), kept=False,
                             before={k: item.get(k) for k in ("x", "y", "w", "h", "crop")})
        self.cv.focus_set()
        self.draw()

    def end_crop(self, cancel=False):
        state, self.cropping = self.cropping, None
        if not state:
            return
        if cancel and state["kept"]:
            for key, value in state["before"].items():
                if value is None:
                    state["item"].pop(key, None)
                else:
                    state["item"][key] = value
            self.history.pop()
        self.changed()
        self.sync()

    def reset_crop(self):
        """Show the whole picture or video again, at the same scale."""
        found = [i for i in self.picked() if any(i.get("crop", ()))]
        if not found:
            return
        self.stop_edit()
        self.stop_play()
        self.keep()
        for i in found:
            l, t, r, b = i.pop("crop")
            if i.get("flip"):
                l, r = r, l
            if i.get("flipv"):
                t, b = b, t
            w, h = i["w"] / (1 - l - r), i["h"] / (1 - t - b)
            cx, cy = deck_media.turn(i["x"] + (.5 - l) * w, i["y"] + (.5 - t) * h, i)
            i.update(x=cx - w / 2, y=cy - h / 2, w=w, h=h)
        self.changed()

    def draw_crop(self):
        """The whole picture, dimmed, with the part that will be kept bright."""
        from PIL import Image, ImageEnhance, ImageTk
        state, k, (ox, oy) = self.cropping, self.k, self.origin
        item = state["item"]
        fx, fy, fw, fh = state["full"]
        x, y, w, h = state["box"]
        size = (max(1, int(fw * k)), max(1, int(fh * k)))
        if state.get("size") != size:
            whole = self.source(item).resize(size, Image.LANCZOS)
            whole = deck_media.apply(whole, item).convert("RGBA")
            state.update(size=size, whole=whole, dim=ImageTk.PhotoImage(
                ImageEnhance.Brightness(whole).enhance(.35), master=self.cv))
        left, top = int((x - fx) * k), int((y - fy) * k)
        state["bright"] = ImageTk.PhotoImage(state["whole"].crop((left, top, left + max(1, int(w * k)),
                                                                  top + max(1, int(h * k)))), master=self.cv)
        cv, angle = self.cv, state["angle"]

        def spot(a, b):                                     # where a point shows on the canvas
            a, b = deck_media.spin(a, b, *state["centre"], angle)
            return ox + a * k, oy + b * k
        if angle:
            turned = {"angle": angle}
            state["turned"] = [ImageTk.PhotoImage(deck_media.rotated(im, turned), master=cv) for im in (
                ImageEnhance.Brightness(state["whole"]).enhance(.35),
                state["whole"].crop((left, top, left + max(1, int(w * k)), top + max(1, int(h * k)))))]
            cv.create_image(*spot(fx + fw / 2, fy + fh / 2), image=state["turned"][0], tags="crop")
            cv.create_image(*spot(x + w / 2, y + h / 2), image=state["turned"][1], tags="crop")
        else:
            cv.create_image(ox + fx * k, oy + fy * k, image=state["dim"], anchor="nw", tags="crop")
            cv.create_image(ox + x * k, oy + y * k, image=state["bright"], anchor="nw", tags="crop")
        cv.create_polygon(*spot(x, y), *spot(x + w, y), *spot(x + w, y + h), *spot(x, y + h),
                          outline="#ffffff", fill="", tags="crop")
        r = int(5 * self.px)
        for hx, hy in CROP_HANDLES:
            cx, cy = spot(x + w * hx, y + h * hy)
            cv.create_rectangle(cx - r, cy - r, cx + r, cy + r, fill="#000000", outline="#ffffff", tags="crop")

    def crop_point(self, e):
        """The mouse, measured on the picture as if it were not rotated."""
        return deck_media.spin(*self.point(e), *self.cropping["centre"], -self.cropping["angle"])

    def crop_handle(self, x, y):
        bx, by, w, h = self.cropping["box"]
        r = 9 * self.px / self.k
        return next(((hx, hy) for hx, hy in CROP_HANDLES
                     if abs(x - bx - w * hx) < r and abs(y - by - h * hy) < r), None)

    def crop_press(self, e):
        x, y = self.crop_point(e)
        bx, by, w, h = self.cropping["box"]
        handle = self.crop_handle(x, y)
        if not handle and not (bx <= x <= bx + w and by <= y <= by + h):
            return self.end_crop()                          # click outside = done
        self.cropping["drag"] = (handle, x, y, tuple(self.cropping["box"]))

    def crop_drag(self, e):
        state = self.cropping
        if not state["drag"]:
            return
        handle, sx, sy, (x, y, w, h) = state["drag"]
        px, py = self.crop_point(e)
        dx, dy = px - sx, py - sy
        fx, fy, fw, fh = state["full"]
        if handle is None:                                  # move the kept part over the picture
            x, y = max(fx, min(fx + fw - w, x + dx)), max(fy, min(fy + fh - h, y + dy))
        else:
            left, top, right, bottom = x, y, x + w, y + h
            if handle[0] == 0:
                left = max(fx, min(right - 20, left + dx))
            elif handle[0] == 1:
                right = min(fx + fw, max(left + 20, right + dx))
            if handle[1] == 0:
                top = max(fy, min(bottom - 20, top + dy))
            elif handle[1] == 1:
                bottom = min(fy + fh, max(top + 20, bottom + dy))
            x, y, w, h = left, top, right - left, bottom - top
        if not state["kept"]:
            self.keep()
            state["kept"] = True
        state["box"] = [x, y, w, h]
        item = state["item"]
        l, t = (x - fx) / fw, (y - fy) / fh
        r, b = 1 - l - w / fw, 1 - t - h / fh
        if item.get("flip"):
            l, r = r, l
        if item.get("flipv"):
            t, b = b, t
        # a rotated picture is cropped upright; put the result where that part was on the slide
        cx, cy = deck_media.spin(x + w / 2, y + h / 2, *state["centre"], state["angle"])
        item.update(x=cx - w / 2, y=cy - h / 2, w=w, h=h, crop=[max(0, round(v, 5)) for v in (l, t, r, b)])
        self.later(self.draw)

    # ----- audio -----
    def add_audio(self, background):
        path = filedialog.askopenfilename(parent=self.win, filetypes=[("Audio", "*.mp3 *.wav *.m4a *.aac *.wma")])
        if not path:
            return
        item = {"type": "audio", "x": 880 if background else 448, "y": 460 if background else 238,
                "w": 64, "h": 64, "path": path, "autoplay": True, "loop": background,
                "across": background, "hide": background, "volume": 60 if background else 100}
        self.add(item)
        self.open_props(item)

    def audio_entries(self):
        return (("Background music…", lambda: self.add_audio(True)), ("Sound effect…", lambda: self.add_audio(False)))

    # ----- smart guides -----
    def guide_targets(self):
        """Lines to stick to on each axis: (position, start, end of the line on the other axis)."""
        targets = [[(0, 0, 540), (480, 0, 540), (960, 0, 540)], [(0, 0, 960), (270, 0, 960), (540, 0, 960)]]
        for n, i in enumerate(self.items()):
            if n not in self.sel:
                x0, y0, x1, y1 = deck_media.bounds(i)
                targets[0] += [(v, y0, y1) for v in (x0, (x0 + x1) / 2, x1)]
                targets[1] += [(v, x0, x1) for v in (y0, (y0 + y1) / 2, y1)]
        return targets

    def nearest(self, axis, mine, span):
        """(how far to move, line) for the closest target to any of my positions, or None."""
        found = [(line - m, (line, min(a, span[0]), max(b, span[1])))
                 for m in mine for line, a, b in self.guide_targets()[axis] if abs(line - m) < 6 / self.k]
        return min(found, key=lambda f: abs(f[0])) if found else None

    def guide_line(self, axis, line, start, end):
        (ox, oy), k = self.origin, self.k
        ends = ((ox + line * k, oy + start * k, ox + line * k, oy + end * k) if axis == 0
                else (ox + start * k, oy + line * k, ox + end * k, oy + line * k))
        self.cv.create_line(*ends, fill="#ff5c8a", dash=(4, 3), tags="guide")

    def snap(self, old, dx, dy):
        """Stick to the slide's and the other objects' edges and middles while moving."""
        self.cv.delete("guide")
        boxes = [deck_media.bounds(i) for i in old]
        low = (min(b[0] for b in boxes), min(b[1] for b in boxes))
        high = (max(b[2] for b in boxes), max(b[3] for b in boxes))
        out = [dx, dy]
        for axis in (0, 1):
            other = 1 - axis
            span = (low[other] + out[other], high[other] + out[other])
            a, b = low[axis] + out[axis], high[axis] + out[axis]
            found = self.nearest(axis, (a, (a + b) / 2, b), span)
            if found:
                out[axis] += found[0]
                self.guide_line(axis, *found[1])
        return out

    def snap_edges(self, old, fx, fy, dx, dy, keep_ratio):
        """The same while resizing (upright objects): only the edges being dragged stick."""
        self.cv.delete("guide")
        out = [dx, dy]
        x0, y0, x1, y1 = deck_media.bounds(old)
        for axis, side, edges, span in ((0, fx, (x0, x1), (y0, y1)), (1, fy, (y0, y1), (x0, x1))):
            if side == .5 or (keep_ratio and axis == 1):
                continue
            found = self.nearest(axis, (edges[int(side)] + out[axis],), span)
            if found:
                out[axis] += found[0]
                self.guide_line(axis, *found[1])
        return out
