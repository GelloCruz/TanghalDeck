"""Flat studio-style controls that ttk does not provide."""
import tkinter as tk

BG, CARD, RAISED, LINE, BLUE, TEXT = "#0E131C", "#151D2B", "#202B3C", "#2C3950", "#2F8FE0", "#E8EDF5"


class Slider(tk.Canvas):
    """A thin track with a round knob, bound to a Tk variable. Horizontal, or a vertical fader."""

    def __init__(self, parent, variable, low, high, length=220, vertical=False):
        super().__init__(parent, width=30 if vertical else length, height=length if vertical else 30,
                         bg=CARD, highlightthickness=0, cursor="hand2")
        self.variable, self.low, self.high, self.length, self.vertical = variable, low, high, length, vertical
        for event in ("<Button-1>", "<B1-Motion>"):
            self.bind(event, self.drag)
        trace = variable.trace_add("write", lambda *_: self.draw())
        self.bind("<Destroy>", lambda e: variable.trace_remove("write", trace))
        self.draw()

    def drag(self, event):
        at = self.length - event.y if self.vertical else event.x
        part = min(1.0, max(0.0, (at - 12) / (self.length - 24)))
        self.variable.set(round(self.low + part * (self.high - self.low)))

    def draw(self):
        try:
            value = self.variable.get()
        except tk.TclError:
            return
        at = 12 + (value - self.low) / (self.high - self.low) * (self.length - 24)
        point = lambda p: (15, self.length - p) if self.vertical else (p, 15)
        self.delete("all")
        self.create_line(*point(12), *point(self.length - 12), width=6, fill=LINE, capstyle="round")
        self.create_line(*point(12), *point(at), width=6, fill=BLUE, capstyle="round")
        x, y = point(at)
        self.create_oval(x - 10, y - 10, x + 10, y + 10, fill=TEXT, outline=BLUE, width=2)


class Meter(tk.Canvas):
    """Twin segmented vertical level meter."""

    def __init__(self, parent, height=160):
        super().__init__(parent, width=16, height=height, bg=CARD, highlightthickness=0)
        self.size, self.shown = height, None
        self.set(0.0)

    def set(self, level):
        lit = round(min(1.0, max(0.0, level)) * (self.size // 6))
        if lit == self.shown:
            return
        self.shown = lit
        self.delete("all")
        for n in range(self.size // 6):
            colour = LINE if n >= lit else "#e5484d" if n > self.size // 6 - 4 else BLUE
            for x in (1, 9):
                self.create_rectangle(x, self.size - n * 6 - 4, x + 6, self.size - n * 6, fill=colour, width=0)


def dark_title(window):
    """Dark title bar on Windows 10 and 11."""
    try:
        import ctypes
        window.update_idletasks()
        handle = ctypes.windll.user32.GetParent(window.winfo_id())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(ctypes.c_int(1)), 4)
    except (AttributeError, OSError):
        pass


class Wheel(tk.Canvas):
    """Pitch or modulation wheel. send(value) gets 0..127; a spring wheel returns to the middle."""

    def __init__(self, parent, label, send, spring=False):
        super().__init__(parent, width=30, height=130, bg=CARD, highlightthickness=0, cursor="sb_v_double_arrow")
        self.label, self.send, self.rest = label, send, 64 if spring else None
        self.bind("<Button-1>", self.drag)
        self.bind("<B1-Motion>", self.drag)
        if spring:
            self.bind("<ButtonRelease-1>", lambda e: self.set(64))
        self.draw(64 if spring else 0)

    def drag(self, event):
        self.set(round(min(1.0, max(0.0, (105 - event.y) / 95)) * 127))

    def set(self, value):
        self.draw(value)
        self.send(value)

    def draw(self, value):
        y = 105 - value / 127 * 95
        self.delete("all")
        self.create_rectangle(5, 5, 25, 110, fill=BG, outline=LINE)
        self.create_rectangle(7, y - 5, 23, y + 5, fill=BLUE, outline=TEXT)
        self.create_text(15, 121, text=self.label, fill=TEXT, font=("TkDefaultFont", 7))
