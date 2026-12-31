"""One AI mouse for every tool button on the left rail, all working at the same time.

Every step changes its own clip or layer directly, so no mouse has to wait for a page."""
import random
import time

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QTimer
from PySide6.QtWidgets import QApplication, QListWidget, QPushButton, QScrollArea

import hulma_cards
import hulma_engine as engine
import hulma_extras as extras
import hulma_more
import hulma_music
import hulma_sfx
import hulma_studio
import hulma_text
from hulma_jobs import Job

COLORS = ("#f2a93b", "#3fe0c8", "#ff6fae", "#7aa2ff", "#b9e24a", "#c792ff", "#ff7a59", "#f4e04d")
# the accent used only where the footage changes; everything else is a straight cut
ACCENTS = {"TikTok / Reels": ("zoomin", "slideleft", "wipeup"), "Cinematic": ("fadeblack", "fade"),
           "Wedding": ("fade", "fadewhite"), "Christmas party": ("circleopen", "fade"),
           "Highlights": ("zoomin", "wipeleft")}
OVERLAYS = {"Cinematic": "Cinema Bars", "Wedding": "Gold Corners", "Christmas party": "Parol Glow",
            "TikTok / Reels": "Confetti"}


class Mouse:
    def __init__(self, cursor, at):
        self.cursor, self.jobs, self.hops = cursor, [], []
        self.cursor.pos_, self.elapsed, self.start = at, 0.0, None


class Crew(QObject):
    def __init__(self, ed, cursor_class):
        super().__init__(ed)
        self.ed, self.cursor_class = ed, cursor_class
        self.running = self.acting = self.paused = False
        self.rushing, self.rush_total = False, 0      # "Finish now" was pressed
        self.song_job, self.song_ready = None, True
        self.extras = None                      # what Pro Edit asked for, used by the next auto edit
        self.mice, self.placed = [], 0
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    # ------------------------------------------------------------ the plan
    def start(self, plan, style, build=False, add_undo=True):
        """plan: the finished clips (with their colour, zoom and transitions).
        The mice take the clips apart and put every setting back with the tools."""
        ed = self.ed
        wish, self.extras = self.extras or {}, None
        self.style, self.build = style, build
        self.saved, self.before = list(ed.undo_stack), ed.snapshot()
        self.add_undo = add_undo
        self.captions, ed.captions_after = bool(wish.get("captions") or ed.captions_after), False
        ed.player.pause()

        self.plan = [dict(c) for c in plan]
        self.placed = len(ed.clips) if not build else 0
        self.total_clips = len(plan)
        if build:
            ed.clips, ed.current = [], -1
            ed.refresh()

        look = wish.get("look")
        trans = wish.get("trans")
        ed.set_locked(True)
        self.running, self.paused, self.rushing = True, False, False
        self.song_job, self.song_ready = None, True
        self.mice = []
        rail = list(ed.layout_tools.rail)
        crew = {}
        for n, name in enumerate(rail):
            cursor = self.cursor_class(ed)
            cursor.color, cursor.name = COLORS[n % len(COLORS)], f"AI {n + 1} · {name}"
            cursor.setGeometry(ed.rect()); cursor.show(); cursor.raise_()
            crew[name] = Mouse(cursor, QPointF(ed.width() * (.1 + .8 * n / len(rail)), ed.height() * (.45 + .2 * (n % 2))))
            self.mice.append(crew[name])
        self.builder = crew.get("Media")       # its clips must go on in order, so nobody helps with those

        for i, final in enumerate(self.plan):
            if build:
                self.add_clip(crew["Media"], i, final)
            self.grade(crew["Filters"], i, final, look)
            self.motion(crew["Effects"], i, final)
        self.transitions(crew["Transitions"], trans)
        self.music(crew["Audio"])
        self.sound_effects(crew["Audio"])
        if style != "Viral Talk":
            self.fades(crew["Audio"])
        self.overlay(crew["Elements"])
        title = ed.name_box.text().strip()
        if title and style != "Viral Talk" and not any(l.get("kind") == "text" for l in ed.layers):
            self.title(crew["Text"], title)
        if self.captions:
            self.caption_button(crew["Captions"])
        for name, mouse in crew.items():          # nothing to change: still look over its own tool
            if not mouse.jobs:
                self.job(mouse, [self.rail(name)], after=self.total_clips)

        self.total = max(1, sum(len(m.jobs) for m in self.mice))
        ed.tasks.start("ai", f"AI editing ({len(self.mice)} mouse)", cancel=self.cancel)
        self.clock.start()
        self.timer.start(16)

    # ------------------------------------------------------------ helpers
    def job(self, mouse, hops, after=0):
        """after = how many clips must be on the timeline before this job can start."""
        mouse.jobs.append((after, hops))

    def clip(self, i):
        uid = self.plan[i]["uid"]
        return next((n for n, c in enumerate(self.ed.clips) if c["uid"] == uid), -1)

    def pick(self, i):
        n = self.clip(i)
        if n >= 0:
            self.ed.select(n, min(1.0, engine.length(self.ed.clips[n]) / 2))
        return n

    def on(self, widget, fx=.5, fy=.5):
        def point():
            parent = widget.parentWidget()
            while parent is not None:               # scroll the tool into view first
                if isinstance(parent, QScrollArea):
                    parent.ensureWidgetVisible(widget, 4, 4)
                parent = parent.parentWidget()
            spot = QPointF(widget.width() * fx, widget.height() * fy).toPoint()
            return widget.mapTo(self.ed, spot).toPointF()
        return point

    def on_clip(self, i):
        return lambda: self.ed.director.on_timeline(self.plan[i]["uid"])()

    def rail(self, name):
        """The hop that opens one tool page on the left."""
        button = self.ed.layout_tools.rail[name]
        return ("click", self.on(button), button.click, name)

    def page(self, name):
        tools = self.ed.layout_tools
        tools.rail[name].click()
        return tools.stack.currentWidget()

    def lazy(self, name, find, fx=.5, fy=.5):
        """A target on a tool page, looked up when the mouse gets there."""
        def point():
            widget = find(self.ed.layout_tools.stack.currentWidget())
            if widget is None:
                return self.on(self.ed.layout_tools.rail[name])()
            return self.on(widget, fx, fy)()
        return point

    def card(self, page, name):
        return next((c for c in page.findChildren(hulma_cards.AnimCard) if c.name == name), None)

    # ------------------------------------------------------------ jobs
    def add_clip(self, mouse, i, final):
        neutral = dict(final, bright=0.0, contrast=1.0, sat=1.0, warmth=0.0, scale=1.0, trans="",
                       tdur=0.0, fadein=0.0, fadeout=0.0)

        def place():
            self.ed.clips.append(neutral)
            self.placed += 1
            self.ed.refresh(); self.ed.timeline.fit(); self.pick(i)

        def item():
            lib = self.ed.library
            for n in range(lib.count()):
                if getattr(lib.item(n), "media", None) is final["media"]:
                    lib.scrollToItem(lib.item(n))
                    return lib.viewport().mapTo(self.ed, lib.visualItemRect(lib.item(n)).center()).toPointF()
            return self.on(lib)()
        self.job(mouse, [self.rail("Media"), ("click", item, place, "add")])

    def grade(self, mouse, i, final, look):
        if look:
            def target():
                page = self.ed.layout_tools.stack.currentWidget()
                for box in page.findChildren(QListWidget):
                    for n in range(box.count()):
                        if box.item(n).text() == look:
                            box.scrollToItem(box.item(n))
                            return box.viewport().mapTo(self.ed, box.visualItemRect(box.item(n)).center()).toPointF()
                return self.on(self.ed.layout_tools.rail["Filters"])()     # no list on this page

            def use():
                if self.pick(i) >= 0:
                    self.ed.style_tools.look(look)
            self.job(mouse, [self.rail("Filters"), ("click", target, use, "filter")], after=i + 1)
            return
        hops = []
        for key, default in (("bright", 0.0), ("contrast", 1.0), ("sat", 1.0), ("warmth", 0.0)):
            if abs(final.get(key, default) - default) > .004:
                hops += self.slider(i, key, final[key], default)
        if abs(final.get("scale", 1.0) - 1) > .01:
            hops += self.slider(i, "scale", final["scale"], 1.0)
        if hops:
            self.job(mouse, hops, after=i + 1)

    def slider(self, i, key, value, default):
        """Open the tab, then drag the knob from the old value to the new one."""
        ed = self.ed
        knob, factor, tab = ed.sliders[key][:3]

        def open_tab():
            self.pick(i)
            ed.tabs.setCurrentIndex(tab)

        def at(v):
            share = (v * factor - knob.minimum()) / max(1, knob.maximum() - knob.minimum())
            return self.on(knob, .04 + .92 * min(max(share, 0), 1))()
        state = {}

        def drag(t):
            n = self.clip(i)
            if n < 0:
                return None
            c = ed.clips[n]
            state.setdefault("from", c.get(key, default))
            c[key] = state["from"] + (value - state["from"]) * t
            if n == ed.current:
                ed.sync_inspector(); ed.stage.refresh()
            return at(c[key])
        return [("click", self.on_clip(i), open_tab, "pick"),
                ("click", lambda: at(default), None, key),
                ("drag", drag, None, key)]

    def transition(self, mouse, i, code, seconds):
        names = [name for name, c in extras.TRANSITIONS if c == code]
        find = lambda page: self.card(page, names[0]) if names else None

        def use():
            if self.pick(i) < 0:
                return
            card = find(self.ed.layout_tools.stack.currentWidget())
            if card:
                card.click()
                self.ed.player.pause()
            c = self.ed.clips[self.clip(i)]
            c["trans"], c["tdur"] = code, seconds
            self.ed.timeline.update()
        self.job(mouse, [("click", self.on_clip(i), lambda: self.pick(i), "pick"), self.rail("Transitions"),
                         ("click", self.lazy("Transitions", find), use, "transition")],
                 after=i + 1)

    def motion(self, mouse, i, final):
        """Vary the camera: push in, hold, pull out, hold closer. Never the same move twice in a row."""
        move = ((1.0, 1.09), None, (1.12, 1.0), (1.1, 1.1))[i % 4]
        if not move or final.get("keys") or abs(final.get("scale", 1.0) - 1) > .01:
            return

        def use():
            n = self.pick(i)
            if n >= 0:
                c = self.ed.clips[n]
                x, y = c.get("x", 0.0), c.get("y", 0.0)
                c["keys"] = [[c["start"], move[0], x, y], [max(c["start"], c["end"] - .05), move[1], x, y]]
                self.ed.stage.refresh(); self.ed.timeline.update()
        find = lambda page: self.card(page, "Add keyframe")
        self.job(mouse, [self.rail("Effects"), ("click", self.lazy("Effects", find), use, "keyframe")], after=i + 1)

    def transitions(self, mouse, wanted):
        if self.style == "Viral Talk":            # straight cuts only
            return
        accents = list(ACCENTS.get(self.style, ("fade",)))
        if wanted and wanted not in accents:
            accents.insert(0, wanted)
        used = 0
        for i in range(1, len(self.plan)):
            changed = self.plan[i].get("path") != self.plan[i - 1].get("path")
            if changed or i % 5 == 0:             # new footage, or a breather in one long take
                quick = self.style in ("TikTok / Reels", "Highlights")
                self.transition(mouse, i, accents[used % len(accents)], .3 if quick else .6)
                used += 1

    def sound_effects(self, mouse):
        """A soft whoosh on the first few changes of footage, for the fast styles."""
        if self.style not in ("TikTok / Reels", "Highlights", "Vlog"):
            return
        name = next((n for group in hulma_sfx.SOUNDS.values() for n in group if "whoosh" in n.lower()), None)
        if not name:
            return
        at, spots = 0.0, []
        for i, c in enumerate(self.plan):
            if i and c.get("path") != self.plan[i - 1].get("path"):
                spots.append(max(0.0, at - .2))
            at += engine.length(c)
        for spot in spots[:4]:
            def put(spot=spot):
                path = hulma_sfx.make(name)
                length = hulma_more.file_length(path) or .6
                self.ed.sounds.append(hulma_more.sound("sfx", path, spot, length))
                self.ed.timeline.update()
            self.job(mouse, [self.rail("Audio"), ("click", self.on(self.ed.layout_tools.rail["Audio"]), put, name)],
                     after=self.total_clips)

    def overlay(self, mouse):
        """One frame or effect that fits the style, over the opening only."""
        wanted = OVERLAYS.get(self.style)
        if not wanted or any(l.get("kind") == "image" for l in self.ed.layers):
            return

        def use():
            page = self.page("Elements")
            for box in page.findChildren(QListWidget):
                for n in range(box.count()):
                    item = box.item(n)
                    look = getattr(item, "look", None)
                    if look and look[1] == wanted:
                        folder = extras.SAVE.parent / "library"; folder.mkdir(parents=True, exist_ok=True)
                        path = str(folder / f"{wanted} {self.ed.canvas[0]}x{self.ed.canvas[1]}.png")
                        hulma_studio.art(look[2], *self.ed.canvas).save(path)
                        self.ed.extra.add("image", path=path, start=0.0, dur=3.0)
                        return
        self.job(mouse, [self.rail("Elements"), ("click", self.on(self.ed.layout_tools.rail["Elements"]), use, wanted)],
                 after=self.total_clips)

    def music(self, mouse):
        ed, panel = self.ed, self.ed.music_panel
        choice = panel.auto.currentData()
        if choice == "No music" or any(s["kind"] == "music" and not s.get("auto_music") for s in ed.sounds):
            return
        mood = hulma_music.mood_for(self.style) if choice == "Match the style" else choice
        names = [name for _, name in hulma_music.tracks(mood)]
        if not names:
            return
        name = random.choice(names)
        self.make_song(name)

        def choose():
            panel.mood.setCurrentIndex(0)
            for n in range(panel.list.count()):
                if panel.list.item(n).data(256) == name:          # Qt.UserRole
                    panel.list.setCurrentRow(n)

        def put():
            ed.sounds[:] = [s for s in ed.sounds if not s.get("auto_music")]
            panel.put(name, auto_music=True)
        add = lambda page: next((b for b in panel.findChildren(QPushButton) if b.text() == "+ Add"), None)
        self.job(mouse, [self.rail("Audio"),
                         ("click", lambda: self.on(panel.list)(), choose, "music"),
                         ("click", self.lazy("Audio", add), put, "add")],
                 after=self.total_clips)
        self.song_job = mouse.jobs[-1][1]

    def make_song(self, name):
        """A track's first use takes seconds to compose, so do that away from the window."""
        self.song_ready = False
        job = Job()
        self.song_waiting = job

        def done():
            if self.song_waiting is job:           # not a leftover from an edit that was stopped
                self.song_ready = True

        def work():
            try:
                hulma_music.path(name)
            finally:
                job.post(done)
        job.start(work)

    def title(self, mouse, words):
        design = random.choice(hulma_text.CATEGORIES["Titles"])

        def find(page):
            return next((c for c in page.findChildren(hulma_text.Card) if c.t is design), None)

        def use():
            ed = self.ed
            layer = hulma_text.values(dict(design, text=words, cy=.2), *ed.canvas)
            ed.layers.append(dict(layer, kind="text", path="", start=0.0, dur=2.5))
            ed.extra.sync(); ed.lanes.fit(); ed.stage.refresh(); ed.timeline.update()
        self.job(mouse, [self.rail("Text"), ("click", self.lazy("Text", find), use, "title")],
                 after=self.total_clips)

    def fades(self, mouse):
        if not self.plan:
            return
        for i, key in ((0, "fadein"), (len(self.plan) - 1, "fadeout")):
            value = self.plan[i].get(key) or (.4 if key == "fadein" else .6)
            self.job(mouse, self.slider(i, key, value, 0.0), after=self.total_clips)

    def caption_button(self, mouse):
        def find(page):
            return next((b for b in page.findChildren(QPushButton) if b.text() == "Auto caption"), None)
        self.job(mouse, [self.rail("Captions"), ("click", self.lazy("Captions", find), None, "captions")],
                 after=self.total_clips)

    # ------------------------------------------------------------ moving
    def tick(self):
        if self.rushing:
            return self.rush()
        ms = self.clock.restart()
        if self.paused:
            return
        ms *= self.ed.ai_speed.currentData() or 1.0
        for mouse in self.mice:
            self.advance(mouse, ms)
            mouse.cursor.ripple = max(0.0, mouse.cursor.ripple - ms / 350)
            mouse.cursor.setVisible(bool(mouse.hops or mouse.jobs))     # a finished mouse leaves
            mouse.cursor.raise_()
            mouse.cursor.update()
            if not self.running:
                return
        left = sum(len(m.jobs) + bool(m.hops) for m in self.mice)
        self.ed.tasks.set("ai", max(0, self.total - left) * 100 // self.total)
        if not left:
            self.finish()

    def advance(self, mouse, ms):
        if not mouse.hops:
            if mouse.jobs and self.ready(mouse.jobs[0]):
                _, hops = mouse.jobs.pop(0)
            else:
                hops = self.borrow(mouse)
                if hops is None:
                    return
            mouse.hops, mouse.elapsed, mouse.start = list(hops), 0.0, None
        kind, target, action, label = mouse.hops[0]
        mouse.cursor.label = label
        mouse.elapsed += ms
        if kind == "drag":
            t = min(1.0, mouse.elapsed / 380)
            spot = self.run(target, t)
            if spot is not None:
                mouse.cursor.pos_ = spot
        else:
            if mouse.start is None:
                mouse.start = QPointF(mouse.cursor.pos_)
            t = min(1.0, mouse.elapsed / 360)
            e = t * t * (3 - 2 * t)
            goal = self.run(target)
            if goal is None:                 # nothing to point at: stay put and still do the step
                goal = mouse.cursor.pos_
            mouse.cursor.pos_ = QPointF(mouse.start.x() + (goal.x() - mouse.start.x()) * e,
                                        mouse.start.y() + (goal.y() - mouse.start.y()) * e
                                        - 22 * (1 - (2 * t - 1) ** 2))
            if t >= 1:
                mouse.cursor.ripple = 1.0
                if action:
                    self.run(action)
        if t >= 1 and mouse.hops:
            mouse.hops.pop(0)
            mouse.elapsed, mouse.start = 0.0, None

    def ready(self, job):
        after, hops = job
        return self.placed >= after and (hops is not self.song_job or self.song_ready)

    def borrow(self, mouse):
        """A free mouse takes a waiting job from the busiest one, so the work is shared."""
        busy = [m for m in self.mice if m is not mouse and m is not self.builder
                and len(m.jobs) > (0 if m.hops else 1) and self.ready(m.jobs[-1])]
        return max(busy, key=lambda m: len(m.jobs)).jobs.pop()[1] if busy else None

    def run(self, action, *args):
        """Tool buttons ignore clicks while the AI works; its own clicks must get through."""
        self.acting = True
        try:
            return action(*args)
        except Exception as error:                       # one tool failing must not stop the others
            self.ed.log(f"AI mouse: {error}")
        finally:
            self.acting = False

    # ------------------------------------------------------------ ending
    def finish_now(self):
        """Do the rest without the animation, a little at a time so the window keeps responding."""
        if not self.running or self.rushing:
            return
        self.rushing, self.paused = True, False
        self.rush_total = max(1, self.remaining())
        for mouse in self.mice:
            mouse.cursor.hide()
        ed = self.ed
        ed.tasks.start("ai", "Finishing the edit…", 0, self.cancel)
        ed.skip_button.setEnabled(False); ed.pause_button.setEnabled(False)
        self.timer.start(15)                    # the gap lets the window repaint between steps

    def remaining(self):
        return sum(len(m.hops) + sum(len(job[1]) for job in m.jobs) for m in self.mice)

    def rush(self):
        began = time.monotonic()
        while time.monotonic() - began < .03:
            for mouse in self.mice:
                self.advance(mouse, 5000)
                if not self.running:            # stopped while a step was running
                    return
                if time.monotonic() - began >= .03:
                    break
            left = self.remaining()
            if not left:
                return self.finish()
            if not any(m.hops for m in self.mice) and not self.song_ready:
                break                           # only the music is still being made
        self.ed.tasks.set("ai", (self.rush_total - self.remaining()) * 100 // self.rush_total)

    def close(self):
        self.timer.stop()
        self.running = self.rushing = False
        for mouse in self.mice:
            mouse.cursor.hide(); mouse.cursor.deleteLater()
        self.mice = []
        ed = self.ed
        ed.set_locked(False)
        ed.player.pause()
        ed.tabs.setCurrentIndex(0)
        ed.layout_tools.rail["Media"].click()

    def finish(self):
        ed = self.ed
        self.close()
        ed.undo_stack = (self.saved + [self.before])[-100:] if self.add_undo else self.saved
        ed.redo_stack.clear()
        ed.music_panel.sync_cuts(self.style)
        ed.extra.sync(); ed.timeline.fit()
        ed.select(0) if ed.clips else ed.refresh()
        ed.tasks.finish("ai")
        ed.log("The AI mice are done. Press Ctrl+Z if you don't like it.")
        if self.captions and ed.clips:
            ed.extra.caption()

    def cancel(self):
        """Stop and put everything back to how it was before the mice started."""
        if not self.running:
            return
        ed = self.ed
        self.close()
        ed.tasks.finish("ai", False, "Stopped")
        ed.agent.queue.clear()
        ed.undo_stack = (self.saved + [self.before])[-100:]
        ed.undo()
        ed.redo_stack.clear()
        ed.log("AI edit cancelled. Your timeline is as it was before the mice started.")
