"""One mixer strip per track: level, pan, on, MIDI input, audio output and effects."""
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import studio_widgets as ui


def open_window(app):
    if getattr(app, "mixer", None) and app.mixer.winfo_exists():
        return app.mixer.lift()
    top = app.mixer = tk.Toplevel(app)
    top.title("Mixer")
    top.configure(bg=ui.BG)
    ui.dark_title(top)
    strips = []

    def setter(i, key):
        def change(value):
            value, track = int(float(value)), app.rack.tracks[i]
            if i == app.index:
                app.vars[key].set(value)     # the main window owns the selected track
            else:
                track.settings[key] = value
                track.apply()
        return change

    def route(i, attr, box):
        value = box.get()
        setattr(app.rack.tracks[i], attr, "" if box.current() == 0 else value)
        if attr == "midi":
            app.connect(remember=False)
        else:
            app.start_audio()
        app.save()

    def effects(i):
        app.select(i)
        app.lift()

    for i, track in enumerate(app.rack.tracks):
        frame = ttk.LabelFrame(top, text=f"Track {i + 1}", padding=6)
        frame.pack(side="left", fill="y", padx=3, pady=3)
        name = ttk.Label(frame, width=16)
        name.pack()
        line = ttk.Frame(frame)
        line.pack(pady=4)
        volume = tk.IntVar(top, track.settings["volume"])
        pan = tk.IntVar(top, track.settings["pan"])
        ui.Slider(line, volume, 0, 100, 180, vertical=True).pack(side="left", padx=8)
        level = ui.Meter(line, 180)
        level.pack(side="left")
        ttk.Label(frame, textvariable=volume).pack()
        ttk.Label(frame, text="Pan").pack(anchor="w")
        ui.Slider(frame, pan, -100, 100, 130).pack()
        for key, var in (("volume", volume), ("pan", pan)):
            var.trace_add("write", lambda *_, c=setter(i, key), v=var: c(v.get()))
        ttk.Checkbutton(frame, text="On", variable=app.on[i],
                        command=lambda i=i: setattr(app.rack.tracks[i].engine, "on", app.on[i].get())).pack()
        for label, attr, first, values in (("MIDI input", "midi", "All MIDI", app.known_ports),
                                           ("Audio output", "out", "Main output", list(app.outputs))):
            ttk.Label(frame, text=label).pack(anchor="w")
            box = ttk.Combobox(frame, values=[first, *values], state="readonly", width=18)
            box.set(getattr(track, attr) or first)
            box.pack()
            box.bind("<<ComboboxSelected>>", lambda e, i=i, a=attr, b=box: route(i, a, b))
        ttk.Button(frame, text="Effects…", command=lambda i=i: effects(i)).pack(fill="x", pady=4)
        strips.append((name, level, volume, pan))

    def refresh():
        for track, (name, level, volume, pan) in zip(app.rack.tracks, strips):
            name.configure(text=Path(track.path).stem[:16] if track.path else "Empty")
            level.set(track.peak)
            for scale, key in ((volume, "volume"), (pan, "pan")):
                if scale.get() != track.settings[key]:
                    scale.set(track.settings[key])
        top.after(100, refresh)

    refresh()
