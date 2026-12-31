"""Small Tk windows that stay readable when resized: text wraps, button rows stack, the page scrolls."""
import tkinter as tk


class Page(tk.Frame):
    def __init__(self, app, win, bg):
        for old in ("_bar", "_view"):
            widget = getattr(win, old, None)
            if widget is not None and widget.winfo_exists():
                widget.destroy()
        view = self.view = win._view = tk.Canvas(win, bg=bg, highlightthickness=0)
        bar = win._bar = tk.Scrollbar(win, orient="vertical", command=view.yview)
        view.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        view.pack(side="left", fill="both", expand=True)
        super().__init__(view, bg=bg)
        self.window = win
        self.inside = view.create_window(0, 0, window=self, anchor="nw")
        self.on_width = None          # extra layout change for this window
        self.fallback = None          # what the mouse wheel does when the page does not need to scroll
        view.bind("<Configure>", lambda e: self.layout())
        self.bind("<Configure>", lambda e: self.after_idle(self.layout), add="+")
        app.wheel_targets[str(win)] = self.wheel

    def wheel(self, steps):
        if self.winfo_reqheight() > self.view.winfo_height():
            self.view.yview_scroll(steps, "units")
        elif self.fallback:
            self.fallback(steps)

    def layout(self):
        if not self.winfo_exists():
            return
        width, height = self.view.winfo_width(), self.view.winfo_height()
        if width <= 1:
            return
        if self.on_width:
            self.on_width(width)
            self.update_idletasks()        # measure after the layout changed
        tall = max(height, self.winfo_reqheight())
        self.view.itemconfigure(self.inside, width=width, height=tall)
        self.view.configure(scrollregion=(0, 0, width, tall))
        self.adjust(self, width)

    def adjust(self, parent, width):
        children = parent.winfo_children()
        for child in children:
            if isinstance(child, (tk.Label, tk.Checkbutton, tk.Radiobutton)) and child.winfo_ismapped():
                room = width - (child.winfo_rootx() - self.winfo_rootx()) - 24
                if isinstance(child, tk.Label) and child.pack_info_side() in ("left", "right"):
                    continue
                if room > 80:
                    child.configure(wraplength=room, justify="left")
            self.adjust(child, width)
        if children and all(isinstance(c, tk.Button) for c in children) and parent.winfo_width() > 1:
            need = sum(c.winfo_reqwidth() + 8 for c in children)
            stack = need > parent.winfo_width()
            if stack != getattr(parent, "_stacked", False):
                parent._stacked = stack
                for c in children:
                    c.pack_configure(side="top" if stack else "left", fill="x", pady=2 if stack else 0)

    def fit(self, width=0, height=0):
        """Open the window big enough for everything, within the screen."""
        self.update_idletasks()
        win = self.window
        width = min(max(width, self.winfo_reqwidth() + 20), win.winfo_screenwidth() - 40)
        height = min(max(height, self.winfo_reqheight()), win.winfo_screenheight() - 100)
        win.geometry(f"{width}x{height}")
        win.minsize(min(width, 300), min(height, 240))


def _side(widget):
    return widget.pack_info().get("side") if widget.winfo_manager() == "pack" else ""


tk.Label.pack_info_side = _side
