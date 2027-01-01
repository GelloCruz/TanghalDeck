"""Hulma Creative Studio home: every project and imported file in one place, with a preview."""
import hashlib, json, os, subprocess, threading, time
from pathlib import Path
from PySide6.QtCore import QSettings, Qt, QSize, QRect, QTimer, QUrl, Signal, QEvent
from PySide6.QtGui import QIcon, QPixmap, QColor, QDesktopServices, QPainter, QKeySequence, QPainterPath, QPen, QFont, QFontMetrics
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import *
import hulma_editor as editor
import hulma_extras as extras
from hulma_commands import videos_folder

FOLDER = extras.SAVE.parent
RECENT, THUMBS = FOLDER / "recent.json", FOLDER / "thumbs"

LIBRARY = FOLDER / "library.json"
KINDS = {"Videos": (".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v"),
         "Images": (".png", ".jpg", ".jpeg", ".bmp", ".webp"),
         "Audio": (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")}
VIEWS = ("Home", "All", "Projects", *KINDS)
META = Qt.UserRole + 1          # "Project  ·  Dec 31, 2026" under a card's name

# Home palette: true black canvas, graphite surfaces, white for the main action.
BG, PANEL, CARD, RAISED, HOVER = "#08080a", "#101013", "#141418", "#1c1c21", "#26262d"
LINE, TEXT, DIM, WHITE = "#27272e", "#f2f2f4", "#8d8d98", "#ffffff"


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    return "Projects" if ext == ".hulma" else next((k for k, exts in KINDS.items() if ext in exts), None)


def saved_list(file):
    try:
        return [p for p in json.loads(file.read_text(encoding="utf-8")) if isinstance(p, str)]
    except (OSError, ValueError, TypeError):
        return []


def _path_key(path):
    """Stable Windows-aware identity for a media/project path."""
    return os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(path))))


def _unique_paths(paths):
    result, seen = [], set()
    for path in paths:
        key = _path_key(path)
        if key not in seen:
            seen.add(key)
            result.append(os.path.abspath(path))
    return result


def add_media(paths):
    """Remember imported files once, newest first. Files are not copied or moved."""
    new = _unique_paths(p for p in paths if kind_of(p) in KINDS)
    if not new:
        return
    try:
        FOLDER.mkdir(parents=True, exist_ok=True)
        LIBRARY.write_text(json.dumps(_unique_paths(new + saved_list(LIBRARY))), encoding="utf-8")
    except OSError as error:
        print("Could not remember media:", error)


def media():
    """Imported files, plus project-used media, deduplicated by canonical path."""
    found = list(saved_list(LIBRARY))
    hidden = {_path_key(p) for p in saved_list(FOLDER / "library_hidden.json")}
    for project in projects():
        try:
            data = json.loads(Path(project).read_text(encoding="utf-8"))
            used = [x.get("path") for key in ("clips", "layers", "sounds") for x in data.get(key, [])]
            found += [p for p in used if p and _path_key(p) not in hidden]
        except (OSError, ValueError, AttributeError):
            continue
    return [p for p in _unique_paths(found) if kind_of(p) in KINDS and os.path.isfile(p)]


def forget(path):
    """Take a file off the list. It stays on the disk."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    key = _path_key(path)
    LIBRARY.write_text(json.dumps([p for p in saved_list(LIBRARY) if _path_key(p) != key]), encoding="utf-8")
    hidden = FOLDER / "library_hidden.json"
    hidden.write_text(json.dumps(_unique_paths(saved_list(hidden) + [path])), encoding="utf-8")


def name_problem(name, folder):
    """Why this cannot be a new project's name, or "" when it can."""
    if not name:
        return "Type a name for the project."
    if any(ch in '<>:"/\\|?*' or ord(ch) < 32 for ch in name) or name.endswith("."):
        return 'A name cannot contain < > : " / \\ | ? * or end with a dot.'
    if os.path.exists(os.path.join(folder, name + ".hulma")):
        return "A project with that name already exists."
    return ""


def recent_paths():
    try:
        saved = json.loads(RECENT.read_text(encoding="utf-8"))
        return [p for p in saved if isinstance(p, str)]
    except (OSError, ValueError):
        return []


def remember(path):
    path = os.path.abspath(path)
    paths = [path] + [p for p in recent_paths() if p != path]
    try:
        FOLDER.mkdir(parents=True, exist_ok=True)
        RECENT.write_text(json.dumps(paths[:60]), encoding="utf-8")
    except OSError as error:
        print("Could not remember project:", error)


def projects():
    """Saved .hulma files not hidden from the library, newest first."""
    hidden = {_path_key(p) for p in saved_list(FOLDER / "projects_hidden.json")}
    found = _unique_paths([p for p in recent_paths() if os.path.isfile(p)] +
                          [str(p.resolve()) for p in Path(videos_folder()).glob("*.hulma")])
    found = [p for p in found if _path_key(p) not in hidden]
    return sorted(found, key=os.path.getmtime, reverse=True)


def thumbnail(path):
    """A still for a project (its first clip) or a video. Cached on disk."""
    try:
        source = path
        if kind_of(path) == "Projects":
            clips = json.loads(Path(path).read_text(encoding="utf-8"))["clips"]
            source = next(c["path"] for c in clips if os.path.isfile(c.get("path", "")))
        if kind_of(source) == "Images":
            return source
        if kind_of(source) != "Videos":
            return None
        out = THUMBS / (hashlib.sha1(source.encode()).hexdigest() + ".jpg")
        if not out.exists():
            import imageio_ffmpeg
            THUMBS.mkdir(parents=True, exist_ok=True)
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", source, "-frames:v", "1",
                            "-vf", "scale=480:-2", str(out)], capture_output=True, timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return str(out) if out.exists() else None
    except Exception:
        return None


class NewProject(QDialog):
    """Asks for the name before the editor opens."""
    def __init__(self, parent, folder):
        super().__init__(parent)
        self.folder = folder
        self.setWindowTitle("New project")
        self.setFixedWidth(420)
        box = QVBoxLayout(self); box.setContentsMargins(20, 18, 20, 16); box.setSpacing(8)
        box.addWidget(QLabel("Name your project", objectName="heading"))
        self.name = QLineEdit(placeholderText="e.g. Sunday Service Intro", maxLength=100)
        box.addWidget(self.name)
        self.problem = QLabel(f"Saved in {folder}", objectName="note"); self.problem.setWordWrap(True)
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.create = buttons.addButton("Create project", QDialogButtonBox.AcceptRole)
        self.create.setObjectName("primary"); self.create.setEnabled(False)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.name.textChanged.connect(self.check)

    def check(self):
        name = self.name.text().strip()
        problem = name_problem(name, self.folder)
        self.create.setEnabled(not problem)
        self.problem.setText(problem if problem and name else f"Saved in {self.folder}")

    def accept(self):
        if not name_problem(self.name.text().strip(), self.folder):
            super().accept()


class CardDelegate(QStyledItemDelegate):
    """Paints the whole card, so there is one checkbox and no blue tint on the picture."""
    BOX, PAD = 20, 8

    def checkbox_rect(self, rect):
        card = rect.adjusted(2, 2, -2, -2)
        return QRect(card.right() - self.PAD - 6 - self.BOX, card.top() + self.PAD + 6, self.BOX, self.BOX)

    def sizeHint(self, option, index):
        return QSize(240, 196)

    def paint(self, painter, option, index):
        checked = Qt.CheckState(index.data(Qt.CheckStateRole)) == Qt.Checked
        active = checked or bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        card = option.rect.adjusted(2, 2, -2, -2)
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        painter.setPen(QPen(QColor(WHITE if active else "#3a3a44" if hover else LINE), 1.5 if active else 1))
        painter.setBrush(QColor(RAISED if active or hover else CARD))
        painter.drawRoundedRect(card, 14, 14)

        width = card.width() - 2 * self.PAD
        picture = QRect(card.left() + self.PAD, card.top() + self.PAD, width, width * 9 // 16)
        clip = QPainterPath(); clip.addRoundedRect(picture, 9, 9)
        painter.save(); painter.setClipPath(clip)
        painter.drawPixmap(picture, index.data(Qt.DecorationRole).pixmap(448, 252))
        painter.restore()

        font = QFont(option.font); font.setPixelSize(13); font.setWeight(QFont.DemiBold)
        line = QRect(picture.left() + 4, picture.bottom() + 10, width - 8, 20)
        painter.setFont(font); painter.setPen(QColor(TEXT))
        painter.drawText(line, Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetrics(font).elidedText(index.data(Qt.DisplayRole), Qt.ElideMiddle, line.width()))
        font.setPixelSize(12); font.setWeight(QFont.Normal)
        painter.setFont(font); painter.setPen(QColor(DIM))
        painter.drawText(line.translated(0, 20), Qt.AlignLeft | Qt.AlignVCenter, index.data(META))

        # always visible, so it is clear that cards can be ticked
        box = self.checkbox_rect(option.rect)
        painter.setPen(QPen(QColor(WHITE), 1.5))
        painter.setBrush(QColor(WHITE) if checked else QColor(0, 0, 0, 170))
        painter.drawRoundedRect(box, 6, 6)
        if checked:
            painter.setPen(QPen(QColor(BG), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x, y = box.x(), box.y()
            painter.drawLine(x + 5, y + 10, x + 8, y + 14)
            painter.drawLine(x + 8, y + 14, x + 15, y + 6)
        painter.restore()

    def editorEvent(self, event, model, option, index):
        if event.type() == QEvent.MouseButtonRelease:
            if (event.button() == Qt.LeftButton
                    and self.checkbox_rect(option.rect).contains(event.position().toPoint())):
                checked = Qt.CheckState(index.data(Qt.CheckStateRole)) == Qt.Checked
                model.setData(index, Qt.Unchecked if checked else Qt.Checked, Qt.CheckStateRole)
                return True
            return False
        return super().editorEvent(event, model, option, index)


class CloseButton(QAbstractButton):
    """A round close button with a drawn cross, sharp at any screen scale."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        hover = self.underMouse()
        painter.setPen(Qt.NoPen); painter.setBrush(QColor(HOVER if hover else RAISED))
        painter.drawEllipse(self.rect())
        painter.setPen(QPen(QColor(WHITE if hover else DIM), 1.6, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(11, 11, 19, 19)
        painter.drawLine(19, 11, 11, 19)


class Home(QMainWindow):
    pictured = Signal(int, str, str)

    def __init__(self):
        super().__init__()
        self.studio, self.round, self.listed, self.path = None, 0, None, None
        self.setWindowTitle("Hulma Creative Studio")
        self.resize(1280, 760)
        self.setAcceptDrops(True)
        self.colors = None
        self.restyle()
        root = QWidget(); self.setCentralWidget(root)
        row = QHBoxLayout(root); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(0)

        side = self.side = QWidget(objectName="side"); row.addWidget(side)
        self.frame_row = row
        box = self.side_box = QVBoxLayout(side)
        box.addWidget(QLabel("HULMA", objectName="brand"))
        box.addWidget(QLabel("Creative Studio", objectName="note"))
        box.addSpacing(22)
        templates = QPushButton("✦  Templates", objectName="primary"); templates.clicked.connect(self.templates)
        box.addWidget(templates); box.addSpacing(10)
        self.nav = QListWidget(objectName="nav"); box.addWidget(self.nav, 1)
        for view in VIEWS:
            QListWidgetItem(view, self.nav).setData(Qt.UserRole, view)
        look = QPushButton("⚙  Appearance"); box.addWidget(look)
        menu = QMenu(look); look.setMenu(menu)
        menu.addAction("Sidebar", lambda: self.apply_layout(False))
        menu.addAction("Top bar", lambda: self.apply_layout(True))

        main = QVBoxLayout(); main.setContentsMargins(28, 22, 24, 16); row.addLayout(main, 1)
        main.setSpacing(16)
        top = QHBoxLayout(); top.setSpacing(10); main.addLayout(top)
        self.heading = QLabel(objectName="heading"); top.addWidget(self.heading, 1)
        self.search = QLineEdit(placeholderText="Search", minimumWidth=180, maximumWidth=260)
        top.addWidget(self.search)
        top.addStretch(0)       # keeps the buttons on the right when the title and search are hidden
        for text, fn, name in (("Import media", self.import_files, ""), ("Open…", self.browse, ""),
                               ("+  New project", self.new_project, "primary")):
            button = QPushButton(text, objectName=name); button.clicked.connect(fn)
            button.setProperty("compact", True)
            top.addWidget(button); button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.note = QLabel(objectName="note"); main.addWidget(self.note)
        selection_bar = QHBoxLayout(); main.addLayout(selection_bar)
        self.select_all_button = QPushButton("Select all")
        self.select_all_button.clicked.connect(self.toggle_select_all)
        selection_bar.addWidget(self.select_all_button)
        self.delete_all_button = QPushButton("Remove selected")
        self.delete_all_button.setObjectName("danger")
        self.delete_all_button.clicked.connect(self.delete_checked)
        self.delete_all_button.setVisible(False)
        selection_bar.addWidget(self.delete_all_button)
        selection_bar.addStretch(1)
        selection_bar.setSpacing(10)

        self.cards = QListWidget(objectName="cards")
        self.cards.setItemDelegate(CardDelegate(self.cards))
        self.cards.setViewMode(QListView.IconMode); self.cards.setResizeMode(QListView.Adjust)
        self.cards.setMovement(QListView.Static); self.cards.setSpacing(0)
        self.cards.setMouseTracking(True)
        self.cards.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.cards.setIconSize(QSize(224, 126))
        self.cards.setGridSize(QSize(252, 208))
        self.cards.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.cards.itemChanged.connect(self.update_selection_actions)
        self.cards.itemSelectionChanged.connect(self.update_selection_actions)
        self.cards.installEventFilter(self)
        self.cards.currentItemChanged.connect(lambda item, _: self.show_preview(item))
        self.cards.itemActivated.connect(self.picked)          # double-click or Enter
        main.addWidget(self.cards, 1)
        from hulma_discover import Discover
        self.discover = Discover(self); main.addWidget(self.discover, 1)

        self.preview = QWidget(objectName="preview"); self.preview.setFixedWidth(340); row.addWidget(self.preview)
        box = QVBoxLayout(self.preview); box.setContentsMargins(20, 16, 20, 20); box.setSpacing(10)
        preview_top = QHBoxLayout(); preview_top.setContentsMargins(0, 0, 0, 0); box.addLayout(preview_top)
        preview_top.addStretch(1)
        self.close_preview = CloseButton()
        self.close_preview.setToolTip("Close preview")
        self.close_preview.clicked.connect(self.close_preview_panel)
        preview_top.addWidget(self.close_preview)
        self.screen = QStackedWidget(objectName="screen"); self.screen.setFixedHeight(172); box.addWidget(self.screen)
        self.still = QLabel(alignment=Qt.AlignCenter, objectName="screenText"); self.screen.addWidget(self.still)
        self.video = QVideoWidget(); self.screen.addWidget(self.video)
        self.player, self.sound = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.sound); self.player.setVideoOutput(self.video)
        box.addSpacing(8)
        self.title = QLabel(objectName="title"); self.title.setWordWrap(True); box.addWidget(self.title)
        self.details = QLabel(objectName="note"); self.details.setWordWrap(True); box.addWidget(self.details)
        self.play = QPushButton("Play"); self.play.clicked.connect(self.toggle_play)
        self.open = QPushButton(objectName="primary"); self.open.clicked.connect(self.open_current)
        self.drop = QPushButton("Remove from list"); self.drop.clicked.connect(self.remove_current)
        box.addStretch(1)                       # actions sit at the bottom
        for button in (self.open, self.play, self.drop):
            box.addWidget(button)
        self.player.playbackStateChanged.connect(
            lambda state: self.play.setText("Pause" if state == QMediaPlayer.PlayingState else "Play"))

        self.pictured.connect(self.put_picture)
        self.search.textChanged.connect(lambda _: self.fill())
        self.nav.currentRowChanged.connect(lambda _: self.fill())
        self.nav.setCurrentRow(0)
        self.apply_layout(QSettings("Hulma", "Studio").value("topbar") == "yes")

    def entries(self):
        """(path, changed time) of everything, newest first."""
        found = []
        for path in projects() + media():
            try:
                found.append((path, os.path.getmtime(path)))
            except OSError:
                continue
        return sorted(found, key=lambda e: e[1], reverse=True)

    def fill(self):
        view = self.nav.currentItem().data(Qt.UserRole)
        self.round += 1
        self.cards.blockSignals(True)
        self.cards.clear()
        self.cards.blockSignals(False)
        self.show_preview(None)
        self.listed = self.entries()
        for i, name in enumerate(VIEWS):
            count = sum(name == "All" or kind_of(p) == name for p, _ in self.listed)
            self.nav.item(i).setText(name if name == "Home" else f"{name}  ({count})")
        front = view == "Home"
        self.discover.setVisible(front)
        for widget in (self.cards, self.heading, self.note, self.search, self.select_all_button):
            widget.setVisible(not front)
        if front:
            return
        self.heading.setText(view)
        text = self.search.text().lower()
        shown = [(p, t) for p, t in self.listed
                 if (view == "All" or kind_of(p) == view) and text in os.path.basename(p).lower()]
        self.note.setText("Click to preview, double-click to open." if shown else
                          "No match." if text else
                          "Nothing here yet. Click “New project” or “Import media”, or drop files here.")
        for path, changed in shown:
            kind = kind_of(path)
            label = {"Projects": "Project", "Videos": "Video", "Images": "Image"}.get(kind, kind)
            blank = QPixmap(448, 252); blank.fill(QColor(BG))
            paint = QPainter(blank); paint.setPen(QColor(DIM))
            font = paint.font(); font.setPixelSize(28); paint.setFont(font)
            paint.drawText(blank.rect(), Qt.AlignCenter, label); paint.end()
            name = Path(path).stem if kind == "Projects" else os.path.basename(path)
            when = time.strftime("%b %d, %Y", time.localtime(changed))
            item = QListWidgetItem(QIcon(blank), name, self.cards)
            item.setData(META, f"{label}  ·  {when}")
            item.setData(Qt.UserRole, path)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            item.setToolTip(path)

        def work(number=self.round):
            for path, _ in shown:
                if number != self.round:
                    return
                picture = thumbnail(path)
                if picture:
                    try:
                        self.pictured.emit(number, path, picture)
                    except RuntimeError:              # window closed
                        return
        threading.Thread(target=work, daemon=True).start()
        self.update_selection_actions()

    def marked(self):
        """Ticked cards, or the highlighted ones when nothing is ticked."""
        items = [self.cards.item(i) for i in range(self.cards.count())]
        return [x for x in items if x.checkState() == Qt.Checked] or self.cards.selectedItems()

    def update_selection_actions(self, *_):
        count, total = len(self.marked()), self.cards.count()
        ticked = sum(self.cards.item(i).checkState() == Qt.Checked for i in range(total))
        self.delete_all_button.setVisible(count > 0)
        self.delete_all_button.setText(f"Remove selected ({count})")
        self.select_all_button.setVisible(total > 0)
        self.select_all_button.setText("Deselect all" if total and ticked == total else "Select all")
        self.cards.viewport().update()

    def toggle_select_all(self):
        select = not (self.cards.count() and all(
            self.cards.item(i).checkState() == Qt.Checked for i in range(self.cards.count())))
        self.cards.blockSignals(True)
        for i in range(self.cards.count()):
            item = self.cards.item(i)
            item.setCheckState(Qt.Checked if select else Qt.Unchecked)
            item.setSelected(select)
        self.cards.blockSignals(False)
        self.update_selection_actions()

    def delete_checked(self):
        checked = [item.data(Qt.UserRole) for item in self.marked()]
        checked = _unique_paths(checked)
        if not checked:
            return
        media_paths = [p for p in checked if kind_of(p) in KINDS]
        project_paths = [p for p in checked if kind_of(p) == "Projects"]
        answer = QMessageBox.question(
            self, "Remove selected items",
            f"Remove {len(checked)} selected item(s) from the library?\n\n"
            "Original media and project files will stay on your computer.")
        if answer != QMessageBox.Yes:
            return
        if media_paths:
            hidden_file = FOLDER / "library_hidden.json"
            hidden_file.write_text(json.dumps(_unique_paths(saved_list(hidden_file) + media_paths)), encoding="utf-8")
            current = [p for p in saved_list(LIBRARY) if _path_key(p) not in {_path_key(x) for x in media_paths}]
            LIBRARY.write_text(json.dumps(current), encoding="utf-8")
        if project_paths:
            hidden_file = FOLDER / "projects_hidden.json"
            hidden_file.write_text(json.dumps(_unique_paths(saved_list(hidden_file) + project_paths)), encoding="utf-8")
            recent = [p for p in recent_paths() if _path_key(p) not in {_path_key(x) for x in project_paths}]
            RECENT.write_text(json.dumps(recent), encoding="utf-8")
        self.fill()

    def close_preview_panel(self):
        self.player.stop(); self.player.setSource(QUrl())
        self.path = None
        self.preview.setVisible(False)
        self.cards.clearSelection()
        self.cards.setCurrentRow(-1)          # so the same card can be clicked again

    def eventFilter(self, watched, event):
        if watched is self.cards and event.type() == QEvent.KeyPress:
            if event.matches(QKeySequence.SelectAll):
                self.toggle_select_all()
                return True
            if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                self.delete_checked()
                return True
        return super().eventFilter(watched, event)

    @staticmethod
    def normalized_thumbnail(source):
        """Return a consistent 16:9 thumbnail canvas for stills and videos."""
        pixmap = QPixmap(source)
        canvas = QPixmap(448, 252)
        canvas.fill(QColor(BG))
        if pixmap.isNull():
            return canvas
        fitted = pixmap.scaled(448, 252, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter = QPainter(canvas)
        painter.drawPixmap((448 - fitted.width()) // 2, (252 - fitted.height()) // 2, fitted)
        painter.end()
        return canvas

    def put_picture(self, number, path, picture):
        if number != self.round:
            return
        for i in range(self.cards.count()):
            item = self.cards.item(i)
            if item.data(Qt.UserRole) == path:
                item.setIcon(QIcon(self.normalized_thumbnail(picture)))
                if item is self.cards.currentItem() and kind_of(path) != "Videos":
                    self.picture(picture)

    def picture(self, file):
        image = QPixmap(file)
        self.still.setPixmap(image.scaled(280, 156, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.screen.setCurrentWidget(self.still)

    def show_preview(self, item):
        self.player.stop(); self.player.setSource(QUrl())
        self.path = item.data(Qt.UserRole) if item else None
        self.preview.setVisible(bool(item))
        if not item:
            return
        path, kind = self.path, kind_of(self.path)
        self.still.clear(); self.screen.setCurrentWidget(self.still)
        if kind == "Images":
            self.picture(path)
        elif kind == "Projects":
            self.still.setPixmap(item.icon().pixmap(280, 156))
        else:
            self.player.setSource(QUrl.fromLocalFile(path))
            if kind == "Videos":
                self.screen.setCurrentWidget(self.video)
                self.player.pause()                    # shows the first picture
            else:
                self.still.setText("Audio")
        self.title.setText(Path(path).stem if kind == "Projects" else os.path.basename(path))
        try:
            size = os.path.getsize(path)
            shown = f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{size / 1024:.0f} KB"
        except OSError:
            shown = "File is missing"
        self.details.setText(f"{shown}\n{path}")
        self.play.setVisible(kind in ("Videos", "Audio"))
        self.open.setText("Open project" if kind == "Projects" else "Open file")
        self.drop.setVisible(kind != "Projects")

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def picked(self, item):
        self.open_current()

    def open_current(self):
        if not self.path:
            return
        if kind_of(self.path) == "Projects":
            self.launch(self.path)
        else:
            self.player.pause()
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.path))

    def remove_current(self):
        if self.path:
            if kind_of(self.path) == "Projects":
                hidden = FOLDER / "projects_hidden.json"
                hidden.write_text(json.dumps(_unique_paths(saved_list(hidden) + [self.path])), encoding="utf-8")
            else:
                forget(self.path)
            self.fill()

    def import_files(self):
        patterns = " ".join(f"*{e}" for exts in KINDS.values() for e in exts)
        paths = QFileDialog.getOpenFileNames(self, "Import media", "", f"Videos, pictures and audio ({patterns})")[0]
        if paths:
            add_media(paths)
            self.fill()

    def dragEnterEvent(self, event):
        if any(kind_of(u.toLocalFile()) in KINDS for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        add_media([u.toLocalFile() for u in event.mimeData().urls() if os.path.isfile(u.toLocalFile())])
        self.fill()

    def browse(self):
        path = QFileDialog.getOpenFileName(self, "Open Project", str(videos_folder()), "Hulma project (*.hulma)")[0]
        if path:
            self.launch(path)

    def templates(self):
        from PySide6.QtWidgets import QMessageBox
        import hulma_design_templates
        gallery = hulma_design_templates.Gallery(self)
        if gallery.exec() != QDialog.Accepted:
            return
        try:
            path = gallery.create(str(videos_folder()))
        except OSError as error:
            return QMessageBox.warning(self, "Templates", str(error))
        self.launch(path)

    def restyle(self):
        """Follow the theme chosen in Tanghal Deck."""
        global BG, PANEL, CARD, RAISED, HOVER, LINE, TEXT, DIM, WHITE
        t = editor.app_theme()
        if t:
            BG, PANEL, CARD, RAISED, HOVER = t["BG"], t["PANEL"], t["CARD"], t["BTN"], t["BTN_HOVER"]
            LINE, TEXT, DIM, WHITE = t["BORDER"], t["FG"], t["MUTED"], t["FG"]
        if t == self.colors and self.styleSheet():
            return
        self.colors = t
        self.setStyleSheet(f"""
QWidget{{background:{BG};color:{TEXT};font-family:"Segoe UI";font-size:13px}}
QWidget#side,QWidget#preview{{background:{PANEL}}}
QLabel{{background:transparent}}
QLabel#brand{{font-size:19px;font-weight:700;letter-spacing:4px}}
QLabel#heading{{font-size:26px;font-weight:600}}
QLabel#title{{font-size:18px;font-weight:600}}
QLabel#note{{color:{DIM}}}
QLabel#screenText{{color:{DIM}}}
QStackedWidget#screen{{background:{BG};border:1px solid {LINE};border-radius:12px}}
QPushButton{{background:{RAISED};border:1px solid {LINE};border-radius:10px;padding:10px 18px;font-weight:600}}
QPushButton:hover{{background:{HOVER};border-color:{DIM}}}
QPushButton#primary{{background:{WHITE};color:{BG};border-color:{WHITE}}}
QPushButton#primary:hover{{background:{DIM}}}
QPushButton#primary:disabled{{background:{RAISED};color:{DIM};border-color:{LINE}}}
QPushButton#danger{{background:#2a1215;color:#ff8a8f;border-color:#57232a}}
QPushButton#danger:hover{{background:#8f2630;color:white}}
QLineEdit{{background:{PANEL};border:1px solid {LINE};border-radius:10px;padding:9px 12px}}
QLineEdit:focus{{border-color:#6b6b78}}
QListWidget{{background:{BG};border:0;outline:0}}
QListWidget#nav{{background:{PANEL}}}
QListWidget#nav::item{{color:{DIM};padding:10px 12px;margin:2px 0;border-radius:10px}}
QListWidget#nav::item:hover{{background:{RAISED};color:{TEXT}}}
QListWidget#nav::item:selected{{background:{HOVER};color:{WHITE}}}
QLabel#hero{{font-size:34px;font-weight:700}}
QLineEdit#ask{{border-radius:22px;padding:22px 24px;font-size:16px}}
QPushButton[compact="true"]{{padding:6px 12px;border-radius:8px}}
QPushButton#chip{{padding:7px 16px;border-radius:16px}}
QPushButton#chip:checked{{background:{WHITE};color:{BG}}}
QPushButton#feature{{background:{CARD};text-align:left;padding:18px;border-radius:14px}}
QPushButton#feature:hover{{background:{HOVER}}}""")
    def apply_layout(self, top):
        """The same buttons, as a sidebar or as a bar across the top."""
        QSettings("Hulma", "Studio").setValue("topbar", "yes" if top else "no")
        self.frame_row.setDirection(QBoxLayout.TopToBottom if top else QBoxLayout.LeftToRight)
        self.side_box.setDirection(QBoxLayout.LeftToRight if top else QBoxLayout.TopToBottom)
        self.side_box.setContentsMargins(*((20, 10, 20, 10) if top else (14, 22, 14, 14)))
        self.side_box.setSpacing(10 if top else 2)
        self.side.setMaximumSize(16777215 if top else 220, 72 if top else 16777215)
        self.side.setMinimumWidth(0 if top else 220)
        self.nav.setFlow(QListView.LeftToRight if top else QListView.TopToBottom)
        self.nav.setMaximumHeight(50 if top else 16777215)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def new_project(self):
        folder = str(videos_folder())
        ask = NewProject(self, folder)
        if ask.exec() == QDialog.Accepted:
            name = ask.name.text().strip()
            self.launch(os.path.join(folder, name + ".hulma"), new=name)

    def launch(self, path, new=None):
        self.player.pause()
        if new and self.studio is not None and self.studio.isVisible() and not self.studio.close():
            return                  # the person chose to keep working on the open project
        if self.studio is None or not self.studio.isVisible():
            self.studio = editor.Editor()
        ed = self.studio
        ed.showMaximized(); ed.raise_(); ed.activateWindow()

        def then():                 # after the editor has finished building its panels
            if not new:
                return editor.project.open_project(ed, path)
            ed.name_box.setText(new)
            ed.project_path = path
            if editor.project.save(ed):        # it shows on this page right away
                ed.setWindowTitle(f"{new} - Hulma AI Editor")
        QTimer.singleShot(300, then)

    def changeEvent(self, event):
        if event.type() == event.Type.ActivationChange and self.isActiveWindow():
            self.restyle()          # follow a theme changed in TanghalDeck
            if self.listed is not None and self.entries() != self.listed:
                self.fill()         # show what was saved or imported in the editor
        super().changeEvent(event)
