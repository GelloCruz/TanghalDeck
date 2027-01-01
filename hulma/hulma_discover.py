"""The Home page: a big search box, shortcuts and templates that open straight in the editor."""
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import *

import hulma_design_templates as designs


class Discover(QScrollArea):
    def __init__(self, home):
        super().__init__()
        self.home, self.icons, self.category = home, {}, None
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        page = QWidget()
        self.setWidget(page)
        box = QVBoxLayout(page)
        box.setSpacing(14)
        box.addWidget(QLabel("Hulma Creative Studio", objectName="note", alignment=Qt.AlignCenter))
        box.addWidget(QLabel("Ano ang gagawin mo ngayon?", objectName="hero", alignment=Qt.AlignCenter))
        kinds = QHBoxLayout()
        box.addLayout(kinds)
        kinds.addStretch()
        self.video, self.design = (QPushButton(t, objectName="chip", checkable=True) for t in ("▶  Video", "▣  Design"))
        group = QButtonGroup(self)
        for button in (self.video, self.design):
            group.addButton(button)
            kinds.addWidget(button)
        kinds.addStretch()
        self.video.setChecked(True)
        self.ask = QLineEdit(placeholderText="Maghanap ng template: praise, worship, sale…", objectName="ask",
                             maximumWidth=720)
        box.addWidget(self.ask, alignment=Qt.AlignHCenter)
        self.ask.setMinimumWidth(460)
        box.addWidget(QLabel("Mga tampok", objectName="title"))
        cards = QHBoxLayout()
        box.addLayout(cards)
        for text, action in (("✂  Video Editor\nBagong project sa timeline", home.new_project),
                             ("✦  Lahat ng Templates\nMay sarili mong headline", home.templates),
                             ("⤓  Import media\nPhotos, videos, audio", home.import_files),
                             ("▤  Buksan\nNa-save na project", home.browse)):
            button = QPushButton(text, objectName="feature")
            button.clicked.connect(lambda _=False, f=action: f())
            cards.addWidget(button)
        box.addWidget(QLabel("Inspiration", objectName="title"))
        self.chips = QHBoxLayout()
        box.addLayout(self.chips)
        self.grid = QListWidget(viewMode=QListWidget.IconMode, resizeMode=QListWidget.Adjust,
                                movement=QListWidget.Static, spacing=10)
        self.grid.setIconSize(QSize(220, 180))
        self.grid.setMinimumHeight(460)
        self.grid.itemClicked.connect(self.use)
        box.addWidget(self.grid, 1)
        group.buttonClicked.connect(lambda _: self.show_chips())
        self.typing = QTimer(self, singleShot=True, interval=300)
        self.typing.timeout.connect(self.fill)
        self.ask.textChanged.connect(lambda _: self.typing.start())
        self.show_chips()

    def names(self):
        every = dict.fromkeys(t["category"] for t in designs.TEMPLATES)
        return [c for c in every if (c == "Video Edits") == self.video.isChecked()]

    def show_chips(self):
        while self.chips.count():
            widget = self.chips.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        group = QButtonGroup(self)
        names = self.names()
        self.category = names[0] if names else None
        for name in names:
            chip = QPushButton(name, objectName="chip", checkable=True)
            chip.setChecked(name == self.category)
            chip.clicked.connect(lambda _=False, n=name: (setattr(self, "category", n), self.fill()))
            group.addButton(chip)
            self.chips.addWidget(chip)
        self.chips.addStretch()
        self.fill()

    def fill(self):
        self.grid.clear()
        find = self.ask.text().strip().lower()
        shown = [(n, t) for n, t in enumerate(designs.TEMPLATES)
                 if (find in f"{t['name']} {t['category']}".lower() if find else t["category"] == self.category)]
        for n, t in shown[:24]:
            size = 0 if t["category"] == "Video Edits" else 2
            if n not in self.icons:
                self.icons[n] = QIcon(designs.preview(t, size))
            item = QListWidgetItem(self.icons[n], t["name"], self.grid)
            item.setData(Qt.UserRole, (n, size))

    def use(self, item):
        n, size = item.data(Qt.UserRole)
        t = designs.TEMPLATES[n]
        from hulma_commands import videos_folder
        try:
            path = designs.Gallery.create(None, str(videos_folder()), (t, size, t["title"], t["sub"], []))
        except (OSError, ValueError) as error:
            return QMessageBox.warning(self, "Templates", str(error))
        self.home.launch(path)
