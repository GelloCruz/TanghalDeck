"""System & Device Center: one window for the PC's devices and the app's setup.

It only shows status and opens what the app already has, so nothing is configured in two places."""
import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

import performance
import safe_store

SECTIONS = ("Display configuration", "Audio devices", "VST3 management", "MIDI devices",
            "Remote access", "Performance monitoring", "Application settings", "Updates and diagnostics")


def audio_devices():
    """PortAudio and ASIO are asked on their own thread, the same one the mixer uses."""
    import asio_capture
    import universal_audio
    return asio_capture._call(universal_audio.inspect_sounddevice)


def vst3_plugins(data_dir):
    """The plugins the mixer's Scan Installed button finds, and whether the native host is there."""
    import vst_host
    try:
        folders = safe_store.read_json(Path(data_dir) / "camera_settings.json").get("vst3_folders", [])
    except Exception:
        folders = []                        # nothing saved yet
    return vst_host.scan_vst3_plugins(folders), vst_host.find_native_host()


class Center:
    def __init__(self, app, ui):
        self.app, self.ui = app, ui
        self.ticket = 0                     # changes with the section, so late results are dropped
        win = self.win = tk.Toplevel(app.root)
        win.title("System & Device Center – Tanghal Deck")
        win.configure(bg=ui.BG)
        width, height = min(900, win.winfo_screenwidth() - 40), min(640, win.winfo_screenheight() - 100)
        win.geometry(f"{width}x{height}")
        win.minsize(min(600, width), min(420, height))

        side = tk.Frame(win, bg=ui.PANEL)
        side.pack(side="left", fill="y")
        self.tabs = {}
        for name in SECTIONS:
            self.tabs[name] = app.btn(side, name, lambda n=name: self.show(n), small=True)
            self.tabs[name].config(anchor="w")
            self.tabs[name].pack(fill="x", padx=8, pady=(8, 0))
        self.page = ui.ScrollFrame(win)
        self.page.pack(side="left", fill="both", expand=True)
        app.wheel_targets[str(win)] = self.page.scroll
        self.show(SECTIONS[0])

    # ---------- building blocks ----------
    def text(self, value, muted=False, bold=False):
        label = tk.Label(self.body, text=value, bg=self.ui.CARD, fg=self.ui.MUTED if muted else self.ui.FG,
                         font=(self.ui.UI_FONT, 10, "bold" if bold else "normal"), anchor="w",
                         justify="left", wraplength=560)
        label.pack(fill="x", padx=14, pady=2)
        return label

    def buttons(self, *items):
        row = tk.Frame(self.body, bg=self.ui.CARD)
        row.pack(fill="x", padx=14, pady=8)
        self.ui.flow(row, [self.app.btn(row, label, command, small=True) for label, command in items])

    def owned(self, command):
        """Run a button that opens a window, keeping that window (and us) in front of the dashboard."""
        def run():
            before = set(self.app.root.winfo_children())
            command()
            if not self.win.winfo_exists():
                return
            opened = [w for w in self.app.root.winfo_children() if w not in before]
            opened += [getattr(self.app, "dialog", None), getattr(self.app, "performance_window", None),
                       getattr(getattr(self.app, "remote_admin", None), "top", None),
                       getattr(getattr(self.app, "remote_control", None), "top", None)] if not opened else []
            found = False
            for child in opened:
                if isinstance(child, tk.Toplevel) and child is not self.win and child.winfo_exists():
                    self.adopt(child)
                    found = True
            if not found:                   # a message box or nothing: just come back
                self.come_back()
        return run

    def adopt(self, child):
        """Make this window the owner, so closing the child returns here."""
        child.transient(self.win)
        child.lift()
        child.focus_force()
        if getattr(child, "_returns_to_center", False):
            return
        child._returns_to_center = True

        def closed(event):
            if event.widget is child and self.win.winfo_exists():
                self.win.after(100, self.come_back)
        child.bind("<Destroy>", closed, add="+")

    def come_back(self):
        if self.win.winfo_exists():
            self.win.lift()
            self.win.focus_force()

    def later(self, job, done):
        """Run a slow lookup off the window's thread, then show it."""
        ticket, result = self.ticket, []
        waiting = self.text("Looking…", muted=True)

        def work():
            try:
                result.append((job(), None))
            except Exception as error:
                result.append((None, error))

        def check():
            if not self.win.winfo_exists() or ticket != self.ticket:
                return
            if not result:
                self.win.after(100, check)
                return
            waiting.destroy()
            value, error = result[0]
            if error:
                self.text(f"Could not read this: {error}")
            else:
                done(value)
        threading.Thread(target=work, daemon=True).start()
        check()

    def show(self, name):
        self.ticket += 1
        self.current = name
        for key, button in self.tabs.items():
            self.app.mark_button(button, key == name)
        for child in self.page.inner.winfo_children():
            child.destroy()
        self.body = tk.Frame(self.page.inner, bg=self.ui.CARD)
        self.body.pack(fill="x", padx=12, pady=12)
        self.text(name, bold=True)
        (self.displays, self.audio, self.vst3, self.midi, self.remote, self.performance,
         self.settings, self.updates)[SECTIONS.index(name)]()
        self.page.canvas.yview_moveto(0)

    # ---------- sections ----------
    def displays(self):
        app = self.app
        for mon in app.mons:
            extra = " (main)" if mon.is_main else " (test screen)" if mon.virtual else ""
            self.text(f"{app.display_name(mon)}{extra}: {mon.w} × {mon.h} at {mon.left}, {mon.top}")
            self.buttons((f"Rename display {mon.idx}…", self.owned(lambda m=mon: (app.rename_display(m), self.show(SECTIONS[0])))))

        def refresh():
            if app.windows and not messagebox.askyesno(
                    "Refresh displays", "This closes everything now on the displays. Continue?", parent=self.win):
                return
            app.refresh()
            self.show(SECTIONS[0])
        self.buttons(("Identify", app.identify), ("Refresh", refresh), ("Test mode…", self.owned(app.open_test_mode)))

    def audio(self):
        def done(devices):
            if not devices:
                self.text("No audio devices found.")
            for d in devices:
                io = f"{d.input_channels} in / {d.output_channels} out"
                default = "  •  default" if d.is_default_input or d.is_default_output else ""
                self.text(f"{d.name}\n{d.backend}  •  {io}  •  {d.default_sample_rate} Hz{default}")
        self.text("Routing and the mixer are in Camera & Live.", muted=True)
        self.buttons(("Refresh list", lambda: self.show(SECTIONS[1])),
                     ("Open Camera & Live", lambda: self.ui.open_camera(self.app)),
                     ("Windows sound settings", self.sound_settings))
        self.later(audio_devices, done)

    def sound_settings(self):
        try:
            os.startfile("ms-settings:sound")
        except (AttributeError, OSError) as error:
            messagebox.showwarning("Sound settings", f"Could not open them: {error}", parent=self.win)

    def vst3(self):
        def done(result):
            plugins, host = result
            self.text("Native VST3 host: " + ("ready" if host else "not found (the fallback loader is used)"))
            self.text(f"{len(plugins)} plugin(s) found")
            for item in plugins:
                self.text(f"{item['name']}\n{item['path']}", muted=True)
        self.text("Add, order and adjust effects from a channel in the Camera & Live mixer. "
                  "Scan folders are added there too.", muted=True)
        self.buttons(("Scan again", lambda: self.show(SECTIONS[2])),
                     ("Open Camera & Live", lambda: self.ui.open_camera(self.app)))
        self.later(lambda: vst3_plugins(self.ui.DATA_DIR), done)

    def midi(self):
        midi = self.app.midi
        ports = midi.available_ports()
        self.text(f"Connected: {midi.port_name}" if midi.port else "Not connected")
        self.text("Inputs found: " + (", ".join(ports) or "none"))
        self.text(f"Saved button mappings: {len(midi.mappings)}")
        self.buttons(("Open MIDI control…", self.owned(self.app.open_midi_control)),
                     ("Refresh", lambda: self.show(SECTIONS[3])))

    def remote(self):
        remote, access = self.app.remote, self.ui.remote_access
        self.text("Remote access is " + ("ON" if remote.server else "OFF"))
        ip = access.tailscale_ip()
        self.text(f"Address: http://{ip}:{access.PORT}" if ip else "Tailscale is not connected.")
        if remote.error:
            self.text(remote.error)
        self.buttons(("Manage remote access…", self.owned(self.app.open_remote_access)),
                     ("Control another PC…", self.owned(self.app.open_remote_control)),
                     ("Refresh", lambda: self.show(SECTIONS[4])))

    def performance(self):
        label = self.text(performance.report())
        ticket = self.ticket

        def tick():                          # the report reads PC specs, so not too often
            if self.win.winfo_exists() and ticket == self.ticket:
                label.config(text=performance.report())
                self.win.after(2000, tick)
        self.win.after(2000, tick)
        self.buttons(("Performance modes and speed test…", self.owned(self.app.open_performance)),)

    def settings(self):
        self.text("Appearance, folders, file formats, playback and timer sound.")
        self.buttons(("Open settings…", self.owned(self.app.open_settings)),
                     ("Customize dashboard…", self.owned(self.app.open_customize)))

    def updates(self):
        app, ui = self.app, self.ui
        self.text(f"Tanghal Deck {ui.APP_VERSION}")
        self.text("The diagnostics report stays on this PC. It leaves out settings, lyrics and media.", muted=True)

        def export():
            target = ui.filedialog.asksaveasfilename(
                parent=self.win, title="Save TanghalDeck diagnostics", defaultextension=".txt",
                initialfile="TanghalDeck_Diagnostics.txt", filetypes=[("Text report", "*.txt")])
            if not target:
                return
            try:
                saved = ui.diagnostics.create_diagnostics_report(target)
                messagebox.showinfo("Diagnostics exported", f"Saved to:\n{saved}", parent=self.win)
            except Exception as error:
                messagebox.showerror("Diagnostics", f"Could not create the report:\n{error}", parent=self.win)
        self.buttons(("Check for updates", self.owned(app.check_for_updates)), ("Export diagnostics report…", export))


def open_window(app, ui):
    center = getattr(app, "system_center", None)
    if center is not None and center.win.winfo_exists():
        center.win.lift()
        center.win.focus_force()
        return center
    app.system_center = Center(app, ui)
    return app.system_center
