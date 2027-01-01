"""PySide6 face for Virtual Instruments. The hidden Tk window still does audio, MIDI and setups."""
import ctypes
import faulthandler
import json
import math
import os
import sys
import threading
import time
import tkinter as tk
from PySide6.QtCore import Qt, QObject, QEvent, QEventLoop, QTimer, QRectF, QPointF, QSize
from PySide6.QtGui import QColor, QPainter, QFont, QIcon, QPixmap
from PySide6.QtWidgets import *

import _paths
import chords
import combo_arrow
import instrument_dialogs
import virtual_instrument as vi
import preset_library

QSS = """
* { color: #E8EEF8; font-family: "Segoe UI"; font-size: 13px; }
QMainWindow, QDialog, QWidget#root { background: #090F1A; }
QMenuBar { background:#0D1625; color:#C8D5E8; border-bottom:1px solid #1D2B42; padding:5px 8px; }
QMenuBar::item { padding:7px 12px; border-radius:6px; background:transparent; }
QMenuBar::item:selected { background:#172A43; color:#65C8FF; }
QMenu, QComboBox QAbstractItemView { background:#111D2E; color:#E8EEF8; border:1px solid #2A3C57; selection-background-color:#1268A8; selection-color:white; padding:5px; }
QMenu::item { padding:7px 24px; border-radius:4px; }
QMenu::item:selected { background:#1268A8; }
QFrame#header { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #101E34,stop:.55 #10182A,stop:1 #17142D); border:1px solid #243B5A; border-radius:12px; border-bottom:2px solid #238ED0; }
QLabel#brand { color:#F4F8FF; font-size:19px; font-weight:750; background:transparent; padding:3px 8px; }
QLabel#field { color:#8FA5C1; font-size:11px; font-weight:600; background:transparent; padding:1px 2px; }
QGroupBox { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #121F32,stop:1 #0F1929); border:1px solid #263B58; border-radius:11px; margin-top:0px; padding:31px 10px 10px 10px; font-weight:650; }
QGroupBox::title { subcontrol-origin:padding; left:13px; top:9px; color:#AFC5DF; font-size:12px; font-weight:750; }
QGroupBox#card { background:#101B2B; border:1px solid #263B52; border-radius:9px; padding:0px; }
QGroupBox#card[on="true"] { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #173653,stop:1 #13243A); border:1px solid #31B8FF; }
QGroupBox#keys { background:#0D1727; border:1px solid #294767; border-radius:11px; padding:6px; }
QPushButton { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #1B2B42,stop:1 #142237); color:#EAF3FF; border:1px solid #304965; border-radius:7px; padding:8px 13px; min-height:18px; font-weight:600; }
QPushButton:hover { background:#203B59; border:1px solid #36A9E8; color:white; }
QPushButton:pressed, QPushButton:checked { background:#126BAA; border:1px solid #55C4FF; color:white; }
QPushButton#accent { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #087DC4,stop:1 #1762B5); border:1px solid #42B9F5; color:white; font-weight:750; }
QPushButton#accent:hover { background:#168FD5; }
QPushButton#danger { background:#5A1F31; border:1px solid #B83E58; color:#FFE8ED; font-weight:750; }
QPushButton#danger:hover { background:#7A263E; border-color:#F05A75; }
QPushButton#mute:checked { background:#B83245; border-color:#FF7183; color:white; }
QPushButton#solo:checked { background:#D4A72C; border-color:#F4D36A; color:#15110A; }
QPushButton#step { padding:0px; min-width:28px; min-height:28px; font-size:16px; }
QPushButton:disabled { color:#61738A; background:#111B29; border:1px solid #24354B; }
QComboBox, QSpinBox, QListWidget, QTreeWidget, QLineEdit { background:#0B1422; color:#E7F0FC; border:1px solid #2C425E; border-radius:7px; padding:7px 9px; selection-background-color:#126BAA; selection-color:white; min-height:19px; }
QComboBox:hover, QSpinBox:hover, QListWidget:hover, QTreeWidget:hover, QLineEdit:hover { border-color:#388FC2; }
QComboBox:focus, QSpinBox:focus, QLineEdit:focus { border:1px solid #39B9F4; background:#101D30; }
QComboBox::drop-down { subcontrol-origin:padding; subcontrol-position:top right; width:25px; border-left:1px solid #263B54; border-top-right-radius:7px; border-bottom-right-radius:7px; }
QCheckBox { spacing:8px; padding:4px 2px; color:#C9D8EA; }
QCheckBox::indicator { width:17px; height:17px; border:1px solid #58708C; border-radius:5px; background:#0C1727; }
QCheckBox::indicator:checked { background:#168BD0; border:1px solid #5BC8FF; }
QSlider::groove:horizontal { height:6px; background:#26384F; border-radius:3px; }
QSlider::sub-page:horizontal { background:#168FD0; border-radius:3px; }
QSlider::handle:horizontal { width:17px; margin:-6px 0; border-radius:8px; background:#EAF6FF; border:2px solid #249BD8; }
QSlider::groove:vertical { width:5px; background:#1C2A3D; border-radius:2px; }
QSlider::handle:vertical { height:22px; margin:0 -8px; border-radius:4px; border:1px solid #6B8EAC; background:#DCEAF5; }
QFrame#strip { background:#111D2D; border:1px solid #263B52; border-radius:6px; }
QHeaderView { background:#17263A; border:0; }
QHeaderView::section { background:#17263A; color:#AFC4DC; border:0; border-bottom:1px solid #2B425E; padding:7px 10px; font-weight:700; }
QScrollArea { border:0; background:#090F1A; }
QScrollBar:vertical { background:#0B1422; width:10px; margin:0; }
QScrollBar:horizontal { background:#0B1422; height:10px; margin:0; }
QScrollBar::handle { background:#314B68; border-radius:5px; min-height:28px; min-width:28px; }
QScrollBar::handle:hover { background:#258CC4; }
QScrollBar::add-line,QScrollBar::sub-line { width:0; height:0; }
QScrollBar::add-page,QScrollBar::sub-page { background:none; }
QTabWidget::pane { border:1px solid #293F5B; border-radius:8px; background:#101B2B; top:-1px; }
QTabBar::tab { background:#15243A; color:#9FB5CE; padding:8px 16px; margin-right:3px; border:1px solid #263D58; border-bottom:0; border-top-left-radius:6px; border-top-right-radius:6px; }
QTabBar::tab:selected { background:#1A3855; color:#6BD0FF; border-color:#328EC2; }
QProgressBar { background:#0B1422; border:1px solid #263B52; border-radius:4px; }
QProgressBar::chunk { background:#1696D2; border-radius:3px; }
QStatusBar { background:#0E1929; color:#9FB6D0; border-top:1px solid #29415D; padding:4px 8px; }
QToolTip { background:#14253A; color:#F2F7FF; border:1px solid #3B6688; padding:5px 8px; border-radius:5px; }
"""


ACCENTS = {"Blue": "#2F8FE0", "Gold": "#D9A328", "Emerald": "#1FA87A", "Violet": "#8B5CF6", "Crimson": "#E0475B"}
SIZES = {"Compact": (12, "4px 8px", 100), "Comfortable": (13, "7px 12px", 150), "Large": (15, "11px 14px", 200)}
SECTIONS = (("tracks", "Tracks"), ("instrument", "Instrument"), ("playing", "Playing"), ("learn", "MIDI learn"),
            ("mix", "Mix and effects"), ("keyboard", "Keyboard"), ("devices", "Setup and devices"))
DEFAULT_LAYOUT = {"accent": "Blue", "size": "Comfortable", "swap": False, "keys_top": False, "widths": [],
                  **{key: True for key, _ in SECTIONS}}
PRESETS = {"Pro Studio": {},
           "Live Performance": {"size": "Large", "learn": False, "devices": False},
           "Keyboard Focus": {"tracks": False, "mix": False, "learn": False, "playing": False, "devices": False},
           "Compact": {"size": "Compact", "learn": False}}


def read_layout(path):
    """The saved layout; anything missing or unreadable falls back to the default."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        layout = {k: saved[k] if type(saved.get(k)) is type(v) else v for k, v in DEFAULT_LAYOUT.items()}
    except (OSError, ValueError, AttributeError):
        return dict(DEFAULT_LAYOUT)
    for key, choices in (("accent", ACCENTS), ("size", SIZES)):
        if layout[key] not in choices:
            layout[key] = DEFAULT_LAYOUT[key]
    return layout


def theme():
    """The colours TanghalDeck passed when it started this program."""
    try:
        return json.loads(sys.argv[3])
    except (IndexError, ValueError):
        return None


def style_sheet(layout):
    size, padding, _ = SIZES[layout["size"]]
    active_theme = theme() or {}
    sheet = chords.themed(QSS, active_theme)

    # Keep the instrument window in lockstep with TanghalDeck's active
    # Default / Dark / Light palette.  These are UI surface colours, not
    # the user's optional instrument accent preference.
    if active_theme:
        bg = active_theme.get("BG", "#101820")
        card = active_theme.get("CARD", bg)
        fg = active_theme.get("FG", "#E8EDF5")
        muted = active_theme.get("MUTED", fg)
        border = active_theme.get("BORDER", card)
        btn = active_theme.get("BTN", card)
        accent = active_theme.get("ACCENT", ACCENTS[layout["accent"]])
        on_accent = active_theme.get("ON_ACCENT", "#FFFFFF")
        def blend(a, b, amount):
            ca, cb = QColor(a), QColor(b)
            return QColor(*(round(x + (y-x)*amount) for x,y in zip(ca.getRgb()[:3], cb.getRgb()[:3]))).name()
        # Replace the remaining decorative surfaces/lines left by the premium QSS.
        palette_map = {
            "#090F1A": bg, "#0D1625": card, "#111D2E": card,
            "#121F32": card, "#0F1929": bg, "#101B2B": card,
            "#0D1727": bg, "#0B1422": bg, "#0E1929": card,
            "#111D2D": card, "#17263A": btn, "#15243A": btn,
            "#1B2B42": btn, "#142237": btn, "#1D2B42": border,
            "#243B5A": border, "#263B58": border, "#263B52": border,
            "#294767": border, "#304965": border, "#2C425E": border,
            "#26384F": border, "#314B68": border, "#293F5B": border,
            "#2A3C57": border, "#203B59": btn,
            "#8FA5C1": muted, "#9FB5CE": muted, "#AFC5DF": fg,
            "#C8D5E8": fg, "#E8EEF8": fg, "#EAF3FF": fg,
            "#E7F0FC": fg, "#C9D8EA": fg,
            "#2F8FE0": accent, "#238ED0": accent, "#168FD0": accent,
            "#168BD0": accent, "#126BAA": accent, "#087DC4": accent,
            "#1762B5": accent, "#36A9E8": accent, "#39B9F4": accent,
            "#42B9F5": accent, "#55C4FF": accent, "#65C8FF": accent,
            "#6BD0FF": accent, "#388FC2": accent, "#249BD8": accent,
        }
        for source, target in palette_map.items():
            sheet = sheet.replace(source, target)
        # Header and active cards also derive their gradients from the theme.
        sheet = sheet.replace("#101E34", blend(card, fg, .07)).replace("#10182A", card).replace("#17142D", blend(card, accent, .12))
        sheet = sheet.replace("#173653", blend(card, accent, .22)).replace("#13243A", blend(card, accent, .12))
        sheet = sheet.replace("#172A43", btn)
        sheet = sheet.replace("#EAF6FF", on_accent)
    else:
        accent = ACCENTS[layout["accent"]]
        sheet = sheet.replace("#2F8FE0", accent)

    sheet += combo_arrow.qss((theme() or {}).get("FG", "#E8EEF8"))
    sheet = sheet.replace("font-size:13px", f"font-size:{size}px")
    sheet = sheet.replace("padding:7px 12px", f"padding:{padding}")
    if not active_theme and layout["accent"] == "Gold":
        sheet += "QPushButton:checked,QPushButton#accent,QPushButton:pressed{color:#111111}"
    tick = os.path.join(assets(), "check.png").replace(os.sep, "/")
    sheet += ("QCheckBox::indicator{width:18px;height:18px;border:2px solid #7D8799;border-radius:4px;background:transparent}"
              f"QCheckBox::indicator:checked{{border-color:{accent};background:{accent};image:url({tick})}}"
              "QPushButton:disabled{color:#6B7280;background:transparent;border:1px solid #3A3F4A}")
    on_accent = active_theme.get("ON_ACCENT", "#111111" if layout["accent"] == "Gold" else "#FFFFFF")
    sheet += f"QTabBar::tab:selected{{background:{accent};color:{on_accent};border-color:{accent}}}"
    return sheet


class AutoGrid(QWidget):
    """Puts its widgets in as many columns as fit, and re-flows them when resized."""

    def __init__(self, widgets, cell, most=8):
        super().__init__()
        self.setStyleSheet("AutoGrid{background:transparent}")
        self.items, self.cell, self.most, self.columns = list(widgets), cell, most, 0
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.arrange(min(most, len(self.items)))

    def arrange(self, columns):
        if columns == self.columns:
            return
        while self.grid.count():
            self.grid.takeAt(0)
        for n in range(max(columns, self.columns)):
            self.grid.setColumnStretch(n, 1 if n < columns else 0)
        for n, widget in enumerate(self.items):
            self.grid.addWidget(widget, n // columns, n % columns)
        self.columns = columns
        self.grid.activate()                # never let a panel squeeze the rows flat
        self.setMinimumHeight(self.grid.sizeHint().height())
        self.updateGeometry()

    def resizeEvent(self, e):
        gap = max(0, self.grid.horizontalSpacing())
        cell = max([self.cell, *(w.minimumSizeHint().width() for w in self.items)])
        self.arrange(max(1, min(self.most, len(self.items), (self.width() + gap) // (cell + gap))))

    def event(self, e):              # a new control size or font changes the height the rows need
        done = super().event(e)
        if e.type() == QEvent.LayoutRequest:
            height = self.grid.sizeHint().height()
            if height != self.minimumHeight():
                self.setMinimumHeight(height)
        return done

    def minimumSizeHint(self):       # narrow enough for one column
        width = max((w.minimumSizeHint().width() for w in self.items), default=0)
        return QSize(width, self.grid.minimumSize().height())


def field(title, widget):
    box = QWidget()
    box.setStyleSheet("QWidget#fieldbox{background:transparent}")
    box.setObjectName("fieldbox")
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    layout.addWidget(QLabel(title, objectName="field"))
    layout.addWidget(widget)
    return box


def group(*widgets):
    box = QWidget()
    box.setObjectName("fieldbox")
    box.setStyleSheet("QWidget#fieldbox{background:transparent}")
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch()
    return box


def fix_plugin_window(name, closed, user32=None):
    """The plugin window ("Pedalboard") opens in the screen corner with its title bar out of reach and
    no maximize button. Wait for it, then give it the buttons and centre it. Windows only."""
    if user32 is None:
        if os.name != "nt":
            return
        user32 = ctypes.WinDLL("user32")
    from ctypes import wintypes
    callback = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.HANDLE]
    found = []

    def look(hwnd, _):
        owner, title = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
        user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
        user32.GetWindowTextW(wintypes.HWND(hwnd), title, 64)
        if owner.value == os.getpid() and title.value == "Pedalboard" and user32.IsWindowVisible(wintypes.HWND(hwnd)):
            found.append(hwnd)
            return False
        return True
    look = callback(look)
    while not found:                    # a big plugin can take a while to draw
        if closed.wait(0.1):
            return
        user32.EnumWindows(look, 0)
    time.sleep(0.2)
    hwnd = wintypes.HWND(found[0])
    rect = lambda: wintypes.RECT()
    inside = rect()
    user32.GetClientRect(hwnd, ctypes.byref(inside))
    # system menu, thick (resizable) frame, minimize and maximize buttons
    style = user32.GetWindowLongW(hwnd, -16) | 0x00080000 | 0x00040000 | 0x00020000 | 0x00010000
    user32.SetWindowLongW(hwnd, -16, style)
    flags = 0x0004 | 0x0020             # keep the stacking order, redraw the frame
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, flags | 0x0001 | 0x0002)
    outer, now, work = rect(), rect(), rect()
    user32.GetWindowRect(hwnd, ctypes.byref(outer))
    user32.GetClientRect(hwnd, ctypes.byref(now))
    width = outer.right - outer.left + inside.right - now.right        # the new frame must not crop the plugin
    height = outer.bottom - outer.top + inside.bottom - now.bottom
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0)     # the screen without the taskbar
    x = work.left + max(0, (work.right - work.left - width) // 2)
    y = work.top + max(0, (work.bottom - work.top - height) // 2)
    user32.SetWindowPos(hwnd, None, x, y, width, height, flags)
    user32.SetWindowTextW(hwnd, f"{name} - Plugin window")
    icon = user32.LoadImageW(None, os.path.join(assets(), "icon.ico"), 1, 0, 0, 0x0010 | 0x0040)
    if icon:
        for size in (0, 1):             # title bar and taskbar
            user32.SendMessageW(hwnd, 0x0080, size, icon)


class Meter(QWidget):
    """Same look as the Live mixer: two LED bars with a dB scale. Click resets the peak."""

    def __init__(self):
        super().__init__()
        self.level = self.peak = self.hold = -60.0
        self.setFixedWidth(44)
        self.setMinimumHeight(64)

    def set_level(self, value):
        self.level = max(-60.0, 20 * math.log10(value)) if value > 0 else -60.0
        self.peak = max(self.level, self.peak - 0.6)
        self.hold = max(self.hold, self.level)
        self.update()

    def mousePressEvent(self, _):
        self.hold = -60.0

    def paintEvent(self, _):
        p = QPainter(self)
        top, height = 16, self.height() - 22
        y = lambda db: top + height * -max(-60, min(0, db)) / 60
        count = max(10, int(height // 5))
        step = 60 / count
        for x in (2, 11):
            p.fillRect(QRectF(x - 1, top - 1, 9, height + 2), QColor("#050607"))
            for i in range(count):
                low = -60 + i * step
                lit = QColor("#ff4052" if low >= -9 else "#f2c230" if low >= -20 else "#3fd14f")
                on = self.level > low or (self.peak > -60 and low <= self.peak < low + step)
                p.fillRect(QRectF(x, y(low + step) + 0.5, 7, max(1.0, height / count - 1.5)),
                           lit if on else lit.darker(430))
        p.setFont(QFont("Segoe UI", 7))
        p.setPen(QColor("#ff4052" if self.hold >= -0.1 else "#8b93a1"))
        p.drawText(QPointF(2, 10), f"{self.hold:.1f}" if self.hold > -60 else "-inf")
        p.setPen(QColor("#8b93a1"))
        for db in range(0, -61, -6 if height >= 110 else -12 if height >= 60 else -30):
            p.drawText(QPointF(23, y(db) + 3), str(db))


class Keys(QWidget):
    """Four octaves, playable with mouse or touch."""

    def __init__(self, app):
        super().__init__()
        self.app, self.lit, self.cue, self.bar = app, set(), set(), None
        self.setMinimumSize(240, 80)
        self.accent = ACCENTS["Blue"]

    def rects(self):
        white, x, blacks, out = self.width() / 29, 0.0, [], []
        for step in range(49):
            if step % 12 in vi.BLACK:
                blacks.append((step, x - white * .3, white * .6, self.height() * .62, True))
            else:
                out.append((step, x, white, self.height(), False))
                x += white
        return out + blacks

    def paintEvent(self, _):
        chords.paint(self)

    def mousePressEvent(self, e):
        for step, x, w, h, _ in reversed(self.rects()):
            if x <= e.position().x() < x + w and e.position().y() < h:
                note = step + chords.LOW
                if self.bar.mode.isChecked():
                    return self.bar.strike("mouse", note % 12, bool(e.modifiers() & Qt.ShiftModifier))
                return self.app.press("mouse", note)

    def mouseReleaseEvent(self, e):
        self.app.release("mouse")
        self.bar.release("mouse")


class NoWheelOnDropdowns(QObject):
    """The mouse wheel scrolls the page, never changes what a closed dropdown has picked."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel and isinstance(obj, QComboBox):
            event.ignore()          # not accepted, so Qt hands it on to the scroll area behind
            return True
        return False


class Window(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.no_wheel = NoWheelOnDropdowns(self)
        QApplication.instance().installEventFilter(self.no_wheel)
        self.app, self.sync = app, []
        self.setWindowTitle("Virtual Instruments")
        app.ask, app.fail, app.edit = self.ask, self.fail, self.edit
        app.on_show = self.come_forward
        app.open_library = lambda: instrument_dialogs.library(self)
        app.open_manager = lambda: instrument_dialogs.manager(self)
        load = app.load

        def slow_load(*args, **kwargs):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            self.statusBar().showMessage("Loading plugin, please wait…")
            QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
            try:
                return load(*args, **kwargs)
            finally:
                QApplication.restoreOverrideCursor()
                self.statusBar().clearMessage()
        app.load = slow_load
        self.layout_file = app.file.with_name("instrument_layout.json")
        self.prefs = read_layout(self.layout_file)
        self.setMinimumSize(420, 420)
        whole = QWidget(objectName="root")
        column = QVBoxLayout(whole)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.setCentralWidget(whole)
        column.addWidget(self.header())
        root = QWidget(objectName="root")
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(root)
        column.addWidget(self.scroll, 1)
        self.column = column
        self.board = QGridLayout(root)
        self.split = QSplitter(Qt.Horizontal)      # drag the gaps between panels, like Live and Camera
        self.split.setChildrenCollapsible(False)
        self.split.setOpaqueResize(True)
        self.split.setHandleWidth(8)
        self.split.splitterMoved.connect(self.keep_widths)
        self.sections, self.boxes = {}, {}
        for key, title in (("tracks", "TRACKS"), ("workstation", "INSTRUMENT WORKSTATION"), ("mix", "MIX AND EFFECTS"),
                           ("keyboard", ""), ("devices", "LIVE, SETUPS AND DEVICES")):
            self.boxes[key] = QGroupBox(title)
        self.boxes["keyboard"].setObjectName("keys")
        self.tracks(QVBoxLayout(self.boxes["tracks"]))
        self.center(QVBoxLayout(self.boxes["workstation"]))
        self.mix(QVBoxLayout(self.boxes["mix"]))
        self.keyboard(QVBoxLayout(self.boxes["keyboard"]))
        self.bottom(QVBoxLayout(self.boxes["devices"]))
        self.menus()
        self.message, self.latency = QLabel(), QLabel()
        self.message.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.statusBar().addWidget(self.message, 1)
        self.statusBar().addPermanentWidget(self.latency)
        self.mode = None
        self.apply_layout()

    def header(self):
        a = self.app
        bar = QFrame(objectName="header")
        line = QHBoxLayout(bar)
        logo = QLabel()
        logo.setStyleSheet("background:transparent")
        picture = QPixmap(os.path.join(assets(), "logo.png"))
        if not picture.isNull():
            logo.setPixmap(picture.scaled(34, 34, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        line.addWidget(logo)
        self.brand = QLabel("TanghalDeck  ·  Virtual Instruments", objectName="brand")
        line.addWidget(self.brand)
        line.addStretch()
        self.stop = self.button("STOP ALL", self.stop_all, "danger")
        self.mute = self.button("EMERGENCY MUTE", a.mute_all, "danger")
        self.customize = self.button("⚙ Customize Layout", self.customize_layout, "accent")
        for widget in (self.stop, self.mute, self.customize):
            line.addWidget(widget)
        return bar

    # layout
    def apply_layout(self):
        prefs = self.prefs
        QApplication.instance().setStyleSheet(style_sheet(prefs))
        self.keys.accent = ACCENTS[prefs["accent"]]
        self.fit_keys()
        for key, box in self.sections.items():
            box.setVisible(prefs[key])
        keys = self.boxes["keyboard"]
        self.column.removeWidget(keys)
        self.column.insertWidget(1 if prefs["keys_top"] else 2, keys)      # 0 is the header
        keys.setVisible(prefs["keyboard"])
        self.mode = None
        self.arrange()

    def fit_keys(self):     # a short window gives the keyboard less room
        self.keys.setFixedHeight(max(80, min(SIZES[self.prefs["size"]][2], self.height() // 5)))

    def arrange(self):
        """Three columns when wide, two when medium, one when narrow. Hidden panels leave no gap."""
        width = self.width()
        mode = 3 if width >= 1180 else 2 if width >= 760 else 1
        self.brand.setVisible(width >= 860)
        self.mute.setProperty("short", width < 620)
        self.customize.setText("⚙ Customize Layout" if width >= 620 else "⚙")
        self.customize.setToolTip("Customize Layout")
        if mode == self.mode:
            return
        self.mode = mode
        prefs, board = self.prefs, self.board
        while board.count():
            board.takeAt(0)
        for n in range(3):
            board.setColumnStretch(n, 0)
            board.setColumnMinimumWidth(n, 0)
        for n in range(8):
            board.setRowStretch(n, 0)
        panels = {k: v for k, v in self.boxes.items() if k != "keyboard"}
        for box in panels.values():
            box.hide()
            box.setMinimumWidth(0)
            box.setMaximumWidth(16777215)
        shown = {"tracks": prefs["tracks"], "mix": prefs["mix"],
                 "devices": prefs["devices"],
                 "workstation": prefs["instrument"] or prefs["playing"] or prefs["learn"]}
        left, right = ("mix", "tracks") if prefs["swap"] else ("tracks", "mix")
        top = [k for k in (left, "workstation", right) if shown[k]]
        below = []
        if mode == 1:
            top, below = [], top
        elif mode == 2 and len(top) == 3:
            top.remove("mix")
            below = ["mix"]
        row = 0
        self.split.setVisible(bool(top))
        if top:
            extra = 40 if prefs["size"] == "Large" else 0
            sizes = []
            for n, key in enumerate(top):
                box = self.boxes[key]
                self.split.insertWidget(n, box)
                box.setMinimumWidth(0 if key == "workstation" else 200)
                self.split.setStretchFactor(n, 1 if key == "workstation" or "workstation" not in top else 0)
                box.show()
                sizes.append({"tracks": 250, "mix": 280}.get(key, self.width() - 530) + extra)
            board.addWidget(self.split, row, 0, 1, 3)
            saved = prefs["widths"]
            if len(saved) == len(top) and all(type(v) is int and v > 0 for v in saved):
                sizes = saved
            self.split.setSizes(sizes)
            board.setColumnStretch(0, 1)
            row += 1
        for key in below + ["devices"]:
            if shown[key]:
                board.addWidget(self.boxes[key], row, 0, 1, 3)
                row += 1
        board.setRowStretch(row, 1)
        for key, box in panels.items():
            box.setVisible(shown[key])

    def keep_widths(self, *_):
        self.prefs["widths"] = [w for w in self.split.sizes() if w > 0]
        try:
            self.layout_file.write_text(json.dumps(self.prefs), encoding="utf-8")
        except OSError:
            pass

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "mode", None) is not None:
            self.fit_keys()
            self.arrange()

    def change_layout(self, **changes):
        self.prefs.update(changes)
        self.apply_layout()
        try:
            self.layout_file.parent.mkdir(parents=True, exist_ok=True)
            self.layout_file.write_text(json.dumps(self.prefs), encoding="utf-8")
        except OSError as exc:
            self.app.status.set(f"Layout not saved: {exc}")

    def customize_layout(self):
        if getattr(self, "customizer", None):
            self.customizer.close()
        dialog = self.customizer = QDialog(self)
        dialog.setWindowTitle("Customize Layout")
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        inside = QWidget(objectName="root")
        page = QVBoxLayout(inside)
        loading = [False]
        checks, combos = {}, {}

        def show():
            loading[0] = True
            for key, check in checks.items():
                check.setChecked(self.prefs[key])
            for key, combo in combos.items():
                combo.setCurrentText(self.prefs[key])
            loading[0] = False

        def change(**changes):
            if not loading[0]:
                self.change_layout(**changes)

        def preset(name):
            self.change_layout(**{**DEFAULT_LAYOUT, "accent": self.prefs["accent"], **PRESETS[name]})
            show()
        page.addWidget(QLabel("PRESETS", objectName="field"))
        buttons = []
        for name in PRESETS:
            button = QPushButton(name)
            button.clicked.connect(lambda _=False, n=name: preset(n))
            buttons.append(button)
        page.addWidget(AutoGrid(buttons, 150, 2))

        def check(key, title):
            box = checks[key] = QCheckBox(title)
            box.toggled.connect(lambda on, k=key: change(**{k: on}))
            return box
        page.addWidget(QLabel("SHOW PANELS", objectName="field"))
        page.addWidget(AutoGrid([check(k, t) for k, t in SECTIONS], 150, 2))
        page.addWidget(QLabel("ARRANGEMENT", objectName="field"))
        page.addWidget(check("swap", "Swap Tracks and Mix sides"))
        page.addWidget(check("keys_top", "Keyboard on top"))
        for key, title, choices in (("size", "Control size", SIZES), ("accent", "Accent color", ACCENTS)):
            combo = combos[key] = QComboBox()
            combo.addItems(list(choices))
            combo.currentTextChanged.connect(lambda value, k=key: change(**{k: value}))
            page.addWidget(field(title, combo))
        line = QHBoxLayout()
        page.addLayout(line)
        reset, done = QPushButton("Reset to default"), QPushButton("Done", objectName="accent")
        reset.clicked.connect(lambda _=False: (self.change_layout(**DEFAULT_LAYOUT), show()))
        done.clicked.connect(lambda _=False: dialog.close())
        line.addWidget(reset)
        line.addStretch()
        line.addWidget(done)
        show()
        scroll.setWidget(inside)
        inside.ensurePolished()
        screen = self.screen().availableGeometry()
        dialog.resize(440, min(inside.sizeHint().height() + 20, screen.height() - 80))
        dialog.show()

    # small builders
    def panel(self, parent, title, stretch=0):
        box = QGroupBox(title)
        parent.addWidget(box, stretch)
        return QVBoxLayout(box)

    def row(self, layout, *widgets):
        line = QHBoxLayout()
        layout.addLayout(line)
        for widget in widgets:
            line.addWidget(widget)
        line.addStretch()
        return line

    def needs(self, ready, why, *buttons):
        def pull():
            ok = bool(ready())
            for b in buttons:
                if b.isEnabled() != ok:
                    b.setEnabled(ok)
                    b.setToolTip("" if ok else why)
        self.sync.append(pull)

    def button(self, text, action, name=""):
        b = QPushButton(text, objectName=name)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(lambda _=False: self.act(action))
        return b

    def act(self, action):
        try:
            action()
            for w in self.app.winfo_children():
                if isinstance(w, tk.Toplevel) and w.winfo_exists():
                    w.deiconify()
                    w.lift()
                    w.attributes("-topmost", True)
                    w.focus_force()
        except Exception as exc:
            self.fail(f"That did not work: {exc}")

    def ask(self, kind, ext, save=False):
        pattern = f"{kind} (*{ext})"
        if save:
            path = QFileDialog.getSaveFileName(self, "Save", "", pattern)[0]
            return path + ext if path and not path.lower().endswith(ext) else path
        if ext != ".vst3":
            return QFileDialog.getOpenFileName(self, "Open", "", pattern)[0]
        start = "C:/Program Files/Common Files/VST3"
        box = QMessageBox(QMessageBox.Question, "Add VST3", "Is the plugin a single file or a folder?", parent=self)
        file = box.addButton(".vst3 file", QMessageBox.AcceptRole)
        folder = box.addButton(".vst3 folder", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() == file:
            return QFileDialog.getOpenFileName(self, "Choose plugin", start, pattern)[0]
        if box.clickedButton() != folder:
            return ""
        path = QFileDialog.getExistingDirectory(self, "Choose the .vst3 folder", start)
        if path and not path.lower().endswith(".vst3"):
            self.fail("Choose a folder ending in .vst3.")
            return ""
        return path

    def fail(self, text):
        self.app.status.set(text)
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(self, "Virtual Instruments", text)

    def edit(self, plugin):
        if not plugin:
            return self.fail("Load an instrument or effect first.")
        if QMessageBox.question(self, "Plugin window", "This window pauses until you close the plugin window. "
                                "Do not open it during a live show. Continue?") != QMessageBox.Yes:
            return
        closed = threading.Event()
        threading.Thread(target=fix_plugin_window, daemon=True,
                         args=(getattr(plugin, "name", "Plugin"), closed)).start()
        try:
            plugin.show_editor()
        except Exception as exc:
            self.fail(f"Plugin window failed: {exc}")
        finally:
            closed.set()
        self.app.save()

    def stop_all(self):
        self.keys.bar.halt()
        a = self.app
        for source in list(a.held):
            a.release(source)
        a.rack.panic()
        a.status.set("All notes stopped.")

    def grid(self, layout, columns, *widgets):
        grid = QGridLayout()
        layout.addLayout(grid)
        for n, widget in enumerate(widgets):
            grid.addWidget(widget, n // columns, n % columns)
        return grid

    def toggle(self, text, get, put):
        b = QPushButton(text)
        b.setCheckable(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(put)
        self.sync.append(lambda: b.setChecked(bool(get())))
        return b

    def number(self, widget, get, put):
        widget.valueChanged.connect(put)

        def pull():
            widget.blockSignals(True)
            widget.setValue(int(get()))
            widget.blockSignals(False)
        self.sync.append(pull)
        return widget

    def slider(self, var, low, high, direction=Qt.Horizontal):
        s = QSlider(direction)
        s.setRange(low, high)
        return self.number(s, var.get, var.set)

    def combo(self, box, after=lambda: None, editable=False, hint=""):
        """Mirror a Tk combobox."""
        c = QComboBox()
        c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)   # long device names may not widen the window
        c.setMinimumContentsLength(6)
        c.setEditable(editable)
        c.setMinimumWidth(90)

        def pull():
            if c.view().isVisible() or c.hasFocus() and editable:
                return
            items = [str(v) for v in box.tk.splitlist(box.cget("values"))]
            if items != [c.itemText(i) for i in range(c.count())]:
                c.clear()
                c.addItems(items)
            if editable:
                c.setEditText(box.get())
            else:
                index = c.findText(box.get())
                c.setPlaceholderText(box.get() or hint)
                c.setCurrentIndex(index)

        def pick(_):
            box.set(c.currentText())
            after()
        c.activated.connect(pick)
        if editable:
            c.editTextChanged.connect(box.set)
        self.sync.append(pull)
        return c

    def meter(self, level):
        bar = Meter()
        self.sync.append(lambda: bar.set_level(level() if self.app.stream else 0))
        return bar

    # panels
    def strip(self, i):
        """M, S, On, shared by track cards and mixer."""
        a = self.app
        engine = a.rack.tracks[i].engine

        def on(value):
            engine.on = value
            a.on[i].set(value)
        tracks = a.rack.tracks

        def solo_now():
            return all(bool(t.engine.on) == (n == i) for n, t in enumerate(tracks))

        def solo(_):
            if not solo_now():
                return a.solo(i)
            for n, t in enumerate(tracks):      # second click: every track plays again
                t.engine.on = True
                a.on[n].set(True)
        def mute_track(value):
            if a.rack.muted:
                a.status.set("Emergency mute is on. Click it again to restore the sound.")
            else:
                engine.muted = value
        mute = self.toggle("M", lambda: a.rack.muted or engine.muted, mute_track)
        only = self.toggle("S", solo_now, solo)
        mute.setObjectName("mute")
        only.setObjectName("solo")
        line = QHBoxLayout()
        for w in (mute, only, self.toggle("On", lambda: engine.on, on)):
            w.setStyleSheet("padding:4px 7px")
            line.addWidget(w)
        return line

    def tracks(self, layout):
        self.track_layout = layout
        self.track_cards = []
        self.track_pulls = []
        self.track_grid = None
        self.add_track_button = self.button("+ Add Track", self.add_track, "accent")
        layout.addWidget(self.add_track_button)
        self.rebuild_tracks()
        self.sync.append(self.pull_tracks)
        layout.addStretch()

    def pull_tracks(self):
        for pull in self.track_pulls:
            pull()

    def make_track_card(self, i, track):
        a = self.app
        card = QGroupBox(objectName="card")
        outer = QHBoxLayout(card)
        outer.setContentsMargins(8, 6, 8, 6)
        box = QVBoxLayout()
        outer.addLayout(box, 1)
        name = self.button("", lambda i=i: a.select(i))
        name.setStyleSheet("background:transparent;border:0;text-align:left;padding:0")
        box.addWidget(name)
        box.addLayout(self.strip(i))
        outer.addWidget(self.meter(lambda t=track: t.peak))

        def pull(i=i, t=track, card=card, name=name):
            name.setText(f"Track {i + 1} (F{i + 1})\n{vi.Path(t.path).stem[:18] if t.path else 'Empty'}")
            selected = i == a.index
            if card.property("on") != selected:
                card.setProperty("on", selected)
                card.style().unpolish(card)
                card.style().polish(card)
        self.track_pulls.append(pull)
        card.setContextMenuPolicy(Qt.CustomContextMenu)
        card.customContextMenuRequested.connect(
            lambda pos, i=i, card=card: self.track_menu(i, card.mapToGlobal(pos)))
        return card

    def track_menu(self, i, position):
        menu = QMenu(self)
        delete = menu.addAction("Delete")
        delete.setEnabled(len(self.app.rack.tracks) > 1)
        if menu.exec(position) == delete:
            self.delete_track(i)

    def delete_track(self, i):
        a = self.app
        path = a.rack.tracks[i].path
        name = f"Track {i + 1}" + (f" ({vi.Path(path).stem})" if path else "")
        if QMessageBox.question(self, "Delete track", f"Delete {name}?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            if a.delete_track(i):
                self.rebuild_tracks()
                a.status.set(f"{name} deleted.")
        except Exception as exc:
            self.fail(f"Could not delete track: {exc}")

    def rebuild_tracks(self):
        self.track_pulls = []
        for card in self.track_cards:
            card.setParent(None)
            card.deleteLater()
        # Each card's refresh callbacks are kept with the cards, so they are dropped together.
        start = len(self.sync)
        self.track_cards = [self.make_track_card(i, track)
                            for i, track in enumerate(self.app.rack.tracks)]
        self.track_pulls += self.sync[start:]
        del self.sync[start:]
        if getattr(self, "desk", None):      # the mixer is rebuilt next time, with the new track
            self.desk_pulls = []
            self.desk.close()
            self.desk.deleteLater()
            self.desk = None
        if self.track_grid is not None:
            self.track_layout.removeWidget(self.track_grid)
            self.track_grid.setParent(None)
            self.track_grid.deleteLater()
        self.track_grid = AutoGrid(self.track_cards, 200, 5)
        self.track_layout.insertWidget(1, self.track_grid)
        self.add_track_button.setEnabled(len(self.app.rack.tracks) < 16)
        self.add_track_button.setToolTip("Add an instrument track (maximum 16)" if len(self.app.rack.tracks) < 16
                                         else "Maximum of 16 tracks reached")

    def add_track(self):
        a = self.app
        if len(a.rack.tracks) >= 16:
            return self.fail("Maximum of 16 instrument tracks reached.")
        try:
            a.rack.add_track()
            a.on.append(tk.BooleanVar(value=True))
            a.select(len(a.rack.tracks) - 1)
            self.rebuild_tracks()
            a.save()
            a.status.set(f"Track {len(a.rack.tracks)} added.")
        except Exception as exc:
            self.fail(f"Could not add track: {exc}")

    def center(self, layout):
        a = self.app

        def section(key, title):
            box = self.sections[key] = QGroupBox(title)
            layout.addWidget(box)
            return QVBoxLayout(box)
        sound = section("instrument", "Instrument")
        sound.addWidget(AutoGrid([field("Sound", self.combo(a.choice, a.load_selected, hint="Pumili ng instrument…"))], 200, 1))
        sound.addWidget(AutoGrid([field("Show", self.combo(a.view, a.list_instruments)),
                                  field("Category", self.combo(a.category, lambda: a.mark_plugin(category=a.category.get()), hint="Wala pa"))],
                                 150, 2))
        load, star = self.button("Load", a.load_selected, "accent"), self.button("★ Favorite", a.star)
        window = self.button("Plugin window", lambda: a.edit(a.engine.plugin))
        before, after = self.button("◀ Previous", lambda: a.step_sound(-1)), self.button("Next ▶", lambda: a.step_sound(1))
        opened, saved = self.button("Load preset…", a.load_preset), self.button("Save preset…", a.save_preset)
        sound.addWidget(AutoGrid([
            load, self.button("Browse…", a.browse), star, window, before, after, opened, saved,
            self.button("Preset library…", a.open_library), self.button("Plugin manager…", a.open_manager),
            self.button("Mixer…", self.mixer)], 150, 4))
        self.needs(lambda: a.choice.current() >= 0, "Pumili muna ng instrument sa Sound.", load)
        self.needs(lambda: a.choice.current() >= 0 or a.path, "Pumili muna ng instrument.", star)
        self.needs(lambda: a.engine.plugin, "Mag-load muna ng instrument.", window, opened, saved)
        self.needs(lambda: a.library.items, "Wala pang saved sound. Magdagdag sa Preset library.", before, after)
        play = section("playing", "Playing")
        play.addWidget(AutoGrid([
            self.button("▶ Solo this track", lambda: a.solo(a.index)), self.button("✕ Clear track", a.clear),
            self.toggle("Bypass", a.bypass.get, lambda v: (a.bypass.set(v), setattr(a.engine, "bypass", v))),
            self.toggle("Sustain", a.sustain.get, lambda v: (a.sustain.set(v), a.engine.send(0xB0, 64, 127 * v)))],
            150, 4))
        learn = section("learn", "MIDI learn")
        action = self.combo(a.action)       # on its own row so the longest name is never cut off
        action.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        learn.addWidget(action)
        learn.addWidget(AutoGrid([self.button("MIDI Learn", a.start_learn),
                                  self.button("Clear learned", a.learn.clear)], 160, 2))
        layout.addStretch()

    def keyboard(self, layout):
        a = self.app
        keys = QHBoxLayout()
        layout.addLayout(keys)
        for kind, high, value in (("PITCH", 127, 64), ("MOD", 127, 0)):
            wheel = QSlider(Qt.Vertical)
            wheel.setRange(0, high)
            wheel.setValue(value)
            wheel.setToolTip(kind)
            wheel.setMinimumHeight(60)
            if kind == "PITCH":
                wheel.valueChanged.connect(lambda v: a.engine.send(0xE0, 0, v))
                wheel.sliderReleased.connect(lambda w=wheel: w.setValue(64))
            else:
                wheel.valueChanged.connect(lambda v: a.engine.send(0xB0, 1, v))
            keys.addWidget(wheel)
        self.keys = Keys(a)
        keys.addWidget(self.keys, 1)
        self.keys.bar = chords.Bar(self)
        layout.addWidget(self.keys.bar)

    def stepper(self, var, low, high):
        box = QWidget()
        box.setObjectName("fieldbox")
        box.setStyleSheet("QWidget#fieldbox{background:transparent}")
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        spin.setAlignment(Qt.AlignCenter)
        self.number(spin, var.get, var.set)
        for text, step in (("−", -1), (None, 0), ("+", 1)):
            if text is None:
                line.addWidget(spin, 1)
                continue
            button = QPushButton(text, objectName="step")
            button.setFocusPolicy(Qt.NoFocus)
            button.setAutoRepeat(True)
            button.clicked.connect(lambda _=False, n=step: spin.setValue(spin.value() + n))
            line.addWidget(button)
        return box

    def mix(self, layout):
        a = self.app
        change = [self.button("Edit effect", a.edit_effect), self.button("Remove effect", a.remove_effect),
                  self.button("Bypass effect", a.bypass_effect)]
        effects = group(self.combo(a.effect_list, hint="No effects"),
                        AutoGrid([self.button("Add effect…", a.add_effect), *change], 115, 2))
        self.needs(lambda: a.fx, "Magdagdag muna ng effect.", *change)
        settings = group(*[field(key.title(), self.stepper(a.vars[key], low, high)) for key, low, high in
                           (("octave", 1, 7), ("velocity", 1, 127), ("channel", 0, 16), ("transpose", -24, 24))],
                         QLabel("Channel 0 = all", objectName="field"))
        level = QWidget()
        level.setObjectName("fieldbox")
        level.setStyleSheet("QWidget#fieldbox{background:transparent}")
        column = QVBoxLayout(level)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(QLabel("Volume and level", objectName="field"))
        fader = self.slider(a.vars["volume"], 0, 200, Qt.Vertical)
        fader.setToolTip("100 = normal, up to 200 = boost")
        fader.setMinimumHeight(160)
        self.row(column, fader, self.meter(lambda: a.track.peak))
        column.addWidget(field("Pan", self.slider(a.vars["pan"], -100, 100)))
        layout.addWidget(AutoGrid([effects, settings, level], 240, 3))
        layout.addStretch()

    def bottom(self, layout):
        a = self.app
        restart = lambda: (a.start_audio(), a.save())
        cpu = QLabel()
        self.sync.append(lambda: (cpu.setText(a.meter.get()), self.mute.setText(
            "MUTE" if self.mute.property("short") and a.emergency.cget("text") == "EMERGENCY MUTE"
            else a.emergency.cget("text"))))
        layout.addWidget(AutoGrid([field("Master volume", self.slider(a.vars["master"], 0, 100)), cpu], 260, 2))
        tabs = QTabWidget()
        layout.addWidget(tabs)

        def tab(title):
            page = QWidget()
            tabs.addTab(page, title)
            return QVBoxLayout(page)
        tab("Setup").addWidget(AutoGrid([
            self.combo(a.setup, editable=True), self.button("Load", a.load_setup), self.button("Save", a.save_setup),
            self.button("Open on startup", lambda: a.start_with(a.setup.get())),
            self.button("No startup", lambda: a.start_with(""))], 150, 5))
        tab("Audio").addWidget(AutoGrid([
            field("Output", self.combo(a.output, restart)), field("Buffer", self.combo(a.block, restart)),
            field("Sample rate", self.combo(a.rate, restart)),
            self.toggle("Through Live Studio only", a.vars["studio"].get, lambda v: a.vars["studio"].set(int(v)))],
            190, 4))
        ports = QListWidget()
        ports.setSelectionMode(QAbstractItemView.MultiSelection)
        ports.setFixedHeight(80)

        def connect():
            a.ports.selection_clear(0, "end")
            for item in ports.selectedItems():
                a.ports.selection_set(ports.row(item))
            a.connect()
        page = tab("MIDI devices")
        page.addWidget(ports)
        page.addWidget(self.button("Connect selected", connect))

        def pull():
            names = list(a.ports.get(0, "end"))
            if names != [ports.item(i).text() for i in range(ports.count())]:
                ports.clear()
                ports.addItems(names)
                for i in a.ports.curselection():
                    ports.item(i).setSelected(True)
        self.sync.append(pull)

    def menus(self):
        a = self.app
        for title, items in (("Tracks", [("Clear track", a.clear)]),
                             ("Instrument", [("Browse…", a.browse), ("Preset library…", a.open_library), ("Plugin manager…", a.open_manager)]),
                             ("View", [("Customize Layout…", self.customize_layout), ("Mixer…", self.mixer), ("Maximize", self.showMaximized)]),
                             ("Settings", [("MIDI Learn", a.start_learn), ("Restart audio", a.start_audio)]),
                             ("Help", [("Keyboard shortcuts", lambda: QMessageBox.information(
                                 self, "Shortcuts", "F1 to F5: play only that track\nPage Up / Down: saved sounds"))])):
            menu = self.menuBar().addMenu(title)
            for text, action in items:
                menu.addAction(text).triggered.connect(lambda _=False, f=action: f())

    def mixer(self):
        if getattr(self, "desk", None):
            self.desk.show()
            return self.desk.raise_()
        a = self.app
        start = len(self.sync)
        self.desk = QDialog(self)
        self.desk.setWindowTitle("Mixer")
        frame = QVBoxLayout(self.desk)
        frame.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        frame.addWidget(scroll)
        inside = QWidget(objectName="root")
        line = QHBoxLayout(inside)
        for i, track in enumerate(a.rack.tracks):
            strip = QFrame(objectName="strip")
            strip.setFixedWidth(124)
            line.addWidget(strip)
            layout = QVBoxLayout(strip)
            title = QLabel(f"TRACK {i + 1}", alignment=Qt.AlignCenter)
            title.setStyleSheet("background:#2F8FE0;font-weight:700;padding:3px")
            layout.addWidget(title)
            readout = QLabel(alignment=Qt.AlignCenter)
            layout.addWidget(readout)

            def put(key, value, i=i, t=track):
                if i == a.index:
                    a.vars[key].set(value)
                else:
                    t.settings[key] = value
                    t.apply()
            fader, pan = QSlider(Qt.Vertical), QSlider(Qt.Horizontal)
            fader.setRange(0, 200)
            fader.setMinimumHeight(200)
            pan.setRange(-100, 100)
            self.number(fader, lambda t=track: t.settings["volume"], lambda v, p=put: p("volume", v))
            self.number(pan, lambda t=track: t.settings["pan"], lambda v, p=put: p("pan", v))
            self.sync.append(lambda r=readout, t=track: r.setText(f"{int(t.settings['volume'])}%"))
            middle = QHBoxLayout()
            layout.addLayout(middle, 1)
            middle.addWidget(fader)
            middle.addWidget(self.meter(lambda t=track: t.peak))
            layout.addWidget(pan)
            layout.addLayout(self.strip(i))
            for attr, first, values in (("midi", "All MIDI", a.known_ports), ("out", "Main output", list(a.outputs))):
                box = QComboBox()
                box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                box.setMinimumContentsLength(8)
                box.addItems([first, *values])
                box.setCurrentText(getattr(track, attr) or first)
                box.setToolTip(box.currentText())

                def route(n, b=box, t=track, attr=attr):
                    setattr(t, attr, b.currentText() if n else "")
                    b.setToolTip(b.currentText())
                    a.connect(remember=False) if attr == "midi" else a.start_audio()
                    a.save()
                box.activated.connect(route)
                layout.addWidget(box)
        self.desk_pulls = self.sync[start:]
        del self.sync[start:]
        scroll.setWidget(inside)
        self.desk.resize(min(inside.sizeHint().width() + 4, self.screen().availableGeometry().width() - 40), min(520, self.screen().availableGeometry().height() - 80))
        self.desk.show()

    def come_forward(self):
        if self.isMinimized():
            self.showMaximized()
        self.show()
        self.raise_()
        self.activateWindow()

    # keys and refresh
    def keyPressEvent(self, e):
        a = self.app
        if e.isAutoRepeat():
            return
        if Qt.Key_F1 <= e.key() <= Qt.Key_F5:
            a.solo(e.key() - Qt.Key_F1)
        elif e.key() in (Qt.Key_PageUp, Qt.Key_PageDown):
            a.step_sound(-1 if e.key() == Qt.Key_PageUp else 1)
        elif self.keys.bar.mode.isChecked():
            letter = e.text().lower()
            if len(letter) == 1 and letter in "cdefgab":
                root = (0, 2, 4, 5, 7, 9, 11)["cdefgab".index(letter)]
                self.keys.bar.strike("pc" + letter, root, bool(e.modifiers() & Qt.ShiftModifier))
        elif e.text().lower() in list(vi.PC_KEYS):
            a.press("pc" + e.text().lower(), list(vi.PC_KEYS).index(e.text().lower()))

    def keyReleaseEvent(self, e):
        if not e.isAutoRepeat():
            self.app.release("pc" + e.text().lower())
            self.keys.bar.release("pc" + e.text().lower())

    def changeEvent(self, e):     # no stuck chords when the window loses focus
        if e.type() == e.Type.ActivationChange and not self.isActiveWindow() and getattr(self, "keys", None):
            for source in list(self.keys.bar.tokens):
                if source != "song":
                    self.keys.bar.release(source)
        super().changeEvent(e)

    def refresh(self):
        a = self.app
        for pull in [*self.sync, *getattr(self, "desk_pulls", ())]:
            pull()
        tall = max((self.split.widget(i).sizeHint().height() for i in range(self.split.count())
                    if not self.split.widget(i).isHidden()), default=0)
        if tall != self.split.minimumHeight():      # the page scrolls instead of crushing buttons
            self.split.setMinimumHeight(tall)
        base = (a.vars["octave"].get() + 1) * 12
        self.keys.lit = {note - base for _, note in [*a.held.values(), *list(a.engine.sounding)]}
        self.keys.update()
        self.message.setText(" ".join(a.status.get().split())[:140])
        live = bool(a.stream and a.stream.active)
        self.latency.setText(f"Latency: {a.stream.latency * 1000:.1f} ms" if live else "Audio stopped")


def assets():
    return os.path.join(getattr(sys, "_MEIPASS", _paths.ROOT), "assets")


class HoldWhileTk(QObject):
    """Tk must not be called again from inside root.update(): Python then dies with
    "PyEval_RestoreThread ... GIL is released". Input arriving then is replayed afterwards."""
    KINDS = {QEvent.KeyPress, QEvent.KeyRelease, QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
             QEvent.MouseButtonDblClick, QEvent.MouseMove, QEvent.Wheel, QEvent.Close,
             QEvent.ActivationChange, QEvent.Resize}

    def __init__(self, state):
        super().__init__()
        self.state, self.held, self.replaying = state, [], False

    def eventFilter(self, obj, event):
        if self.replaying or event.type() not in self.KINDS or not isinstance(obj, QWidget):
            return False
        if QApplication.activeModalWidget() or not (self.state["busy"] or self.held):
            return False
        if event.type() == QEvent.Close:
            event.ignore()
            self.held.append((obj, None))
        else:
            self.held.append((obj, event.clone()))
        return True

    def replay(self):
        while self.held and not self.state["busy"]:
            obj, event = self.held.pop(0)
            self.replaying = True
            try:
                obj.close() if event is None else QApplication.sendEvent(obj, event)
            except RuntimeError:        # the widget is already gone
                pass
            finally:
                self.replaying = False


def run(root, make, again):
    """make() builds the Tk window; again(window) returns a new one after a setup load, or None."""
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.window=false")     # harmless DPI notice
    if sys.stderr:                      # still not open after 25 s: print where it is stuck
        faulthandler.dump_traceback_later(25)
    print("Virtual Instruments: starting…", flush=True)
    qt = QApplication.instance() or QApplication([])
    qt.setStyle("Fusion")
    qt.setStyleSheet(chords.themed(QSS, theme()) + combo_arrow.qss((theme() or {}).get("FG", "#E8EEF8")))
    qt.setWindowIcon(QIcon(os.path.join(assets(), "icon.ico")))
    state = {"busy": False}
    hold = HoldWhileTk(state)
    qt.installEventFilter(hold)
    chords.tk_busy = lambda: state["busy"]

    def show(app):
        app.withdraw()
        state["app"], state["view"] = app, Window(app)
        state["view"].refresh()        # names and dropdowns are filled before plugins load
        state["view"].showMaximized()
        for text in app.warnings or ():
            QTimer.singleShot(0, lambda t=text: state["view"].fail(t))
        app.warnings = None

    def pump():
        if state["busy"]:
            return
        state["busy"] = True
        try:
            root.update()
            app = state["app"]
            if app.winfo_exists():
                state["view"].refresh()
            else:
                new = again(app)
                state["view"].hide()
                show(new) if new else qt.quit()
        except tk.TclError:
            qt.quit()
        finally:
            state["busy"] = False
        hold.replay()

    show(make())
    faulthandler.cancel_dump_traceback_later()
    print("Virtual Instruments: window opened.", flush=True)
    for name in ("tcl86t", "tcl90"):
        try:                            # Tk events now run only inside root.update()
            ctypes.CDLL(name).Tcl_SetServiceMode(0)
            break
        except (OSError, AttributeError):
            pass
    timer = QTimer()
    timer.timeout.connect(pump)
    timer.start(30)
    qt.exec()
    if state["app"].winfo_exists():
        app = state["app"]
        app.save()                              # first, so a hang below loses nothing
        last = threading.Timer(4, os._exit, (0,))
        last.daemon = True
        last.start()                            # closing the audio or MIDI device can hang
        app.close()
