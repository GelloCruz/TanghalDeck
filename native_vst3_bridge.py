"""Windows shared-memory client for the isolated TanghalDeck native VST3 host.

The first transport version is deliberately bounded to stereo float32 blocks
of at most 512 frames at 48 kHz. It is a development bridge, not yet wired
into the live mixer callback.
"""
import ctypes
import mmap
import struct
import subprocess
import time
import uuid


_MAGIC = 0x54445633
_VERSION = 1
_MAX_FRAMES = 512
_HEADER = struct.Struct("<6I Q 256s")
_BLOCK_BYTES = _HEADER.size + (_MAX_FRAMES * 2 * 4 * 2)
_WAIT_OBJECT_0 = 0
_INFINITE = 0xFFFFFFFF
_EVENT_ALL_ACCESS = 0x1F0003


class NativeVST3Bridge:
    """One isolated VST3 effect process and its single-block shared-memory link."""

    def __init__(self, executable, plugin_path, sample_rate=48000, timeout_ms=2000):
        if sample_rate != 48000:
            raise ValueError("The first native bridge supports 48 kHz only.")
        self.id = uuid.uuid4().hex
        self.prefix = "Local\\TanghalDeckVST3_" + self.id
        self.timeout_ms = int(timeout_ms)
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
            deadline = time.monotonic() + self.timeout_ms / 1000
            while time.monotonic() < deadline:
                magic, version = struct.unpack_from("<2I", self._mapping, 0)
                if magic == _MAGIC and version == _VERSION:
                    break
                if self.process.poll() is not None:
                    raise RuntimeError("Native VST3 host exited during shared-memory initialization.")
                time.sleep(0.005)
            else:
                raise TimeoutError("Native VST3 shared-memory initialization timed out.")
        except Exception:
            self.close()
            raise

    def _open_event(self, suffix):
        deadline = time.monotonic() + self.timeout_ms / 1000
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
        """Process channels-first or frames-first stereo float32 audio; returns frames-first."""
        import numpy as np
        array = np.asarray(audio, dtype=np.float32)
        if array.ndim != 2:
            raise ValueError("Audio must be a two-dimensional stereo array.")
        if array.shape[0] == 2:
            array = array.T
        if array.shape[1] != 2 or not 0 < len(array) <= _MAX_FRAMES:
            raise ValueError("Expected 1–512 frames of stereo audio.")
        frames = len(array)
        flat = np.ascontiguousarray(array).reshape(-1)
        self._mapping.seek(_HEADER.size)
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
        output_offset = _HEADER.size + (_MAX_FRAMES * 2 * 4)
        self._mapping.seek(output_offset)
        return np.frombuffer(self._mapping.read(frames * 2 * 4), dtype=np.float32).copy().reshape(frames, 2)

    def close(self):
        if getattr(self, "_stop", None):
            self._kernel.SetEvent(self._stop)
        if getattr(self, "_mapping", None):
            self._mapping.close()
            self._mapping = None
        for name in ("_input", "_output", "_stop"):
            handle = getattr(self, name, None)
            if handle:
                self._kernel.CloseHandle(handle)
                setattr(self, name, None)
        process = getattr(self, "process", None)
        if process and process.poll() is None:
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=2)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
