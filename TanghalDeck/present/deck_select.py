"""Drag a box to pick many objects, and drop files from File Explorer onto the slide."""
from pathlib import Path

import deck_media

PICTURES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")
VIDEOS = (".mp4", ".mov", ".avi", ".wmv", ".mkv", ".webm", ".m4v")
SOUNDS = (".mp3", ".wav", ".m4a", ".aac", ".wma", ".ogg", ".flac")
DECKS = (".pptx", ".ppsx", ".potx", ".tdeck")


class SelectTools:
    """Methods of DeckStudio."""

    # ----- rubber band -----
    def marquee_press(self, e, x, y):
        add = bool(e.state & 0x5)                       # Shift or Ctrl keeps what is already picked
        self.stop_edit()
        base = list(self.sel) if add else []
        self.sel = list(base)
        self.grab = dict(marquee=(x, y), base=base)
        self.outline()
        self.sync()

    def marquee_drag(self, e):
        g = self.grab
        x0, y0 = g["marquee"]
        x, y = self.point(e)
        left, right, top, bottom = min(x0, x), max(x0, x), min(y0, y), max(y0, y)
        inside = set(g["base"])
        for n, item in enumerate(self.items()):
            a, b, c, d = deck_media.bounds(item)
            if a >= left and b >= top and c <= right and d <= bottom:      # wholly inside, as in PowerPoint
                inside |= set(self.members(n))
        self.sel = sorted(inside)
        self.outline()
        ox, oy = self.origin
        self.cv.delete("marquee")
        self.cv.create_rectangle(ox + left * self.k, oy + top * self.k, ox + right * self.k, oy + bottom * self.k,
                                 outline="#3b9cff", width=2, dash=(5, 3), tags="marquee")

    def marquee_release(self):
        self.grab = None
        self.cv.delete("marquee")
        self.outline()
        self.sync()

    # ----- files from File Explorer -----
    def enable_drop(self):
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            TkinterDnD._require(self.win.winfo_toplevel())
            for widget in (self.cv, self.film):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self.on_drop)
            self.drop_ready = True
        except Exception as exc:                        # missing package: everything else still works
            print("File drag and drop is off:", exc)
            self.drop_ready = False

    def on_drop(self, e):
        paths = list(self.win.tk.splitlist(e.data))
        spot = None
        if e.widget is self.cv:
            spot = ((e.x_root - self.cv.winfo_rootx() - self.origin[0]) / self.k,
                    (e.y_root - self.cv.winfo_rooty() - self.origin[1]) / self.k)
        self.win.after(10, lambda: self.take_files(paths, spot))    # let Explorer finish the drag first
        return getattr(e, "action", "copy")

    def take_files(self, paths, spot=None):
        decks = [p for p in paths if Path(p).suffix.lower() in DECKS]
        if decks:
            self.stop_edit()
            if self.keep_changes():
                self.open_file(decks[0])
            return
        new, skipped = [], []
        cx, cy = spot or (480, 270)
        for path in paths:
            ext = Path(path).suffix.lower()
            step = 24 * len(new)
            if ext in PICTURES or ext in VIDEOS:
                w, h = 480, 270
                if ext in PICTURES:
                    try:
                        from PIL import Image
                        with Image.open(path) as im:
                            scale = min(480 / im.width, 360 / im.height)
                            w, h = im.width * scale, im.height * scale
                    except Exception:
                        skipped.append(Path(path).name)
                        continue
                kind = "image" if ext in PICTURES else "video"
                new.append({"type": kind, "w": w, "h": h, "path": path})
                if kind == "video":
                    new[-1]["autoplay"] = False     # plays only when asked
            elif ext in SOUNDS:
                new.append({"type": "audio", "w": 64, "h": 64, "path": path, "autoplay": True,
                            "loop": False, "across": False, "hide": False, "volume": 100})
            else:
                skipped.append(Path(path).name)
                continue
            item = new[-1]
            item["x"] = max(0, min(960 - item["w"], cx - item["w"] / 2 + step))
            item["y"] = max(0, min(540 - item["h"], cy - item["h"] / 2 + step))
        if new:
            self.add(*new)
        if skipped:
            self.status.config(text="Not supported here: " + ", ".join(skipped[:3]))
