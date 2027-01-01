"""The navigation sidebar of the main window. Every item runs something the app already does."""
import sys
import tkinter as tk
import tkinter.font as tkfont
from contextlib import contextmanager

from PIL import Image, ImageTk

WIDTH = 210
WIDEST = 420
GRIP = 6
NARROW = 900


@contextmanager
def frozen(window, erase=True):
    """Windows: paint nothing while the layout changes, then draw the finished page once."""
    if sys.platform != "win32":
        yield
        return
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    send, redraw = user32.SendMessageW, user32.RedrawWindow
    send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    redraw.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    handle = window.winfo_id()
    send(handle, 0x000B, 0, 0)                  # WM_SETREDRAW off
    try:
        yield
    finally:
        send(handle, 0x000B, 1, 0)
        # invalidate + erase + include child windows + draw immediately
        redraw(handle, None, None, 0x0001 | (0x0004 if erase else 0) | 0x0080 | 0x0100)


class Sidebar(tk.Frame):
    top = False

    def __init__(self, app, ui):
        super().__init__(app.root, bg=ui.PANEL)
        self.app, self.ui = app, ui
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96)
        self._dragging = False
        self._applying = False
        self._job = None
        self.body = tk.Frame(self, bg=ui.PANEL)
        self.wanted = None
        self.shown = True
        self.places = {}
        self.buttons = []
        self._item_font = tkfont.Font(self, family="Segoe UI", size=10)
        self._icon_slot = round(25 * self.scale)

        self.brand(ui)
        tk.Frame(self.body, bg=ui.BORDER, height=1).pack(fill="x")
        self.list = ui.ScrollFrame(self.body, bg=ui.PANEL)
        self.list.pack(fill="both", expand=True)

        self.menu(ui)
        app.mark_button(self.places["overview"], True)

        self.update_idletasks()
        self.smallest = self.header.winfo_reqwidth() + round(20 * self.scale) + GRIP
        saved = app.settings.get("sidebar_width")
        self.size = self.clamp(saved or round(WIDTH * self.scale))
        self.grip = tk.Frame(self, bg=ui.BORDER, cursor="sb_h_double_arrow")
        self.grip.place(relx=1, x=-GRIP, width=GRIP, relheight=1)
        self.grip.bind("<ButtonPress-1>", self.begin_drag)
        self.grip.bind("<B1-Motion>", self.drag)
        self.grip.bind("<ButtonRelease-1>", self.end_drag)
        self.grip.bind("<Double-Button-1>", self.reset_width)
        self.set_width(self.size)


    def menu(self, ui):
        app = self.app
        self.group("DASHBOARD")
        for text, key, glyph in (
            ("Overview", "overview", "⌂"),
            ("Displays", "displays", "▣"),
            ("Timer", "timer", "◷"),
            ("Media", "media", "♫"),
        ):
            self.places[key] = self.item(text, lambda k=key: self.go(k), glyph)

        self.group("CREATE & PRESENT")
        self.item("Workspace", lambda: ui.workspace.open_workspace(app), "▤")
        self.item("Camera & Live", lambda: ui.open_camera(app), "◉")
        self.item("Hulma Studio", ui.open_editor, "✂")

        self.group("REMOTE & CONTROL")
        self.item("Remote access", app.open_remote_access, "↗")
        self.item("Control another PC", app.open_remote_control, "⌘")
        self.item("MIDI control", app.open_midi_control, "♫")

        self.group("SYSTEM")
        self.item("System & Devices", app.open_system_center, "▦")
        self.item("Settings", app.open_settings, "⚙")

    # ---------- size ----------
    def clamp(self, width):
        window = self.app.root.winfo_width()
        widest = round(WIDEST * self.scale)
        if window > 1:
            widest = min(widest, window // 2)
        return int(max(self.smallest, min(widest, width)))

    def set_width(self, width):
        """Apply one sidebar width; the content keeps its own stable width."""
        width = max(1, int(width))
        if int(float(self.cget("width"))) != width:
            self.configure(width=width)
        self.body.place_configure(relx=1, x=-GRIP, anchor="ne", width=max(1, self.size - GRIP), relheight=1)

    def begin_drag(self, event):
        self._dragging = True
        self._drag_start_x = event.x_root
        self._drag_start_width = self._pending_width = self.size

    def drag(self, event):
        if not self._dragging:
            return
        self._pending_width = self.clamp(self._drag_start_width + event.x_root - self._drag_start_x)
        if self._job is None:                   # many mouse moves, one redraw
            self._job = self.after(10, self.follow)

    def follow(self):
        """Resize while the mouse is still down. Each step is painted once, already finished."""
        self._job = None
        if not self._dragging or self._pending_width == self.size:
            return
        self.size = self._pending_width
        with frozen(self.app.root, erase=False):
            self.set_width(self.size)
            self.app.root.update_idletasks()
            self.app.page._fit_width()
            self.app.root.update_idletasks()

    def end_drag(self, event=None):
        if not self._dragging:
            return
        self._dragging = False
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        self.size = self._pending_width
        if self.size != self._drag_start_width:
            self.apply(self.size)               # the full layout, once
            self.remember(self.size)

    def apply(self, width):
        """Change the width (0 hides) and finish the whole page layout in a single paint."""
        app, page = self.app, self.app.page
        self._applying = True
        try:
            with frozen(app.root):
                if width:
                    self.set_width(width)
                    if not self.winfo_manager():
                        self.pack(side="left", fill="y", before=app.events.side if app.console() else page)
                else:
                    self.pack_forget()
                app.root.update_idletasks()
                page._fit_width()
                if app._relayout_job:               # do it now, not 100 ms later
                    app.root.after_cancel(app._relayout_job)
                    app.relayout()
                app.root.update()                   # let wrapped rows and previews settle
        finally:
            self._applying = False

    def remember(self, width):
        self.app.settings.set("sidebar_width", int(width))
        self.app.settings.save()

    def reset_width(self, _=None):
        self.end_drag()
        self.size = self.clamp(round(WIDTH * self.scale))
        self.apply(self.size)
        self.remember(0)

    def brand(self, ui):
        outer = tk.Frame(self.body, bg=ui.PANEL)
        outer.pack(fill="x", padx=10, pady=10)
        row = self.header = tk.Frame(outer, bg=ui.PANEL)
        row.pack(side="left", fill="x", expand=True)
        try:
            picture = Image.open(ui.APP_DIR / "assets" / "logo.png").convert("RGBA")
            high = round(32 * self.scale)
            picture = picture.resize((round(picture.width * high / picture.height), high), Image.LANCZOS)
            mark = ImageTk.PhotoImage(picture, master=self)
            logo = tk.Label(row, image=mark, bg=ui.PANEL)
            logo.image = mark
            logo.pack(side="left", padx=(0, 8))
        except Exception as error:
            print("Could not load the logo:", error)
        tk.Label(row, text="Tanghal Deck", font=(ui.UI_FONT, 13, "bold"), bg=ui.PANEL, fg=ui.FG).pack(side="left")

    def group(self, title):
        tk.Label(self.list.inner, text=title, bg=self.ui.PANEL, fg=self.ui.MUTED,
                 font=(self.ui.UI_FONT, 8, "bold"), anchor="w").pack(fill="x", padx=14, pady=(12, 3))

    def item(self, text, command, glyph):
        # Keep the existing button and command, but reserve a fixed pixel-width
        # column for the icon so every label starts at the same horizontal point.
        space_width = max(1, self._item_font.measure(" "))
        icon_width = self._item_font.measure(glyph)
        padding = max(1, (self._icon_slot - icon_width + space_width - 1) // space_width)
        label = f"{glyph}{' ' * padding}{text}"

        button = self.app.btn(self.list.inner, label, command, small=True)
        button.config(anchor="w", font=self._item_font, padx=13)
        button.pack(fill="x", padx=8, pady=1)
        self.buttons.append(button)
        return button

    def go(self, key):
        self.mark(key)
        self.app.navigate_section(key)

    def mark(self, key):
        for name, button in self.places.items():
            self.app.mark_button(button, name == key)

    def toggle(self):
        if self._applying:
            return
        # Apply the user's immediate choice, but keep automatic responsive
        # behavior enabled for the next window resize.
        self.wanted = None
        self.shown = not self.shown
        self.apply(self.size if self.shown else 0)

    def fit(self):
        """Show or hide, depending on the person's choice or else the window width."""
        if self._applying:
            return
        width = self.app.root.winfo_width()
        show = self.wanted if self.wanted is not None else width <= 1 or width >= NARROW
        if show == self.shown:
            return
        self.shown = show
        self.apply(self.size if show else 0)

    def holds(self, widget):
        return str(widget).startswith(str(self) + ".")


class TopBar(Sidebar):
    """The same buttons in rows across the top, for people who prefer no sidebar."""

    top = True

    def __init__(self, app, ui):
        tk.Frame.__init__(self, app.root, bg=ui.PANEL)
        self.app, self.ui = app, ui
        self.wanted, self.shown, self._applying = None, True, False
        self.places, self.buttons, self._columns = {}, [], 0
        self._item_font = tkfont.Font(self, family="Segoe UI", size=10)
        self.list = self                                  # the mouse wheel over the bar scrolls the page
        self.row = tk.Frame(self, bg=ui.PANEL)
        self.row.pack(fill="x", padx=8, pady=6)
        tk.Frame(self, bg=ui.BORDER, height=1).pack(fill="x")
        self.menu(ui)
        app.mark_button(self.places["overview"], True)
        self.row.bind("<Configure>", lambda e: self.wrap(e.width))

    def scroll(self, *args):
        return self.app.page.scroll(*args)

    def group(self, title):
        pass

    def item(self, text, command, glyph):
        button = self.app.btn(self.row, f"{glyph}  {text}", command, small=True)
        button.config(font=self._item_font, padx=10)
        self.buttons.append(button)
        return button

    def wrap(self, width):
        """As many buttons per row as fit."""
        widest = max(b.winfo_reqwidth() for b in self.buttons) + 4
        columns = max(1, min(len(self.buttons), width // widest))
        if columns != self._columns:
            self._columns = columns
            for i, button in enumerate(self.buttons):
                button.grid(row=i // columns, column=i % columns, sticky="ew", padx=2, pady=2)

    def apply(self, width):
        if width:
            before = self.app.events.side if self.app.console() else self.app.page
            self.pack(side="top", fill="x", before=before)
        else:
            self.pack_forget()

    def toggle(self):
        self.shown = not self.shown
        self.apply(self.shown)

    def fit(self):
        pass


def build(app, ui):
    """The navigation where the person chose to have it."""
    return (TopBar if app.settings.get("nav_position") == "top" else Sidebar)(app, ui)


def refresh(app, ui):
    """Move the navigation right away after Settings is saved."""
    old = app.sidebar
    if old.top == (app.settings.get("nav_position") == "top"):
        return
    old.pack_forget()
    old.destroy()
    new = app.sidebar = build(app, ui)
    before = app.events.side if app.console() else app.page
    new.pack(side="top" if new.top else "left", fill="x" if new.top else "y", before=before)
