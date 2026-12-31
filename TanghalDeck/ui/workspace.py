"""Content Workspace: the libraries as pages of one window instead of separate pop-ups."""
import sys
import tkinter as tk
from tkinter import ttk

SECTIONS = (("lyrics", "Lyrics"), ("bible", "Bible"), ("powerpoint", "PowerPoint"),
            ("media", "Media"), ("backgrounds", "Backgrounds"))


class Page(tk.Frame):
    """A frame that answers the window calls the library screens already make."""

    def __init__(self, space, key, bg):
        super().__init__(space.body, bg=bg)
        self.space, self.key, self.routes = space, key, {}

    def bind(self, sequence=None, func=None, add=None):
        if func is None or sequence in ("<Destroy>", "<Configure>"):
            return super().bind(sequence, func, add)
        self.routes[sequence] = func            # keys and clicks work anywhere on the page
        self.space.listen(sequence)

    def title(self, text=None):
        return ""

    def geometry(self, spec=None):
        return ""

    def minsize(self, *size):
        pass

    def protocol(self, *args):
        pass

    def transient(self, *args):
        pass

    def state(self, *args):
        pass

    def attributes(self, *args):
        pass

    def withdraw(self):
        self.pack_forget()

    def deiconify(self):
        self.space.show(self.key)

    def lift(self, *args):
        self.space.show(self.key)

    def focus_force(self):
        self.focus_set()


class Workspace:
    def __init__(self, app):
        self.app = app
        self.ui = ui = sys.modules[type(app).__module__]     # the main program: theme colours
        self.pages, self.current, self.listening = {}, None, set()
        self.section = "lyrics"
        win = self.win = tk.Toplevel(app.root)
        win.title("Content Workspace – Tanghal Deck")
        win.configure(bg=ui.BG)
        width, height = min(1280, win.winfo_screenwidth() - 60), min(780, win.winfo_screenheight() - 90)
        win.geometry(f"{width}x{height}")
        win.minsize(min(900, width), min(520, height))
        win.protocol("WM_DELETE_WINDOW", win.withdraw)
        side = tk.Frame(win, bg=ui.CARD, width=180)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="WORKSPACE", bg=ui.CARD, fg=ui.ACCENT_TXT, anchor="w",
                 font=(ui.UI_FONT, 11, "bold")).pack(fill="x", padx=14, pady=(14, 8))
        self.nav = {}
        for key, label in SECTIONS:
            button = app.btn(side, label, lambda k=key: self.open(k))
            button.pack(fill="x", padx=8, pady=3)
            self.nav[key] = button
        tk.Label(side, text="Present to", bg=ui.CARD, fg=ui.MUTED, anchor="w").pack(fill="x", padx=14, pady=(18, 4))
        self.screen = ttk.Combobox(side, state="readonly")
        self.screen.pack(fill="x", padx=8)
        self.screen.bind("<<ComboboxSelected>>", lambda e: self.open(self.section))
        self.body = tk.Frame(win, bg=ui.BG)
        self.body.pack(side="left", fill="both", expand=True)
        self.fill_screens()

    def fill_screens(self, mon=None):
        names = [self.app.display_name(m) for m in self.app.mons]
        chosen = self.screen.current()
        self.screen.config(values=names)
        if mon is not None:
            chosen = next((i for i, m in enumerate(self.app.mons) if m.idx == mon.idx), 0)
        if names:
            self.screen.current(chosen if 0 <= chosen < len(names) else len(names) - 1)

    def mon(self):
        self.fill_screens()
        return self.app.mons[self.screen.current()] if self.app.mons else None

    def listen(self, sequence):
        if sequence not in self.listening:
            self.listening.add(sequence)
            self.win.bind(sequence, lambda e, s=sequence: self.route(s, e), add="+")

    def route(self, sequence, event):
        page = self.pages.get(self.current)
        if page is None or sequence not in page.routes:
            return
        widget = str(event.widget)
        if widget == str(self.win) or widget.startswith(str(page)):
            return page.routes[sequence](event)

    def new_page(self, key):
        old = self.pages.pop(key, None)
        if old is not None and old.winfo_exists():
            old.destroy()
        page = self.pages[key] = Page(self, key, self.ui.BG)
        self.show(key)
        return page

    def show(self, key):
        for other in self.pages.values():
            if other.winfo_exists():
                other.pack_forget()
        page = self.pages.get(key)
        if page is not None and page.winfo_exists():
            page.pack(fill="both", expand=True)
        self.current = key
        self.section = key.split(":")[0]
        for name, button in self.nav.items():
            button.config(font=(self.ui.UI_FONT, 10, "bold" if name == self.section else "normal"))
        self.win.deiconify()
        self.win.lift()

    def shortcuts(self, key, heading, note, actions):
        page = self.new_page(key)
        tk.Label(page, text=heading, bg=self.ui.BG, fg=self.ui.ACCENT_TXT,
                 font=(self.ui.UI_FONT, 16, "bold")).pack(anchor="w", padx=24, pady=(24, 4))
        tk.Label(page, text=note, bg=self.ui.BG, fg=self.ui.MUTED, justify="left",
                 wraplength=640).pack(anchor="w", padx=24, pady=(0, 14))
        for label, command in actions:
            self.app.btn(page, label, command).pack(anchor="w", padx=24, pady=4)

    def open(self, section):
        app, mon = self.app, self.mon()
        self.section = section
        if mon is None:
            return
        if section == "lyrics":
            app.open_lyrics_library(mon)
        elif section == "bible":
            import scripture
            key = f"bible:{mon.idx}"
            if key in self.pages and self.pages[key].winfo_exists():
                self.show(key)
            else:
                scripture.Library(app, mon)
        elif section == "media":
            app.open_media_library(mon)
        elif section == "powerpoint":
            self.shortcuts("powerpoint", "PowerPoint", "Slides are controlled from the PowerPoint remote window.",
                           (("Open presentation…", lambda: app.show_powerpoint(self.mon())),
                            ("Show current presentation", app.show_current_powerpoint)))
        else:
            self.shortcuts("backgrounds", "Backgrounds and animation",
                           "Lyrics backgrounds open for the song selected in Lyrics. "
                           "Bible styling is on the Bible page.",
                           (("Lyrics background and effects…", self.lyrics_background),))

    def lyrics_background(self):
        self.app.open_lyrics_library(self.mon())
        self.app.lyrics_background_settings()


def get(app):
    space = getattr(app, "workspace", None)
    if space is None or not space.win.winfo_exists():
        space = app.workspace = Workspace(app)
    return space


def host(app, key, mon):
    """An empty page for a library screen that used to make its own window."""
    space = get(app)
    space.fill_screens(mon)
    return space.new_page(key)


def open_workspace(app):
    space = get(app)
    space.open(space.section)


def open_bible(app, mon):
    space = get(app)
    space.fill_screens(mon)
    space.open("bible")
