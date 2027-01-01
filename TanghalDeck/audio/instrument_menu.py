"""Dark menu bar for the instrument window (the native Windows one stays white)."""
from tkinter import Menu, messagebox, ttk

import studio_widgets as ui
import track_mixer

HELP = "F1 to F5: play only that track\nPage Up / Page Down: previous or next saved sound"


def build(app):
    bar = ttk.Frame(app, padding=(6, 2))
    bar.pack(side="top", fill="x")
    menus = {
        "Tracks": [(f"Track {i + 1}", lambda i=i: app.select(i)) for i in range(len(app.rack.tracks))]
                  + [("Play only this track", lambda: app.solo(app.index)), ("Clear track", app.clear)],
        "Instrument": [("Browse…", app.browse), ("Plugin window", lambda: app.edit(app.engine.plugin)),
                       ("Load preset…", app.load_preset), ("Save preset…", app.save_preset),
                       ("Preset library…", app.open_library), ("Plugin manager…", app.open_manager)],
        "View": [("Mixer…", lambda: track_mixer.open_window(app)), ("Maximize", app.maximize)],
        "Settings": [("MIDI Learn", app.start_learn), ("Clear learned", lambda: app.learn.clear()),
                     ("Save setup", app.save_setup), ("Restart audio", app.start_audio)],
        "Help": [("Keyboard shortcuts", lambda: messagebox.showinfo("Shortcuts", HELP, parent=app))],
    }
    for title, items in menus.items():
        button = ttk.Menubutton(bar, text=title, style="Bar.TMenubutton")
        menu = Menu(button, tearoff=False, bg=ui.RAISED, fg=ui.TEXT, activebackground=ui.BLUE)
        for label, command in items:
            menu.add_command(label=label, command=command)
        button["menu"] = menu
        button.pack(side="left")
