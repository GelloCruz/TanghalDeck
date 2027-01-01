"""VST3 effect chains for TanghalDeck mixer channels.

The native Steinberg host is preferred when its executable is present. It runs
as a separate process; calls are made by Channel's capture worker, never by the
mixer's timed output thread. Pedalboard remains the development fallback.
"""
import _paths  # noqa: F401
import base64
import os
from pathlib import Path
import threading
import numpy as np


def binary_path(path, windows=os.name == "nt"):
    """On Windows pedalboard cannot open a .vst3 folder, only the file inside it."""
    if windows:
        inner = Path(path) / "Contents" / "x86_64-win" / Path(path).name
        if inner.is_file():
            return str(inner)
    return str(path)


def load_plugin_fast(path, instrument=None):
    """pedalboard reads 1,000 values of every parameter while loading, which takes
    minutes on big synths. Nothing is set at load time, so skip that; it still runs if asked later."""
    import pedalboard
    mixin = getattr(getattr(pedalboard, "_pedalboard", None), "_PythonExternalPluginMixin", None)
    if mixin and not getattr(mixin, "_tanghal_fast", False):
        original = mixin.__set_initial_parameter_values__

        def only_when_given(self, values):
            if values:
                original(self, values)
        mixin.__set_initial_parameter_values__ = only_when_given
        set_attribute = mixin.__setattr__

        def real_attributes_first(self, name, value):
            # pedalboard takes any assignment (even raw_state, the saved sound) as a possible
            # parameter name, and reads every parameter 1,000 times just to check.
            built_in = getattr(type(self), name, None)
            if hasattr(built_in, "__set__"):
                built_in.__set__(self, value)
            else:
                set_attribute(self, name, value)
        mixin.__setattr__ = real_attributes_first
        mixin._tanghal_fast = True
    file = binary_path(path)
    try:
        return pedalboard.load_plugin(file)
    except ValueError as exc:
        if "plugin_name" not in str(exc):
            raise
    # One file holding several plugins: take the first of the wanted kind.
    first = None
    for name in pedalboard.VST3Plugin.get_plugin_names_for_file(file):
        plugin = pedalboard.load_plugin(file, plugin_name=name)
        if instrument is None or bool(plugin.is_instrument) == instrument:
            return plugin
        first = first or plugin
    if first is None:
        raise ValueError(f"No plugin found in {path}")
    return first


def replace_channel_vst_chain(channel, chain):
    """Atomically replace a channel's VST chain and retire the previous chain."""
    with channel._vst_lock:
        previous = channel.vst_chain
        channel.vst_chain = chain
        if previous is not None and previous is not chain and hasattr(previous, "close"):
            previous.close()


def transfer_channel_vst_chain(source, target):
    """Move a live VST chain to a replacement channel without racing audio processing."""
    with source._vst_lock:
        chain = source.vst_chain
        signature = getattr(source, "_vst_signature", None)
        source.vst_chain = None
        if hasattr(source, "_vst_signature"):
            source._vst_signature = None
    with target._vst_lock:
        previous = target.vst_chain
        target.vst_chain = chain
        target._vst_signature = signature
        if previous is not None and previous is not chain and hasattr(previous, "close"):
            previous.close()
    return chain is not None


def find_native_host():
    """Locate the separately-built host in a source checkout or PyInstaller app."""
    roots = [Path(_paths.ROOT)]
    frozen = getattr(__import__("sys"), "_MEIPASS", None)
    if frozen:
        roots.insert(0, Path(frozen))
    candidates = []
    for root in roots:
        candidates.extend((
            root / "tanghaldeck_vst3_host.exe",
            root / "native_vst3" / "bin" / "Release" / "tanghaldeck_vst3_host.exe",
            root / "native_vst3" / "bin" / "tanghaldeck_vst3_host.exe",
            root / "build" / "native-vst3" / "bin" / "Release" / "tanghaldeck_vst3_host.exe",
        ))
    for path in candidates:
        if path.is_file():
            return path
    return None


class NativeVST3Chain:
    """One isolated native host per effect, serialized on the channel capture thread."""

    def __init__(self, entries, executable, sample_rate=48000):
        from native_vst3_bridge import NativeVST3Bridge
        self.sample_rate = int(sample_rate)
        self.executable = str(executable)
        self._lock = threading.RLock()
        self.plugins, self.errors = [], []
        for item in entries or ():
            path = str(item.get("path", "") if isinstance(item, dict) else item).strip()
            enabled = bool(item.get("enabled", True)) if isinstance(item, dict) else True
            if not path:
                continue
            plugin = {"path": path, "enabled": enabled, "configured_enabled": enabled,
                      "failed": False, "bridge": None,
                      "state": item.get("state", "") if isinstance(item, dict) else ""}
            if enabled:
                try:
                    plugin["bridge"] = NativeVST3Bridge(executable, path, self.sample_rate)
                    if plugin["bridge"].channels not in (1, 2):
                        raise ValueError(
                            f"Plugin bus is {plugin['bridge'].channels}-channel; "
                            "mixer strips support mono or stereo VST3 effects."
                        )
                    plugin["channels"] = plugin["bridge"].channels
                    self._restore_state(plugin, plugin["bridge"])
                except Exception as exc:
                    if plugin["bridge"] is not None:
                        plugin["bridge"].close()
                    plugin["bridge"] = None
                    plugin["enabled"] = False
                    plugin["failed"] = True
                    self.errors.append(f"{path}: native load failed ({exc})")
            self.plugins.append(plugin)

    def _restore_state(self, plugin, bridge):
        """A bad saved state keeps the plugin running with its default settings."""
        if not plugin.get("state"):
            return
        try:
            bridge.set_state(base64.b64decode(plugin["state"]))
        except Exception as exc:
            self.errors.append(f"{plugin['path']}: saved settings not restored ({exc})")

    def _loaded(self, path):
        for item in self.plugins:
            if item["path"].casefold() == path.casefold() and item.get("bridge") is not None:
                return item
        raise RuntimeError("This plugin is not loaded. Enable it and press OK first.")

    def parameters(self, path):
        with self._lock:
            return self._loaded(path)["bridge"].parameters()

    def set_parameter(self, path, parameter_id, value):
        with self._lock:
            return self._loaded(path)["bridge"].set_parameter(parameter_id, value)

    def capture_state(self, path):
        """Return the plugin's current settings as text for the settings file."""
        with self._lock:
            item = self._loaded(path)
            item["state"] = base64.b64encode(item["bridge"].get_state()).decode("ascii")
            return item["state"]

    def process(self, data):
        """Process a stereo frames-first block in <=512-frame IPC slices."""
        if data is None or not len(data):
            return data
        with self._lock:
            audio = np.asarray(data, dtype=np.float32).copy()
            for item in self.plugins:
                bridge = item.get("bridge")
                if not item["enabled"] or bridge is None:
                    continue
                try:
                    output = np.empty_like(audio)
                    channels = int(item.get("channels", getattr(bridge, "channels", 2)))
                    for start in range(0, len(audio), 512):
                        end = min(len(audio), start + 512)
                        block = audio[start:end]
                        # A mono effect is useful on a stereo mixer strip too. Feed it
                        # a centred mono signal, then return its result to both sides.
                        plugin_input = block.mean(axis=1, keepdims=True) if channels == 1 else block
                        processed = bridge.process_block(plugin_input)
                        if channels == 1:
                            if processed.ndim != 2 or processed.shape[1] != 1:
                                raise ValueError(f"Mono plugin returned an invalid shape: {processed.shape}")
                            processed = np.repeat(processed, 2, axis=1)
                        output[start:end] = processed
                    if output.shape != audio.shape or not np.isfinite(output).all():
                        raise ValueError("Plugin returned invalid audio samples.")
                    audio = output
                except Exception as exc:
                    item["enabled"] = False
                    item["failed"] = True
                    try:
                        bridge.close()
                    except Exception:
                        pass
                    item["bridge"] = None
                    self.errors.append(f"{item['path']}: processing bypassed ({exc}); dry signal retained")
            return audio

    def retry_failed_plugins(self):
        """Restart failed native plugin processes from the mixer/UI thread."""
        from native_vst3_bridge import NativeVST3Bridge
        recovered, failures = 0, []
        with self._lock:
            for item in self.plugins:
                if not item.get("failed") or not item.get("configured_enabled"):
                    continue
                bridge = None
                try:
                    bridge = NativeVST3Bridge(self.executable, item["path"], self.sample_rate)
                    if bridge.channels not in (1, 2):
                        raise ValueError(
                            f"Plugin bus is {bridge.channels}-channel; mixer strips support mono or stereo."
                        )
                    item["bridge"] = bridge
                    item["channels"] = bridge.channels
                    self._restore_state(item, bridge)
                    item["enabled"] = True
                    item["failed"] = False
                    recovered += 1
                except Exception as exc:
                    if bridge is not None:
                        try:
                            bridge.close()
                        except Exception:
                            pass
                    item["bridge"] = None
                    item["enabled"] = False
                    item["failed"] = True
                    failures.append(f"{item['path']}: retry failed ({exc})")
            self.errors.extend(failures)
        return recovered, failures

    def close(self):
        with self._lock:
            for item in self.plugins:
                bridge = item.get("bridge")
                if bridge is not None:
                    try:
                        bridge.close()
                    except Exception:
                        pass
                    item["bridge"] = None


class VSTChain:
    """Pedalboard fallback for one mixer channel."""

    def __init__(self, entries=(), sample_rate=48000):
        self.sample_rate = int(sample_rate)
        self._lock = threading.RLock()
        self.plugins = []
        self.errors = []
        self.set_entries(entries)

    def set_entries(self, entries):
        try:
            from pedalboard import load_plugin
        except Exception as exc:
            self.errors = [f"VST3 support is unavailable: {exc}"]
            with self._lock:
                self.plugins = []
            return
        loaded, errors = [], []
        for item in entries or ():
            path = str(item.get("path", "") if isinstance(item, dict) else item).strip()
            enabled = bool(item.get("enabled", True)) if isinstance(item, dict) else True
            if not path:
                continue
            try:
                plugin = load_plugin_fast(path, instrument=False)
                if not getattr(plugin, "is_effect", False):
                    raise ValueError("This VST3 is an instrument, not an audio effect.")
                loaded.append({"path": path, "enabled": enabled, "plugin": plugin})
            except Exception as exc:
                errors.append(f"{path}: {exc}")
        with self._lock:
            self.plugins, self.errors = loaded, errors

    def process(self, data):
        if data is None or not len(data):
            return data
        with self._lock:
            if not self.plugins or not any(item["enabled"] for item in self.plugins):
                return data
            audio = np.asarray(data, dtype=np.float32).T.copy()
            for item in self.plugins:
                if not item["enabled"]:
                    continue
                try:
                    wet = np.asarray(item["plugin"].process(audio, self.sample_rate, reset=False), dtype=np.float32)
                    if wet.ndim == 1:
                        wet = wet.reshape(1, -1)
                    if wet.ndim != 2 or wet.shape != audio.shape:
                        raise ValueError(f"Plugin returned an unsupported audio shape: {wet.shape}")
                    audio = wet
                except Exception as exc:
                    item["enabled"] = False
                    self.errors.append(f"{item['path']}: processing bypassed ({exc})")
            return np.asarray(audio.T, dtype=np.float32)

    def close(self):
        return None


def scan_vst3_plugins(extra_paths=()):
    """List VST3 plugins in the standard Windows folders and any user folders."""
    home = Path.home()
    roots = [
        Path(os.environ.get("CommonProgramFiles", "C:/Program Files/Common Files")) / "VST3",
        Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local"))) / "Programs" / "Common" / "VST3",
        home / "Documents" / "VST3",
    ]
    roots.extend(Path(p).expanduser() for p in (extra_paths or ()) if str(p).strip())
    found, seen = [], set()
    for root in roots:
        try:
            if not root.exists():
                continue
            candidates = [root] if root.suffix.lower() == ".vst3" else list(root.rglob("*.vst3"))
            for path in candidates:
                # a bundle holds an inner .vst3 binary; list only the bundle
                if any(parent.suffix.lower() == ".vst3" for parent in path.parents):
                    continue
                resolved = str(path.resolve())
                if resolved.casefold() not in seen:
                    seen.add(resolved.casefold())
                    found.append({"name": path.stem, "path": resolved})
        except OSError:
            continue
    return sorted(found, key=lambda item: item["name"].casefold())


def create_chain(entries, sample_rate=48000):
    """Prefer native VST3 hosting when built; otherwise retain existing behavior."""
    entries = [dict(item) for item in (entries or ()) if isinstance(item, dict) and item.get("path")]
    if not entries:
        return None
    executable = find_native_host()
    if executable:
        return NativeVST3Chain(entries, executable, sample_rate)
    return VSTChain(entries, sample_rate)
