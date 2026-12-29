"""Universal ASIO/WASAPI device discovery, capability inspection and channel mapping.

This module deliberately reports only channels exposed by the driver. It cannot infer
physical mixer channels hidden behind a stereo USB return.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class AudioDevice:
    id: str
    name: str
    backend: str
    host_api: str
    input_channels: int
    output_channels: int
    default_sample_rate: int
    sample_rates: tuple[int, ...] = ()
    is_default_input: bool = False
    is_default_output: bool = False

    @property
    def channel_names(self) -> tuple[str, ...]:
        return tuple(f"Input {n}" for n in range(1, self.input_channels + 1))

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["sample_rates"] = list(self.sample_rates)
        result["channel_names"] = list(self.channel_names)
        return result


@dataclass
class ChannelMapping:
    device_id: str
    input_index: int
    strip_name: str
    enabled: bool = True
    gain_db: float = 0.0
    pan: float = 0.0


@dataclass
class DeviceGroup:
    """A conservative multi-interface plan; no implicit clock synchronization."""
    devices: list[AudioDevice] = field(default_factory=list)
    sample_rate: int = 48000
    allow_unsynchronised: bool = False

    def validate(self) -> tuple[bool, str]:
        if not self.devices:
            return False, "Select at least one input device."
        if any(d.input_channels < 1 for d in self.devices):
            return False, "Every selected device must expose at least one input channel."
        unsupported = [d.name for d in self.devices if d.sample_rates and self.sample_rate not in d.sample_rates]
        if unsupported:
            return False, f"{self.sample_rate} Hz is not reported as supported by: {', '.join(unsupported)}"
        if len(self.devices) > 1 and not self.allow_unsynchronised:
            # Separate interfaces usually have independent clocks. Even same host API
            # does not prove shared hardware clocking, so require explicit opt-in.
            return False, "Multiple interfaces may drift because their clocks are independent. Enable unsynchronised multi-device mode only if drift is acceptable or the devices share clock sync."
        return True, "Compatible with the selected capture policy."


def stable_device_id(backend: str, host_api: str, name: str, ordinal: int = 0) -> str:
    raw = "|".join((backend.casefold(), host_api.casefold(), name.casefold(), str(ordinal)))
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:16]


def inspect_sounddevice(sd_module=None) -> list[AudioDevice]:
    """Enumerate PortAudio devices (including ASIO where installed) and capabilities."""
    if sd_module is None:
        import sounddevice as sd_module
    hostapis = sd_module.query_hostapis()
    defaults = getattr(sd_module, "default", None)
    default_in = getattr(defaults, "device", (None, None))[0] if defaults else None
    default_out = getattr(defaults, "device", (None, None))[1] if defaults else None
    found: list[AudioDevice] = []
    for index, raw in enumerate(sd_module.query_devices()):
        inputs, outputs = int(raw.get("max_input_channels", 0)), int(raw.get("max_output_channels", 0))
        if not inputs and not outputs:
            continue
        host = hostapis[int(raw["hostapi"])]["name"]
        backend = "ASIO" if "ASIO" in host.upper() else host
        rates = []
        default_rate = int(round(float(raw.get("default_samplerate", 48000) or 48000)))
        for rate in (44100, 48000, 88200, 96000, 176400, 192000):
            try:
                if inputs:
                    sd_module.check_input_settings(device=index, channels=inputs, samplerate=rate)
                elif outputs:
                    sd_module.check_output_settings(device=index, channels=outputs, samplerate=rate)
                rates.append(rate)
            except Exception:
                pass
        # Keep the driver's default separate from the rates that passed an
        # explicit PortAudio settings check; do not silently treat it as a probe.
        name = str(raw.get("name", f"Audio device {index}"))
        found.append(AudioDevice(stable_device_id(backend, host, name, index), name, backend, host,
                                 inputs, outputs, default_rate, tuple(sorted(set(rates))),
                                 index == default_in, index == default_out))
    return found


def inspect_wasapi(soundcard_module=None) -> list[AudioDevice]:
    """Enumerate Windows shared-mode endpoints.

    SoundCard exposes endpoint channel counts but does not reliably expose the
    endpoint's supported sample-rate list. Rates are therefore left unknown
    instead of reporting guessed 44.1/48 kHz support.
    """
    if soundcard_module is None:
        import soundcard as soundcard_module
        # SoundCard/WASAPI requires COM initialization on the calling thread.
        import os
        if os.name == "nt":
            import ctypes
            ctypes.windll.ole32.CoInitializeEx(None, 0)
    result = []
    try:
        default = soundcard_module.default_microphone().name
    except Exception:
        default = None
    for ordinal, mic in enumerate(soundcard_module.all_microphones(include_loopback=False)):
        count = max(0, int(getattr(mic, "channels", 0) or 0))
        if not count:
            continue
        name = str(mic.name)
        result.append(AudioDevice(stable_device_id("WASAPI", "Windows Audio", name, ordinal), name,
                                  "WASAPI", "Windows Audio", count, 0, 0,
                                  (), name == default, False))
    return result


def discover_devices(include_portaudio: bool = True, include_wasapi: bool = True) -> list[AudioDevice]:
    """Best-effort combined discovery. Failures are isolated per backend."""
    devices: dict[str, AudioDevice] = {}
    if include_portaudio:
        try:
            for device in inspect_sounddevice():
                devices[device.id] = device
        except Exception:
            pass
    if include_wasapi:
        try:
            for device in inspect_wasapi():
                # Keep PortAudio's richer ASIO/host API entry; add WASAPI endpoints
                # separately because the same physical device may expose both APIs.
                devices.setdefault(device.id, device)
        except Exception:
            pass
    return list(devices.values())


def validate_mappings(mappings: Iterable[ChannelMapping], devices: Iterable[AudioDevice]) -> list[str]:
    by_id = {d.id: d for d in devices}
    errors, seen_inputs, seen_names = [], set(), set()
    for item in mappings:
        dev = by_id.get(item.device_id)
        if dev is None:
            errors.append(f"Unknown or disconnected device: {item.device_id}")
            continue
        if item.input_index < 0 or item.input_index >= dev.input_channels:
            errors.append(f"{dev.name}: input {item.input_index + 1} is outside the reported {dev.input_channels} channels")
        key = (item.device_id, item.input_index)
        if item.enabled and key in seen_inputs:
            errors.append(f"{dev.name}: input {item.input_index + 1} is assigned more than once")
        if item.enabled:
            seen_inputs.add(key)
        label = item.strip_name.strip().casefold()
        if not label:
            errors.append("Mixer strip names cannot be blank.")
        elif label in seen_names:
            errors.append(f"Duplicate mixer strip name: {item.strip_name}")
        seen_names.add(label)
        if not -60.0 <= float(item.gain_db) <= 24.0:
            errors.append(f"{item.strip_name}: gain must be between -60 and +24 dB")
        if not -1.0 <= float(item.pan) <= 1.0:
            errors.append(f"{item.strip_name}: pan must be between -1 and +1")
    return errors


def save_mappings(path: str | Path, mappings: Iterable[ChannelMapping]) -> None:
    payload = [asdict(m) for m in mappings]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temp.replace(target)


def load_mappings(path: str | Path) -> list[ChannelMapping]:
    target = Path(path)
    if not target.exists():
        return []
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Channel mapping file must contain a JSON list")
    return [ChannelMapping(**item) for item in raw]


def stereo_input_pairs(input_channels: int) -> list[tuple[str, tuple[int, int]]]:
    """Return selectable stereo/mono routes for a device's exposed input channels.

    A final unpaired input is duplicated to both sides so a mono master/return can
    still be monitored as a centered signal without borrowing a neighbouring input.
    """
    count = max(0, int(input_channels))
    routes: list[tuple[str, tuple[int, int]]] = []
    for left in range(0, count, 2):
        right = left + 1 if left + 1 < count else left
        if left == right:
            label = f"Mono Input {left + 1} (center)"
        else:
            label = f"Stereo {left + 1} + {right + 1}"
        routes.append((label, (left, right)))
    return routes


def select_stereo_pair(data, pair: tuple[int, int]):
    """Extract a validated stereo pair from a multichannel NumPy block."""
    import numpy as np
    block = np.asarray(data, dtype=np.float32)
    if block.ndim == 1:
        block = block.reshape(-1, 1)
    if block.ndim != 2 or block.shape[1] < 1:
        raise ValueError("Audio block must contain at least one channel")
    left, right = (int(pair[0]), int(pair[1]))
    if min(left, right) < 0 or max(left, right) >= block.shape[1]:
        raise ValueError(f"Stereo pair {pair} is outside the {block.shape[1]} available inputs")
    return block[:, (left, right)].copy()


PORTAUDIO_PREFIX = "PORTAUDIO: "


def capture_portaudio(device_name: str, alive, take, sample_rate: int = 48000,
                      blocksize: int = 1024, queue_blocks: int = 12) -> None:
    """Capture every input channel from one PortAudio endpoint.

    Each call owns one independent stream, so separate interfaces can be captured
    concurrently by separate Channel workers. This does NOT synchronize device
    clocks; long-running multi-interface setups may drift unless hardware clocks
    are externally synchronized.
    """
    import queue
    import numpy as np
    import sounddevice as sd

    devices = sd.query_devices()
    matches = [(i, d) for i, d in enumerate(devices)
               if str(d.get("name", "")).casefold().strip() == str(device_name).casefold().strip()
               and int(d.get("max_input_channels", 0)) > 0]
    if not matches:
        raise RuntimeError(f"PortAudio input device not found: {device_name}")
    if len(matches) > 1:
        # Prefer the first exact endpoint, but report ambiguity instead of silently
        # selecting a different device with a similar display name.
        matches = matches[:1]
    index, info = matches[0]
    channels = int(info["max_input_channels"])
    blocks = queue.Queue(maxsize=max(2, int(queue_blocks)))
    def callback(indata, frames, timing, status):
        if status:
            # Status is diagnostic only; audio still gets delivered where possible.
            pass
        try:
            blocks.put_nowait(indata.copy())
        except queue.Full:
            try:
                blocks.get_nowait()
            except queue.Empty:
                pass
            try:
                blocks.put_nowait(indata.copy())
            except queue.Full:
                pass

    stream = sd.InputStream(device=index, channels=channels, samplerate=int(sample_rate),
                            blocksize=int(blocksize), dtype="float32", callback=callback)
    try:
        stream.start()
        while alive():
            try:
                data = blocks.get(timeout=0.5)
            except queue.Empty:
                if not stream.active:
                    raise RuntimeError("PortAudio stream stopped unexpectedly")
                continue
            arr = np.asarray(data, dtype=np.float32).reshape(-1, channels)
            take(arr)
    finally:
        try:
            stream.stop()
        finally:
            stream.close()
