"""Lightweight VST3 effect hosting for TanghalDeck mixer channels.

Plugins are loaded on the UI thread and processed on each channel's capture
thread. Audio buffers use pedalboard's channels-first float32 convention.
"""
import threading
import numpy as np


class VSTChain:
    """A thread-safe, ordered chain of VST3 effects for one mixer channel."""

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

        loaded = []
        errors = []
        for item in entries or ():
            path = str(item.get("path", "") if isinstance(item, dict) else item).strip()
            enabled = bool(item.get("enabled", True)) if isinstance(item, dict) else True
            if not path:
                continue
            try:
                plugin = load_plugin(path)
                if not getattr(plugin, "is_effect", False):
                    raise ValueError("This VST3 is an instrument, not an audio effect.")
                loaded.append({"path": path, "enabled": enabled, "plugin": plugin})
            except Exception as exc:
                errors.append(f"{path}: {exc}")
        with self._lock:
            self.plugins = loaded
            self.errors = errors

    def process(self, data):
        """Process one stereo block; bypass a plugin that raises instead of dropping audio."""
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
                    wet = item["plugin"].process(audio, self.sample_rate, reset=False)
                    wet = np.asarray(wet, dtype=np.float32)
                    if wet.ndim == 1:
                        wet = wet.reshape(1, -1)
                    if wet.ndim != 2 or wet.shape[0] != 2 or wet.shape[1] != audio.shape[1]:
                        raise ValueError(f"Plugin returned an unsupported audio shape: {wet.shape}")
                    audio = wet
                except Exception as exc:
                    item["enabled"] = False
                    self.errors.append(f"{item['path']}: processing bypassed ({exc})")
            return np.asarray(audio.T, dtype=np.float32)
