"""Play one VST3 instrument from MIDI, on-screen keys or the computer keyboard."""
import base64
import json
import os
import socket
import sys
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np

import midi_control
import mixer_link
import plugin_manager
import preset_library
import setups
import track_mixer
import studio_widgets as ui
import instrument_menu
import vst_host

RATE = 48000
PC_KEYS = "awsedftgyhujk"          # one octave, C to C
BLACK = {1, 3, 6, 8, 10}


class Engine:
    muted = False

    """MIDI queue in, audio blocks out. No UI, so it can be tested."""

    def __init__(self, sample_rate=RATE):
        self.rate, self.plugin, self.volume, self.error = sample_rate, None, 0.8, ""
        self.queue = deque()
        self.channel, self.transpose, self.pan = 0, 0, 0.0    # channel 0 = all
        self.effects, self.sounding, self.on = [], {}, True
        self.bypass, self.bypassed = False, set()
        self.log, self.hits, self.lock = deque(maxlen=6), 0, threading.RLock()

    def send(self, *data):
        self.queue.append(bytes(data))

    def feed(self, packed):
        """Take a packed Windows MIDI value. True means the instrument used it."""
        status, d1, d2 = packed & 0xFF, (packed >> 8) & 0x7F, (packed >> 16) & 0x7F
        kind = status & 0xF0
        # notes, bend, aftertouch, mod wheel, expression and sustain
        if self.plugin is None or not (kind in (0x80, 0x90, 0xA0, 0xD0, 0xE0) or (kind == 0xB0 and d1 in (1, 11, 64))):
            return False
        if self.channel and (status & 0x0F) != self.channel - 1:
            return False
        if not self.on and kind == 0x90 and d2:
            return True                      # switched off: no new notes, old ones ring out
        name = {0x80: "Off", 0x90: "On", 0xA0: "Poly AT", 0xB0: "CC", 0xD0: "Pressure", 0xE0: "Bend"}[kind]
        self.log.append(f"ch {(status & 15) + 1}  {name}  {d1}  {d2}")
        self.hits += 1
        if kind in (0x80, 0x90):
            key = (status & 15, d1)
            if kind == 0x90 and d2:
                d1 = self.sounding[key] = max(0, min(127, d1 + self.transpose))
            else:
                d1 = self.sounding.pop(key, d1)
        self.send(*((status, d1) if kind == 0xD0 else (status, d1, d2)))   # pressure is 2 bytes
        return True

    def panic(self):
        self.queue.clear()
        self.sounding.clear()
        for channel in range(16):
            for control in (64, 120, 123):
                self.send(0xB0 | channel, control, 0)

    def render(self, frames):
        silence = np.zeros((frames, 2), dtype=np.float32)
        if self.plugin is None:
            return silence
        messages = []
        while self.queue:
            messages.append((self.queue.popleft(), 0.0))
        try:
          with self.lock:
            plugin = self.plugin
            if plugin is None:                   # cleared while we waited for the lock
                return silence
            audio = plugin(messages, duration=frames / self.rate, sample_rate=self.rate,
                                num_channels=2, buffer_size=frames, reset=False)
            count = min(frames, audio.shape[1])
            main = audio[:2]                     # multi-output kits: the first pair is the main mix
            silence[:count] = main.T[:count]
            for effect in [e for e in self.effects if e not in self.bypassed]:
                try:
                    wet = effect.process(silence.T, self.rate, buffer_size=frames, reset=False).T
                    silence = np.zeros_like(silence)
                    silence[:len(wet)] = wet[:frames]
                except Exception as exc:
                    self.effects.remove(effect)
                    self.error = f"Effect removed: {exc}"
        except Exception as exc:
            self.error, self.plugin = f"Instrument stopped: {exc}", None
        out = (np.nan_to_num(silence) * (0.0 if self.bypass or self.muted else self.volume)
               * np.array([min(1, 1 - self.pan), min(1, 1 + self.pan)], dtype=np.float32))
        if self.volume > 1:      # boost above 100%: round off the peaks instead of cracking
            over = np.maximum(np.abs(out) - 0.8, 0)
            out = np.sign(out) * (np.minimum(np.abs(out), 0.8) + 0.2 * np.tanh(over / 0.2))
        return np.clip(out, -1.0, 1.0)


TRACKS = 5
DEFAULTS = {"channel": 0, "transpose": 0, "volume": 80, "pan": 0}


class Track:
    peak = 0.0

    def __init__(self, data):
        self.midi, self.out = data.get("midi", ""), data.get("out", "")
        self.engine = Engine()
        self.path, self.state = data.get("path", ""), data.get("state", "")
        self.fx, self.fx_loaded = data.get("effects", []), {}
        self.settings = {k: data.get(k, d) for k, d in DEFAULTS.items()}
        self.engine.on = data.get("on", True)
        self.engine.bypass = data.get("bypass", False)
        self.engine.muted = data.get("mute", False)
        self.apply()

    def apply(self):
        e, v = self.engine, self.settings
        e.channel, e.transpose = v["channel"], v["transpose"]
        e.volume, e.pan = v["volume"] / 100, v["pan"] / 100

    def data(self):
        return dict(self.settings, midi=self.midi, out=self.out, mute=self.engine.muted, path=self.path, state=self.state, effects=self.fx, on=self.engine.on, bypass=self.engine.bypass)


class Rack:
    peak, rate = 0.0, RATE

    """Several instrument tracks mixed to one output."""

    def __init__(self, saved=(), fill=True):
        saved = list(saved)[:16]
        empty = max(0, TRACKS - len(saved)) if fill else 0
        self.tracks = [Track(d) for d in saved + [{}] * empty]
        self.master, self.muted, self.load = 1.0, False, 0.0

    def add_track(self, data=None):
        """Append an independent instrument track; existing tracks remain untouched."""
        track = Track(data or {})
        self.tracks.append(track)
        return track

    def feed(self, packed, source=""):
        base = source.rsplit(" [", 1)[0]
        return any([t.engine.feed(packed) for t in self.tracks      # every matching track hears it
                    if not t.midi or t.midi.rsplit(" [", 1)[0] == base])

    def only(self, index):
        for i, track in enumerate(self.tracks):
            track.engine.on = i == index

    def panic(self):
        for track in self.tracks:
            track.engine.panic()

    def render(self, frames, tracks=None, main=True):
        start = time.perf_counter()
        mix = np.zeros((frames, 2), dtype=np.float32)
        for track in self.tracks if tracks is None else tracks:
            audio = track.engine.render(frames)
            track.peak = float(np.abs(audio).max(initial=0))
            mix += audio
        if main:
            self.load = (time.perf_counter() - start) * self.rate / frames
        bus = getattr(self, "fx_bus", None)        # recommended effects picked beside the piano
        if main and bus is not None:
            try:
                mix = bus.process(mix.T, RATE, reset=False).T
            except Exception:
                self.fx_bus = None
        out = np.clip(mix * (0.0 if self.muted else self.master), -1.0, 1.0).astype(np.float32)
        if main:
            self.peak = float(np.abs(out).max(initial=0))
        return out


ACTIONS = ("Master volume", "Track volume", "Emergency mute", "Track on/off", "Bypass instrument",
           "Bypass effect", "Next saved sound", "Previous saved sound",
           *(f"Play only track {i + 1}" for i in range(TRACKS)))


def learn_key(packed):
    """(key, value) for a note or control message; value 0 for a release."""
    kind, channel = packed & 0xF0, packed & 0x0F
    number, value = (packed >> 8) & 0x7F, (packed >> 16) & 0x7F
    if kind in (0x80, 0x90):
        return f"note:{channel}:{number}", value if kind == 0x90 else 0
    return (f"cc:{channel}:{number}", value) if kind == 0xB0 else (None, 0)


def remote_action(message):
    """The instrument action for a browser remote message, or None."""
    action, _, track = message.partition(":")
    if action == "track":
        return f"Play only track {track}" if track in [str(i + 1) for i in range(TRACKS)] else None
    return {"next": "Next saved sound", "previous": "Previous saved sound", "mute": "Emergency mute"}.get(action)


def load_instrument(path):
    from pedalboard import load_plugin
    plugin = vst_host.load_plugin_fast(path, instrument=True)
    if not plugin.is_instrument:
        raise ValueError("This VST3 is an effect, not an instrument.")
    return plugin


def state_of(plugin):
    return base64.b64encode(plugin.raw_state).decode("ascii")


def restore(plugin, state):
    if state:
        plugin.raw_state = base64.b64decode(state)


class InstrumentWindow(tk.Toplevel):
    current = None
    hidden = False      # True when the new interface is used: this Tk window never shows
    warnings = None     # errors raised while it is still being built, for the new interface to show
    on_show = None      # the new interface puts its own "bring the window forward" here
    track = property(lambda self: self.rack.tracks[self.index])
    engine = property(lambda self: self.track.engine)
    fx = property(lambda self: self.track.fx)
    fx_loaded = property(lambda self: self.track.fx_loaded)
    path = property(lambda self: self.track.path, lambda self, v: setattr(self.track, "path", v))
    state = property(lambda self: self.track.state, lambda self, v: setattr(self.track, "state", v))

    def __init__(self, master, midi):
        if InstrumentWindow.current and InstrumentWindow.current.winfo_exists():
            InstrumentWindow.current.lift()
            raise RuntimeError("Virtual Instruments is already open")
        super().__init__(master)
        InstrumentWindow.current = self
        if self.hidden:
            self.withdraw()
            self.warnings = []
        if len(sys.argv) > 3:
            self.configure(bg=ui.BG)
        self.title("Virtual Instruments")
        self.midi, self.stream, self.streams = midi, None, []
        self.file = midi.config_path.with_name("instrument.json")
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
        except Exception:
            saved = {}
        self.rack, self.index = Rack(saved.get("tracks") or [saved], fill=not saved.get("tracks")), 0    # old one-instrument file: track 1
        self.extras, self.held = [], {}
        self.learn, self.learning, self.actions = saved.get("learn", {}), None, deque()
        self.library = preset_library.Library(self.file.with_name("presets.json"))
        midi.callback = lambda action: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(
            str(action).encode("utf-8"), ("127.0.0.1", 47816))
        self.link, self.to_studio = mixer_link.Sender(), False
        self.manager = plugin_manager.Manager(self.file.with_name("plugins.json"))
        self.plugins = self.known_instruments()
        self.status = tk.StringVar(value="Load a VST3 instrument.")
        number = lambda key, default: tk.IntVar(value=saved.get(key, default))
        self.vars = {k: number(k, d) for k, d in (("octave", 4), ("velocity", 100), ("studio", 0), ("master", 100))}
        self.vars.update({k: tk.IntVar(value=v) for k, v in self.track.settings.items()})

        instrument_menu.build(self)
        status = ttk.Frame(self, padding=(10, 3))
        status.pack(side="bottom", fill="x")
        ttk.Label(status, textvariable=self.status).pack(side="left")
        self.latency = tk.StringVar(value="Latency: -")
        ttk.Label(status, textvariable=self.latency).pack(side="right")
        bottom = ttk.LabelFrame(self, text="LIVE, SETUPS AND DEVICES", padding=10)
        bottom.pack(side="bottom", fill="x", padx=5, pady=5)
        left = ttk.LabelFrame(self, text="TRACKS", padding=10)
        left.pack(side="left", fill="y", padx=5, pady=5)
        right = ttk.LabelFrame(self, text="MIX AND EFFECTS", padding=10)
        right.pack(side="right", fill="y", padx=5, pady=5)
        center = ttk.LabelFrame(self, text="INSTRUMENT WORKSTATION", padding=10)
        center.pack(side="left", fill="both", expand=True, padx=5, pady=5)
        area = center

        def row(*buttons):
            frame = ttk.Frame(area, padding=3)
            frame.pack(fill="x")
            for n, (text, command) in enumerate(buttons):
                button = ttk.Button(frame, text=text, command=command)
                if area is right:
                    button.grid(row=n // 2, column=n % 2, sticky="ew", padx=2, pady=2)
                else:
                    button.pack(side="left", padx=2)
            return frame

        def combo(parent, values, value, width=34):
            box = ttk.Combobox(parent, values=values, state="readonly", width=width)
            box.set(value)
            box.pack(side="left", padx=2)
            return box

        area = left
        tracks = row()
        self.picked = tk.IntVar(value=0)
        self.on = [tk.BooleanVar(value=track.engine.on) for track in self.rack.tracks]
        self.track_buttons = []
        self.cards, self.bars = [], []
        for i in range(min(TRACKS, len(self.rack.tracks))):
            box = tk.Frame(tracks, bg=ui.CARD, highlightthickness=1, highlightbackground=ui.LINE, padx=6, pady=2)
            box.pack(side="top", fill="x", pady=2)
            button = ttk.Radiobutton(box, text=f"Track {i + 1} (F{i + 1})", variable=self.picked, value=i,
                                     width=18, style="Card.TRadiobutton", command=lambda i=i: self.select(i))
            button.pack(anchor="w")
            self.track_buttons.append(button)
            line = tk.Frame(box, bg=ui.CARD)
            line.pack(fill="x")
            muted = tk.BooleanVar(value=self.rack.tracks[i].engine.muted)
            ttk.Checkbutton(line, text="M", style="Toolbutton", variable=muted,
                            command=lambda i=i, v=muted: setattr(self.rack.tracks[i].engine, "muted", v.get())
                            ).pack(side="left", padx=(0, 4))
            ttk.Button(line, text="S", width=3, command=lambda i=i: self.solo(i)).pack(side="left")
            ttk.Checkbutton(line, text="On", style="Toolbutton", variable=self.on[i],
                            command=lambda i=i: setattr(self.rack.tracks[i].engine, "on", self.on[i].get())
                            ).pack(side="left", padx=4)
            bar = tk.Canvas(line, width=70, height=6, bg=ui.BG, highlightthickness=0)
            bar.pack(side="right")
            bar.create_rectangle(0, 0, 0, 6, width=0, fill=ui.BLUE, tags="bar")
            self.cards.append(box)
            self.bars.append(bar)
            self.bind(f"<F{i + 1}>", lambda e, i=i: self.solo(i))
        area = center
        switches = row(("▶ Play only this track", lambda: self.solo(self.index)), ("✕ Clear track", self.clear))
        self.bypass = tk.BooleanVar(value=self.engine.bypass)
        self.sustain = tk.BooleanVar()
        ttk.Checkbutton(switches, text="Bypass instrument", variable=self.bypass,
                        command=lambda: setattr(self.engine, "bypass", self.bypass.get())).pack(side="left", padx=6)
        ttk.Checkbutton(switches, text="Sustain", variable=self.sustain,
                        command=lambda: self.engine.send(0xB0, 64, 127 * self.sustain.get())).pack(side="left")
        sounds = row()
        for text, delta, key in (("◀ Previous sound", -1, "<Prior>"), ("Next sound ▶", 1, "<Next>")):
            ttk.Button(sounds, text=text, width=20,
                       command=lambda d=delta: self.step_sound(d)).pack(side="left", padx=2)
            self.bind(key, lambda e, d=delta: self.step_sound(d))
        area = bottom
        saved_setups = row()
        ttk.Label(saved_setups, text="Setup").pack(side="left")
        self.next_setup = None
        self.setup = ttk.Combobox(saved_setups, values=setups.names(self.file), width=24)
        self.setup.set(saved.get("setup", ""))
        self.setup.pack(side="left", padx=4)
        for text, command in (("Load", self.load_setup), ("Save", self.save_setup),
                              ("Open on startup", lambda: self.start_with(self.setup.get())),
                              ("No startup", lambda: self.start_with(""))):
            ttk.Button(saved_setups, text=text, command=command).pack(side="left", padx=2)
        live = row()
        ttk.Label(live, text="Master").pack(side="left")
        ui.Slider(live, self.vars["master"], 0, 100).pack(side="left")
        ttk.Label(live, textvariable=self.vars["master"], width=4).pack(side="left")
        self.emergency = tk.Button(live, text="EMERGENCY MUTE", bg="#b00020", fg="white", relief="flat", bd=0, padx=14, pady=7, command=self.mute_all)
        self.emergency.pack(side="left", padx=8)
        self.meter = tk.StringVar()
        ttk.Label(live, textvariable=self.meter).pack(side="left")
        self.level = tk.Canvas(live, width=160, height=14, bg="#090D16", highlightthickness=0)
        self.level.pack(side="left", padx=8)
        self.level.create_rectangle(0, 0, 0, 14, width=0, tags="bar")

        area = center
        learning = row()
        self.action = combo(learning, ACTIONS, ACTIONS[0], 22)
        for text, command in (("MIDI Learn", self.start_learn), ("Clear learned", self.learn.clear),
                              ("Preset library…", self.open_library),
                              ("Plugin manager…", self.open_manager),
                              ("Mixer…", lambda: track_mixer.open_window(self))):
            ttk.Button(learning, text=text, command=command).pack(side="left", padx=2)

        shelf = row()
        self.view = combo(shelf, ("All", "Favorites", *preset_library.CATEGORIES), "All", 12)
        self.view.bind("<<ComboboxSelected>>", lambda e: self.list_instruments())
        ttk.Button(shelf, text="★ Favorite", command=self.star).pack(side="left", padx=2)
        ttk.Label(shelf, text="Category").pack(side="left", padx=4)
        self.category = combo(shelf, preset_library.CATEGORIES, "", 10)
        self.category.bind("<<ComboboxSelected>>", lambda e: self.mark_plugin(category=self.category.get()))
        self.choice = combo(row(), [p["name"] for p in self.plugins], "")
        row(("Load", self.load_selected), ("Browse…", self.browse), ("Plugin window", lambda: self.edit(self.engine.plugin)),
            ("Load preset…", self.load_preset), ("Save preset…", self.save_preset))

        area = right
        self.effect_list = combo(row(), [], "No effects")
        row(("Add effect…", self.add_effect), ("Edit effect", self.edit_effect), ("Remove effect", self.remove_effect), ("Bypass effect", self.bypass_effect))

        try:
            import sounddevice as sd
            self.list_outputs(sd)
        except Exception as exc:
            self.outputs = {}
            self.status.set(f"Audio unavailable: {exc}")
        area = bottom
        audio = row()
        wanted = saved.get("output", "")
        self.output = combo(audio, ["Default output", *self.outputs], wanted or "Default output")
        self.block = combo(audio, (64, 128, 256, 512, 1024), saved.get("block", 256), 6)
        ttk.Label(audio, text="Sample rate").pack(side="left", padx=6)
        self.rate = combo(audio, (44100, 48000, 96000), saved.get("rate", RATE), 7)
        for box in (self.output, self.block, self.rate):
            box.bind("<<ComboboxSelected>>", lambda e: (self.start_audio(), self.save()))
        ttk.Checkbutton(row(), text="Sound out through Live Studio only (more delay; Live Studio must be open)",
                        variable=self.vars["studio"]).pack(side="left")

        midi_row = row()
        ports = midi.available_ports()
        self.ports = tk.Listbox(midi_row, selectmode="multiple", exportselection=False, height=2, width=36)
        self.ports.pack(side="left")
        for i, name in enumerate(ports):
            self.ports.insert("end", name)
            if name in saved.get("ports", []) or name == midi.port_name:
                self.ports.selection_set(i)
        ttk.Button(midi_row, text="Connect selected", command=self.connect).pack(side="left", padx=4)
        self.monitor = tk.StringVar()
        ttk.Label(midi_row, textvariable=self.monitor, font="TkFixedFont", width=22).pack(side="left")

        limits = {"octave": (1, 7), "velocity": (1, 127), "channel": (0, 16), "transpose": (-24, 24)}
        area = right
        numbers = row()
        for key, (low, high) in limits.items():
            line = ttk.Frame(numbers)
            line.pack(fill="x")
            ttk.Label(line, text=key.title(), width=10).pack(side="left")
            ttk.Spinbox(line, textvariable=self.vars[key], from_=low, to=high, width=5).pack(side="left", pady=2)
        levels = row()
        side = ttk.Frame(levels)
        side.pack(side="right", padx=4)
        ui.Slider(side, self.vars["volume"], 0, 100, 160, vertical=True).pack(side="left")
        self.upright = ui.Meter(side, 160)
        self.upright.pack(side="left")
        for key, low, high in (("volume", 0, 100), ("pan", -100, 100)):
            ttk.Label(levels, text=key.title()).pack(anchor="w")
            ui.Slider(levels, self.vars[key], low, high, 220).pack(anchor="w")
            ttk.Label(levels, textvariable=self.vars[key]).pack(anchor="e")
        ttk.Button(levels, text="STOP ALL", style="Danger.TButton", command=self.rack.panic).pack(fill="x", pady=4)
        ttk.Label(levels, text="(Channel 0 = all)").pack()

        keys = ttk.Frame(center)
        keys.pack(padx=6, pady=4)
        ui.Wheel(keys, "PITCH", lambda v: self.engine.send(0xE0, 0, v), spring=True).pack(side="left")
        ui.Wheel(keys, "MOD", lambda v: self.engine.send(0xB0, 1, v)).pack(side="left", padx=4)
        self.canvas = tk.Canvas(keys, width=754, height=130, bg=ui.BG, highlightthickness=0)
        self.canvas.pack(side="left")
        x, blacks, self.colours = 0, [], {}
        for step in range(49):
            if step % 12 in BLACK:
                blacks.append((step, x - 8))
            else:
                self.draw_key(step, x, 26, 130, "white")
                x += 26
        for step, left in blacks:
            self.draw_key(step, left, 16, 80, "black")

        self.bind("<KeyPress>", self.key_down)
        self.bind("<KeyRelease>", lambda e: self.release("pc" + e.keysym.lower()))
        self.bind("<FocusOut>", lambda e: ([self.release(s) for s in list(self.held)],
                                          self.after(150, lambda: self.focus_displayof() is None and self.save())))
        self.protocol("WM_DELETE_WINDOW", self.close)
        midi.raw = self.on_midi
        self.inbox = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)     # browser remote
        try:
            self.inbox.bind(("127.0.0.1", 47817))
        except OSError:
            self.status.set("Browser remote unavailable: port 47817 is in use.")
        self.inbox.setblocking(False)
        if ports and not self.ports.curselection():
            self.ports.selection_set(0)
        self.known_ports, self.ticks, self.heard = ports, 0, 0.0
        self.connect()
        self.wanted |= {n.rsplit(" [", 1)[0] for n in saved.get("ports", [])}
        self.tick()
        self.after(300, self.load_tracks)    # the window opens first, then the plugins load
        self.maximize()
        ui.dark_title(self)

    def load_tracks(self):
        """Load every track's saved effects and instrument, then return to the chosen track."""
        chosen = self.index
        for i in range(len(self.rack.tracks)):
            self.select(i)
            for item in list(self.fx):
                self.load_effect(item)
            if self.path:
                self.load(self.path, self.state)
        self.select(chosen)

    def maximize(self):
        if self.hidden:
            return                       # maximizing would show it again
        try:
            self.wm_state("zoomed")
        except tk.TclError:
            pass                         # not supported on this system

    def store(self):
        for key in DEFAULTS:
            self.track.settings[key] = self.value(key)
        self.track.apply()

    def select(self, index):
        for source in list(self.held):
            self.release(source)
        self.store()
        if self.sustain.get():
            self.engine.send(0xB0, 64, 0)
            self.sustain.set(False)
        self.show_track(index)

    def show_track(self, index):
        self.index = index
        self.bypass.set(self.engine.bypass)
        self.picked.set(index)
        for key in DEFAULTS:
            self.vars[key].set(self.track.settings[key])
        self.choice.set(Path(self.path).stem if self.path else "")
        self.show_effects()

    def delete_track(self, index):
        """Remove one track for good. The last remaining track cannot be removed."""
        tracks = self.rack.tracks
        if len(tracks) < 2 or not 0 <= index < len(tracks):
            return False
        self.select(self.index)              # let go of held notes and keep the current settings
        current = self.track
        self.stop_audio()
        gone = tracks.pop(index)
        self.on.pop(index)
        gone.engine.panic()
        self.show_track(tracks.index(current) if current is not gone else min(index, len(tracks) - 1))
        self.save()
        self.start_audio()
        return True

    def solo(self, index):
        if not 0 <= index < len(self.rack.tracks):
            return                           # F key, pad or remote for a deleted track
        self.select(index)
        self.rack.only(index)
        for i, var in enumerate(self.on):
            var.set(i == index)

    def clear(self):
        with self.engine.lock:
            self.engine.plugin = None
            self.engine.effects.clear()
        self.path = self.state = ""
        self.fx.clear()
        self.fx_loaded.clear()
        self.select(self.index)
        self.save()

    def mute_all(self):
        self.rack.muted = not self.rack.muted
        if self.rack.muted:
            self.rack.panic()
        self.emergency.config(text="MUTED: click to restore" if self.rack.muted else "EMERGENCY MUTE")

    def draw_key(self, step, x, width, height, colour):
        tag = f"k{step}"
        self.colours[step] = colour
        self.canvas.create_rectangle(x, 0, x + width, height, fill=colour, outline="#333", tags=tag)
        self.canvas.tag_bind(tag, "<ButtonPress-1>", lambda e: self.press("mouse", step))
        self.canvas.tag_bind(tag, "<ButtonRelease-1>", lambda e: self.release("mouse"))

    def value(self, key):
        try:
            return self.vars[key].get()
        except tk.TclError:                       # box is empty while typing
            return 0

    def press(self, source, step):
        if source in self.held:
            return
        note = max(0, min(127, (self.value("octave") + 1) * 12 + step))
        channel = max(0, self.value("channel") - 1)
        self.held[source] = (channel, note)
        velocity = max(1, min(127, self.value("velocity")))
        self.rack.feed(0x90 | channel | note << 8 | velocity << 16)

    def release(self, source):
        if source in self.held:
            channel, note = self.held.pop(source)
            self.rack.feed(0x80 | channel | note << 8)

    def key_down(self, event):
        key = event.keysym.lower()
        if len(key) == 1 and key in PC_KEYS:
            self.press("pc" + key, PC_KEYS.index(key))

    def ask(self, kind, ext, save=False):
        dialog = filedialog.asksaveasfilename if save else filedialog.askopenfilename
        return dialog(parent=self, filetypes=[(kind, "*" + ext)], defaultextension=ext)

    def fail(self, text):
        self.status.set(text)
        if self.warnings is not None:    # the new interface shows it once it is open
            return self.warnings.append(text)
        messagebox.showerror("Virtual Instruments", text, parent=self)

    def browse(self):
        path = self.ask("VST3", ".vst3")
        if path:
            self.load(path)

    def load_selected(self):
        if self.choice.current() >= 0:
            self.load(self.plugins[self.choice.current()]["path"])

    def load(self, path, state=""):
        if not self.manager.usable(path):
            return self.fail(f"This plugin is disabled in Plugin Manager: {path}")
        marker = self.file.with_name("instrument.loading")
        if marker.exists() and marker.read_text(encoding="utf-8") == path:
            marker.unlink()
            return self.fail(f"Skipped {path}: the program closed while loading it last time. Load it again to retry.")
        if not state and path == self.path and not self.engine.plugin:
            state = self.state           # retrying this track's plugin keeps its saved sound
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(path, encoding="utf-8")
            plugin = load_instrument(path)
        except Exception as exc:
            marker.unlink(missing_ok=True)
            return self.fail(f"Could not load {path}: {exc}")
        try:
            restore(plugin, state)
        except Exception as exc:
            self.status.set(f"Saved sound not restored: {exc}")
        marker.unlink(missing_ok=True)
        with self.engine.lock:
            self.engine.plugin, self.engine.error = plugin, ""
        self.path = path
        self.manager.remember(path)              # plugins opened with Browse join the Sound list
        self.choice.set(Path(path).stem)
        if not (self.stream and self.stream.active):
            self.start_audio()
        self.save()

    def load_preset(self):
        path = self.engine.plugin and self.ask("Preset", ".vstpreset")
        if path:
            try:
                with self.engine.lock:
                    self.engine.plugin.load_preset(path)
                self.save()
            except Exception as exc:
                self.fail(f"Preset not loaded: {exc}")

    def save_preset(self):
        path = self.engine.plugin and self.ask("VST3 preset", ".vstpreset", save=True)
        if path:
            try:
                with self.engine.lock:
                    Path(path).write_bytes(self.engine.plugin.preset_data)
            except Exception as exc:
                self.fail(f"Preset not saved: {exc}")

    def edit(self, plugin):
        if plugin and messagebox.askokcancel(
                "Plugin window", "This window pauses until you close the plugin window.\n"
                "Do not open it during a live show. Continue?", parent=self):
            try:
                plugin.show_editor()
            except Exception as exc:
                self.fail(f"Plugin window failed: {exc}")
            self.save()

    def load_effect(self, item):
        try:
            from pedalboard import load_plugin
            if not self.manager.usable(item["path"]):
                raise ValueError("disabled in Plugin Manager")
            plugin = vst_host.load_plugin_fast(item["path"], instrument=False)
            if not plugin.is_effect:
                raise ValueError("not an audio effect")
            restore(plugin, item.get("state"))
            with self.engine.lock:
                self.engine.effects.append(plugin)
                if item.get("bypass"):
                    self.engine.bypassed.add(plugin)
            self.fx_loaded[id(item)] = plugin
            error = ""
        except Exception as exc:
            error = f"Effect not loaded: {item['path']} ({exc})"
            self.status.set(error)
        self.show_effects()
        return error

    def show_effects(self, index=None):
        names = [Path(i["path"]).stem + (" (not loaded)" if id(i) not in self.fx_loaded
                 else " (bypassed)" if i.get("bypass") else "") for i in self.fx]
        self.effect_list["values"] = names
        if names:
            self.effect_list.current(len(names) - 1 if index is None else index)
        else:
            self.effect_list.set("No effects")

    def bypass_effect(self):
        index = self.effect_list.current()
        if index >= 0:
            item = self.fx[index]
            item["bypass"] = not item.get("bypass")
            plugin = self.fx_loaded.get(id(item))
            if plugin is not None:
                (self.engine.bypassed.add if item["bypass"] else self.engine.bypassed.discard)(plugin)
            self.show_effects(index)
            self.save()

    def add_effect(self):
        path = self.ask("VST3 effect", ".vst3")
        if path:
            self.fx.append({"path": path, "state": ""})
            error = self.load_effect(self.fx[-1])
            if error:                    # an instrument or broken file must not stay in the chain
                self.fx.pop()
                self.show_effects()
                return self.fail(error)
            self.save()

    def edit_effect(self):
        index = self.effect_list.current()
        if index >= 0:
            self.edit(self.fx_loaded.get(id(self.fx[index])))

    def remove_effect(self):
        index = self.effect_list.current()
        if index >= 0:
            plugin = self.fx_loaded.pop(id(self.fx.pop(index)), None)
            with self.engine.lock:
                if plugin in self.engine.effects:
                    self.engine.effects.remove(plugin)
            self.show_effects()
            self.save()

    def connect(self, remember=True):
        for extra in self.extras:
            extra.disconnect()
        self.extras = []
        names = [self.ports.get(i) for i in self.ports.curselection()]
        if remember:
            self.wanted = {n.rsplit(" [", 1)[0] for n in names}
        assigned = {t.midi.rsplit(" [", 1)[0] for t in self.rack.tracks if t.midi}
        names += [p for p in self.midi.available_ports() if p.rsplit(" [", 1)[0] in assigned and p not in names]
        hear = lambda n: lambda packed: self.on_midi(packed, n)
        self.midi.raw = hear(self.midi.port_name or "")
        for name in names:
            if name == self.midi.port_name:
                continue
            device = self.midi if not self.midi.port else type(self.midi)(self.midi.callback, self.midi.config_path)
            if device is not self.midi:
                device.raw = hear(name)
                self.extras.append(device)
            else:
                device.raw = hear(name)
            ok, message = device.connect(name)
            if not ok:
                self.status.set(message)

    def on_midi(self, packed, source=""):
        key, value = learn_key(packed)
        if self.learning and key and value:
            self.learn[key], self.learning = self.learning, None
            return True
        if key in self.learn:
            self.actions.append((self.learn[key], value, key.startswith("cc")))
            return True
        message = midi_control.parse(packed)
        if message and self.midi.key_for(message) in self.midi.mappings:
            return False                          # a pad mapped in the main app
        if getattr(self, "chord_hook", None) and self.chord_hook(packed):
            return True                           # one-finger chord mode took the key
        return self.rack.feed(packed, source)

    def start_learn(self):
        self.learning = self.action.get()
        self.status.set(f"Move a knob or press a pad for: {self.learning}")

    def run_action(self, action, value, is_cc):
        if action.endswith("volume"):
            self.vars["master" if action.startswith("Master") else "volume"].set(round(value * 100 / 127))
        elif value < (64 if is_cc else 1):
            return                                # button released
        elif action == "Emergency mute":
            self.mute_all()
        elif action == "Track on/off":
            self.on[self.index].set(not self.engine.on)
            self.engine.on = self.on[self.index].get()
        elif action == "Bypass instrument":
            self.engine.bypass = not self.engine.bypass
            self.bypass.set(self.engine.bypass)
        elif action == "Bypass effect":
            self.bypass_effect()
        elif action.endswith("saved sound"):
            self.step_sound(1 if action.startswith("Next") else -1)
        elif action.startswith("Play only track"):
            self.solo(int(action.split()[-1]) - 1)

    def state_now(self):
        return state_of(self.engine.plugin)

    def open_manager(self):
        plugin_manager.open_window(self, self.manager, self.list_instruments)

    def known_instruments(self):
        if not self.manager.instruments():
            self.manager.seed(vst_host.scan_vst3_plugins(self.manager.folders))
        return self.manager.instruments()

    def list_instruments(self):
        self.known_instruments()
        view = self.view.get()
        self.plugins = self.manager.filtered(view)
        self.choice["values"] = [p["name"] for p in self.plugins]
        loaded = [p["name"] for p in self.plugins if p["path"] == self.path]
        self.choice.set(loaded[0] if loaded else "")
        if not self.plugins:
            self.status.set(f"No instruments in {view}. Choose All, then use Favorite or Category to add some.")

    def mark_plugin(self, **change):
        index = self.choice.current()
        path = self.plugins[index]["path"] if index >= 0 else self.path
        if path not in self.manager.plugins:
            return self.status.set("Choose an instrument first, or scan it in Plugin manager.")
        self.manager.mark(path, **change)
        self.status.set(f"Updated: {Path(path).stem}")

    def star(self):
        index = self.choice.current()
        path = self.plugins[index]["path"] if index >= 0 else self.path
        self.mark_plugin(favorite=not self.manager.plugins.get(path, {}).get("favorite"))

    def apply_sound(self, item):
        self.track.sound = item
        if self.engine.plugin and item["path"] == self.path:
            try:
                with self.engine.lock:
                    restore(self.engine.plugin, item["state"])
                self.save()
            except Exception as exc:
                self.fail(f"Sound not loaded: {exc}")
        else:
            self.load(item["path"], item["state"])
        self.status.set(f"Track {self.index + 1}: {item['name']}")

    def step_sound(self, delta):
        item = self.library.step(getattr(self.track, "sound", None), delta)
        if item:
            self.apply_sound(item)
        else:
            self.status.set("No saved sounds yet. Add one in Preset library.")

    def name_tracks(self):
        for i, (button, track) in enumerate(zip(self.track_buttons, self.rack.tracks)):
            name = Path(track.path).stem[:16] if track.path else "Empty"
            button.configure(text=f"Track {i + 1} (F{i + 1})\n{name}")

    def open_library(self):
        def current():
            if not self.engine.plugin:
                return self.status.set("Load an instrument first.")
            with self.engine.lock:
                return self.path, state_of(self.engine.plugin)

        preset_library.open_window(self, self.library, current, self.apply_sound)

    def reconnect(self):
        """Bring MIDI and audio devices back after they are unplugged."""
        ports = self.midi.available_ports()
        if ports != self.known_ports:
            self.known_ports = ports
            self.ports.delete(0, "end")
            for i, name in enumerate(ports):
                self.ports.insert("end", name)
                if name.rsplit(" [", 1)[0] in self.wanted:
                    self.ports.selection_set(i)
            self.midi.disconnect()
            self.connect(remember=False)
        dead = not (self.stream and self.stream.active) or time.monotonic() - self.heard > 2 or any(not s.active for s in self.streams)
        if dead and any(t.engine.plugin for t in self.rack.tracks):
            self.stop_audio()
            try:
                import sounddevice as sd
                sd._terminate()                  # PortAudio only sees new devices after a restart
                sd._initialize()
                self.list_outputs(sd)
            except Exception as exc:
                self.status.set(f"Audio unavailable: {exc}")
            self.start_audio()

    def list_outputs(self, sd):
        apis = sd.query_hostapis()
        self.outputs = {f"{d['name']} ({apis[d['hostapi']]['name']})": i
                        for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] >= 2}

    def save_setup(self):
        self.save()
        try:
            name = setups.store(self.file, self.setup.get())
        except (OSError, ValueError) as exc:
            return self.fail(f"Setup not saved: {exc}")
        self.setup.set(name)
        self.setup["values"] = setups.names(self.file)
        self.save()
        setups.store(self.file, name)
        self.status.set(f"Saved setup: {name}")

    def load_setup(self):
        if self.setup.get() not in setups.names(self.file):
            return self.status.set("Choose a saved setup first.")
        self.next_setup = self.setup.get()
        self.close()                     # run() applies it and reopens the window

    def start_with(self, name):
        if name and name not in setups.names(self.file):
            return self.status.set("Save the setup first.")
        setups.set_startup(self.file, name)
        self.status.set(f"Opens with TanghalDeck: {name}" if name else "Startup setup turned off.")

    def save(self):
        try:
            self.store()
            for track in self.rack.tracks:
                with track.engine.lock:
                    if track.engine.plugin:
                        track.state = state_of(track.engine.plugin)
                    for item in track.fx:
                        if id(item) in track.fx_loaded:
                            item["state"] = state_of(track.fx_loaded[id(item)])
            data = {k: self.value(k) for k in self.vars if k not in DEFAULTS}
            data.update(setup=self.setup.get(), learn=self.learn, tracks=[t.data() for t in self.rack.tracks], output=self.output.get(),
                        block=int(self.block.get()), rate=int(self.rate.get()),
                        ports=[self.ports.get(i) for i in self.ports.curselection()])
            temp = self.file.with_suffix(".tmp")
            self.file.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps(data), encoding="utf-8")
            temp.replace(self.file)
        except Exception as exc:
            self.status.set(f"Setup not saved: {exc}")

    def start_audio(self):
        self.stop_audio()
        if not any(t.engine.plugin for t in self.rack.tracks):
            return
        try:
            import sounddevice as sd

            chosen = self.output.get()
            if chosen != "Default output" and chosen not in self.outputs:
                self.status.set(f"Waiting for {chosen}…")
                return

            rate = self.rack.rate = int(self.rate.get())
            for track in self.rack.tracks:
                track.engine.rate = rate

            own = {}
            for track in self.rack.tracks:
                key = track.out if track.out in self.outputs and track.out != chosen else None
                own.setdefault(key, []).append(track)

            def callback(out, frames, timing, state):
                self.heard = time.monotonic()
                block = self.rack.render(frames, own.get(None, []))
                studio = self.to_studio and rate == RATE     # Live Studio takes 48 kHz only
                if rate == RATE:
                    self.link.send(block, studio)
                out[:] = 0 if studio else block

            self.stream = sd.OutputStream(
                samplerate=rate, channels=2, dtype="float32", latency="low",
                blocksize=int(self.block.get()), callback=callback,
                device=self.outputs.get(self.output.get()))
            self.heard = time.monotonic()
            self.stream.start()
            self.status.set(f"Ready. Output latency about {self.stream.latency * 1000:.0f} ms.")
            for label, tracks in own.items():
                if label is None:
                    continue
                extra = sd.OutputStream(
                    samplerate=rate, channels=2, dtype="float32", latency="low",
                    blocksize=int(self.block.get()), device=self.outputs[label],
                    callback=lambda out, frames, timing, state, t=tracks:
                        out.__setitem__(slice(None), self.rack.render(frames, t, main=False)))
                self.streams.append(extra)
                extra.start()
        except Exception as exc:
            self.status.set(f"Could not start audio: {exc}")

    def stop_audio(self):
        stream, self.stream = self.stream, None
        if stream:
            stream.close()
        while self.streams:
            self.streams.pop().close()

    def tick(self):
        engine = self.engine
        self.name_tracks()
        live = bool(self.stream and self.stream.active)
        self.latency.set(f"Latency: {self.stream.latency * 1000:.1f} ms  |  Audio running" if live
                         else "Latency: -  |  Audio stopped")
        self.upright.set(self.track.peak if live else 0.0)
        for i, (card, bar, track) in enumerate(zip(self.cards, self.bars, self.rack.tracks)):
            card.configure(highlightbackground=ui.BLUE if i == self.index else ui.LINE)
            bar.coords("bar", 0, 0, 70 * min(1.0, track.peak if self.stream else 0.0), 6)
        try:
            data, sender = self.inbox.recvfrom(64)
            action = remote_action(data.decode("utf-8", "replace"))
            if data == b"show":          # TanghalDeck's button was clicked while this is open
                self.inbox.sendto(b"ok", sender)
                if self.on_show:
                    self.on_show()
                else:
                    self.deiconify()
                    self.lift()
            elif action:
                self.actions.append((action, 127, False))
        except OSError:
            pass                         # nothing waiting
        while self.actions:
            self.run_action(*self.actions.popleft())
        self.ticks += 1
        if self.ticks % 20 == 0:
            self.reconnect()
        lit = {note for _, note in [*self.held.values(), *list(engine.sounding)]}
        for step, colour in self.colours.items():
            self.canvas.itemconfig(f"k{step}", fill="#ffa000" if (self.value("octave") + 1) * 12 + step in lit else colour)
        self.store()
        self.rack.master = self.value("master") / 100
        audio = "audio running" if self.stream and self.stream.active else "audio stopped"
        peak = self.rack.peak if self.stream and self.stream.active else 0.0
        self.level.coords("bar", 0, 0, 160 * peak, 14)
        self.level.itemconfig("bar", fill="#e5484d" if peak > 0.98 else "#DDAA36" if peak > 0.7 else "#30a46c")
        self.meter.set(f"CPU {self.rack.load:.0%} of buffer, {audio}")
        self.to_studio = bool(self.value("studio"))
        light = "●" if engine.hits != getattr(self, "seen", 0) else "○"
        self.seen = engine.hits
        self.monitor.set("\n".join([f"{light} MIDI", *list(engine.log)[-3:]]))
        if engine.error:
            self.status.set(engine.error)
        self.job = self.after(100, self.tick)

    def close(self):
        self.save()
        self.after_cancel(self.job)
        self.midi.raw = None
        self.inbox.close()
        for extra in self.extras:
            extra.disconnect()
        self.stop_audio()
        self.destroy()


def apply_theme(root, t):
    """The studio theme for this separate program; the font follows TanghalDeck."""
    font = (t["FONT"], 10)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=ui.CARD, foreground=ui.TEXT, fieldbackground=ui.BG, font=font,
                    bordercolor=ui.LINE, lightcolor=ui.CARD, darkcolor=ui.CARD, troughcolor=ui.BG,
                    arrowcolor=ui.TEXT, focuscolor=ui.BLUE, insertcolor=ui.TEXT)
    style.configure("TButton", background=ui.RAISED, padding=(12, 7), lightcolor=ui.RAISED, darkcolor=ui.RAISED)
    style.map("TButton", background=[("active", ui.BLUE)], lightcolor=[("active", ui.BLUE)],
              darkcolor=[("active", ui.BLUE)])
    style.configure("Danger.TButton", background="#8f1d2c", font=(t["FONT"], 11, "bold"))
    style.configure("TLabelframe", bordercolor=ui.LINE, relief="solid")
    style.configure("TLabelframe.Label", font=(t["FONT"], 10, "bold"))
    for name in ("TCombobox", "TSpinbox"):
        style.configure(name, padding=5, background=ui.RAISED, arrowsize=14)
        style.map(name, fieldbackground=[("readonly", ui.BG)], foreground=[("readonly", ui.TEXT)],
                  bordercolor=[("focus", ui.BLUE)])
    for name in ("TRadiobutton", "TCheckbutton"):
        style.configure(name, padding=5, indicatorbackground=ui.BG, indicatorforeground=ui.TEXT)
        style.map(name, background=[("active", ui.RAISED)], indicatorbackground=[("selected", ui.BLUE)])
    style.configure("Bar.TMenubutton", background=ui.CARD, relief="flat", arrowsize=0, padding=(10, 4))
    style.map("Bar.TMenubutton", background=[("active", ui.RAISED)])
    style.configure("Card.TRadiobutton", padding=1)
    style.configure("Treeview", background=ui.BG, fieldbackground=ui.BG, foreground=ui.TEXT, rowheight=28)
    style.map("Treeview", background=[("selected", ui.BLUE)], foreground=[("selected", "#ffffff")])
    style.configure("Treeview.Heading", background=ui.RAISED, foreground=ui.TEXT)
    style.map("Treeview.Heading", background=[("active", ui.LINE)])
    style.map("TCombobox", selectbackground=[("readonly", ui.BG)], selectforeground=[("readonly", ui.TEXT)])
    style.map("TButton", foreground=[("disabled", "#7d8799"), ("active", "#ffffff")])
    for option, value in (("activeBackground", ui.BLUE), ("activeForeground", "#ffffff"),
                          ("selectForeground", "#ffffff"), ("insertBackground", ui.TEXT),
                          ("disabledForeground", "#7d8799")):
        root.option_add("*" + option, value)
    style.configure("Toolbutton", background=ui.RAISED, padding=(10, 4))
    style.map("Toolbutton", background=[("selected", ui.BLUE), ("active", ui.LINE)])
    for option, value in (("background", ui.CARD), ("foreground", ui.TEXT), ("font", font),
                          ("Listbox.background", ui.BG), ("Listbox.relief", "flat"),
                          ("Listbox.highlightBackground", ui.LINE), ("selectBackground", ui.BLUE)):
        root.option_add("*" + option, value)


def run(config_path):
    """The whole program when started with --instruments."""
    if sys.argv[3:4] == ["--scan"]:
        Path(sys.argv[5]).write_text(json.dumps(plugin_manager.probe(sys.argv[4])), encoding="utf-8")
        os._exit(0)          # some plugins hang or crash while unloading; the result is already saved
    root = tk.Tk()
    root.withdraw()
    if len(sys.argv) > 3:
        apply_theme(root, json.loads(sys.argv[3]))
    midi = midi_control.MIDIController(None, config_path)
    current = midi.config_path.with_name("instrument.json")
    name = setups.startup(current)
    try:
        import instrument_qt
    except ImportError as exc:
        instrument_qt = None                 # no PySide6: keep the Tk window
        print(f"Virtual Instruments: new interface not loaded: {exc!r}", flush=True)
        messagebox.showwarning("Virtual Instruments", f"The new interface did not load, so the old one will open.\n\n{exc}")
    if instrument_qt:
        InstrumentWindow.hidden = True
        def make(setup=name):
            if setup:
                try:
                    setups.apply(current, setup)
                except (OSError, ValueError):
                    pass
            return InstrumentWindow(root, midi_control.MIDIController(None, config_path))

        instrument_qt.run(root, make, lambda w: make(w.next_setup) if w.next_setup else None)
        root.destroy()
        os._exit(0)          # settings are saved; some plugins hang while unloading and keep this program alive
    while True:
        if name:
            try:
                setups.apply(current, name)
            except (OSError, ValueError):
                pass                     # keep the last setup
        window = InstrumentWindow(root, midi)
        root.wait_window(window)
        name = window.next_setup
        if not name:
            break
        midi = midi_control.MIDIController(None, config_path)
    root.destroy()
