"""Block-based audio bus processor and conservative multi-device clock drift control.

The engine accepts normalized float32 blocks from capture callbacks and returns
separate master, monitor, stream and recording blocks. Device I/O is deliberately
kept outside this deterministic processor so ASIO/WASAPI callbacks never block
on Qt or file/network operations.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from collections import deque
import math
import threading
from typing import Mapping

import numpy as np

BUS_NAMES = ("master", "monitor", "stream", "record")

@dataclass
class StripState:
    gain_db: float = 0.0
    pan: float = 0.0
    buses: tuple[str, ...] = ("master", "stream", "record")
    muted: bool = False

@dataclass
class BusBlock:
    master: np.ndarray
    monitor: np.ndarray
    stream: np.ndarray
    record: np.ndarray

@dataclass
class EngineConfig:
    sample_rate: int = 48000
    block_size: int = 512
    master_device_id: str | None = None
    master_output_channels: tuple[int, int] = (0, 1)
    monitor_device_id: str | None = None
    monitor_output_channels: tuple[int, int] = (0, 1)
    stream_device_id: str | None = None
    stream_output_channels: tuple[int, int] = (0, 1)
    feedback_guard: bool = True
    monitor_dim_db: float = 0.0

class FeedbackError(ValueError):
    pass

class AudioBusEngine:
    """Thread-safe, allocation-bounded-enough float audio bus summing core."""
    def __init__(self, config: EngineConfig | None = None):
        self.config = config or EngineConfig()
        self.strips: dict[str, StripState] = {}
        self._lock = threading.RLock()
        self._last_peak = {name: 0.0 for name in BUS_NAMES}

    def configure_strip(self, key: str, state: StripState):
        unknown = set(state.buses) - set(BUS_NAMES)
        if unknown: raise ValueError(f"Unknown buses: {sorted(unknown)}")
        if not -60 <= state.gain_db <= 24: raise ValueError("Strip gain must be -60..+24 dB")
        if not -1 <= state.pan <= 1: raise ValueError("Pan must be -1..+1")
        with self._lock: self.strips[str(key)] = state

    def remove_strip(self, key: str):
        with self._lock: self.strips.pop(key, None)

    @staticmethod
    def _stereo(block: np.ndarray) -> np.ndarray:
        a = np.asarray(block, dtype=np.float32)
        if a.ndim == 1: a = a[:, None]
        if a.ndim != 2: raise ValueError("Audio blocks must be frames x channels")
        if a.shape[1] == 1: return np.repeat(a, 2, axis=1)
        if a.shape[1] >= 2: return a[:, :2].copy()
        return np.zeros((a.shape[0], 2), np.float32)

    def process(self, inputs: Mapping[str, np.ndarray], *, external_returns: Mapping[str, np.ndarray] | None = None) -> BusBlock:
        """Mix each named input into independently routed stereo buses.

        `external_returns` is for device loopback/returns. By default returns are
        rejected when they target the same output route, preventing accidental
        software feedback loops. A caller must explicitly omit or safely isolate
        loopback inputs rather than feeding an output back into its own bus.
        """
        with self._lock:
            if not inputs:
                n = self.config.block_size
                zero = np.zeros((n, 2), np.float32)
                return BusBlock(zero.copy(), zero.copy(), zero.copy(), zero.copy())
            frames = next(iter(inputs.values())).shape[0]
            buses = {name: np.zeros((frames, 2), np.float32) for name in BUS_NAMES}
            for key, raw in inputs.items():
                state = self.strips.get(key, StripState())
                if state.muted: continue
                x = self._stereo(raw)
                if x.shape[0] != frames: raise ValueError("All input blocks must have the same frame count")
                x *= np.float32(10.0 ** (state.gain_db / 20.0))
                # Constant-power pan; center is unity on both channels.
                p = (state.pan + 1.0) * math.pi / 4.0
                left, right = math.cos(p) * math.sqrt(2), math.sin(p) * math.sqrt(2)
                x[:, 0] *= np.float32(left); x[:, 1] *= np.float32(right)
                for bus in state.buses: buses[bus] += x
            if external_returns:
                if self.config.feedback_guard:
                    for bus, ret in external_returns.items():
                        if bus in BUS_NAMES and np.any(np.asarray(ret)):
                            raise FeedbackError("External loopback return blocked by feedback guard; isolate the return from its originating output.")
                for bus, ret in external_returns.items():
                    if bus in BUS_NAMES: buses[bus] += self._stereo(ret)
            if self.config.feedback_guard:
                # Hard safety ceiling protects downstream outputs from runaway sums.
                for value in buses.values(): np.clip(value, -1.0, 1.0, out=value)
            if self.config.monitor_dim_db:
                buses["monitor"] *= np.float32(10 ** (self.config.monitor_dim_db / 20))
            for name, value in buses.items():
                self._last_peak[name] = float(np.max(np.abs(value))) if value.size else 0.0
            return BusBlock(**buses)

    def meters(self) -> dict[str, float]:
        with self._lock: return dict(self._last_peak)

@dataclass
class DriftStatus:
    correction_ppm: float
    estimated_drift_frames: float
    stable: bool

class ClockDriftController:
    """Slow PI controller for asynchronous resampling ratio adjustment.

    Feed queue-depth error (frames) relative to the target. This does not lock
    hardware clocks; the capture pipeline must apply the returned ratio using a
    proper resampler. Limits are intentionally conservative.
    """
    def __init__(self, sample_rate: int, target_frames: int = 2048, max_ppm: float = 500.0):
        if sample_rate <= 0: raise ValueError("sample_rate must be positive")
        self.sample_rate, self.target_frames, self.max_ppm = sample_rate, target_frames, abs(max_ppm)
        self._integral = 0.0
        self._history = deque(maxlen=32)
        self._lock = threading.Lock()

    def update(self, queued_frames: int) -> DriftStatus:
        with self._lock:
            error = float(queued_frames - self.target_frames)
            self._history.append(error)
            self._integral = max(-self.sample_rate * 2, min(self.sample_rate * 2, self._integral + error))
            # Queue depth high => consume slightly faster (positive correction).
            ppm = max(-self.max_ppm, min(self.max_ppm, error * 0.08 + self._integral * 0.0005))
            drift = sum(self._history) / len(self._history) if self._history else error
            stable = abs(drift) < max(8.0, self.target_frames * 0.05)
            return DriftStatus(ppm, drift, stable)

    @staticmethod
    def resample_ratio(status: DriftStatus) -> float:
        return 1.0 + status.correction_ppm / 1_000_000.0


def validate_output_routes(master_device: str | None, monitor_device: str | None,
                            master_channels=(0, 1), monitor_channels=(0, 1)) -> list[str]:
    errors = []
    for label, device, channels in (("Master", master_device, master_channels), ("Monitor", monitor_device, monitor_channels)):
        if device is None: continue
        if len(channels) != 2 or min(channels) < 0 or channels[0] == channels[1]:
            errors.append(f"{label}: choose two distinct non-negative output channels")
    if master_device and monitor_device and master_device == monitor_device and set(master_channels) & set(monitor_channels):
        errors.append("Master and Monitor outputs overlap on the same device; choose separate output pairs to prevent accidental mix/feedback.")
    return errors
