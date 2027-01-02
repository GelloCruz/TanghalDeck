"""TanghalDeck's own slide show (no Microsoft PowerPoint needed), and export to PDF or pictures."""
import copy, faulthandler, json, queue, sys, time, tkinter as tk
from pathlib import Path

import deck_fx, deck_media


def click_groups(items):
    """Animation steps bunched by the click that starts them: (needs a click, steps)."""
    groups = []
    for step in deck_fx.steps_of(items):
        click = step[2].get("start", "On click") == "On click"
        if click or not groups:
            groups.append((click, [step]))
        else:
            groups[-1][1].append(step)
    return groups


class Renderer:
    """Draws slides without a Deck Studio window."""

    def __init__(self):
        import deck_maker
        self.THEMES, self.POLYGONS, self.sources = deck_maker.THEMES, deck_maker.POLYGONS, {}

    def source(self, i):
        import deck_maker
        return deck_maker.DeckStudio.source(self, i)

    def picture_of(self, slide, w, only=None, clear=False):
        import deck_maker
        return deck_maker.DeckStudio.picture_of(self, slide, w, only, clear)


class SlideShow:
    current = None

    def __init__(self, app, mon, renderer, slides, start=0, controller=None, focus=True, windowed=False):
        if SlideShow.current:
            SlideShow.current.close()
        SlideShow.current = self
        self.app, self.mon, self.r, self.slides, self.ctl = app, mon, renderer, slides, controller
        self.order = [n for n, s in enumerate(slides) if not s.get("hidden") or n == start] or [start]
        self.pos = self.order.index(start) if start in self.order else 0
        self.job = self.play_job = self.auto_job = None
        self.players, self.photo, self.blank, self.typed, self.ended = [], None, False, "", False
        self.windowed = windowed                        # never covers the operator's own screen
        w = self.win = tk.Toplevel(app.root)
        w.configure(bg="black")
        if mon is None or windowed:
            self.W, self.H = 960, 540
            w.title("TanghalDeck slide show")
            w.geometry("960x540")
        else:
            app.close_display(mon.idx)                 # a black screen or timer would cover the slides
            self.W, self.H = (960, 540) if mon.virtual else (mon.w, mon.h)
            w.overrideredirect(True)
            w.geometry(f"{mon.w}x{mon.h}+{mon.left}+{mon.top}")
            w.attributes("-topmost", True)
        self.measure()
        cv = self.cv = tk.Canvas(w, bg="black", highlightthickness=0, cursor="" if windowed else "none")
        cv.pack(fill="both", expand=True)
        w.bind("<Key>", self.key)
        cv.bind("<Button-1>", self.click)
        cv.bind("<Button-3>", lambda e: self.previous())
        cv.bind("<MouseWheel>", lambda e: self.previous() if e.delta > 0 else self.next())
        w.protocol("WM_DELETE_WINDOW", lambda: app.stop_ppt() if controller else self.close())
        if windowed:
            w.iconify()                                 # waits on the taskbar; the remote is what you see
            cv.bind("<Configure>", self.resized)
        else:
            w.update_idletasks()
            w.lift()
            if focus:                                   # with the remote, the keyboard stays with the operator
                w.focus_force()
        self.enter(transition=False)

    def measure(self):
        self.sw = max(2, int(min(self.W, self.H * 16 / 9)))
        self.sh = int(self.sw * 9 / 16)
        self.ox, self.oy = (self.W - self.sw) // 2, (self.H - self.sh) // 2

    def resized(self, e):
        if e.width < 100 or e.height < 100 or (e.width, e.height) == (self.W, self.H):
            return
        self.W, self.H = e.width, e.height
        self.measure()
        if not (self.job or self.blank or self.ended):
            self.paint(self.still(self.done))

    def replace_slides(self, slides):
        """Take in edits made while presenting, staying on the slide being shown."""
        before, at = self.slides, self.order[self.pos]
        old = before[at]
        key = lambda s: json.dumps(s, sort_keys=True)
        moved = len(slides) != len(before) or sorted(map(key, slides)) == sorted(map(key, before))
        same = [n for n, s in enumerate(slides) if s == old] if moved else []
        n = min(same, key=lambda i: abs(i - at)) if same else min(at, len(slides) - 1)
        self.slides = slides
        self.order = [i for i, s in enumerate(slides) if not s.get("hidden") or i == n]
        self.pos = self.order.index(n)
        new = slides[n]
        if new == old:
            return
        self.stop_motion()
        self.groups = click_groups(new["items"])
        self.done = min(self.done, len(self.groups))
        media = ("video", "audio")
        keep = []
        for entry in self.players:
            was = entry["item"]
            places = slides if was.get("across") else [new]
            found = next((i for s in [new] + places for i in s["items"]
                          if i["type"] == was["type"] and i.get("path") == was["path"]), None)
            if found:
                entry["item"] = found
                number = next((n for n, i in enumerate(new["items"]) if i is found), None)
                if number is not None and entry["tag"] != f"media{number}":     # layers were reordered
                    self.cv.delete(entry["tag"])
                    entry["tag"], entry["due"] = f"media{number}", 0
                keep.append(entry)
            else:
                entry["player"].close()
                self.cv.delete(entry["tag"])
        self.players = keep
        if self.blank or self.ended:
            return
        self.paint(self.still(self.done))
        had = {i["path"] for i in old["items"] if i["type"] in media}
        playing = {e["item"]["path"] for e in self.players}
        hidden = self.hidden_objects(self.done)
        for number, item in enumerate(new["items"]):       # only media that was just added starts
            if (item["type"] in media and item["path"] not in had | playing and number not in hidden
                    and deck_fx.starts_alone(item)):
                self.play(number, item)
        if self.groups and not self.groups[0][0] and self.done == 0:
            self.play_group()
        else:
            self.wait_auto()

    @property
    def slide(self):
        return self.slides[self.order[self.pos]]

    def paint(self, image):
        from PIL import ImageTk
        self.photo = ImageTk.PhotoImage(image, master=self.cv)
        self.cv.delete("slide")
        self.cv.create_image(self.ox, self.oy, image=self.photo, anchor="nw", tags="slide")
        self.cv.tag_lower("slide")

    def hidden_objects(self, done):
        """Objects not on screen after `done` click groups."""
        hidden = set()
        steps = [s for _, group in self.groups for s in group]
        for n, way, _ in reversed(steps):
            if way == "in":
                hidden.add(n)
        for _, group in self.groups[:done]:
            for n, way, _ in group:
                hidden.discard(n) if way == "in" else hidden.add(n)
        return hidden

    def still(self, done, without=()):
        items = self.slide["items"]
        off = self.hidden_objects(done) | set(without)
        off |= {n for n, i in enumerate(items) if i["type"] == "audio" and i.get("hide")}
        only = set(range(len(items))) - off
        return self.r.picture_of(self.slide, self.sw, only=only).convert("RGB")

    def stop_motion(self):
        for name in ("job", "auto_job"):
            if getattr(self, name):
                self.win.after_cancel(getattr(self, name))
                setattr(self, name, None)

    def stop_media(self, everything=False):
        """Background music marked to play across slides stays until the show ends."""
        keep = []
        for entry in self.players:
            if entry["item"].get("across") and not everything:
                keep.append(entry)
            else:
                entry["player"].close()
                self.cv.delete(entry["tag"])
        self.players = keep

    def enter(self, transition=True, done=0, old=None):
        self.stop_motion()
        self.stop_media()
        self.ended = False
        if self.ctl:
            self.ctl.events.put(("state", self.order[self.pos] + 1, False))
        self.groups, self.done = click_groups(self.slide["items"]), done
        new = self.still(done)
        spec = self.slide.get("transition", {})
        name = spec.get("name", "None")
        if transition and old is not None and name != "None":
            seconds = deck_fx.SPEEDS[spec.get("speed", "Medium")][1]
            self.run(seconds, lambda t: deck_fx.transition_frame(old, new, name, t), self.arrived)
        else:
            self.paint(new)
            self.arrived()

    def arrived(self):
        self.job = None
        self.start_media()
        if self.groups and not self.groups[0][0] and self.done == 0:
            self.play_group()
        else:
            self.wait_auto()

    def wait_auto(self):
        after = self.slide.get("transition", {}).get("after")
        if after and self.done >= len(self.groups):
            self.auto_job = self.win.after(int(float(after) * 1000), self.next)

    def run(self, seconds, frame, then):
        began = time.monotonic()

        def tick():
            t = min(1, (time.monotonic() - began) / max(.05, seconds))
            self.paint(frame(t))
            if t < 1:
                self.job = self.win.after(15, tick)
            else:
                self.job = None
                then()
        tick()

    def play_group(self):
        steps = self.groups[self.done][1]
        items, k = self.slide["items"], self.sw / 960
        moving = {s[0] for s in steps}
        base = self.still(self.done, without=moving)
        off = self.hidden_objects(self.done)
        clips, clock, last = [], 0, 0
        for n, way, a in steps:
            begin = last if a.get("start") == "With previous" else clock
            begin += a.get("delay", 0)
            layer = self.r.picture_of(self.slide, self.sw, only={n}, clear=True)
            x0, y0, x1, y1 = (int(v * k) for v in deck_media.bounds(items[n]))
            box = (x0, y0, max(1, x1 - x0), max(1, y1 - y0))
            dur = max(.05, a.get("dur", .5))
            clips.append((begin, dur, n, layer, box, a["name"], way))
            last, clock = begin, max(clock, begin + dur)

        def frame(t):
            now, out = t * clock, base
            for begin, dur, n, layer, box, name, way in clips:
                u = (now - begin) / dur
                if u < 0:
                    if way == "out" or n not in off:
                        out = out.copy()
                        out.paste(layer, (0, 0), layer)
                else:
                    out = deck_fx.effect_frame(out, layer, box, name, way, min(1, u))
            return out

        def finished():
            self.done += 1
            self.paint(self.still(self.done))
            if self.done < len(self.groups) and not self.groups[self.done][0]:
                self.play_group()
            else:
                self.wait_auto()
        self.run(clock, frame, finished)

    # ----- video and sound -----
    def start_media(self):
        playing = {e["item"]["path"] for e in self.players}
        hidden = self.hidden_objects(self.done)
        for n, item in enumerate(self.slide["items"]):
            if (item["type"] in ("video", "audio") and n not in hidden and deck_fx.starts_alone(item)
                    and item["path"] not in playing):
                self.play(n, item)

    def play(self, n, item):
        k, sound = self.sw / 960, item["type"] == "audio"
        size = (2, 2) if sound else (max(2, int(item["w"] * k)) // 2 * 2, max(2, int(item["h"] * k)) // 2 * 2)
        try:
            if sound:
                import ffpyplayer.player
            player = deck_media.Player(item["path"], size, item.get("loop", False), item.get("mute", False), sound)
            if player.media:
                volume, start = item.get("volume", 100) / 100, item.get("start")
                if volume != 1:
                    player.when_ready(lambda media: media.set_volume(volume))
                if start and not sound:
                    player.when_ready(lambda media: media.seek(start, relative=False))
        except Exception as exc:
            print("Slide show media:", exc)
            return
        self.players.append(dict(item=item, player=player, tag=f"media{n}", due=0))
        if not self.play_job:
            self.media_tick()

    def media_tick(self):
        from PIL import ImageTk
        self.play_job = None
        k, now = self.sw / 960, time.monotonic()
        for entry in list(self.players):
            if now < entry["due"]:
                continue
            item, player = entry["item"], entry["player"]
            try:
                picture, wait, ended = player.read()
            except Exception as exc:
                print("Slide show media:", exc)
                ended = True
                picture, wait = None, 0
            if item["type"] == "video" and player.media and item.get("end") and player.media.get_pts() >= item["end"]:
                ended = True
            if ended:
                player.close()
                self.players.remove(entry)
                continue
            entry["due"] = now + max(0, min(wait, .1))
            if picture is not None and item["type"] == "video" and not self.job and not self.blank:
                size = (max(1, int(item["w"] * k)), max(1, int(item["h"] * k)))
                picture = deck_media.cropped(picture, item).resize(size)
                picture = deck_media.rotated(deck_media.apply(picture, item), item)
                entry["frame"] = picture            # the remote shows it too
                entry["drawn"] = entry.get("drawn", 0) + 1
                entry["photo"] = ImageTk.PhotoImage(picture, master=self.cv)
                self.cv.delete(entry["tag"])
                self.cv.create_image(self.ox + (item["x"] + item["w"] / 2) * k, self.oy + (item["y"] + item["h"] / 2) * k,
                                     image=entry["photo"], tags=entry["tag"])
        if self.players:
            wait = min(e["due"] for e in self.players) - time.monotonic()
            self.play_job = self.win.after(max(10, int(wait * 1000)), self.media_tick)

    def videos(self):
        hidden = self.hidden_objects(self.done)
        return [(n, i) for n, i in enumerate(self.slide["items"]) if i["type"] == "video" and n not in hidden]

    def player_of(self, n, item):
        """The running player of this video. Matched by place and file: live edits replace the item objects."""
        return next((e for e in self.players
                     if e["tag"] == f"media{n}" and e["item"]["path"] == item["path"]), None)

    def timeline(self):
        """(number, seconds in, length) of the video the remote's time bar follows, or None."""
        found = [(n, i, self.player_of(n, i)) for n, i in self.videos()]
        found = [f for f in found if f[2]]
        if not found or self.blank or self.ended:
            return None
        n, item, entry = next((f for f in found if not f[2]["player"].paused), found[0])
        player, first = entry["player"], item.get("start") or 0
        last = min(item.get("end") or player.length(), player.length())
        if last <= first:
            return None
        return n, min(max(player.position() - first, 0), last - first), last - first

    def seek_video(self, n, seconds):
        """Move to this many seconds after the video's start."""
        for number, item in self.videos():
            entry = self.player_of(number, item)
            if number == n and entry:
                first, player = item.get("start") or 0, entry["player"]
                last = min(item.get("end") or player.length(), player.length())
                player.seek(first + min(max(seconds, 0), max(0, last - first - .5)))
                entry["due"] = 0

    def toggle_video(self, n=None):
        """Play or pause one video (the first on the slide if none is named). False if there is none."""
        found = [(m, i) for m, i in self.videos() if n is None or m == n]
        if not found or self.blank or self.ended or self.job:
            return False
        number, item = found[0]
        entry = self.player_of(number, item)
        if entry:
            entry["player"].pause()
        else:
            self.play(number, item)
        return True

    def click(self, e):
        """A click on a video plays or pauses it; anywhere else goes on."""
        k = self.sw / 960
        for n, item in reversed(self.videos()):
            x0, y0, x1, y1 = deck_media.bounds(item)
            if x0 * k <= e.x - self.ox <= x1 * k and y0 * k <= e.y - self.oy <= y1 * k:
                if self.toggle_video(n):
                    return
        self.next()

    def toggle_media(self):
        for entry in self.players:
            entry["player"].pause()

    # ----- moving about -----
    def next(self):
        if self.ended:
            return self.close()
        if self.job:                                    # a second click finishes the motion at once
            self.stop_motion()
            self.done = min(len(self.groups), self.done + 1) if self.groups else 0
            self.paint(self.still(self.done))
            return self.start_media()
        self.stop_motion()
        if self.done < len(self.groups):
            return self.play_group()
        if self.pos + 1 >= len(self.order):
            return self.finish()
        old = self.still(self.done)
        self.pos += 1
        self.enter(old=old)

    def previous(self):
        self.stop_motion()
        if self.ended:
            return self.enter(transition=False, done=len(click_groups(self.slide["items"])))
        if self.done > 0:
            self.done -= 1
            return self.paint(self.still(self.done))
        if self.pos:
            self.pos -= 1
            self.enter(transition=False, done=len(click_groups(self.slide["items"])))

    def go(self, pos):
        self.pos = max(0, min(len(self.order) - 1, pos))
        self.enter(transition=False)

    def goto_slide(self, number):
        """Slide number counted from 1, as the remote shows it (hidden slides may be asked for)."""
        n = max(0, min(len(self.slides) - 1, number - 1))
        if n not in self.order:
            self.order = sorted(self.order + [n])
        self.go(self.order.index(n))

    def finish(self):
        from PIL import Image, ImageDraw
        if self.ctl:                                    # stay on the last slide, as the remote expects
            if self.ctl.loop:
                return self.go(0)
            return self.ctl.events.put(("note", "Last slide – press End show when you are finished"))
        self.stop_media(everything=True)
        self.ended = True
        im = Image.new("RGB", (self.sw, self.sh), "black")
        ImageDraw.Draw(im).text((self.sw / 2, self.sh / 2), "End of slide show. Click to exit.", fill="#bbbbbb", anchor="mm")
        self.paint(im)

    def key(self, e):
        k = e.keysym
        if self.blank:
            self.blank = False
            return self.paint(self.still(self.done))
        if k == "Escape":
            self.app.stop_ppt() if self.ctl else self.close()
        elif k in ("Right", "Down", "space", "Next"):
            self.next()
        elif k in ("Left", "Up", "BackSpace", "Prior"):
            self.previous()
        elif k == "Home":
            self.go(0)
        elif k == "End":
            self.go(len(self.order) - 1)
        elif k.isdigit():
            self.typed += k
        elif k in ("Return", "KP_Enter"):
            if self.typed:
                number, self.typed = int(self.typed) - 1, ""
                self.go(next((p for p, n in enumerate(self.order) if n >= number), len(self.order) - 1))
            else:
                self.next()
        elif k.lower() == "b":
            from PIL import Image
            self.stop_motion()
            self.blank = True
            for entry in self.players:
                self.cv.delete(entry["tag"])
            self.paint(Image.new("RGB", (self.sw, self.sh), "black"))
        elif k.lower() == "p":
            self.toggle_media()

    def close(self):
        self.stop_motion()
        self.stop_media(everything=True)
        if self.play_job:
            self.win.after_cancel(self.play_job)
            self.play_job = None
        if self.win.winfo_exists():
            self.win.destroy()
        if SlideShow.current is self:
            SlideShow.current = None


# ----- driven by the PowerPoint Remote window -----
class Exporter:
    """Slide previews for the remote: the same jobs as the PowerPoint exporter, drawn by TanghalDeck.

    One small picture at a time on the Tk loop: drawing them on a second thread can take the whole
    program down on Windows."""

    def __init__(self, root, slides, folder, count):
        self.root, self.slides, self.folder, self.count = root, slides, Path(folder), count
        self.results, self.want, self.done = queue.Queue(), [], set()
        self.renderer, self.thumb, self.job = Renderer(), 1, None
        self.again = set()                      # previews to redraw after an edit

    def refresh(self, slides, changed):
        self.slides, self.count = slides, len(slides)
        self.done -= set(changed)
        self.again |= set(changed)
        if not self.job:
            self.job = self.root.after(30, self.step)

    def hi_path(self, n):
        return str(self.folder / f"slide_{n}.jpg")

    def thumb_path(self, n):
        return str(self.folder / f"thumb_{n}.jpg")

    def start(self):
        self.job = self.root.after(200, self.step)

    def set_want(self, numbers):
        self.want = list(numbers)
        if not self.job:
            self.job = self.root.after(30, self.step)

    def stop(self):
        if self.job:
            self.root.after_cancel(self.job)
        self.job, self.count, self.want = None, 0, []

    def join(self, timeout=None):
        pass

    def step(self):
        self.job = None
        want = [n for n in self.want if 1 <= n <= self.count and n not in self.done]
        if want:
            kind, n, path, width = "hi", want[0], self.hi_path(want[0]), 960
            self.done.add(n)
        elif self.thumb <= self.count:
            kind, n, path, width = "thumb", self.thumb, self.thumb_path(self.thumb), 320
            self.thumb += 1
        else:
            self.again = {n for n in self.again if n <= self.count}
            if not self.again:
                return
            n = min(self.again)
            self.again.remove(n)
            kind, path, width = "thumb", self.thumb_path(n), 320
        try:
            self.renderer.picture_of(self.slides[n - 1], width).convert("RGB").save(path, quality=90)
            self.results.put((kind, n, None))
        except Exception as exc:
            self.results.put((kind, n, str(exc)))
        self.job = self.root.after(60, self.step)          # leave time for clicks and the slide show


class Commands:
    def __init__(self, run):
        self.put = run


class Controller:
    """Stands in for the PowerPoint controller, so the PowerPoint Remote drives our own slide show."""
    hwnd = 0

    def __init__(self, app, mon, slides, start, loop, windowed, live=None, path=None):
        self.app, self.mon, self.start_at, self.loop, self.windowed = app, mon, start, loop, windowed
        self.live, self.path, self.seen = live, path, json.dumps(slides)
        self.slides, self.count = copy.deepcopy(slides), len(slides)
        self.grab, self.bound = None, None       # a picture being resized in the remote
        self.published = self.base_key = self.base = self.later_job = None
        self.stale = set()                       # previews waiting for the editing to pause
        self.dragged = set()                     # slides changed in place by the remote's resize
        self.editor = None                       # the typing box open in the remote
        self.events, self.cmds, self.show = queue.Queue(), Commands(self.command), None

    def start(self):
        self.events.put(("started", self.count))
        self.show = SlideShow(self.app, self.mon, Renderer(), self.slides, self.start_at, self,
                              False, self.windowed)
        if self.live:
            self.app.root.after(300, self.watch)
        self.reported = None
        self.app.root.after(250, self.report_videos)
        self.app.root.after(250, self.mirror_videos)

    # ----- move and resize pictures from the remote -----
    def pictures(self):
        """(number, item) of the pictures, videos and text boxes on this slide that can be changed."""
        if not self.live or self.live() is None or self.show.blank or self.show.job:
            return []
        hidden = self.show.hidden_objects(self.show.done)
        return [(n, i) for n, i in enumerate(self.show.slide["items"]) if i["type"] in ("image", "video", "text") and n not in hidden]

    def draw_handles(self, cv, left, top, k):
        if cv is not self.bound:                    # a new remote window
            self.bound = cv
            cv.bind("<Button-1>", self.grab_picture, add="+")
            cv.bind("<B1-Motion>", self.drag_picture, add="+")
            cv.bind("<ButtonRelease-1>", self.drop_picture, add="+")
            cv.bind("<Double-Button-1>", self.edit_text, add="+")
        self.view = left, top, k
        cv.delete("handle")
        for n, i in self.pictures():
            x0, y0 = left + i["x"] * k, top + i["y"] * k
            x1, y1 = x0 + i["w"] * k, y0 + i["h"] * k
            cv.create_rectangle(x0, y0, x1, y1, outline="#7c6cf0", width=2, dash=(4, 3), tags="handle")
            cv.create_rectangle(x1 - 7, y1 - 7, x1 + 7, y1 + 7, fill="#ffffff", outline="#7c6cf0",
                                width=2, tags="handle")

    def grab_picture(self, e):
        if self.editor:                             # a click outside the typing box saves it
            return self.close_editor()
        if self.app.ppt_ctl is not self or not self.pictures():
            return
        left, top, k = self.view
        x, y, reach = (e.x - left) / k, (e.y - top) / k, 12 / k
        for n, i in reversed(self.pictures()):      # the topmost one first
            corner = abs(x - i["x"] - i["w"]) <= reach and abs(y - i["y"] - i["h"]) <= reach
            if corner or (i["x"] <= x <= i["x"] + i["w"] and i["y"] <= y <= i["y"] + i["h"]):
                self.grab = dict(slide=self.show.order[self.show.pos], n=n, resize=corner, x=x, y=y,
                                 box=(i["x"], i["y"], i["w"], i["h"]), moved=False, painted=0, studio=0)
                show, k = self.show, self.show.sw / 960
                self.grab["base"] = show.still(show.done, without={n})
                layer = show.r.picture_of(show.slide, show.sw, only={n}, clear=True)
                self.grab["layer"] = layer.crop(tuple(int(v * k) for v in deck_media.bounds(i)))
                return

    def drag_picture(self, e):
        g, studio = self.grab, self.studio()
        if not g or studio is None:
            return
        left, top, k = self.view
        dx, dy = (e.x - left) / k - g["x"], (e.y - top) / k - g["y"]
        if not g["moved"]:
            if abs(dx) * k + abs(dy) * k < 3:
                return
            studio.keep()                           # one Undo step in Deck Studio
            g["moved"] = True
            self.app.ppt_dragging = True            # quicker, rougher preview while moving
        item = studio.slides[g["slide"]]["items"][g["n"]]
        x, y, w, h = g["box"]
        if g["resize"] and item["type"] == "text":  # the box changes, the letters keep their size
            item["w"], item["h"] = max(40, w + dx), max(20, h + dy)
        elif g["resize"]:                           # from the corner, keeping the shape
            scale = max(20 / min(w, h), 1 + (dx * w + dy * h) / (w * w + h * h))
            item["w"], item["h"] = w * scale, h * scale
        else:
            item["x"], item["y"] = x + dx, y + dy
        if time.monotonic() - g["painted"] > .05:
            g["painted"] = time.monotonic()
            self.paint_change(studio)

    def paint_change(self, studio):
        """Show the change on the display, in the remote and in Deck Studio."""
        g, show = self.grab, self.show
        item, k = studio.slides[g["slide"]]["items"][g["n"]], show.sw / 960
        x0, y0, x1, y1 = (int(v * k) for v in deck_media.bounds(item))
        show.slide["items"][g["n"]].update({key: item[key] for key in ("x", "y", "w", "h")})
        if item["type"] == "text" and g["resize"]:      # wrap the words again
            layer = show.r.picture_of(show.slide, show.sw, only={g["n"]}, clear=True).crop((x0, y0, x1, y1))
        else:
            layer = g["layer"]
        layer = layer.resize((max(1, x1 - x0), max(1, y1 - y0))).convert("RGBA")
        image = g["base"].copy()
        image.paste(layer, (x0, y0), layer)
        if self.mon is not None and self.mon.virtual:
            self.app.ppt_live = (self, image)
        else:
            show.paint(image)
        self.dragged.add(g["slide"] + 1)    # so apply() redraws it: comparing old and new finds no change
        self.move_frame(g["n"])
        self.app.ppt_cur_src = image
        self.app.redraw_remote_images()
        if self.bound is not None:          # redrawing cleared the boxes: put them back at once
            self.draw_handles(self.bound, *self.view)
        if g.get("dropped") and studio.cv.winfo_viewable() and studio.at == g["slide"]:
            studio.draw()                   # only on release, so dragging stays smooth

    def drop_picture(self, e):
        g, studio = self.grab, self.studio()
        self.app.ppt_dragging = False
        if g and g["moved"] and studio is not None:
            g["dropped"] = True
            self.paint_change(studio)
            studio.thumb(g["slide"])
        self.grab = None                            # watch() now saves it and redraws the previews

    def move_frame(self, n):
        """A video's picture on the display follows its box, even while it is paused."""
        show = self.show
        item = show.slide["items"][n]
        entry = show.player_of(n, item) if item["type"] == "video" else None
        if not entry or "frame" not in entry:
            return
        from PIL import ImageTk
        k = show.sw / 960
        size = (max(1, int(item["w"] * k)), max(1, int(item["h"] * k)))
        entry["photo"] = ImageTk.PhotoImage(entry["frame"].resize(size), master=show.cv)
        show.cv.delete(entry["tag"])
        show.cv.create_image(show.ox + (item["x"] + item["w"] / 2) * k, show.oy + (item["y"] + item["h"] / 2) * k,
                             image=entry["photo"], tags=entry["tag"])

    # ----- typing into a text box from the remote: the display changes only when saved -----
    def edit_text(self, e):
        if self.app.ppt_ctl is not self or self.editor or not self.pictures():
            return
        left, top, k = self.view
        x, y = (e.x - left) / k, (e.y - top) / k
        found = next(((n, i) for n, i in reversed(self.pictures()) if i["type"] == "text"
                      and i["x"] <= x <= i["x"] + i["w"] and i["y"] <= y <= i["y"] + i["h"]), None)
        if not found:
            return
        self.grab = None
        n, item = found
        cv = self.bound
        box = tk.Text(cv, wrap="word", undo=True, bg="#14161c", fg="#ffffff", insertbackground="#ffffff",
                      relief="flat", highlightthickness=2, highlightcolor="#7c6cf0", font=("Segoe UI", 13))
        box.insert("1.0", item["text"])
        box.edit_reset()
        width, height = max(260, item["w"] * k), max(90, item["h"] * k)
        box.place(x=max(0, min(left + item["x"] * k, cv.winfo_width() - width)),
                  y=max(0, min(top + item["y"] * k, cv.winfo_height() - height)), width=width, height=height)
        box.bindtags((box, "Text", "all"))      # so Space, arrows and Esc do not reach the remote
        box.bind("<Control-Return>", lambda e: self.close_editor() or "break")
        box.bind("<Escape>", lambda e: self.close_editor(save=False) or "break")
        box.bind("<FocusOut>", lambda e: self.close_editor())
        self.editor = box, self.show.order[self.show.pos], n, item["text"]
        box.focus_force()
        self.events.put(("note", "Ctrl+Enter or click outside to save, Esc to cancel"))

    def close_editor(self, save=True):
        if not self.editor:
            return
        (box, slide, n, before), self.editor = self.editor, None
        if not box.winfo_exists():
            return
        words = box.get("1.0", "end-1c")
        box.destroy()
        if self.app.remote_alive():
            self.app.ppt_remote.focus_set()
        studio = self.studio()
        if not save or words == before or studio is None or slide >= len(studio.slides):
            return
        items = studio.slides[slide]["items"]
        if n >= len(items) or items[n].get("text") != before:      # changed in Deck Studio meanwhile
            return self.events.put(("note", "Not saved: this text was changed in Deck Studio"))
        studio.stop_edit()
        studio.keep()                               # one Undo step
        items[n]["text"] = words
        self.fit_height(studio.slides[slide], n)
        if studio.at == slide:
            studio.changed()
        else:
            studio.thumb(slide)                     # watch() takes it to the display

    def fit_height(self, slide, n):
        """Make the box taller when the new words no longer fit."""
        item = slide["items"][n]
        if item.get("angle"):
            return
        trial = dict(slide, items=[dict(i) for i in slide["items"]])
        trial["items"][n].update(y=0, h=540, valign="top")
        ink = self.show.r.picture_of(trial, 960, only={n}, clear=True).getbbox()
        if ink and ink[3] + 4 > item["h"]:
            item["h"] = ink[3] + 4

    def studio(self):
        if not self.live or self.live() is None:
            return None
        import workspace
        return workspace.get(self.app).pages["powerpoint:deck"].studio

    def publish(self):
        """The slide as it looks this moment, for the test screen's panel."""
        show = self.show
        videos = [e for e in show.players if e["item"]["type"] == "video" and "frame" in e]
        key = (show.order[show.pos], show.done, show.blank, json.dumps(show.slide["items"]),
               tuple(e.get("drawn", 0) for e in videos))
        if key == self.published:
            return
        if show.blank:
            image = show.still(show.done).point(lambda v: 0)
        else:
            if key[:4] != self.base_key:            # the slide itself is only drawn when it changes
                self.base_key, self.base = key[:4], show.still(show.done)
            image = self.base.copy()
            k = show.sw / 960
            for entry in videos:
                x0, y0, x1, y1 = (int(v * k) for v in deck_media.bounds(entry["item"]))
                frame = entry["frame"].resize((max(1, x1 - x0), max(1, y1 - y0))).convert("RGBA")
                image.paste(frame, (x0, y0), frame)
        self.published = key
        self.app.ppt_live = (self, image)

    def play_from_studio(self, slide, number):
        """Deck Studio's play button: go to that slide and play there."""
        show = self.show
        if show.order[show.pos] != slide:
            show.goto_slide(slide + 1)
        return show.toggle_video(number)

    def mirror_videos(self):
        """Move the video in the remote's Current Slide preview along with the display."""
        show, app = self.show, self.app
        if app.ppt_ctl is not self or not show.win.winfo_exists():
            return
        try:
            if self.mon is not None and self.mon.virtual and not self.grab:
                self.publish()
            app.ppt_playing = any(e["item"]["type"] == "video" and not e["player"].paused for e in show.players)
            if app.remote_alive():
                app.draw_timeline(show.timeline())
                if self.editor and self.editor[1] != show.order[show.pos]:
                    self.close_editor()             # moved to another slide: save what was typed
            src = app.ppt_cur_src if app.remote_alive() else None
            if src is not None and app.ppt_last_idx == show.order[show.pos] + 1:
                from PIL import ImageTk
                cv = app.ppt_cur_canvas
                cw, ch = cv.winfo_width(), cv.winfo_height()
                scale = min(cw / src.width, ch / src.height)
                w, h = src.width * scale, src.height * scale
                left, top = (cw - w) / 2, (ch - h) / 2
                cv.delete("video_frame")
                for entry in show.players:
                    if entry["item"]["type"] != "video" or "frame" not in entry:
                        continue
                    x0, y0, x1, y1 = deck_media.bounds(entry["item"])
                    size = (max(1, int((x1 - x0) / 960 * w)), max(1, int((y1 - y0) / 540 * h)))
                    entry["mirror"] = ImageTk.PhotoImage(entry["frame"].resize(size), master=cv)
                    cv.create_image(left + x0 / 960 * w, top + y0 / 540 * h, image=entry["mirror"],
                                    anchor="nw", tags="video_frame")
                cv.tag_raise("video_button")        # the pause button stays on top
                self.draw_handles(cv, left, top, w / 960)
        except Exception as exc:
            print("Video preview:", exc)
        app.root.after(66, self.mirror_videos)

    def report_videos(self):
        """Tell the remote where the videos are on this slide and which one is playing."""
        show = self.show
        if self.app.ppt_ctl is not self or not show.win.winfo_exists():
            return
        try:
            found = []
            for n, item in show.videos():
                x0, y0, x1, y1 = deck_media.bounds(item)
                entry = show.player_of(n, item)
                playing = bool(entry) and not entry["player"].paused
                found.append((n, (x0 / 960, y0 / 540, x1 / 960, y1 / 540), playing))
            state = (show.order[show.pos] + 1, found)
            if state != self.reported:
                self.reported = state
                self.events.put(("videos",) + state)
        except Exception as exc:
            print("Video buttons:", exc)
        self.app.root.after(250, self.report_videos)

    def watch(self):
        """Follow the editor while the show is running."""
        if self.app.ppt_ctl is not self:
            return
        try:
            if self.grab:                       # the remote is changing it right now
                return self.app.root.after(100, self.watch)
            slides = self.live()
            if slides is None:                  # the editor now holds another deck
                return
            text = json.dumps(slides)
            if text != self.seen and slides and self.show.win.winfo_exists():
                self.seen = text
                self.apply(json.loads(text))
        except Exception as exc:
            print("Live update:", exc)
        self.app.root.after(100, self.watch)

    def apply(self, slides):
        changed = {n + 1 for n, s in enumerate(slides) if n >= len(self.slides) or s != self.slides[n]}
        dragged, self.dragged = self.dragged, set()
        changed |= dragged
        self.slides, self.count = slides, len(slides)
        self.show.replace_slides(slides)
        app = self.app
        self.stale |= set(changed)
        if app.remote_alive():
            app.ppt_count = self.count
            app.ppt_thumbs = (app.ppt_thumbs + [None] * self.count)[:self.count]
            now = self.show.order[self.show.pos] + 1
            if now in changed:                      # the slide on screen follows at once
                app.slide_cache[now] = self.show.still(self.show.done)
                if now in dragged and not (self.show.blank or self.show.job or (self.mon and self.mon.virtual)):
                    self.show.paint(self.show.still(self.show.done))     # put the layers back in order
                app.ppt_hi_ready.discard(now)
                app.apply_ppt_state(now, False, force=True)
        if self.later_job:
            app.root.after_cancel(self.later_job)
        self.later_job = app.root.after(500, self.refresh_previews)

    def refresh_previews(self):
        app, changed, self.later_job = self.app, sorted(self.stale), None
        if app.ppt_ctl is not self:
            return
        self.stale = set()
        try:
            Path(self.path).write_text(self.seen, encoding="utf-8")
        except (OSError, TypeError) as exc:
            print("Live update:", exc)
        if not app.remote_alive():
            return
        for n in changed:
            app.slide_cache.pop(n, None)
            app.ppt_hi_ready.discard(n)
        now = self.show.order[self.show.pos] + 1
        if now in changed:      # keep a fresh picture on hand, or the old thumbnail flashes until the new one is drawn
            app.slide_cache[now] = self.show.still(self.show.done)
        app.thumb_photos.clear()
        app.exporter.refresh(self.slides, [n for n in changed if n <= self.count])
        app.apply_ppt_state(self.show.order[self.show.pos] + 1, False, force=True)

    def make_exporter(self, folder, count):
        return Exporter(self.app.root, self.slides, folder, count)

    def command(self, cmd):
        show, kind = self.show, cmd[0]
        if show is None or not show.win.winfo_exists():
            return
        if kind == "end":
            self.close_editor()         # keep words still in the typing box
            show.close()
        elif kind == "next":
            show.next()
        elif kind == "prev":
            show.previous()
        elif kind == "video":
            n = cmd[1] if len(cmd) > 1 else None
            if not show.toggle_video(n):
                self.events.put(("note", "There is no video to play right now"))
            elif not any(e["item"]["type"] == "video" for e in show.players):
                self.events.put(("note", "This video could not be played"))
        elif kind == "space":           # animations first, then play / pause, otherwise next
            if show.job or show.done < len(show.groups) or not show.videos():
                show.next()
            else:
                show.toggle_video()
        elif kind == "seek":
            show.seek_video(cmd[1], cmd[2])
        elif kind == "goto":
            show.goto_slide(int(cmd[1]))
        elif kind == "restore" and not self.windowed and not getattr(self.app, "blackout", False):
            show.win.deiconify()
            show.win.lift()
        elif kind in ("hush", "unhush"):
            for entry in show.players:
                if entry["player"].paused != (kind == "hush"):
                    entry["player"].pause()

    def join(self, timeout=None):
        pass


CRASH_LOG = None


def log_hard_crashes(app):
    """If the program is ever closed by a fault below Python, leave a note of where it happened."""
    global CRASH_LOG
    if CRASH_LOG is None:
        try:
            folder = Path(sys.modules[type(app).__module__].DATA_DIR) / "diagnostics"
            folder.mkdir(parents=True, exist_ok=True)
            CRASH_LOG = open(folder / "native_crash.log", "a", encoding="utf-8")
            faulthandler.enable(file=CRASH_LOG, all_threads=True)
        except Exception as exc:
            print("Crash log:", exc)


def present(app, mon, slides, path, start=0, live=None):
    """Show the slides on one display and run them from the PowerPoint Remote."""
    from tkinter import messagebox
    here, real = app.controller_monitor(), [m for m in app.mons if not m.virtual]
    same = here is not None and here.idx == mon.idx
    windowed = not mon.virtual and len(real) <= 1      # one screen only: do not cover it
    if same and len(real) > 1:
        messagebox.showinfo("Tanghal Deck", f"Display {mon.idx} is the display this control window is on. "
                            "Choose another display in \"Present to\".")
        return False
    log_hard_crashes(app)
    app.stop_ppt()
    taken = app.stage_on(mon.idx)
    if taken is not None:
        app.stop_stage(taken.kind)
    app.ppt_path, app.ppt_last_idx, app.ppt_mon = path, 0, mon
    token = app.ppt_token
    app.ppt_ctl = Controller(app, mon, slides, start, app.settings.get("ppt_loop"), windowed, live, path)
    try:
        app.ppt_ctl.start()
    except Exception as exc:
        app.stop_ppt()
        messagebox.showerror("Could not start the slide show", str(exc))
        return False
    app.pump_ppt(token)

    def ready():
        if app.ppt_token == token and app.remote_alive():
            app.ppt_remote.bind("<Escape>", lambda e: app.stop_ppt())
            app.ppt_remote.focus_force()
    app.root.after(300, ready)
    return True


def read_deck(path, data_dir):
    """Slides from a .tdeck or .pptx file."""
    if str(path).lower().endswith(".tdeck"):
        import deck_package
        return deck_package.read(path, data_dir)
    import deck_import
    return deck_import.read(path, Path(data_dir) / "deck_imports")


# ----- export -----
def pages(renderer, slides, width=1920):
    for slide in (s for s in slides if not s.get("hidden")):
        yield renderer.picture_of(slide, width).convert("RGB")


def export_pdf(renderer, slides, path):
    images = list(pages(renderer, slides))
    if not images:
        raise ValueError("Every slide is hidden, so there is nothing to export.")
    images[0].save(path, "PDF", save_all=True, append_images=images[1:], resolution=144)
    return len(images)


def export_images(renderer, slides, folder, kind="png"):
    count = 0
    for count, image in enumerate(pages(renderer, slides), 1):
        image.save(Path(folder) / f"Slide {count:02d}.{kind}", **({"quality": 95} if kind == "jpg" else {}))
    if not count:
        raise ValueError("Every slide is hidden, so there is nothing to export.")
    return count
