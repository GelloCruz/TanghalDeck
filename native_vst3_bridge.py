"""Windows shared-memory client for the isolated TanghalDeck native VST3 host.

Audio blocks are interleaved float32, frames-first, with 1-8 channels and
up to 512 frames at 48 kHz. Calls are synchronous and MUST stay off the
mixer/audio callback thread. Processing has a short timeout so a failed plugin
is bypassed quickly instead of stalling capture for multiple seconds.
"""
import ctypes
import json
import mmap
import struct
import subprocess
import time
import uuid


_MAGIC = 0x54445633
_VERSION = 2
_MAX_FRAMES = 512
_MAX_CHANNELS = 8
_HEADER = struct.Struct("<6I Q 256s")
_INPUT_OFFSET = _HEADER.size
_OUTPUT_OFFSET = _INPUT_OFFSET + _MAX_FRAMES * _MAX_CHANNELS * 4
_BLOCK_BYTES = _HEADER.size + (_MAX_FRAMES * _MAX_CHANNELS * 4 * 2)
_WAIT_OBJECT_0 = 0
_INFINITE = 0xFFFFFFFF
_EVENT_ALL_ACCESS = 0x1F0003
_CONTROL = struct.Struct("<4I")             # command, status, size, sequence
_CONTROL_CAPACITY = 4 * 1024 * 1024
_LIST_PARAMETERS, _SET_PARAMETER, _GET_STATE, _SET_STATE = 1, 2, 3, 4


class NativeVST3Bridge:
    """One isolated VST3 effect process and its bounded shared-memory link."""

    def __init__(self, executable, plugin_path, sample_rate=48000, timeout_ms=100, startup_timeout_ms=5000):
        if sample_rate != 48000:
            raise ValueError("The native bridge supports 48 kHz only.")
        self.id = uuid.uuid4().hex
        self.prefix = "Local\\TanghalDeckVST3_" + self.id
        self.timeout_ms = max(25, int(timeout_ms))
        self.startup_timeout_ms = max(1000, int(startup_timeout_ms))
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.OpenEventW.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_wchar_p]
        self._kernel.OpenEventW.restype = ctypes.c_void_p
        self._kernel.OpenFileMappingW.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_wchar_p]
        self._kernel.OpenFileMappingW.restype = ctypes.c_void_p
        self._kernel.SetEvent.argtypes = [ctypes.c_void_p]
        self._kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        self._kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        self.process = subprocess.Popen(
            [str(executable), "--serve", str(plugin_path), self.id],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self._mapping = None
        self._input = self._output = self._stop = None
        try:
            self._input = self._open_event("_input")
            self._output = self._open_event("_output")
            self._stop = self._open_event("_stop")
            self._mapping = mmap.mmap(-1, _BLOCK_BYTES, tagname=self.prefix + "_mem")
            deadline = time.monotonic() + self.startup_timeout_ms / 1000
            while time.monotonic() < deadline:
                magic, version = struct.unpack_from("<2I", self._mapping, 0)
                if magic == _MAGIC and version == _VERSION:
                    break
                if self.process.poll() is not None:
                    raise RuntimeError("Native VST3 host exited during shared-memory initialization.")
                time.sleep(0.005)
            else:
                raise TimeoutError("Native VST3 shared-memory initialization timed out.")
            self.channels = struct.unpack_from("<I", self._mapping, 16)[0]
            self.sample_rate = struct.unpack_from("<I", self._mapping, 20)[0]
            if not 1 <= self.channels <= _MAX_CHANNELS:
                raise RuntimeError(f"Plugin bus has unsupported channel count: {self.channels}.")
            if self.sample_rate != sample_rate:
                raise RuntimeError(f"Plugin host negotiated unexpected sample rate: {self.sample_rate}.")
        except Exception:
            self.close()
            raise

    def _open_event(self, suffix):
        deadline = time.monotonic() + self.startup_timeout_ms / 1000
        name = self.prefix + suffix
        while time.monotonic() < deadline:
            handle = self._kernel.OpenEventW(_EVENT_ALL_ACCESS, False, name)
            if handle:
                return handle
            if self.process.poll() is not None:
                raise RuntimeError("Native VST3 host exited during startup.")
            time.sleep(0.01)
        raise TimeoutError("Timed out waiting for the native VST3 IPC endpoint.")

    def process_block(self, audio):
        """Process frames-first or channels-first float32 audio; returns frames-first."""
        import numpy as np
        array = np.asarray(audio, dtype=np.float32)
        if array.ndim != 2:
            raise ValueError("Audio must be a two-dimensional array.")
        # Preserve channels-first convenience for unambiguous channel/frame shapes.
        if array.shape[0] == self.channels and array.shape[1] != self.channels:
            array = array.T
        if array.shape[1] != self.channels or not 0 < len(array) <= _MAX_FRAMES:
            raise ValueError(
                f"Expected 1-{_MAX_FRAMES} frames with {self.channels} channel(s); got {array.shape}."
            )
        process = getattr(self, "process", None)
        if process is not None:
            exit_code = process.poll()
            if exit_code is not None:
                raise RuntimeError(
                    f"Native VST3 host exited unexpectedly (exit code {exit_code})."
                )
        frames = len(array)
        flat = np.ascontiguousarray(array).reshape(-1)
        self._mapping.seek(_INPUT_OFFSET)
        self._mapping.write(flat.tobytes())
        struct.pack_into("<I", self._mapping, 12, frames)
        struct.pack_into("<I", self._mapping, 8, 1)
        struct.pack_into("<Q", self._mapping, 24, time.monotonic_ns())
        self._kernel.SetEvent(self._input)
        result = self._kernel.WaitForSingleObject(self._output, self.timeout_ms)
        if result != _WAIT_OBJECT_0:
            raise TimeoutError("Native VST3 processing timed out.")
        state = struct.unpack_from("<I", self._mapping, 8)[0]
        if state != 2:
            raw = self._mapping[32:288].split(b"\0", 1)[0]
            raise RuntimeError(raw.decode("utf-8", "replace") or "Native VST3 processing failed.")
        self._mapping.seek(_OUTPUT_OFFSET)
        return np.frombuffer(
            self._mapping.read(frames * self.channels * 4), dtype=np.float32
        ).copy().reshape(frames, self.channels)

    def _open_control(self):
        """Opened on first use; audio works without it."""
        if getattr(self, "_control", None) is not None:
            return
        self._control_request = self._open_event("_ctlreq")
        self._control_done = self._open_event("_ctlresp")
        self._control = mmap.mmap(-1, _CONTROL.size + _CONTROL_CAPACITY, tagname=self.prefix + "_ctl")

    def _call(self, command, payload=b"", timeout_ms=3000):
        """Send one control request. The caller serializes this with process_block."""
        if len(payload) > _CONTROL_CAPACITY:
            raise ValueError("Plugin data is too large.")
        if self.process.poll() is not None:
            raise RuntimeError("Native VST3 host is no longer running.")
        self._open_control()
        self._sequence = (getattr(self, "_sequence", 0) + 1) & 0xFFFFFFFF
        block = self._control
        block[_CONTROL.size:_CONTROL.size + len(payload)] = payload
        _CONTROL.pack_into(block, 0, command, 0, len(payload), self._sequence)
        self._kernel.SetEvent(self._control_request)
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            left = max(0, int((deadline - time.monotonic()) * 1000))
            if self._kernel.WaitForSingleObject(self._control_done, left) != _WAIT_OBJECT_0:
                raise TimeoutError("The plugin did not answer in time.")
            _command, status, size, sequence = _CONTROL.unpack_from(block, 0)
            if status and sequence == self._sequence:
                break
        reply = bytes(block[_CONTROL.size:_CONTROL.size + min(size, _CONTROL_CAPACITY)])
        if status != 1:
            raise RuntimeError(reply.decode("utf-8", "replace") or "Plugin request failed.")
        return reply

    def parameters(self):
        return json.loads(self._call(_LIST_PARAMETERS).decode("utf-8", "replace"))

    def set_parameter(self, parameter_id, value):
        """Set a normalized 0..1 value and return the plugin's display text."""
        reply = self._call(_SET_PARAMETER, struct.pack("<Id", int(parameter_id), float(value)))
        return json.loads(reply.decode("utf-8", "replace"))

    def get_state(self):
        return self._call(_GET_STATE)

    def set_state(self, state):
        self._call(_SET_STATE, bytes(state))

    def close(self):
        """Stop the host before releasing IPC resources it may still be using."""
        process = getattr(self, "process", None)
        try:
            stop = getattr(self, "_stop", None)
            if stop:
                self._kernel.SetEvent(stop)
            if process and process.poll() is None:
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
        finally:
            # Keep the mapping and event handles alive until the child exits;
            # otherwise a slow shutdown can race against its final IPC access.
            mapping = getattr(self, "_mapping", None)
            if mapping is not None:
                try:
                    mapping.close()
                finally:
                    self._mapping = None
            control = getattr(self, "_control", None)
            if control is not None:
                control.close()
                self._control = None
            for name in ("_input", "_output", "_stop", "_control_request", "_control_done"):
                handle = getattr(self, name, None)
                if handle:
                    try:
                        self._kernel.CloseHandle(handle)
                    finally:
                        setattr(self, name, None)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
