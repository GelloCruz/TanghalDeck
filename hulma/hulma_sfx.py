"""Built-in sound effects, made by the computer on first use (no downloads)."""
import os
import wave
import zlib

import numpy as np
from PySide6.QtCore import Qt, QRectF, QUrl
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QLabel, QScrollArea, QFrame, QVBoxLayout, QWidget

import hulma_cards
import hulma_more as more_tools

RATE = 44100
FOLDER = os.path.join(os.path.expanduser("~"), "TanghalDeck SFX")


def span(seconds):
    return np.arange(int(RATE * seconds)) / RATE


def sweep(a, b, t, shape="sine"):
    phase = 2 * np.pi * np.cumsum(a * (b / a) ** (t / t[-1])) / RATE
    y = np.sin(phase)
    return np.sign(y) * .6 if shape == "square" else y


def noise(t, smooth=1):
    y = np.random.default_rng(len(t)).uniform(-1, 1, len(t))
    return np.convolve(y, np.ones(smooth) / smooth, "same")


def whoosh(seconds, smooth):
    t = span(seconds)
    return noise(t, smooth) * np.sin(np.pi * t / seconds) ** 2


def tone(freq, seconds, decay, shape="sine"):
    t = span(seconds)
    return sweep(freq, freq, t, shape) * np.exp(-decay * t)


def glide(a, b, seconds, decay=3, shape="sine"):
    t = span(seconds)
    return sweep(a, b, t, shape) * np.exp(-decay * t)


def hit(freq, seconds, decay, grit=0.0):
    t = span(seconds)
    return (sweep(freq * 2.5, freq, t) + grit * noise(t, 3)) * np.exp(-decay * t)


def bell(freq, seconds=1.2, decay=4):
    return sum(tone(freq * m, seconds, decay * (1 + i)) / (i + 1) for i, m in enumerate((1, 2.76, 5.4)))


def notes(freqs, step=.1, shape="sine", decay=7):
    out = np.zeros(int(RATE * (step * len(freqs) + .5)))
    for i, f in enumerate(freqs):
        y, at = tone(f, .5, decay, shape), int(RATE * step * i)
        out[at:at + len(y)] += y
    return out


def clicks(count, gap, smooth=2, decay=90):
    out = np.zeros(int(RATE * (count * gap + .1)))
    for i in range(count):
        t = span(.06)
        y, at = noise(t, smooth) * np.exp(-decay * t), int(RATE * gap * i)
        out[at:at + len(y)] += y * (.7 + .3 * (i % 3) / 2)
    return out


def crowd(seconds, count):
    rng, out = np.random.default_rng(count), np.zeros(int(RATE * seconds))
    t = span(.05)
    clap = noise(t, 2) * np.exp(-70 * t)
    for at in rng.integers(0, len(out) - len(clap), count):
        out[at:at + len(clap)] += clap * rng.uniform(.3, 1)
    return out * np.minimum(1, np.linspace(6, 0, len(out)))


def shaped(seconds, smooth, rate, depth=1.0):
    t = span(seconds)
    swell = 1 - depth + depth * np.abs(np.sin(np.pi * rate * t))
    return noise(t, smooth) * swell * np.minimum(1, np.minimum(t, seconds - t) * 8)


SOUNDS = {
    "Whoosh": {"Whoosh": lambda: whoosh(.6, 12), "Fast whoosh": lambda: whoosh(.3, 6),
               "Deep whoosh": lambda: whoosh(.9, 60), "Airy swish": lambda: whoosh(.45, 3),
               "Riser": lambda: glide(150, 1800, 1.6, -1.2), "Drop": lambda: glide(1500, 60, 1.2, 1),
               "Noise riser": lambda: noise(span(1.8), 5) * (span(1.8) / 1.8) ** 2},
    "Hits": {"Boom": lambda: hit(45, 1.5, 3, .1), "Impact": lambda: hit(70, .8, 6, .8),
             "Punch": lambda: hit(110, .25, 18, .9), "Thud": lambda: hit(60, .4, 12, .2),
             "Slam": lambda: hit(90, .6, 9, 1.4), "Kick": lambda: hit(55, .3, 14),
             "Snare": lambda: hit(180, .25, 22, 2), "Cymbal": lambda: noise(span(1.4)) * np.exp(-3 * span(1.4))},
    "Pop & click": {"Pop": lambda: glide(300, 900, .12, 20), "Bubble": lambda: glide(250, 1100, .18, 12),
                    "Plop": lambda: glide(900, 200, .15, 18), "Click": lambda: clicks(1, .05),
                    "Double click": lambda: clicks(2, .09), "Typing": lambda: clicks(12, .09),
                    "Camera shutter": lambda: clicks(2, .12, 4, 45), "Clock tick": lambda: clicks(4, .5, 1, 140),
                    "Zipper": lambda: clicks(30, .02)},
    "Bells & alerts": {"Ding": lambda: bell(1320), "Bell": lambda: bell(660, 2, 2),
                       "Church bell": lambda: bell(330, 3, 1.2), "Notification": lambda: notes((880, 1175)),
                       "Correct": lambda: notes((660, 880, 1320), .09), "Wrong": lambda: notes((160, 130), .22, "square", 4),
                       "Beep": lambda: tone(1000, .2, 1), "Countdown": lambda: notes((600, 600, 600, 1200), .6),
                       "Alarm": lambda: notes((900, 700) * 4, .18, "square", 12),
                       "Doorbell": lambda: notes((659, 523), .45, decay=4), "Sparkle": lambda: notes((1568, 2093, 2637, 3136, 4186), .06)},
    "Funny & game": {"Coin": lambda: notes((988, 1319), .07, "square", 8), "Jump": lambda: glide(200, 700, .3, 4, "square"),
                     "Laser": lambda: glide(2200, 200, .3, 5, "square"), "Power up": lambda: notes((262, 330, 392, 523, 659, 784), .07, "square", 14),
                     "Game over": lambda: notes((392, 330, 262, 196), .22, "square", 6),
                     "Level up": lambda: notes((523, 659, 784, 1047, 784, 1047), .1),
                     "Boing": lambda: np.sin(2 * np.pi * 180 * span(.8) + 14 * np.sin(2 * np.pi * 11 * span(.8))) * np.exp(-4 * span(.8)),
                     "Slide whistle up": lambda: glide(400, 1600, .7, 1), "Slide whistle down": lambda: glide(1600, 400, .7, 1),
                     "Fail": lambda: notes((311, 294, 277, 262), .35, "square", 5), "Glitch": lambda: clicks(16, .035, 1, 30)},
    "Crowd & nature": {"Applause": lambda: crowd(3, 600), "Small applause": lambda: crowd(2, 120),
                       "Rain": lambda: shaped(5, 3, 1, .1), "Ocean waves": lambda: shaped(6, 30, .25, .85),
                       "Wind": lambda: shaped(5, 90, .4, .6), "Heartbeat": lambda: np.tile(np.concatenate(
                           (hit(50, .18, 20), hit(45, .25, 18), np.zeros(int(RATE * .45)))), 4),
                       "Drum roll": lambda: clicks(50, .045, 4, 60)},
}


def _family(title, names, build, values):
    SOUNDS[title] = {n: (lambda v=v: build(v)) for n, v in zip(names.split(";"), values)}


_family("More whooshes", "Tiny swish;Swoosh low;Long sweep;Heavy pass;Soft breeze", lambda v: whoosh(*v),
        ((.18, 4), (.7, 30), (1.4, 14), (1.1, 110), (1.0, 25)))
_family("Tones", "Low note;Mid note;High note;Soft chime;Bright chime", lambda v: bell(*v),
        ((220, 1.2), (523, 1.2), (1047, 1.0), (784, 2, 2), (2093, 1.0, 5)))
_family("Sci-fi", "Zap;Teleport;Scanner;Shields up;Warp", lambda v: glide(*v),
        ((3000, 90, .18, 8, "square"), (200, 3000, .8, 1), (900, 1400, 1.2, .2), (80, 700, 1.0, .5, "square"), (60, 2400, 1.5, -.6)))
_family("Melodies", "Success;Reward;Magic;Question;Lullaby", lambda v: notes(*v),
        (((523, 659, 784, 1047), .12), ((784, 988, 1175, 1568), .08), ((1047, 1319, 1175, 1568, 2093), .07),
         ((440, 554), .2), ((659, 587, 523, 587, 659), .35, "sine", 4)))
_family("Ambience", "Stream;Steam;Traffic hum;Storm;Static", lambda v: shaped(*v),
        ((5, 2, 6, .3), (3, 1, .2, .3), (6, 150, .3, .4), (6, 50, .5, .9), (3, 1, 9, .2)))


# 22 more
def wobble(freq, depth, speed, seconds, decay=2):
    t = span(seconds)
    return np.sin(2 * np.pi * freq * t + depth * np.sin(2 * np.pi * speed * t)) * np.exp(-decay * t)


_family("More transitions", "Snap swish;Slow air;Paper swipe;Thunder sweep;Cinema swell",
        lambda v: whoosh(*v), ((.12, 2), (2.2, 20), (.25, 1), (2.0, 200), (2.8, 35)))
_family("More hits", "Sub drop;Wood knock;Metal hit;Big gong;Rim tap",
        lambda v: hit(*v), ((35, 2.2, 2), (220, .12, 40, .3), (420, .6, 7, .9), (110, 3, 1.2, .15), (600, .08, 60, .5)))
_family("Cartoon", "Spring;Silly siren;Dizzy", lambda v: wobble(*v),
        ((250, 20, 9, .9, 4), (700, 90, 2, 2, .4), (500, 40, 3, 1.8, 1)))
_family("Phone & apps", "Message in;Ringtone;Error buzz;Upload done", lambda v: notes(*v),
        (((1047, 1568), .07), ((988, 784, 988, 784, 988, 784), .12), ((110, 104, 110), .09, "square", 9),
         ((523, 784, 1047), .09)))
_family("Stings", "Ta-da;Sad trombone;Suspense", lambda v: notes(*v),
        (((523, 523, 784), .14, "square", 8), ((233, 220, 208, 196), .4, "square", 4),
         ((147, 156, 147, 156, 147), .32, "sine", 3)))
_family("More nature & places", "Waterfall;Crowd murmur", lambda v: shaped(*v), ((6, 4, 2, .1), (5, 25, 2.3, .6)))

def make(name):
    """The WAV file for one effect."""
    path = os.path.join(FOLDER, f"{name}.wav")
    if not os.path.exists(path):
        os.makedirs(FOLDER, exist_ok=True)
        y = next(group[name] for group in SOUNDS.values() if name in group)()
        y = np.asarray(y, np.float64)
        fade = min(len(y), 300)
        y[-fade:] *= np.linspace(1, 0, fade)
        y *= .85 / max(1e-6, np.abs(y).max())
        with wave.open(path, "wb") as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(RATE)
            f.writeframes((y * 32767).astype("<i2").tobytes())
    return path


def picture(name):
    """A small wave drawing, with a line that moves across it."""
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    bars = rng.uniform(.2, 1, 26) * np.sin(np.linspace(.3, 2.9, 26))

    def draw(t):
        image = QImage(hulma_cards.W, hulma_cards.H, QImage.Format_RGB888); image.fill(QColor("#14332f"))
        p = QPainter(image); p.setPen(Qt.NoPen)
        for i, v in enumerate(bars):
            p.setBrush(QColor("#3fe0c8" if i / 26 <= t else "#2f7d72"))
            p.drawRect(QRectF(5 + i * 4, 31 - v * 24, 2.5, v * 48))
        p.end()
        return image
    return draw


class Card(hulma_cards.AnimCard):
    def __init__(self, name, use, listen):
        super().__init__(name, picture(name), use, f"{name}\nClick: add at the playhead. Right-click: listen.")
        self.listen = listen

    def contextMenuEvent(self, e):
        self.listen()


def panel(ed):
    player, out = QMediaPlayer(ed), QAudioOutput(ed)
    player.setAudioOutput(out)

    def listen(name):
        player.setSource(QUrl.fromLocalFile(make(name))); player.setPosition(0); player.play()

    def add(name):
        if ed.busy():
            return
        path = make(name)
        with wave.open(path) as f:
            seconds = f.getnframes() / f.getframerate()
        ed.remember()
        ed.sounds.append(more_tools.sound("sfx", path, ed.position(), seconds))
        ed.autocap.placed(ed.sounds[-1])
        ed.timeline.update()
        listen(name)
        ed.log(f"Sound effect added: {name}")

    ed.add_sfx = add
    holder = QWidget(); box = QVBoxLayout(holder)
    for title, group in SOUNDS.items():
        box.addWidget(QLabel(title))
        box.addWidget(hulma_cards.grid([Card(n, lambda n=n: add(n), lambda n=n: listen(n)) for n in group]))
    box.addStretch()
    area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
    area.setWidget(holder)
    return area
