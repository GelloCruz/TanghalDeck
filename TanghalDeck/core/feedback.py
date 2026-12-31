"""Anti-feedback for one microphone: find a howl early and cut only its frequency."""
from __future__ import annotations

import math

import numpy as np

RATE, WINDOW = 48000, 4096


class FeedbackSuppressor:
    """A howl is one clean tone (no overtones), steady in pitch, that keeps getting louder.

    Instruments have overtones or vibrato, and a held organ note does not keep growing,
    so those are left alone. A very loud clean tone that lasts 3 seconds is also cut.
    """

    def __init__(self):
        self.history = np.zeros(WINDOW)
        self.notches = []                   # [frequency, blocks left, filter state]
        self.count, self.tone, self.base = 0, 0.0, 0.0

    def _find(self):
        """(frequency, level in dB) of a single clean tone, else None."""
        power = np.abs(np.fft.rfft(self.history * np.hanning(WINDOW))) ** 2
        peak = int(power[:WINDOW // 3].argmax())            # up to 16 kHz
        if peak < 9 or power[peak - 3:peak + 4].sum() < 0.7 * power.sum():
            return None
        for n in (2, 3):                                    # overtones mean a voice or instrument
            if power[n * peak - 3:n * peak + 4].max(initial=0.0) > power[peak] * 1e-3:
                return None
        a, b, c = np.log(power[peak - 1:peak + 2] + 1e-20)
        shift = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0.0
        return (peak + shift) * RATE / WINDOW, 10 * math.log10(power[peak] + 1e-20)

    def process(self, block):
        """Returns (block, frequency in Hz when a new howl was just cut, else None)."""
        mono = block.mean(axis=1)
        self.history = np.concatenate((self.history, mono))[-WINDOW:]
        rms = float(np.sqrt(np.mean(mono ** 2)))
        found = self._find() if rms > 0.05 else None        # louder than -26 dB
        started = None
        if found and abs(found[0] - self.tone) < 6:
            self.count += 1
        else:
            self.count = int(bool(found))
        if found:
            self.tone = found[0]
            if self.count <= 6:                             # level once the note has settled in
                self.base = found[1]
            growing = self.count >= 35 and found[1] - self.base >= 6
            stuck = self.count >= 140 and rms > 0.5
            if growing or stuck:
                old = next((n for n in self.notches if abs(n[0] - found[0]) < 20), None)
                if old:
                    old[1] = 470                            # still ringing: hold it longer
                else:
                    self.notches = self.notches[-2:] + [[found[0], 470, np.zeros((2, 2))]]   # about 10 s
                    started = found[0]
                self.count = 0
        for notch in self.notches:
            block = self._cut(block, notch)
            notch[1] -= 1
        self.notches = [n for n in self.notches if n[1] > 0]
        return block, started

    @staticmethod
    def _cut(block, notch):
        w = 2 * math.pi * notch[0] / RATE
        alpha = math.sin(w) / (2 * 12)                      # Q 12: a narrow cut
        b0 = 1 / (1 + alpha)
        b1 = a1 = -2 * math.cos(w) * b0
        a2 = (1 - alpha) * b0
        out = np.empty_like(block)
        for c in (0, 1):
            z1, z2 = notch[2][c].tolist()
            values = []
            for x in block[:, c].tolist():
                y = b0 * x + z1
                z1 = b1 * x - a1 * y + z2
                z2 = b0 * x - a2 * y
                values.append(y)
            out[:, c] = values
            notch[2][c] = z1, z2
        return out
