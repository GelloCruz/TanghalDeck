"""Live Master and Monitor outputs: clock drift correction."""
from __future__ import annotations

import threading

import numpy as np

from audio_bus_engine import ClockDriftController

RATE = 48000


class DriftBuffer:
    """A FIFO between two clocks. It reads slightly faster or slower to stay near `target` frames."""

    def __init__(self, target: int = 4096):
        self.target = target
        self.control = ClockDriftController(RATE, target)
        self.data = np.zeros((0, 2), np.float32)
        self.position, self.primed, self.ratio = 0.0, False, 1.0
        self.lock = threading.Lock()

    def push(self, block):
        with self.lock:
            self.data = np.concatenate((self.data, np.asarray(block, np.float32)))
            if len(self.data) > self.target * 3:            # a long stall: drop the oldest sound
                self.data, self.position = self.data[-self.target:], 0.0

    def pull(self, frames: int):
        """`frames` of stereo sound, or None while the buffer is filling up."""
        with self.lock:
            if not self.primed:
                if len(self.data) < self.target:
                    return None
                self.primed = True
            self.ratio = self.control.resample_ratio(self.control.update(len(self.data)))
            at = self.position + np.arange(frames) * self.ratio
            end = self.position + frames * self.ratio
            if at[-1] > len(self.data) - 1:                 # ran dry: fill up again
                self.primed = False
                return None
            index = np.arange(len(self.data))
            out = np.column_stack([np.interp(at, index, self.data[:, c]) for c in (0, 1)]).astype(np.float32)
            used = min(int(end), len(self.data))
            self.data, self.position = self.data[used:], end - used
            return out


def same_device(a: str, b: str) -> bool:
    """PortAudio may cut long names, so compare the start."""
    a, b = a.casefold().strip(), b.casefold().strip()
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def find_output(sd, saved: dict):
    """PortAudio index of a saved output, or None. Numbers change between restarts, so match by name."""
    apis = sd.query_hostapis()
    for index, device in enumerate(sd.query_devices()):
        host = apis[device["hostapi"]]["name"]
        backend = "ASIO" if "ASIO" in host.upper() else host
        if (device["name"] == saved.get("device_name") and saved.get("backend") in (None, backend)
                and device["max_output_channels"] > max(saved["channels"])):
            return index
    return None


class Router:
    """Plays the Master and Monitor buses. One stream per device, so two pairs can share an interface."""

    def __init__(self, errors, call=None):
        self.errors = errors
        self.call = call                    # runs a job on the PortAudio thread
        self.streams, self.routes, self.names = [], {}, {}

    def _job(self, job):
        if self.call is None:
            import asio_capture
            self.call = asio_capture._call
        return self.call(job)

    def configure(self, routing: dict):
        self.close()
        wanted = {bus: r for bus, r in (routing or {}).items()
                  if bus in ("master", "monitor") and r.get("device_name")}
        if not wanted:
            return
        devices = {}
        for bus, route in wanted.items():
            try:
                index = self._job(lambda sd: find_output(sd, route))
                if index is None:
                    raise RuntimeError("device not found or it has too few channels")
                devices.setdefault(index, []).append((bus, tuple(route["channels"])))
            except Exception as error:
                self.errors.append(f"{bus.title()} output failed: {error}")
        for index, pairs in devices.items():
            try:
                self._open(index, pairs, wanted)
            except Exception as error:
                self.errors.append(f"{' and '.join(b.title() for b, _ in pairs)} output failed: {error}")

    def _open(self, index, pairs, wanted):
        buffers = {bus: DriftBuffer() for bus, _ in pairs}
        channels = max(max(pair) for _, pair in pairs) + 1

        def callback(outdata, frames, time_info, status):
            outdata.fill(0)
            for bus, pair in pairs:
                block = buffers[bus].pull(frames)
                if block is not None:
                    outdata[:, list(pair)] = block

        def start(sd):
            extra = None
            if "WASAPI" in sd.query_hostapis()[sd.query_devices()[index]["hostapi"]]["name"]:
                extra = sd.WasapiSettings(auto_convert=True)
            stream = sd.OutputStream(device=index, channels=channels, samplerate=RATE, dtype="float32",
                                     callback=callback, extra_settings=extra)
            stream.start()
            import asio_capture
            asio_capture._open += 1         # stops a device rescan from closing this stream
            return stream

        self.streams.append(self._job(start))
        for bus, _ in pairs:
            self.routes[bus] = buffers[bus]
            self.names[bus] = wanted[bus]["device_name"]

    def has(self, bus):
        return bus in self.routes

    def captured(self, bus, loopback_name):
        """True when this output plays on the device that desktop audio is recording."""
        return bus in self.names and same_device(self.names[bus], loopback_name)

    def send(self, bus, block):
        buffer = self.routes.get(bus)
        if buffer:
            buffer.push(np.clip(block, -1, 1))

    def close(self):
        streams, self.streams, self.routes, self.names = self.streams, [], {}, {}

        def stop(sd, stream):
            import asio_capture
            asio_capture._open -= 1
            stream.close()

        for stream in streams:
            try:
                self._job(lambda sd: stop(sd, stream))
            except Exception as error:
                self.errors.append(f"Could not close an audio output: {error}")
