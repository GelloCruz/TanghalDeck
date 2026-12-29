"""Text and picture/video layers as blocks on the timeline."""
import os
from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QColor, QPen, QImage, QPainterPath
from PySide6.QtWidgets import QMenu
import hulma_project as project
import hulma_engine as engine
import hulma_target as target

ROW, GAP = 36, 4                   # lane height, space between


class Lanes:
    def __init__(self, ed):
        self.ed, self.drag, self.spare, self.rows = ed, None, 0, 0
        self.hold, self.shown, self.mouse_y, self.pictures = 0, {}, 0.0, {}

    def top(self):
        return self.ed.timeline.RULER + 4               # layers sit above the video

    def assign(self):
        """Give new layers a free lane, and keep drawing order the same as lane order."""
        layers = self.ed.layers
        for l in layers:
            if "lane" not in l:
                under = [o["lane"] for o in layers if o is not l and "lane" in o
                         and o["start"] < l["start"] + l["dur"] - .01 and l["start"] < o["start"] + o["dur"] - .01]
                l["lane"] = max(under, default=-1) + 1
        ordered = sorted(layers, key=lambda l: l["lane"])
        if any(a is not b for a, b in zip(ordered, layers)):
            picked = self.ed.extra.current()
            layers[:] = ordered
            self.ed.extra.sync()
            for i, l in enumerate(layers):
                if l is picked:
                    self.ed.extra.list.setCurrentRow(i)

    def count(self):
        if self.drag:
            return self.hold                             # the video row must not move during a drag
        return max((l.get("lane", 0) for l in self.ed.layers), default=-1) + 2 + self.spare   # one free lane on top

    def add_lane(self, above=True):
        if above:
            self.spare += 1
        else:
            self.ed.remember()
            self.assign()
            for l in self.ed.layers:
                l["lane"] += 1
        self.fit(); self.ed.timeline.update()

    def blocks(self):
        self.assign()
        tl, rows = self.ed.timeline, self.count()
        for l in self.ed.layers:
            y = self.top() + (rows - 1 - l["lane"]) * (ROW + GAP)
            yield l, QRectF(tl.x_of(l["start"]), y, max(6, l["dur"] * tl.scale()), ROW)

    def fit(self):
        """Grow or shrink the timeline with the number of lanes."""
        self.assign()
        rows = self.count()
        tl = self.ed.timeline
        tl.VIDEO_TOP = self.top() + rows * (ROW + GAP) + 2
        if rows != self.rows:
            self.rows = rows
            height = tl.VIDEO_TOP + tl.VIDEO_H + len(tl.AUDIO_ROWS) * (tl.AUDIO_H + 6) + 8
            tl.setMinimumHeight(height)
            self.ed.scroller.setMinimumHeight(min(height, 230) + 14)   # grows with the lanes; drag for more
            self.ed.scroller.verticalScrollBar().setSingleStep(ROW)

    def thumb(self, l):
        if l["path"] not in self.pictures:
            item = next((self.ed.library.item(i) for i in range(self.ed.library.count())
                         if self.ed.library.item(i).media["path"] == l["path"]), None)
            frames = item.media["frames"] if item else None
            self.pictures[l["path"]] = (QImage(frames[0].data, frames[0].shape[1], frames[0].shape[0], 3 * frames[0].shape[1],
                                               QImage.Format_RGB888).copy() if frames is not None else QImage(l["path"]))
        return self.pictures[l["path"]]

    def wave(self, p, l, box):
        """The sound of a video layer, along the bottom of its block."""
        media = next((self.ed.library.item(i).media for i in range(self.ed.library.count())
                      if self.ed.library.item(i).media["path"] == l["path"]), None)
        if not media or not media["audio"] or not len(media["env"]):
            return
        env, peak = media["env"], max(float(media["env"].max()), 1e-6)
        strip = QRectF(box.left(), box.bottom() - 14, box.width(), 14)
        p.fillRect(strip, QColor(0, 0, 0, 170))
        p.setPen(QPen(QColor(255, 255, 255, 150), 1))
        for x in range(0, int(strip.width()), 3):
            at = int((l.get("src", 0.0) + l["dur"] * l.get("speed", 1.0) * x / strip.width()) * engine.ENV_RATE)
            if at < len(env):
                h = float(env[at]) / peak * 12 * min(l.get("vol", 1.0), 1.0)
                p.drawLine(int(strip.left() + x), int(strip.bottom() - h), int(strip.left() + x), int(strip.bottom()))

    def paint(self, p):
        """Blocks glide to their places; the carried one follows the mouse."""
        picked, moving = self.ed.extra.current(), False
        carried = self.drag[0] if self.drag and self.drag[1] == "move" else None
        for l, box in sorted(self.blocks(), key=lambda pair: pair[0] is carried):
            y = box.top()
            if l is carried:
                lift = self.mouse_y - ROW / 2
                self.shown[id(l)] = lift
                p.setPen(QPen(QColor(242, 169, 59, 140), 2, Qt.DashLine)); p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box, 5, 5)
                box.moveTop(lift)
            else:
                now = self.shown.get(id(l), y)
                if abs(y - now) > .6:
                    now, moving = now + (y - now) * .25, True
                else:
                    now = y
                self.shown[id(l)] = now
                box.moveTop(now)
            shape = QPainterPath(); shape.addRoundedRect(box, 5, 5)
            p.save(); p.setClipPath(shape, Qt.IntersectClip)
            p.fillRect(box, QColor({"text": "#8a6d2f", "image": "#3f6b9a", "video": "#9a4f6b", "blur": "#5f6670"}[l["kind"]]))
            picture = self.thumb(l) if l["kind"] in ("image", "video") else None
            if picture is not None and not picture.isNull():
                wide, x = ROW * 16 / 9, box.left()
                while x < min(box.right(), self.ed.timeline.width()):
                    p.drawImage(QRectF(x, box.top(), wide, ROW), picture); x += wide
            else:
                p.setPen(QColor("#f1ebe2"))
                p.drawText(box.adjusted(6, 0, -3, 0), Qt.AlignVCenter, l["text"] or os.path.basename(l["path"]))
            if l["kind"] == "video" and not l.get("mute"):
                self.wave(p, l, box)
            p.restore()
            p.setPen(QPen(QColor("#f2a93b" if l is picked else "#35302a"), 2 if l is picked else 1)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 5, 5)
        if moving:
            QTimer.singleShot(15, self.ed.timeline.update)

    def press(self, x, y, button):
        ed = self.ed
        for l, box in reversed(list(self.blocks())):
            if not box.contains(x, y):
                continue
            ed.extra.list.setCurrentRow(next(i for i, other in enumerate(ed.layers) if other is l))
            ed.tabs.setCurrentIndex(4)
            ed.stage.drag_.picked = l
            target.focus(ed, l)
            ed.keys.uids, ed.keys.items = set(), [l]      # Delete or Backspace removes this layer
            if button == Qt.RightButton:
                self.menu(l)
            else:
                edge = min(7, box.width() / 4)
                mode = "left" if x - box.left() < edge else "right" if box.right() - x < edge else "move"
                ed.remember()
                self.hold, self.mouse_y = self.count(), y
                self.drag = (l, mode, x, l["start"], l["dur"])
            break
        else:                                        # empty space moves the playhead
            target.focus(ed, None)
            ed.go(max(0, x - 10) / ed.timeline.scale())
        ed.timeline.update(); ed.stage.update()

    def move(self, x, y):
        if not self.drag:
            return False
        ed = self.ed
        l, mode, x0, start, dur = self.drag
        rows = project.layout(ed)
        points = [ed.position(), project.total(rows)] + [r[5] for r in rows]
        points += [t for o in ed.layers if o is not l for t in (o["start"], o["start"] + o["dur"])]
        points += [t for s in ed.sounds for t in (s["at"], s["at"] + s["dur"])]
        edge = start + (dur if mode == "right" else 0)
        wanted = edge + (x - x0) / ed.timeline.scale()
        hit = project.snap(ed, wanted, points)
        if mode == "move" and hit == wanted:         # the start did not catch, so try the end
            hit += project.snap(ed, wanted + dur, points) - (wanted + dur)
        if mode == "move":
            l["start"] = max(0.0, hit)
            self.mouse_y = y
            row = int((y - self.top()) // (ROW + GAP))            # drag up or down to change lane
            lane = min(max(self.hold - 1 - row, 0), self.hold - 1)
            if lane != l["lane"] and y < ed.timeline.VIDEO_TOP:
                for o in ed.layers:                              # whatever is in the way trades places
                    if o is not l and o["lane"] == lane and o["start"] < l["start"] + l["dur"] and l["start"] < o["start"] + o["dur"]:
                        o["lane"] = l["lane"]
                l["lane"] = lane
                self.assign(); ed.stage.refresh()
        elif mode == "right":
            l["dur"] = max(.2, hit - start)
        else:
            l["start"] = min(max(0.0, hit), start + dur - .2)
            l["dur"] = start + dur - l["start"]
        ed.timeline.update(); ed.stage.update()
        return True

    def release(self):
        if not self.drag:
            return
        (l, mode, _x, start, _dur), self.drag = self.drag, None
        ed, self.spare = self.ed, 0
        if mode == "move" and self.mouse_y > ed.timeline.VIDEO_TOP + 10 and l["kind"] in ("video", "image"):
            self.to_clip(l)
        self.fit(); ed.extra.sync(); ed.timeline.fit(); ed.stage.refresh()

    def to_clip(self, l):
        """A layer dropped on the video row joins the main video."""
        ed, at, clips_end = self.ed, 0.0, []
        for c in ed.clips:
            clips_end.append(at + engine.length(c) / 2); at += engine.length(c)
        media = next((ed.library.item(i).media for i in range(ed.library.count())
                      if ed.library.item(i).media["path"] == l["path"]), None) or engine.load_media(l["path"])
        src = l.get("src", 0.0)
        end = src + l["dur"] if l["kind"] == "image" else min(media["dur"], src + l["dur"] * l.get("speed", 1.0))
        n = sum(middle < l["start"] for middle in clips_end)
        ed.layers[:] = [o for o in ed.layers if o is not l]
        clip = engine.new_clip(media, src, min(end, media["dur"]))
        clip.update({k: l[k] for k in target.CARRIED if k in l})
        ed.clips.insert(n, clip)
        ed.keys.clear(); ed.select(n)

    def menu(self, l):
        m = QMenu(self.ed)
        copy, delete = m.addAction('Duplicate'), m.addAction('Delete')
        script = m.addAction("Add script / lyrics…") if l["kind"] == "video" else None
        auto = m.addAction("Auto Caption") if l["kind"] == "video" else None
        m.addSeparator()
        up, down = m.addAction("Bring forward (lane up)"), m.addAction("Send back (lane down)")
        picked = m.exec(self.ed.cursor().pos())
        if script is not None and picked == script:
            import hulma_script
            return hulma_script.layer(self.ed, l)
        if auto is not None and picked == auto:
            import hulma_script
            return hulma_script.layer(self.ed, l, hulma_script.run)
        if picked in (up, down):
            self.ed.remember()
            l["lane"] = max(0, l["lane"] + (1 if picked == up else -1))
            self.assign(); self.ed.stage.refresh()
        if picked == copy:
            self.ed.remember()
            self.ed.layers.append(dict(l, start=l["start"] + l["dur"], auto=False))
        elif picked == delete:
            self.ed.remember()
            self.ed.layers[:] = [other for other in self.ed.layers if other is not l]
        self.ed.extra.sync()
