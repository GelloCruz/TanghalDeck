"""Keeps the AI Director panel short: three main buttons, the rest in sections under Advanced."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QComboBox

# (section title, [(start of the old label, new shorter label)])
SECTIONS = (
    ("Create an edit", [("✦  Create Intelligent", "Smart first cut"),
                        ("✦  Build AI Director", "Director cut from media bin"), ("▶  Make Shorts", "Make Shorts"),
                        ("✂  Transcript Cut", "Cut fillers, repeats and bad takes")]),
    ("Analyze footage", [("◉  Analyze", "Find scenes"), ("✧  Understand", "Describe scenes (local AI)"),
                         ("▦  Generate AI", "Storyboard"), ("▣  AI Multicam", "Multicam and best takes")]),
    ("Polish", [("✧  AI Director · Full", "Editorial suite"), ("♫  Advanced", "Audio"),
                ("CC  Speech", "Speech and captions"), ("◐  AI Color", "Color grading"),
                ("✓  AI Director Final", "Final review")]),
    ("Project tools", [("✦  AI Director Master", "Project health check"), ("▧  AI Templates", "Templates and assets"),
                       ("◈  Project Intelligence", "Workflows"), ("⇧  Smart Export", "Export profiles"),
                       ("⚙  Hardware", "Hardware and rendering"), ("◷  Project Versions", "Versions and recovery")]),
)


def arrange(ed):
    layout = ed.auto_button.parentWidget().layout()
    widgets = [layout.itemAt(i).widget() for i in range(layout.count())]
    buttons = [w for w in widgets if isinstance(w, QPushButton)]
    presets = next((w for w in widgets if isinstance(w, QComboBox)), None)     # Pro Edit style
    headers, bodies = [], []

    def show(index):
        for i, (head, body) in enumerate(zip(headers, bodies)):
            body.setVisible(i == index)
            head.setText(("▾  " if i == index else "▸  ") + SECTIONS[i][0])

    for index, (title, entries) in enumerate(SECTIONS):
        head, body = QPushButton(), QWidget()
        head.setObjectName("section")
        box = QVBoxLayout(body); box.setContentsMargins(10, 0, 0, 6); box.setSpacing(2)
        for start, label in entries:
            button = next((b for b in buttons if b.text().startswith(start)), None)
            if button is None:
                continue
            layout.removeWidget(button)
            if not button.toolTip():
                button.setToolTip(button.text().split("  ", 1)[-1])
            button.setText(label); button.setObjectName("item")
            button.style().unpolish(button); button.style().polish(button)
            box.addWidget(button)
        head.clicked.connect(lambda _=False, i=index: show(-1 if bodies[i].isVisible() else i))
        headers.append(head); bodies.append(body)
    # now that the grouped buttons are out: sections go after Auto Edit and the other main buttons
    at = layout.indexOf(ed.auto_button) + 1
    while at < layout.count() and isinstance(layout.itemAt(at).widget(), QPushButton):
        at += 1
    for head, body in zip(headers, bodies):
        layout.insertWidget(at, head); layout.insertWidget(at + 1, body)
        at += 2
    show(-1)                                    # every section starts closed
    pro = next((b for b in buttons if b.text().startswith("★")), None)
    # a turn later, after the other tools have added their own buttons under Auto Edit
    QTimer.singleShot(0, lambda: simplify(ed, layout, presets, pro))


def simplify(ed, layout, presets, pro):
    """Three buttons in front (Auto Edit, Pro Edit, Captions); everything else under Advanced."""
    advanced, toggle = QWidget(), QPushButton("▸  Advanced")
    box = QVBoxLayout(advanced); box.setContentsMargins(0, 0, 0, 0)
    toggle.setObjectName("section")
    front = [w for w in (presets, pro) if w is not None]
    for widget in front:
        layout.removeWidget(widget)
    at = layout.indexOf(ed.auto_button) + 1
    while at < layout.count() and layout.itemAt(at).widget() is not None:     # up to the Pause/Stop row
        widget = layout.itemAt(at).widget()
        layout.removeWidget(widget); box.addWidget(widget)
    front += [ed.button("CC  Captions", ed.extra.caption, edits=True), toggle, advanced]
    for offset, widget in enumerate(front):
        layout.insertWidget(at + offset, widget)
    advanced.hide()

    def flip():
        advanced.setVisible(advanced.isHidden())
        toggle.setText(("▸" if advanced.isHidden() else "▾") + "  Advanced")

    toggle.clicked.connect(lambda _=False: flip())
