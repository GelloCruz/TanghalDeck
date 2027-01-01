"""Drag from the media list onto the timeline, with clips sliding aside, plus track guide lines.
Also the media list's right-click menu and keys."""
import re

from PySide6.QtCore import QObject, QEvent, QRectF, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPen, QKeySequence
from PySide6.QtWidgets import QAbstractItemView, QMenu, QMessageBox

import hulma_engine as engine
import hulma_autocaption
import hulma_gap
import hulma_project as project
from hulma_uploads import UploadStack


class DragDrop(QObject):
    progress = Signal(int, int)            # upload id, percent (-1 = failed)

    def __init__(self, ed, accent, line):
        super().__init__(ed)
        self.ed, self.accent, self.line = ed, accent, line
        ed.library.setDragEnabled(True)
        ed.library.setDragDropMode(QAbstractItemView.DragOnly)
        ed.timeline.setAcceptDrops(True)
        ed.timeline.installEventFilter(self)
        self.uploads = UploadStack(ed.library, accent, line)    # loading cards along the bottom of the media bin
        self.progress.connect(self.uploads.update_job)
        ed.library.setContextMenuPolicy(Qt.CustomContextMenu)
        ed.library.customContextMenuRequested.connect(self.media_menu)
        ed.library.setSelectionMode(QAbstractItemView.ExtendedSelection)     # Ctrl/Shift pick several
        ed.library.installEventFilter(self)
        ed.stage.installEventFilter(self)
        self.over = None                       # (x, y) while a drag is above the video row
        self.view_x = 0.0                      # pointer position inside the visible area
        self.scroll_timer = QTimer(self)       # keeps scrolling while the mouse rests near an edge
        self.scroll_timer.timeout.connect(self.auto_scroll)

    def auto_scroll(self):
        tl, bar = self.ed.timeline, self.ed.scroller.horizontalScrollBar()
        if not tl.incoming:
            return self.scroll_timer.stop()
        view = self.ed.scroller.viewport().width()
        if self.view_x > view - 70:
            # grow into empty space, up to two screens past the last clip
            limit = int(tl.x_of(self.ed.duration()) + view * 2)
            tl.setMinimumWidth(max(tl.minimumWidth(), min(limit, bar.value() + view + 60)))
            bar.setValue(bar.value() + 18)
        elif self.view_x < 50:
            bar.setValue(bar.value() - 18)
        else:
            return
        tl.incoming = (bar.value() + self.view_x, *tl.incoming[1:])
        tl.update()

    def fill_placeholders(self):
        """Put the person's files into the template's slots, in order; cuts and effects stay."""
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        import hulma_design_templates as designs
        ed = self.ed
        files = QFileDialog.getOpenFileNames(ed, "Your photos or videos", "",
                                             "Media (*.png *.jpg *.jpeg *.bmp *.webp *.mp4 *.mov *.mkv *.webm)")[0]
        if not files:
            return
        try:
            lengths = {f: designs.seconds(f) for f in files if f.lower().endswith(designs.VIDEO)}
        except OSError as error:
            return QMessageBox.warning(ed, "Media", str(error))
        ed.remember()
        slots = [c for c in ed.clips if "Your media " in str(c.get("path", ""))]
        for n, clip in enumerate(slots):
            path = files[n % len(files)]
            length = clip["end"] - clip["start"]
            clip.pop("keys", None)
            clip.update(path=path, start=0.0, end=min(length, lengths.get(path, length)))
        ed.refresh()

    def media_menu(self, pos):
        ed = self.ed
        if ed.busy():
            return
        library = ed.library
        library.setFocus()
        menu = QMenu(ed)
        add = menu.addAction("Import")
        every = menu.addAction("Select All")
        menu.addSeparator()
        a_to_z = menu.addAction("Alphabet Order (A-Z)")
        z_to_a = menu.addAction("Inverse Order (Z-A)")
        menu.addSeparator()
        delete = menu.addAction("Delete from media bin")
        mine = menu.addAction("Palitan ang template placeholders ng media ko…")
        mine.setEnabled(any("Your media " in str(c.get("path", "")) for c in ed.clips))
        for action in (every, a_to_z, z_to_a):
            action.setEnabled(library.count() > 0)
        delete.setEnabled(bool(library.selectedItems()) and not ed.pending)
        picked = menu.exec(library.viewport().mapToGlobal(pos))
        if picked == mine:
            self.fill_placeholders()
        elif picked == add:
            ed.import_media()                       # opens File Explorer
        elif picked == every:
            library.selectAll()
        elif picked in (a_to_z, z_to_a):
            self.sort_media(reverse=picked == z_to_a)
        elif picked == delete:
            self.delete_media()

    def sort_media(self, reverse=False):
        """By file name, ignoring capitals, with 2 before 10."""
        library = self.ed.library
        picked = library.selectedItems()
        items = [library.takeItem(0) for _ in range(library.count())]
        items.sort(key=lambda i: [int(part) if part.isdecimal() else part
                                  for part in re.split(r"(\d+)", i.media["name"].casefold())], reverse=reverse)
        for item in items:
            library.addItem(item)
        for item in picked:
            item.setSelected(True)

    def delete_media(self):
        """Take every selected file out of the media bin. The files on the PC are kept."""
        ed = self.ed
        items = ed.library.selectedItems()
        if not items or ed.busy() or ed.pending:
            return
        chosen = {item.media["path"] for item in items}
        clips = [c for c in ed.clips if c["media"]["path"] in chosen]
        paths = chosen | {c["path"] for c in clips} | {i.media["source"] for i in items if i.media.get("source")}
        used = len(clips) + sum(x.get("path") in paths for x in ed.layers + ed.sounds)
        if used:
            what = items[0].media["name"] if len(items) == 1 else f"{len(items)} selected files"
            answer = QMessageBox.question(
                ed, "Delete media", f"{what}: used {used} time(s) on the timeline.\n"
                "Delete from the timeline too? (The files on your PC are kept.)")
            if answer != QMessageBox.Yes:
                return
            ed.remember()
            ed.clips[:] = [c for c in ed.clips if c["media"]["path"] not in chosen]
            ed.layers[:] = [x for x in ed.layers if x.get("path") not in paths]
            ed.sounds[:] = [x for x in ed.sounds if x.get("path") not in paths]
        for item in items:
            ed.library.takeItem(ed.library.row(item))
        if used:
            project.follow(ed)
            ed.current = -1
            ed.select(0) if ed.clips else ed.refresh()
            ed.timeline.fit(); ed.stage.refresh()

    def locked(self):
        headers = getattr(self.ed, "headers", None)
        return bool(headers) and "V1" in headers.state["lock"]

    def eventFilter(self, obj, e):
        kind, tl = e.type(), self.ed.timeline
        if obj is self.ed.library:
            return self.media_key(e)
        if kind == QEvent.MouseButtonPress:     # working elsewhere: Backspace must not hit the media
            self.ed.library.clearSelection(); self.ed.library.clearFocus()
        if obj is not tl:
            return False
        if kind == QEvent.DragLeave:
            tl.incoming = self.over = None
            self.scroll_timer.stop(); tl.fit()
            return False                    # text and element markers clear themselves too
        if kind not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            return False
        if e.source() is not self.ed.library:
            return False                    # a text, element or file drag: its own handler takes it
        item = self.ed.library.currentItem()
        if not item or self.ed.busy() or self.locked():
            e.ignore()
            return True
        e.acceptProposedAction()
        x = e.position().x()
        if item.media.get("kind") == "audio":
            if kind == QEvent.Drop:
                hulma_autocaption.drop_audio(self.ed, item.media, x, e.position().y())
            return True
        y = e.position().y()
        if y < tl.VIDEO_TOP - 3:                 # above the video row: lay it on top, nothing moves
            tl.incoming = None
            self.scroll_timer.stop()
            self.over = None if kind == QEvent.Drop else (x, y)
            if kind == QEvent.Drop:
                self.add_overlay(item.media, x)
            tl.update()
            return True
        self.over = None
        if kind == QEvent.Drop:
            at = tl.gap(x)
            tl.incoming = None
            self.scroll_timer.stop()
            self.ed.remember()
            clip = engine.new_clip(item.media)
            self.ed.clips.insert(at, clip)
            drop = (x - 10) / tl.scale()
            if at == len(self.ed.clips) - 1 and drop > sum(map(engine.length, self.ed.clips[:at])):
                at = hulma_gap.place(self.ed, clip, drop)     # dropped past the end: stay there
            self.ed.select(at)
            tl.fit()
        else:
            width = max(engine.length(engine.new_clip(item.media)) * tl.scale(), 3)
            tl.incoming = (x, width, item.media)
            self.view_x = x - self.ed.scroller.horizontalScrollBar().value()
            if not self.scroll_timer.isActive():
                self.scroll_timer.start(30)
        tl.update()
        return True

    def add_overlay(self, media, x):
        """Put a picture or video on its own lane at that time, under any words shown then."""
        ed, tl = self.ed, self.ed.timeline
        start = project.snap(ed, max(0.0, (x - 10) / tl.scale()), [0.0, ed.position()])
        source = media.get("source") or media["path"]
        picture = source.lower().endswith(engine.IMAGES)
        dur = engine.length(engine.new_clip(media))
        ed.remember()
        ed.lanes.assign()
        during = [l for l in ed.layers if l["start"] < start + dur and start < l["start"] + l["dur"]]
        words = [l["lane"] for l in during if l["kind"] == "text"]
        lane = min(words) if words else max((l["lane"] for l in during), default=-1) + 1
        for l in ed.layers:
            if l["lane"] >= lane:
                l["lane"] += 1
        ed.layers.append(dict(kind="image" if picture else "video", path=source if picture else media["path"],
                              text="", start=start, dur=dur, src=0.0, x=0.0, y=0.0,
                              scale=.5 if ed.clips else 1.0, lane=lane, pin=True))
        ed.lanes.fit(); ed.extra.sync(); tl.fit(); ed.stage.refresh()

    def media_key(self, e):
        """While the media list has the keyboard, these keys act on it and not on the timeline."""
        if e.type() not in (QEvent.ShortcutOverride, QEvent.KeyPress):
            return False
        remove = e.key() in (Qt.Key_Backspace, Qt.Key_Delete) and bool(self.ed.library.selectedItems())
        if not (remove or e.matches(QKeySequence.SelectAll)):
            return False
        if e.type() == QEvent.ShortcutOverride:
            e.accept()                          # the window shortcut stands aside
        elif remove:
            self.delete_media()
        else:
            self.ed.library.selectAll()
        return True

    def paint(self, p):
        tl = self.ed.timeline
        top, bottom = tl.VIDEO_TOP - 3, tl.VIDEO_TOP + tl.VIDEO_H + 3
        p.setPen(QPen(QColor(self.line), 1))
        audio = [bottom + i * (tl.AUDIO_H + 6) for i in range(len(tl.AUDIO_ROWS) + 1)]
        for y in [top] + audio:
            p.drawLine(QPointF(0, y), QPointF(tl.width(), y))
        if self.over:
            p.setPen(QPen(QColor(self.accent), 2, Qt.DashLine))
            p.drawLine(QPointF(self.over[0], self.ed.lanes.top()), QPointF(self.over[0], top))
        if not tl.incoming:
            return
        x, width, media = tl.incoming
        at = tl.gap(x)
        blocks = list(tl.blocks())
        left = blocks[at][2] if at < len(blocks) else max(x, tl.x_of(self.ed.duration()))
        box = QRectF(left + 1, tl.VIDEO_TOP, width - 2, tl.VIDEO_H)
        p.setPen(QPen(QColor(self.accent), 2, Qt.DashLine)); p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(0, top), QPointF(tl.width(), top))
        p.drawLine(QPointF(0, bottom), QPointF(tl.width(), bottom))
        p.drawRoundedRect(box, 6, 6)
        p.setOpacity(.55)
        p.drawImage(QRectF(box.left() + 2, box.top() + 16, min(96, box.width() - 4), 54), tl.thumb(media, 0))
        p.setOpacity(1)
