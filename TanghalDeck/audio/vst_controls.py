"""Sliders for the parameters a VST3 plugin exposes. Changes apply immediately."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QSlider, QVBoxLayout, QWidget)

SHOWN = 150                     # some plugins expose thousands; search narrows them


def edit(parent, chain, path):
    """Show the controls, then return the plugin's state for saving."""
    parameters = chain.parameters(path)
    dialog = QDialog(parent)
    dialog.setWindowTitle("Controls - " + path.replace("/", "\\").rsplit("\\", 1)[-1])
    dialog.resize(620, 520)
    layout = QVBoxLayout(dialog)
    search = QLineEdit()
    search.setPlaceholderText("Search controls (gain, threshold, attack...)")
    layout.addWidget(search)
    status = QLabel("")
    status.setWordWrap(True)
    area = QScrollArea()
    area.setWidgetResizable(True)
    layout.addWidget(area, 1)
    layout.addWidget(status)

    def text_for(parameter):
        return f"{parameter['text']} {parameter['units']}".strip()

    def row(parameter):
        holder = QWidget()
        line = QHBoxLayout(holder)
        title = QLabel(parameter["title"])
        title.setFixedWidth(180)
        steps = parameter["steps"] if 0 < parameter["steps"] <= 1000 else 1000
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, steps)
        slider.setValue(round(parameter["value"] * steps))
        value = QLabel(text_for(parameter))
        value.setFixedWidth(110)

        def moved(position):
            try:
                parameter["text"] = chain.set_parameter(path, parameter["id"], position / steps)
                parameter["value"] = position / steps
                value.setText(text_for(parameter))
                status.setText("")
            except Exception as exc:
                status.setText(str(exc))

        slider.valueChanged.connect(moved)
        line.addWidget(title)
        line.addWidget(slider, 1)
        line.addWidget(value)
        return holder

    def rebuild():
        wanted = search.text().strip().casefold()
        matches = [p for p in parameters if wanted in p["title"].casefold()]
        body = QWidget()
        column = QVBoxLayout(body)
        for parameter in matches[:SHOWN]:
            column.addWidget(row(parameter))
        if not matches:
            column.addWidget(QLabel("No controls found."))
        elif len(matches) > SHOWN:
            column.addWidget(QLabel(f"Showing {SHOWN} of {len(matches)}. Search to find the others."))
        column.addStretch(1)
        area.setWidget(body)

    search.textChanged.connect(rebuild)
    rebuild()
    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()
    return chain.capture_state(path)
