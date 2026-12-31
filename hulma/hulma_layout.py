"""Left icon rail, resizable panels and the Customize Layout menu."""
from PySide6.QtCore import Qt, QSettings, QEvent, QObject
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import *
import hulma_extras as extras
import hulma_more as more_tools
import hulma_plus as plus
import hulma_style
import hulma_cards
import hulma_music_panel
import hulma_sfx

RAIL_CSS = ("QToolButton{border:0;border-radius:8px;padding:6px 0;color:#a89880}"
            "QToolButton:checked{background:#3a3128;color:#f2a93b}")


def column(*widgets):
    page = QWidget(); box = QVBoxLayout(page); box.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        box.addWidget(w, 1 if isinstance(w, (QListWidget, QTabWidget, QScrollArea)) else 0)
        w.show()
    return page


def choices(names, use):
    w = QListWidget(); w.addItems(names)
    w.setToolTip("Double-click to apply to the selected clip")
    w.itemDoubleClicked.connect(lambda item: use(w.row(item)))
    return w


class Click(QObject):
    def __init__(self, target, action):
        super().__init__(target)
        self.action = action
        target.installEventFilter(self)

    def eventFilter(self, target, e):
        if e.type() == QEvent.MouseButtonPress:
            self.action()
            return True
        return False


class Layout:
    def __init__(self, ed):
        self.ed, self.store = ed, QSettings("Hulma", "Editor")
        left = ed.library.parentWidget().parentWidget()
        while left.objectName() != "panel":
            left = left.parentWidget()
        studio_tabs = left.findChild(QTabWidget)
        grids = {studio_tabs.tabText(i): studio_tabs.widget(i) for i in range(studio_tabs.count())}
        hint = next(l for l in left.findChildren(QLabel) if l.text().startswith("Drag to"))

        elements = QTabWidget()
        for name in ("Backdrops", "Overlays"):
            elements.addTab(grids[name], name)

        def trans(n):
            if ed.clip() and not ed.busy():
                ed.remember(); ed.set_value("trans", extras.TRANSITIONS[n][1])
                ed.log(f"Transition: {extras.TRANSITIONS[n][0]}")
                if ed.current == 0:
                    ed.log("A transition plays between two clips. Pick the second clip or a later one.")
                elif extras.TRANSITIONS[n][1]:
                    ed.select(ed.current, 0, play=True)     # show it right away
            elif not ed.clip():
                ed.log("Import a video first.")

        def transitions():
            cards = [hulma_cards.AnimCard(name, hulma_cards.transition(kind), lambda n=n: trans(n))
                     for n, (name, kind) in enumerate(extras.TRANSITIONS)]
            area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
            area.setWidget(hulma_cards.grid(cards))
            return area

        def filters():
            def use(name):
                if not ed.clip():
                    ed.log("Import a video first.")
                elif not ed.busy():
                    ed.style_tools.look(name)
            cards = [hulma_cards.AnimCard(name.replace("&&", "&"), hulma_cards.look(values), lambda n=name: use(n))
                     for name, values in hulma_style.LOOKS.items()]
            area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
            area.setWidget(hulma_cards.grid(cards))
            return area

        ed.music_panel = hulma_music_panel.MusicPanel(ed)
        audio = QTabWidget()
        audio.addTab(column(ed.music_panel, ed.button("+ Add your own music", self.music, edits=True)), "Music")
        audio.addTab(column(self.take("Sound")), "Sound")
        audio.addTab(column(hulma_sfx.panel(ed)), "Sound effects")
        pages = {
            "Media": ("▦", column(ed.import_button, ed.library, hint)),
            "Elements": ("❖", column(elements)),
            "Audio": ("♪", column(audio)),
            "Text": ("T", column(grids["Text"])),
            "Captions": ("CC", column(ed.button("Import .srt", lambda: plus.import_srt(ed), edits=True),
                                      ed.button("Export .srt", lambda: plus.export_srt(ed), edits=True), QWidget())),
            "Effects": ("✦", column(self.take("Effects"))),
            "Transitions": ("⇄", column(transitions())),
            "Filters": ("◐", column(filters())),
        }

        # empty the old Footage panel, then fill it with rail + pages
        box = left.layout()
        while box.count():
            w = box.takeAt(0).widget()
            if w:
                w.hide()
        row = QHBoxLayout(); box.addLayout(row)
        holder = QWidget(); rail = QVBoxLayout(holder); rail.setContentsMargins(0, 0, 0, 0)
        strip = QScrollArea(); strip.setWidgetResizable(True); strip.setFrameShape(QFrame.NoFrame)
        strip.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # a short window scrolls, never squashes
        strip.setStyleSheet("QScrollBar:vertical{width:6px}")
        strip.setWidget(holder); strip.setFixedWidth(74); row.addWidget(strip)
        self.stack = QStackedWidget(); row.addWidget(self.stack, 1)
        self.rail, group = {}, QButtonGroup(left)
        for name, (glyph, page) in pages.items():
            self.stack.addWidget(page)
            b = QToolButton(); b.setText(f"{glyph}\n{name}"); b.setCheckable(True); b.setFixedWidth(66)
            b.setStyleSheet(RAIL_CSS); b.setFocusPolicy(Qt.NoFocus)
            b.setMinimumHeight(44)
            b.clicked.connect(lambda _=False, p=page: self.stack.setCurrentWidget(p))
            group.addButton(b); rail.addWidget(b); self.rail[name] = b
        # opens a window rather than a page, so it is kept out of self.rail
        three = self.three = QToolButton(); three.setText("\u25c9\n3D"); three.setFixedWidth(66)
        three.setStyleSheet(RAIL_CSS); three.setFocusPolicy(Qt.NoFocus); three.setMinimumHeight(44)
        three.setToolTip("3D Animation: select a picture clip on V1 first")
        three.clicked.connect(lambda _=False: self.animate())
        rail.addWidget(three)
        rail.addStretch(); self.rail["Media"].setChecked(True)

        # The editor already owns the horizontal workspace splitter and the
        # vertical workspace/timeline splitter. Reuse them instead of trying
        # to reconstruct the old three-item central layout (which no longer
        # exists in the current Editor implementation).
        root_layout = ed.centralWidget().layout()
        self.across = getattr(ed, "upper_splitter", None)
        self.down = getattr(ed, "workspace_splitter", None)
        if not isinstance(self.across, QSplitter) or not isinstance(self.down, QSplitter):
            raise RuntimeError("Hulma workspace splitters are unavailable; UI layout integration cannot start")
        timeline = self.down.widget(1)
        stage = self.across.widget(1)
        right = self.across.widget(2)
        if timeline is None or stage is None or right is None:
            raise RuntimeError("Hulma workspace is incomplete; expected preview, inspector and timeline panels")
        self.panels = {"Tools panel": left, "Inspector": right, "Timeline": timeline}
        self.left, self.stage, self.right = left, stage, right
        for w, low in ((left, 175), (stage, 320), (right, 285)):
            w.setMinimumWidth(low); w.setMaximumWidth(16777215)
        self.across.setStretchFactor(0, 0); self.across.setStretchFactor(1, 1); self.across.setStretchFactor(2, 0)
        ed.scroller.setMinimumHeight(120); ed.scroller.setMaximumHeight(16777215)
        for splitter in (self.across, self.down):
            splitter.setChildrenCollapsible(False); splitter.setHandleWidth(8)
            splitter.splitterMoved.connect(lambda *_: (ed.timeline.fit(), self.save()))

        button = QPushButton("Customize Layout"); button.setFocusPolicy(Qt.NoFocus)
        menu = QMenu(button); button.setMenu(menu)
        button.setStyleSheet("QPushButton{padding:4px 26px 4px 10px}")    # room for the arrow
        button.setFixedHeight(34); button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        button.ensurePolished(); button.setMinimumWidth(button.sizeHint().width())
        bar = root_layout.itemAt(0).layout()
        bar.insertWidget(bar.indexOf(ed.aspect), button)
        for name, sizes, height in (("Default", (360, 620, 340), 270), ("Big preview", (300, 800, 280), 220),
                                    ("Wide tools", (520, 520, 300), 270), ("Tall timeline", (360, 620, 340), 430)):
            menu.addAction(name, lambda s=sizes, h=height: self.preset(s, h))
        self.swap = menu.addAction("Swap left and right"); self.swap.setCheckable(True)
        self.swap.triggered.connect(lambda on: (self.arrange(on), self.save()))
        self.toggles = {}
        for title, items in (("Show panels", self.panels), ("Show tools", self.rail)):
            sub = menu.addMenu(title)
            for name, w in items.items():
                a = sub.addAction(name); a.setCheckable(True); a.setChecked(True)
                a.toggled.connect(lambda on, w=w: (w.setVisible(on), self.save()))
                self.toggles[name] = a
        menu.addAction("Reset layout", self.reset)
        self.restore()
        brand = bar.itemAt(0).widget()
        brand.setCursor(Qt.PointingHandCursor); brand.setToolTip("Full screen (click or F11)")
        self.click = Click(brand, self.fullscreen)
        QShortcut(QKeySequence("F11"), ed, self.fullscreen)

    def animate(self):
        import hulma_commands
        if self.ed.busy():
            return
        try:
            hulma_commands.run(self.ed, dict(action="globe"))
        except ValueError as problem:
            if str(problem) != "cancelled":
                QMessageBox.information(self.ed, "3D Animation",
                                        f"{problem}.\n\nPut a picture on V1, click it, then press 3D again.")

    def fullscreen(self):
        ed = self.ed
        ed.showMaximized() if ed.isFullScreen() else ed.showFullScreen()
        return True

    def take(self, title):
        """Move a right-side tab to the rail, keeping the other tab numbers the same."""
        tabs = self.ed.tabs
        n = next(i for i in range(tabs.count()) if tabs.tabText(i) == title)
        page = tabs.widget(n)
        tabs.removeTab(n); tabs.insertTab(n, QWidget(), title); tabs.setTabVisible(n, False)
        for bar in tabs.parentWidget().findChildren(QTabBar):
            if bar.count() == tabs.count() and bar.tabText(n) == title:
                bar.setTabVisible(n, False); bar.adjustSize()
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(page); page.show()
        return scroll

    def music(self):
        path = QFileDialog.getOpenFileName(self.ed, "Add music", "", "Audio (*.mp3 *.wav *.m4a *.aac *.ogg *.flac)")[0]
        full = path and more_tools.file_length(path)
        if full:
            self.ed.remember()
            self.ed.sounds.append(more_tools.sound("music", path, 0.0, full))
            self.ed.autocap.placed(self.ed.sounds[-1])
            self.ed.timeline.update()

    def arrange(self, swapped):
        order = (self.right, self.stage, self.left) if swapped else (self.left, self.stage, self.right)
        for i, w in enumerate(order):
            self.across.insertWidget(i, w)
        self.across.setStretchFactor(1, 1)

    def preset(self, sizes, height):
        self.across.setSizes(list(reversed(sizes)) if self.swap.isChecked() else list(sizes))
        total = max(self.down.height(), 700)
        self.down.setSizes([total - height, height])
        self.ed.timeline.fit(); self.save()

    def reset(self):
        for a in self.toggles.values():
            a.setChecked(True)
        self.swap.setChecked(False); self.arrange(False)
        self.preset((360, 620, 340), 270)

    def save(self):
        s = self.store
        s.setValue("across", self.across.saveState()); s.setValue("down", self.down.saveState())
        s.setValue("swap", int(self.swap.isChecked()))
        s.setValue("hidden", "|".join(n for n, a in self.toggles.items() if not a.isChecked()))

    def restore(self):
        s = self.store
        swapped = bool(int(s.value("swap", 0)))
        hidden = str(s.value("hidden", "")).split("|")
        states = s.value("across"), s.value("down")
        self.swap.setChecked(swapped); self.arrange(swapped)
        for splitter, state, start in ((self.across, states[0], [360, 620, 340]), (self.down, states[1], [500, 270])):
            splitter.restoreState(state) if state else splitter.setSizes(start)
        for name, a in self.toggles.items():
            if name in hidden:
                a.setChecked(False)
