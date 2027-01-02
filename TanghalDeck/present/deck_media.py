"""Deck Studio's pictures, videos and audio: adjustments, playing on the slide, the properties panel,
video autoplay in the exported .pptx, and the sliding thumbnails."""
import hashlib, json, math, os, subprocess, tempfile, time, tkinter as tk
from pathlib import Path

DEFAULTS = {"opacity": 100, "brightness": 100, "contrast": 100, "saturation": 100,
            "blur": 0, "sharpness": 0, "flip": False, "flipv": False}
SLIDERS = (("opacity", "Opacity", 0, 100), ("brightness", "Brightness", 0, 200), ("contrast", "Contrast", 0, 200),
           ("saturation", "Saturation", 0, 200), ("blur", "Blur", 0, 100), ("sharpness", "Sharpness", 0, 100))
LUMA = (.299, .587, .114)


def value(i, key):
    return i.get(key, DEFAULTS[key])


def adjusted(i):
    """The settings that differ from the untouched picture, in a hashable form."""
    return tuple((k, value(i, k)) for k in DEFAULTS if value(i, k) != DEFAULTS[k])


# ----- rotation (degrees clockwise about the middle, as in PowerPoint) and crop -----
def spin(x, y, cx, cy, degrees):
    if not degrees:
        return x, y
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c


def turn(x, y, i):
    """A point of the upright frame, moved to where the object's rotation puts it."""
    return spin(x, y, i["x"] + i["w"] / 2, i["y"] + i["h"] / 2, i.get("angle", 0))


def corners(i):
    x, y, w, h = i["x"], i["y"], i["w"], i["h"]
    return [turn(a, b, i) for a, b in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]


def bounds(i):
    """(left, top, right, bottom) as seen on the slide."""
    xs, ys = zip(*corners(i))
    return min(xs), min(ys), max(xs), max(ys)


def contains(i, x, y, pad=0):
    x, y = spin(x, y, i["x"] + i["w"] / 2, i["y"] + i["h"] / 2, -i.get("angle", 0))
    return i["x"] - pad <= x <= i["x"] + i["w"] + pad and i["y"] - pad <= y <= i["y"] + i["h"] + pad


def cropped(im, i):
    """The part of the original picture that is kept. crop = fractions cut from left, top, right, bottom."""
    if not i.get("crop") or not any(i["crop"]):
        return im
    l, t, r, b = i["crop"]
    left, top = int(l * im.width), int(t * im.height)
    return im.crop((left, top, max(left + 1, round((1 - r) * im.width)), max(top + 1, round((1 - b) * im.height))))


def rotated(im, i):
    if not i.get("angle"):
        return im
    from PIL import Image
    return im.convert("RGBA").rotate(-i["angle"], resample=Image.BICUBIC, expand=True)


def speaker_image(color, n=256):
    """The picture PowerPoint shows for a sound."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((0, 0, n - 1, n - 1), fill=color)
    d.polygon([(a * n, b * n) for a, b in ((.24, .38), (.36, .38), (.52, .24), (.52, .76), (.36, .62), (.24, .62))],
              fill="white")
    for r in (.14, .24):
        d.arc(((.52 - r) * n, (.5 - r) * n, (.52 + r) * n, (.5 + r) * n), -50, 50, fill="white", width=n // 28)
    return im


def mix(s):
    """Saturation as a colour matrix (used by both the preview and the video export)."""
    return [[LUMA[col] * (1 - s) + (s if row == col else 0) for col in range(3)] for row in range(3)]


def apply(im, i):
    """A copy of the picture with the object's adjustments (preview and .pptx pictures)."""
    if not adjusted(i):
        return im
    from PIL import Image, ImageFilter
    im = im.convert("RGBA")
    alpha, rgb = im.getchannel("A"), im.convert("RGB")
    b, c, s = (value(i, k) / 100 for k in ("brightness", "contrast", "saturation"))
    if b != 1 or c != 1:
        table = [max(0, min(255, round((min(255, v * b) - 128) * c + 128))) for v in range(256)]
        rgb = rgb.point(table * 3)
    if s != 1:
        rgb = rgb.convert("RGB", tuple(v for row in mix(s) for v in (*row, 0)))
    if value(i, "blur"):
        rgb = rgb.filter(ImageFilter.GaussianBlur(value(i, "blur") / 100 * rgb.width * .03))
    if value(i, "sharpness"):
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=2, percent=int(value(i, "sharpness") * 2), threshold=2))
    out = rgb.convert("RGBA")
    o = value(i, "opacity") / 100
    out.putalpha(alpha.point([round(v * o) for v in range(256)]))
    if value(i, "flip"):
        out = out.transpose(Image.FLIP_LEFT_RIGHT)
    return out.transpose(Image.FLIP_TOP_BOTTOM) if value(i, "flipv") else out


def video_filter(i, bg):
    """The same adjustments for ffmpeg. A video cannot be see-through, so opacity fades to the slide colour."""
    b, c, s = (value(i, k) / 100 for k in ("brightness", "contrast", "saturation"))
    steps = ["format=rgb24"]
    if any(i.get("crop", ())):
        l, t, r, bottom = i["crop"]
        steps.append(f"crop=iw*{1 - l - r:.5f}:ih*{1 - t - bottom:.5f}:iw*{l:.5f}:ih*{t:.5f}")
    steps.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
    if b != 1:
        steps.append(f"colorchannelmixer=rr={b}:gg={b}:bb={b}")
    if c != 1:
        f = f"clip((val-128)*{c}+128\\,0\\,255)"
        steps.append(f"lutrgb=r={f}:g={f}:b={f}")
    if s != 1:
        m = mix(s)
        steps.append("colorchannelmixer=" + ":".join(
            f"{'rgb'[row]}{'rgb'[col]}={m[row][col]:.4f}" for row in range(3) for col in range(3)))
    if value(i, "blur"):
        steps.append(f"gblur=sigma={value(i, 'blur') / 100 * 30:.2f}")
    if value(i, "sharpness"):
        steps.append(f"unsharp=5:5:{value(i, 'sharpness') / 50:.2f}")
    if value(i, "flip"):
        steps.append("hflip")
    if value(i, "flipv"):
        steps.append("vflip")
    o = value(i, "opacity") / 100
    if o != 1:
        base = [int(bg.lstrip("#")[n:n + 2], 16) for n in (0, 2, 4)]
        steps.append("format=rgb24,lutrgb=" + ":".join(
            f"{ch}=val*{o}+{base[n] * (1 - o):.2f}" for n, ch in enumerate("rgb")))
    steps.append("format=yuv420p")
    return ",".join(steps)


class Player:
    """Frames of one video, with sound through ffpyplayer; silent through ffmpeg if that is missing."""

    def __init__(self, path, size, loop, mute, sound=False):
        self.sound, self.seeked = sound, 0
        self.path, self.size, self.loop, self.paused = path, size, loop, False
        self.media = self.reader = None
        self.later, self.opened = [], 0       # calls that must wait until the file is open
        self.target, self.peek = None, 0      # where a seek is going; until when to redraw while paused
        try:
            from ffpyplayer.player import MediaPlayer
            self.media = MediaPlayer(path, ff_opts={"an": mute, "out_fmt": "rgb24", "sync": "audio"})
            self.media.set_size(*size)
            self.opened = time.monotonic()
        except ImportError:
            self.rewind()

    def when_ready(self, call):
        """Volume and seek right after opening can crash ffpyplayer, so read() runs them later."""
        self.later.append(call)

    def run_later(self):
        if not self.later or time.monotonic() - self.opened < .2:
            return
        if self.media.get_metadata().get("duration") or time.monotonic() - self.opened > 2:
            calls, self.later = self.later, []
            for call in calls:
                call(self.media)

    def length(self):
        return (self.media.get_metadata().get("duration") or 0) if self.media else 0

    def position(self):
        if self.paused and self.target is not None:
            return self.target
        return max(0, self.media.get_pts()) if self.media else 0

    def seek(self, seconds):
        if not self.media or not self.length() or self.later:
            return                            # still opening
        self.media.seek(seconds, relative=False)
        self.target, self.seeked = seconds, time.monotonic()
        self.peek = self.seeked + .6

    def rewind(self):
        import imageio_ffmpeg
        self.close()
        self.reader = imageio_ffmpeg.read_frames(self.path)
        meta = next(self.reader)
        self.full, self.step = meta["size"], 1 / (meta.get("fps") or 25)
        self.due = time.monotonic()

    def resize(self, size):
        self.size = size
        if self.media:
            self.media.set_size(*size)

    def pause(self):
        self.paused = not self.paused
        self.target, self.peek = None, 0
        if self.media:
            self.media.set_pause(self.paused)
        else:
            self.due = time.monotonic()

    def read(self):
        """(picture or None, seconds to wait, ended)"""
        from PIL import Image
        if self.paused:
            if self.media and time.monotonic() < self.peek:     # show the frame we moved to
                frame = self.media.get_frame(force_refresh=True)[0]
                if frame is not None:
                    picture = frame[0]
                    return Image.frombytes("RGB", picture.get_size(), bytes(picture.to_bytearray()[0])), .05, False
            return None, .05, False
        if self.media:
            self.run_later()
            frame, wait = self.media.get_frame()
            if self.sound:                       # a sound file never reports "eof", so go by its length
                length = self.media.get_metadata().get("duration") or 0
                if length and self.media.get_pts() >= length and time.monotonic() - self.seeked > .5:
                    wait = "eof"
            if wait == "eof":
                if not self.loop:
                    return None, 0, True
                self.media.seek(0, relative=False)
                self.seeked = time.monotonic()
                return None, .05, False
            if frame is None:
                return None, .02, False
            picture = frame[0]
            return Image.frombytes("RGB", picture.get_size(), bytes(picture.to_bytearray()[0])), wait, False
        raw = next(self.reader, None)
        if raw is None:
            if not self.loop:
                return None, 0, True
            self.rewind()
            return None, .01, False
        self.due += self.step
        picture = Image.frombytes("RGB", self.full, raw).resize(self.size, Image.BILINEAR)
        return picture, self.due - time.monotonic(), False

    def close(self):
        if self.media:
            self.media.close_player()
            self.media = None
        if self.reader:
            self.reader.close()
            self.reader = None


class MediaTools:
    """Methods of DeckStudio."""

    # ----- export -----
    def picture_file(self, i):
        """The picture to put in the .pptx: the original, or a copy with the adjustments baked in."""
        if not adjusted(i) and not any(i.get("crop", ())):
            return i["path"]
        from PIL import Image
        with Image.open(i["path"]) as original:
            picture = apply(cropped(original.convert("RGBA"), i), i)
        path = Path(tempfile.mkdtemp()) / "picture.png"
        picture.save(path)
        return str(path)

    def video_file(self, i, bg):
        """The video to put in the .pptx; converted once when it has adjustments or is not an .mp4."""
        source = Path(i["path"])
        start, end = i.get("start", 0), i.get("end")
        if not adjusted(i) and not any(i.get("crop", ())) and not start and not end and source.suffix.lower() == ".mp4":
            return str(source)
        import imageio_ffmpeg
        stat = source.stat()
        vf = video_filter(i, bg)
        name = hashlib.sha1(f"{source}|{stat.st_mtime_ns}|{stat.st_size}|{vf}|{start}|{end}".encode()).hexdigest()[:20]
        folder = Path(self.u.DATA_DIR) / "deck_videos"
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / f"{name}.mp4"
        if out.exists():
            return str(out)
        part = folder / f"{name}.part.mp4"
        command = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
                   *(["-ss", str(start)] if start else []), *(["-t", str(end - start)] if end else []), "-i", str(source), "-vf", vf,
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
                   "-movflags", "+faststart", str(part)]
        self.wait_for(command, f"Preparing video: {source.name}")
        part.replace(out)
        return str(out)

    def wait_for(self, command, message):
        """Run ffmpeg without freezing the window; the small box blocks edits and can cancel."""
        u = self.u
        box = tk.Toplevel(self.win)
        box.title("Deck Studio")
        box.configure(bg=u.CARD)
        box.transient(self.win.winfo_toplevel())
        box.resizable(False, False)
        cancelled = []
        tk.Label(box, text=message, bg=u.CARD, fg=u.FG, font=(u.UI_FONT, 10), padx=24, pady=14).pack()
        self.btn(box, "Cancel", lambda: cancelled.append(True)).pack(pady=(0, 12))
        box.protocol("WM_DELETE_WINDOW", lambda: cancelled.append(True))
        with tempfile.TemporaryFile() as log:
            job = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                box.update()
                box.grab_set()
                while job.poll() is None and not cancelled:
                    box.update()
                    time.sleep(.03)
            finally:
                if job.poll() is None:
                    job.kill()
                    job.wait()
                box.destroy()
            if cancelled:
                raise RuntimeError("Video preparation was cancelled.")
            if job.returncode:
                log.seek(0)
                raise RuntimeError("Could not convert the video.\n" + log.read().decode(errors="replace")[-600:])

    # ----- time bar under the slide: operator only, never on the display -----
    def start_time_bar(self):
        u = self.u
        row = self.time_row = tk.Frame(self.cv.master, bg=u.BG)
        self.time_state, self.time_drag = None, None
        self.btn(row, "⏪ 10s", lambda: self.time_skip(-10)).pack(side="left", padx=6, pady=4)
        self.btn(row, "10s ⏩", lambda: self.time_skip(10)).pack(side="right", padx=6)
        self.time_label = tk.Label(row, bg=u.BG, fg=u.FG, font=(u.UI_FONT, 10))
        self.time_label.pack(side="right", padx=6)
        bar = self.time_bar = tk.Canvas(row, bg=u.BG, highlightthickness=0, width=1, height=22, cursor="hand2")
        bar.pack(side="left", fill="x", expand=True)
        bar.bind("<Button-1>", self.time_press)
        bar.bind("<B1-Motion>", self.time_press)
        bar.bind("<ButtonRelease-1>", self.time_release)
        self.time_tick()

    def time_source(self):
        """(seconds in, length, seek function) of the video playing here or on the display, or None."""
        player = self.player
        if player:
            length = player.length()
            if not length:
                return None
            return min(player.position(), length), length, lambda s: player.seek(min(max(s, 0), max(0, length - .5)))
        show = getattr(getattr(self.app, "ppt_ctl", None), "show", None)
        if show is None or not show.win.winfo_exists() or show.order[show.pos] != self.at:
            return None
        state = show.timeline()
        if not state:
            return None
        n, at, length = state
        here, there = self.items(), show.slide["items"]
        if n >= len(here) or here[n].get("path") != there[n].get("path"):
            return None                       # the editor holds another deck
        return at, length, lambda s: show.seek_video(n, s)

    def time_tick(self):
        if not self.cv.winfo_exists():
            return
        try:
            self.draw_time_bar()
        except Exception as exc:
            print("Video time bar:", exc)
        self.cv.after(150, self.time_tick)

    def draw_time_bar(self):
        row, u = self.time_row, self.u
        state = self.time_state = self.time_source()
        if state is None:
            self.time_drag = None
            row.pack_forget()
            return
        if not row.winfo_manager():
            row.pack(side="bottom", fill="x", before=self.cv)
        at, length, _ = state
        if self.time_drag is not None:
            at = self.time_drag * length
        clock = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"
        self.time_label.config(text=f"{clock(at)} / {clock(length)}")
        bar = self.time_bar
        w = bar.winfo_width()
        x = 8 + max(0, w - 16) * min(1, at / length)
        bar.delete("all")
        bar.create_line(8, 11, w - 8, 11, fill=u.BORDER, width=5, capstyle="round")
        bar.create_line(8, 11, x, 11, fill=u.ACCENT_TXT, width=5, capstyle="round")
        bar.create_oval(x - 7, 4, x + 7, 18, fill="#ffffff", outline=u.ACCENT_TXT, width=2)

    def time_press(self, e):
        self.time_drag = min(1, max(0, (e.x - 8) / max(1, self.time_bar.winfo_width() - 16)))
        self.draw_time_bar()

    def time_release(self, e):
        if self.time_state and self.time_drag is not None:
            self.time_state[2](self.time_drag * self.time_state[1])
        self.time_drag = None

    def time_skip(self, seconds):
        if self.time_state:
            self.time_state[2](self.time_state[0] + seconds)

    # ----- playing on the slide -----
    def media_at_centre(self, n, e):
        """Is the click on the ▶ in the middle of video n?"""
        i = self.items()[n]
        if i["type"] != "video":
            return False
        cx = self.origin[0] + (i["x"] + i["w"] / 2) * self.k
        cy = self.origin[1] + (i["y"] + i["h"] / 2) * self.k
        r = max(14 * self.px, i["h"] * self.k * .12)
        return abs(e.x - cx) <= r and abs(e.y - cy) <= r

    def frame_size(self, item):
        """The size to decode at, so that the part kept by Crop fills the object."""
        l, t, r, b = item.get("crop", (0, 0, 0, 0))
        return (max(2, int(item["w"] * self.k / (1 - l - r))), max(2, int(item["h"] * self.k / (1 - t - b))))

    def play(self, item):
        """Play or pause a video on the slide."""
        show = getattr(self.app, "ppt_ctl", None)
        if item["type"] == "video" and getattr(show, "show", None) is not None:
            # same video on the same slide of the running show: play it there, not a second copy here
            slides = show.show.slides
            there = slides[self.at]["items"] if self.at < len(slides) else []
            number = next((n for n, i in enumerate(there)
                           if i["type"] == "video" and i.get("path") == item.get("path")), None)
            if number is not None and show.play_from_studio(self.at, number):
                self.stop_play()
                self.status.config(text="Playing on the display. Press play again to pause.")
                return
        if self.player and self.playing is item:
            self.player.pause()
            return
        self.stop_play()
        sound = item["type"] == "audio"
        size = (2, 2) if sound else self.frame_size(item)
        try:
            if sound:
                import ffpyplayer.player                     # silent ffmpeg fallback is no use for sound
            path = item["path"]
            if not sound and (item.get("start") or item.get("end")):
                cut = {k: item[k] for k in ("path", "start", "end") if k in item}
                path = self.video_file(cut, "#000000")       # made once, then reused
            self.player = Player(path, size, item.get("loop", False), item.get("mute", False), sound)
            if sound:
                volume = item.get("volume", 100) / 100
                if volume != 1:
                    self.player.when_ready(lambda media: media.set_volume(volume))
        except Exception as exc:
            self.status.config(text=f"Cannot play this file: {exc}")
            return
        self.playing, self.frame_now, self.play_wait = item, None, time.monotonic()
        self.play_tick()

    def play_tick(self):
        self.play_job = None
        player, item = self.player, self.playing
        if not player:
            return
        n = next((n for n, i in enumerate(self.items()) if i is item), None)
        if n is None or not self.cv.winfo_viewable():      # slide changed, deleted, or page left
            return self.stop_play()
        try:
            picture, wait, ended = player.read()
            if ended:
                return self.stop_play()
            if picture is not None:
                self.frame_now = picture
            if self.frame_now is not None:
                self.show_frame(n, item)
            if item["type"] == "video" and self.frame_now is None and time.monotonic() - self.play_wait > 8:
                raise RuntimeError("no picture from this file")
        except Exception as exc:
            self.stop_play()
            self.status.config(text=f"Cannot play this video: {exc}")
            return
        self.play_job = self.cv.after(max(5, int(min(wait, .1) * 1000)), self.play_tick)

    def live_photo(self, item, w, h):
        """The frame now showing, at the object's current size."""
        from PIL import Image, ImageTk
        size = (max(1, int(w)), max(1, int(h)))
        picture = cropped(self.frame_now, item)
        picture = picture if picture.size == size else picture.resize(size, Image.BILINEAR)
        self.frame_photo = ImageTk.PhotoImage(rotated(apply(picture, item), item), master=self.cv)
        return self.frame_photo

    def show_frame(self, n, item):
        found = self.cv.find_withtag(f"o{n}&&pic")
        if not found:
            return
        size = (max(2, int(item["w"] * self.k)), max(2, int(item["h"] * self.k)))
        if not self.grab and self.player.size != self.frame_size(item):   # decode at the new size
            self.player.resize(self.frame_size(item))
        self.cv.itemconfig(found[0], image=self.live_photo(item, *size))
        self.cv.delete(f"o{n}&&playmark")

    def stop_play(self):
        if self.play_job:
            self.cv.after_cancel(self.play_job)
        player, self.player, self.playing, self.play_job = self.player, None, None, None
        if player:
            player.close()
            if self.cv.winfo_exists():
                self.later(self.draw)                       # back to the first frame

    # ----- properties panel -----
    def open_props(self, item):
        """item: a picture, video or audio object, or None for the slide's background picture."""
        u, px = self.u, self.px
        self.close_props()
        slide = self.slides[self.at]
        self.tune = (item, slide)
        holder = item if item is not None else dict(slide.get("bgadjust", {}))
        panel = self.props = tk.Frame(self.page, bg=u.CARD, width=int(197 * px))
        panel.pack(side="right", fill="y", before=self.status)
        panel.pack_propagate(False)
        tk.Frame(panel, bg=u.BORDER, width=1).pack(side="left", fill="y")
        cv = tk.Canvas(panel, bg=u.CARD, highlightthickness=0, height=10, width=10, yscrollincrement=30)
        cv.pack(fill="both", expand=True)
        body = tk.Frame(cv, bg=u.CARD)
        window = cv.create_window(0, 0, window=body, anchor="nw")
        body.bind("<Configure>", lambda e: cv.configure(scrollregion=(0, 0, 0, body.winfo_reqheight())))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(window, width=e.width))
        sound = item is not None and item["type"] == "audio"
        kind = "Background" if item is None else {"video": "Video", "audio": "Audio"}.get(item["type"], "Picture")
        tk.Label(body, text=f"{kind} properties", bg=u.CARD, fg=u.FG, anchor="w",
                 font=(u.UI_FONT, 10, "bold")).pack(fill="x", padx=12, pady=(12, 4))
        self.scales = scales = {}
        checks = []

        def start(_=None):
            self.tuned = False

        def change(key, new):
            if new == holder.get(key, DEFAULTS.get(key, {"autoplay": True, "angle": 0, "volume": 100}.get(key, False))):
                return
            if not self.tuned:
                self.keep()                                 # one Undo step for each drag
                self.tuned = True
            holder[key] = new
            if item is None:
                slide["bgadjust"] = holder
            if key in ("loop", "mute", "volume"):
                self.stop_play()
            self.later(self.tune_draw)

        sliders = SLIDERS if item is None else (("angle", "Rotation", 0, 359), *SLIDERS)
        if sound:
            sliders = (("volume", "Volume", 0, 100),)
        for key, label, low, high in sliders:
            row = tk.Frame(body, bg=u.CARD)
            row.pack(fill="x", padx=12, pady=(5, 1))
            tk.Label(row, text=label, bg=u.CARD, fg=u.FG, font=(u.UI_FONT, 8)).pack(side="left")
            number = tk.Label(row, bg=u.CARD, fg=u.MUTED, font=(u.UI_FONT, 8))
            number.pack(side="right")
            var = tk.IntVar(body, value=int(holder.get(key, DEFAULTS.get(key, 100 if key == "volume" else 0))))
            number.config(textvariable=var)
            s = tk.Scale(body, variable=var, from_=low, to=high, orient="horizontal", showvalue=False,
                         bg=u.ACCENT_TXT, activebackground=u.ACCENT_TXT, troughcolor=u.BORDER,
                         highlightthickness=0, bd=0, sliderrelief="flat", sliderlength=int(14 * px),
                         width=int(8 * px), takefocus=0)
            s.config(command=lambda v, k=key: change(k, int(float(v))))
            s.bind("<ButtonPress-1>", start)
            s.pack(fill="x", padx=12)
            scales[key] = s

        def check(key, label, default):
            var = tk.BooleanVar(body, value=holder.get(key, default))

            def flip():
                start()
                change(key, var.get())
            tk.Checkbutton(body, text=label, variable=var, command=flip, bg=u.CARD, fg=u.FG, selectcolor=u.INPUT,
                           activebackground=u.CARD, activeforeground=u.FG, anchor="w", highlightthickness=0,
                           font=(u.UI_FONT, 9), takefocus=0).pack(fill="x", padx=10)
            checks.append(var)

        if not sound:
            check("flip", "Flip horizontally", False)
            check("flipv", "Flip vertically", False)
        if item is not None and item["type"] in ("video", "audio"):
            check("autoplay" if sound else "autostart", "Play automatically", sound)
            check("loop", "Loop", False)
            if sound:
                check("across", "Play across slides", False)
                check("hide", "Hide icon in show", False)
            else:
                check("mute", "Mute sound", False)
            self.btn(body, "Play / Pause", lambda: self.play(item)).pack(fill="x", padx=12, pady=(8, 2))
            if not sound:
                self.btn(body, "Trim…", lambda: self.trim_dialog(item)).pack(fill="x", padx=12, pady=2)
        if item is not None and item["type"] != "audio":
            self.btn(body, "Crop", self.start_crop).pack(fill="x", padx=12, pady=(8, 2))

        def reset():
            self.keep()
            for key in (*DEFAULTS, "autoplay", "autostart", "loop", "mute", "angle", "volume", "across", "hide"):
                holder.pop(key, None)
            if item is None:
                slide["bgadjust"] = {}
            self.stop_play()
            self.changed()
            self.open_props(item)

        self.btn(body, "Reset", reset).pack(fill="x", padx=12, pady=(8, 2))
        if item is None:
            self.btn(body, "Remove picture", lambda: (self.close_props(), self.background(bgimage=""))
                     ).pack(fill="x", padx=12, pady=2)
        self.btn(body, "Done", self.close_props, True).pack(fill="x", padx=12, pady=(2, 12))

        def wheel(e):
            if body.winfo_reqheight() > cv.winfo_height():
                cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
            return "break"

        def bind_wheel(w):
            w.bind("<MouseWheel>", wheel)
            for child in w.winfo_children():
                bind_wheel(child)
        bind_wheel(cv)

    def tune_draw(self):
        """Redraw only what the slider changes, then the thumbnail."""
        if not self.tune:
            return
        item = self.tune[0]
        n = next((n for n, i in enumerate(self.items()) if i is item), None)
        if n is None:
            self.draw()
        elif not (self.player and self.playing is item):    # a playing video picks it up on its next frame
            self.cv.delete(f"o{n}")
            self.render(self.cv, self.slides[self.at], self.k, *self.origin, only=[n])
            if n + 1 < len(self.items()) and self.cv.find_withtag(f"o{n + 1}"):
                self.cv.tag_lower(f"o{n}", f"o{n + 1}")
            self.outline()
        if not self.thumb_job:
            self.thumb_job = self.cv.after(120, self.refresh_thumb)

    def follow_props(self):
        """Keep the panel on what is selected; close it when that is gone."""
        if not self.tune:
            return
        item, slide = self.tune
        if self.slides[self.at] is not slide:
            return self.close_props()
        if item is None:
            if self.sel or not slide.get("bgimage"):
                self.close_props()
            return
        chosen = self.picked()
        if len(chosen) == 1 and chosen[0] is item:
            return
        if len(chosen) == 1 and chosen[0]["type"] in ("image", "video", "audio"):
            self.open_props(chosen[0])
        else:
            self.close_props()

    def close_props(self):
        if self.tune:
            self.tune = None
            self.props.destroy()

    # ----- sliding thumbnails -----
    def shift_thumb(self, n, to):
        """Move thumbnail n so that it is `to` pixels away from its own row."""
        now = self.shift.get(n, 0)
        if to != now:
            self.film.move(f"s{n}", 0, to - now)
            self.shift[n] = to

    def animate(self):
        if not self.anim_job:
            self.anim_job = self.film.after(15, self.animate_step)

    def animate_step(self):
        self.anim_job = None
        if not self.film.winfo_exists():
            return
        busy = False
        g = self.film_grab
        if g and g.get("gap") is not None:                 # held near the top or bottom: keep scrolling
            edge = -1 if g["at"] < 24 else 1 if g["at"] > self.film.winfo_height() - 24 else 0
            if edge:
                g["wait"] = (g.get("wait", 0) + 1) % 8
                if not g["wait"]:
                    self.film.yview_scroll(edge, "units")
                    self.place_drag()
                busy = True
        for n, goal in list(self.target.items()):
            now = self.shift.get(n, 0)
            step = goal if abs(goal - now) < 1.5 else now + (goal - now) * .28
            self.shift_thumb(n, step)
            if step == goal:
                del self.target[n]
            else:
                busy = True
        if busy:
            self.animate()

    def place_drag(self):
        """The held thumbnails follow the mouse; the others slide out of the way."""
        g, chosen = self.film_grab, self.chosen_slides()
        rest = [n for n in range(len(self.slides)) if n not in chosen]
        lead = chosen.index(g["n"]) if g["n"] in chosen else 0
        top = self.film.canvasy(g["at"]) - g["hold"] - lead * self.row_h     # top of the held block
        top = max(-self.row_h / 3, min(top, (len(rest) + .33) * self.row_h))
        to = max(0, min(len(rest), int(top / self.row_h + .5)))
        for j, n in enumerate(chosen):
            self.target.pop(n, None)
            self.shift_thumb(n, top + (j - n) * self.row_h)
            self.film.tag_raise(f"s{n}")
        for j, n in enumerate(rest):
            self.target[n] = (j + (len(chosen) if j >= to else 0) - n) * self.row_h
        g["gap"] = rest[to] if to < len(rest) else len(self.slides)
        self.animate()

    def spots(self):
        """Where each slide's thumbnail is on screen now."""
        return {id(s): n * self.row_h + self.shift.get(n, 0) for n, s in enumerate(self.slides)}

    def glide(self, before):
        """After the thumbnails were redrawn, slide each one from where it was to its new row."""
        for n, s in enumerate(self.slides):
            if id(s) in before and abs(before[id(s)] - n * self.row_h) >= 1:
                self.shift_thumb(n, before[id(s)] - n * self.row_h)
                self.target[n] = 0
        for n in self.chosen_slides():
            self.film.tag_raise(f"s{n}")
        self.animate()
