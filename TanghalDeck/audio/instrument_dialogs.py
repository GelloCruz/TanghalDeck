"""Preset library and Plugin manager for the Qt instrument window."""
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QListWidget, QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

import preset_library


def _open(window, name, title, width, height):
    """A fresh dialog each time; an older one of the same kind is closed."""
    old = getattr(window, name, None)
    if old:
        old.close()
    dialog = QDialog(window)
    setattr(window, name, dialog)
    dialog.setWindowTitle(title)
    dialog.resize(width, height)
    return dialog, QVBoxLayout(dialog)


def _buttons(window, page, items):
    line = QHBoxLayout()
    page.addLayout(line)
    made = []
    for text, action in items:
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.clicked.connect(lambda _=False, f=action: window.act(f))
        line.addWidget(button)
        made.append(button)
    return made


def library(window):
    app, lib = window.app, window.app.library
    dialog, page = _open(window, "library_dialog", "Preset Library", 620, 480)
    view, box, hint = QComboBox(), QListWidget(), QLabel(objectName="field")
    view.addItems(["All", "Favorites", *preset_library.CATEGORIES])
    for widget in (view, box, hint):
        page.addWidget(widget)
    shown = []

    def refresh(*_):
        shown[:] = lib.find(view.currentText())
        box.clear()
        box.addItems([f"{'★ ' if i.get('favorite') else ''}{i['name']}  [{i['category']}]" for i in shown])
        hint.setText("" if shown else "Wala pang sound dito. Mag-load ng instrument, tapos pindutin ang Save current.")
        pick()

    def chosen():
        return shown[box.currentRow()] if 0 <= box.currentRow() < len(shown) else None

    def pick(*_):
        for button in needs_choice:
            button.setEnabled(chosen() is not None)

    def load():
        if chosen():
            app.apply_sound(chosen())

    def add():
        if not app.engine.plugin:
            return QMessageBox.information(dialog, "Save current", "Mag-load muna ng instrument.")
        category = view.currentText() if view.currentText() in preset_library.CATEGORIES else "Keys"
        name, ok = QInputDialog.getText(dialog, "Save sound", f"Name (category: {category})")
        if ok and name.strip():
            with app.engine.lock:
                state = app.state_now()
            lib.items.append({"name": name.strip(), "category": category, "path": app.path, "state": state})
            lib.save()
            refresh()

    def favorite():
        item = chosen()
        if item:
            item["favorite"] = not item.get("favorite")
            lib.save()
            refresh()

    def rename():
        item = chosen()
        if item:
            name, ok = QInputDialog.getText(dialog, "Rename", "New name", text=item["name"])
            if ok and name.strip():
                item["name"] = name.strip()
                lib.save()
                refresh()

    def delete():
        item = chosen()
        if item and QMessageBox.question(dialog, "Delete", f"Burahin ang {item['name']}?") == QMessageBox.Yes:
            lib.items.remove(item)
            lib.save()
            refresh()

    made = _buttons(window, page, (("Load", load), ("Save current", add), ("★ Favorite", favorite),
                                   ("Rename", rename), ("Delete", delete)))
    needs_choice = [made[0], *made[2:]]
    view.currentTextChanged.connect(refresh)
    box.currentRowChanged.connect(pick)
    box.itemDoubleClicked.connect(lambda _: window.act(load))
    refresh()
    dialog.show()


def manager(window):
    app, plugins = window.app, window.app.manager
    dialog, page = _open(window, "manager_dialog", "Plugin Manager", 860, 500)
    tree, info = QTreeWidget(), QLabel(objectName="field")
    tree.setHeaderLabels(["Name", "Maker", "Type", "Status"])
    tree.setRootIsDecorated(False)
    tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    info.setWordWrap(True)
    page.addWidget(tree)
    page.addWidget(info)
    worker, timer = [None], QTimer(dialog)

    def refresh():
        keep = tree.currentItem() and tree.currentItem().data(0, Qt.UserRole)
        tree.clear()
        for path, p in list(plugins.plugins.items()):
            status = p["error"] or ("Enabled" if p["enabled"] else "Disabled")
            item = QTreeWidgetItem([p["name"], p["manufacturer"], p["kind"], status])
            item.setData(0, Qt.UserRole, path)
            item.setToolTip(3, status)
            item.setToolTip(0, path)
            tree.addTopLevelItem(item)
            if path == keep:
                tree.setCurrentItem(item)

    def busy():
        return bool(worker[0] and worker[0].is_alive())

    def watch():
        for button in made:
            button.setEnabled(not busy())
        if busy():
            info.setText(plugins.busy or "Scanning…")
            return
        timer.stop()
        info.setText(f"{len(plugins.plugins)} plugins")
        refresh()
        app.list_instruments()

    def scan(force=False):
        if not busy():
            worker[0] = threading.Thread(target=plugins.scan, args=(force,), daemon=True)
            worker[0].start()
            timer.start(200)
            watch()

    def add_folder():
        folder = QFileDialog.getExistingDirectory(dialog, "Add VST3 folder")
        if folder and folder not in plugins.folders:
            plugins.folders.append(folder)
            scan()

    def toggle():
        item = tree.currentItem()
        if not item:
            return QMessageBox.information(dialog, "Enable / Disable", "Pumili muna ng plugin sa listahan.")
        path = item.data(0, Qt.UserRole)
        plugins.mark(path, enabled=not plugins.plugins[path]["enabled"])
        refresh()
        app.list_instruments()

    made = _buttons(window, page, (("Scan new", scan), ("Rescan all", lambda: scan(True)),
                                   ("Add folder…", add_folder), ("Enable / Disable", toggle)))
    timer.timeout.connect(watch)
    refresh()
    dialog.show()
    scan()
