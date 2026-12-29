"""Built-in background music: original tracks that Hulma composes itself.

Nothing is downloaded or copied from anywhere. Each track is made from a fixed
seed the first time it is used, then kept as a WAV file. Every track is a
seamless loop, so it can run under a video of any length.
"""
import os
import random
import wave
from functools import lru_cache
import numpy as np

RATE = 44100
VERSION = 1          # raise this when the sound changes, so old files are not reused
FOLDER = os.path.join(os.path.expanduser("~"), "TanghalDeck Music")

MAJOR, MINOR = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10)

# mood: tempo range, scale, chord progressions (scale steps), chord sound, melody sound,
# drum beat, chord pattern, bass pattern, notes per beat of the melody, track names
MOODS = {
    "Chill / Lo-fi": ((70, 86), MAJOR, ((1, 4, 2, 5), (3, 6, 2, 5), (4, 3, 2, 1)), "keys", "bell", "lofi", "hold", "slow", 1,
                      ("Kape sa Hapon", "Ulan sa Bintana", "Tahimik na Gabi", "Study Desk", "Late Jeepney")),
    "Masaya / Vlog": ((104, 120), MAJOR, ((1, 5, 6, 4), (1, 4, 6, 5), (4, 1, 5, 6)), "pluck", "marimba", "pop", "strum", "beat", 2,
                      ("Good Vibes", "Gala Day", "Barkada", "Sunny Street", "Tara Na")),
    "Upbeat Pop": ((116, 128), MAJOR, ((6, 4, 1, 5), (1, 5, 6, 4), (4, 5, 3, 6)), "keys", "lead", "four", "pulse", "eight", 2,
                   ("Sigla", "Bright Lights", "Jump In", "New Day", "Arangkada")),
    "Cinematic": ((68, 82), MINOR, ((1, 6, 3, 7), (1, 4, 6, 5), (6, 7, 1, 1)), "strings", "keys", "epic", "hold", "slow", 1,
                  ("Bukang-Liwayway", "The Journey", "Matayog", "Horizon", "Paglalakbay")),
    "Worship / Ambient": ((64, 76), MAJOR, ((1, 5, 6, 4), (4, 1, 5, 6), (1, 3, 4, 4)), "pad", "keys", "", "hold", "slow", .5,
                          ("Katahimikan", "Still Waters", "Pasasalamat", "Morning Grace", "Pag-asa")),
    "Acoustic": ((82, 100), MAJOR, ((1, 5, 6, 4), (1, 4, 1, 5), (6, 4, 1, 5)), "pluck", "pluck", "light", "arp", "beat", 1,
                 ("Probinsya", "Porch Song", "Alaala", "Simple Days", "Duyan")),
    "Romantic / Wedding": ((66, 80), MAJOR, ((1, 6, 4, 5), (1, 3, 4, 5), (4, 5, 3, 6)), "keys", "strings", "", "arp", "slow", 1,
                           ("Unang Sayaw", "Pangako", "Forever Yours", "Sinta", "White Flowers")),
    "Corporate / Tutorial": ((96, 110), MAJOR, ((1, 5, 4, 4), (1, 4, 5, 4), (6, 4, 1, 1)), "marimba", "bell", "light", "pulse", "beat", 1,
                             ("Clear Steps", "Forward", "Open Desk", "Bagong Ideya", "Progress")),
    "Party / EDM": ((124, 132), MINOR, ((1, 6, 3, 7), (1, 1, 6, 7), (6, 7, 1, 1)), "saw", "lead", "four", "pulse", "eight", 2,
                    ("Pista", "Neon Night", "Bass Drop", "Sayawan", "All In")),
    "Hip-hop": ((84, 96), MINOR, ((1, 4, 1, 5), (1, 7, 6, 7), (6, 5, 1, 1)), "keys", "bell", "hiphop", "hold", "beat", 1,
                ("Kanto", "Head Nod", "City Steps", "Swabe", "Night Shift")),
    "Gaming / 8-bit": ((130, 150), MINOR, ((1, 6, 7, 1), (1, 4, 7, 3), (6, 7, 1, 5)), "square", "square", "pop", "arp", "eight", 4,
                       ("Level Up", "Boss Run", "Pixel Rush", "Extra Life", "High Score")),
    "Pasko / Holiday": ((100, 118), MAJOR, ((1, 4, 5, 1), (1, 6, 2, 5), (4, 5, 1, 6)), "marimba", "bell", "sleigh", "strum", "beat", 2,
                        ("Parol", "Simbang Gabi", "Noche Buena", "Malamig na Umaga", "Regalo")),
}

MOODS.update({
    "Jazz / Cafe": ((88, 108), MAJOR, ((2, 5, 1, 6), (1, 6, 2, 5), (3, 6, 2, 5)), "keys", "keys", "light", "strum", "beat", 2,
                    ("Kapihan", "Blue Cup", "Evening Swing", "Lakad Gabi", "Velvet")),
    "Sad / Emotional": ((60, 74), MINOR, ((1, 6, 3, 7), (1, 4, 1, 5), (6, 4, 1, 1)), "strings", "keys", "", "arp", "slow", 1,
                        ("Pangungulila", "Huling Liham", "Ambon", "Faded Photo", "Paalam")),
    "Action / Sports": ((136, 148), MINOR, ((1, 1, 6, 7), (1, 6, 4, 5), (6, 7, 1, 1)), "saw", "lead", "four", "pulse", "eight", 2,
                        ("Laban", "Final Lap", "Adrenaline", "Takbo", "Champion")),
    "Kids / Playful": ((108, 124), MAJOR, ((1, 4, 1, 5), (1, 5, 4, 5), (4, 1, 5, 1)), "marimba", "marimba", "pop", "strum", "beat", 2,
                       ("Laro", "Bubbles", "Recess", "Kulay", "Tumbang Preso")),
})

for new, base, shift, names in (
        ("Tropical", "Masaya / Vlog", -8, ("Island Breeze", "Mango Shake", "Beach Walk", "Palm Shade", "Sea Glass")),
        ("Meditation", "Worship / Ambient", -12, ("Deep Breath", "Calm Lake", "Soft Cloud", "Inner Peace", "Still Night")),
        ("Trailer / Epic", "Cinematic", 24, ("The Summit", "Iron Gate", "Last Stand", "Skyfire", "Legacy")),
        ("Synthwave", "Party / EDM", -28, ("Night Drive", "Retro City", "Laser Road", "Chrome Sunset", "Arcade Love")),
        ("News / Info", "Corporate / Tutorial", 14, ("Headline", "Daily Brief", "Fact Check", "Live Report", "Top Story"))):
    (low, high), *rest, _ = MOODS[base]
    MOODS[new] = ((low + shift, high + shift), *rest, names)

# which mood suits each edit style; anything else gets the vlog mood
STYLE_MOOD = {
    "cinematic": "Cinematic", "documentary": "Cinematic", "vlog": "Masaya / Vlog", "travel montage": "Masaya / Vlog",
    "wedding": "Romantic / Wedding", "tutorial": "Corporate / Tutorial", "product ad": "Upbeat Pop",
    "tiktok / reels": "Upbeat Pop", "highlights": "Upbeat Pop", "gaming": "Gaming / 8-bit", "podcast": "Chill / Lo-fi",
    "talking head": "Chill / Lo-fi", "christmas party": "Pasko / Holiday", "worship": "Worship / Ambient",
    "church": "Worship / Ambient", "birthday": "Party / EDM", "party": "Party / EDM",
}


MOOD_LABEL = {"Masaya / Vlog": "Happy / Vlog", "Pasko / Holiday": "Holiday"}
LABEL = dict(pair.split("=") for pair in (
    "Kape sa Hapon=Afternoon Coffee;Ulan sa Bintana=Rain on the Window;Tahimik na Gabi=Quiet Night;"
    "Barkada=Best Friends;Tara Na=Let's Go;Sigla=Energy;Arangkada=Full Speed;Bukang-Liwayway=Daybreak;"
    "Matayog=Soaring;Paglalakbay=The Voyage;Katahimikan=Stillness;Pasasalamat=Gratitude;Pag-asa=Hope;"
    "Probinsya=Countryside;Alaala=Memories;Duyan=Hammock;Unang Sayaw=First Dance;Pangako=Promise;"
    "Sinta=Beloved;Bagong Ideya=New Idea;Pista=Festival;Sayawan=Dance Floor;Kanto=Street Corner;"
    "Swabe=Smooth;Late Jeepney=Late Ride;Parol=Lantern;Simbang Gabi=Dawn Mass;Noche Buena=Christmas Eve;"
    "Malamig na Umaga=Cold Morning;Regalo=Gift;Kapihan=Coffee Shop;Lakad Gabi=Night Walk;"
    "Pangungulila=Longing;Huling Liham=Last Letter;Ambon=Drizzle;Paalam=Farewell;Laban=The Fight;"
    "Takbo=Run;Laro=Playtime;Kulay=Colors;Tumbang Preso=Tag Game").split(";"))


def label(name):
    """The English name shown on screen."""
    return LABEL.get(name, name)


def mood_for(style):
    return STYLE_MOOD.get(str(style or "").strip().lower(), "Masaya / Vlog")


def tracks(mood=None):
    """(mood, name) for every built-in track, or for one mood."""
    return [(m, n) for m, v in MOODS.items() if mood in (None, m) for n in v[-1]]


def file_for(name):
    return os.path.join(FOLDER, f"v{VERSION}", f"{name}.wav")


# ------------------------------------------------------------------ instruments
def hz(note):
    return 440.0 * 2 ** ((note - 69) / 12)


@lru_cache(maxsize=512)
def tone(kind, note, samples):
    """One note with its own fade in and fade out."""
    t = np.arange(samples) / RATE
    w = 2 * np.pi * hz(note) * t
    attack, release, decay = .005, .06, 0.0
    if kind == "keys":
        y, decay = np.sin(w) + .35 * np.sin(2 * w) + .12 * np.sin(3 * w), 1.6
    elif kind == "bell":
        y, decay = np.sin(w) + .5 * np.sin(2.76 * w) * np.exp(-6 * t), 3.0
    elif kind == "marimba":
        y, decay = np.sin(w) + .4 * np.sin(4 * w) * np.exp(-18 * t), 6.0
    elif kind == "pluck":
        y, decay = sum(np.sin(k * w) / k * np.exp(-2.2 * k * t) for k in range(1, 8)), 1.4
    elif kind in ("pad", "strings"):
        wob = .0025 * np.sin(2 * np.pi * 5 * t)
        y = sum(np.sin(w * d * (1 + wob)) + .3 * np.sin(2 * w * d) + (.15 * np.sin(3 * w * d) if kind == "strings" else 0)
                for d in (.997, 1.003)) / 2
        attack, release = (.5, .6) if kind == "pad" else (.25, .35)
    elif kind in ("saw", "lead"):
        y = sum((np.sin(k * w * d) / k for k in range(1, 7) for d in (.996, 1.004)), np.zeros(samples)) / 2.2
        attack, decay = .01, .8
    elif kind == "square":
        y, attack, release = .45 * np.sign(np.sin(w)), .002, .02
        decay = 2.0
    else:  # bass
        y, decay = np.sin(w) + .25 * np.sin(2 * w), .9
    env = np.exp(-decay * t)
    a, r = min(samples, int(attack * RATE)), min(samples, int(release * RATE))
    env[:a] *= np.linspace(0, 1, a)
    env[samples - r:] *= np.linspace(1, 0, r)
    return (y * env).astype(np.float32)


@lru_cache(maxsize=16)
def drum(kind):
    noise = np.random.default_rng(7).uniform(-1, 1, int(RATE * .6))
    t = np.arange(len(noise)) / RATE
    bright = np.diff(noise, prepend=0)                       # crude high-pass
    if kind == "kick":
        y = np.sin(2 * np.pi * (45 * t + 110 / 30 * (1 - np.exp(-30 * t)))) * np.exp(-9 * t)
    elif kind == "snare":
        y = .6 * bright * np.exp(-18 * t) + .5 * np.sin(2 * np.pi * 190 * t) * np.exp(-22 * t)
    elif kind == "hat":
        y = .35 * bright * np.exp(-60 * t)
    elif kind == "sleigh":
        y = .25 * bright * np.exp(-22 * t) * (1 + np.sin(2 * np.pi * 35 * t))
    else:  # boom
        y = np.sin(2 * np.pi * (38 * t + 3 * (1 - np.exp(-8 * t)))) * np.exp(-4 * t)
    y *= np.minimum(1, (len(t) - np.arange(len(t))) / 400)
    return y.astype(np.float32)


# which of the 16 steps in a bar each drum plays on
BEATS = {
    "pop": {"kick": (0, 8, 10), "snare": (4, 12), "hat": range(0, 16, 2)},
    "four": {"kick": (0, 4, 8, 12), "snare": (4, 12), "hat": (2, 6, 10, 14)},
    "lofi": {"kick": (0, 7, 10), "snare": (4, 12), "hat": range(0, 16, 2)},
    "hiphop": {"kick": (0, 3, 10, 11), "snare": (4, 12), "hat": range(16)},
    "light": {"kick": (0, 8), "hat": (4, 12)},
    "epic": {"boom": (0,), "kick": (8, 11)},
    "sleigh": {"kick": (0, 8), "snare": (4, 12), "sleigh": range(0, 16, 2)},
    "": {},
}


# ------------------------------------------------------------------ composing
def compose(name):
    """The whole track as stereo floats between -1 and 1."""
    mood = next(m for m, v in MOODS.items() if name in v[-1])
    (low, high), scale, progressions, chord_sound, lead, beat, pattern, bass, density, names = MOODS[mood]
    number = names.index(name)
    rng = random.Random(f"{mood}/{name}")
    tempo = low + (high - low) * number // max(1, len(names) - 1)
    key = 48 + (number * 5 + rng.randrange(3)) % 12            # a different key per track
    step = int(RATE * 60 / tempo / 4)                          # one sixteenth note
    first = progressions[number % len(progressions)]
    second = progressions[(number + 1) % len(progressions)]
    bars = list(first) * 2 + list(second) * 2 + list(first) * 2  # A A B
    mix = np.zeros((len(bars) * 16 * step, 2), np.float32)

    def place(sound, at, gain, pan=0.0):
        """Add a sound; whatever runs past the end wraps to the start, so the loop has no seam."""
        stereo = np.stack((sound * gain * (1 - pan) , sound * gain * (1 + pan)), 1)
        at %= len(mix)
        head = min(len(stereo), len(mix) - at)
        mix[at:at + head] += stereo[:head]
        mix[:len(stereo) - head] += stereo[head:]

    def pitch(degree, octave=0):
        return key + 12 * (octave + degree // 7) + scale[degree % 7]

    # one melody phrase of two bars for each section, repeated so it can be remembered
    def phrase():
        gap = max(1, int(4 / density))
        out, at, pos = [], 0, rng.choice((0, 2, 4))
        while at < 32:
            length = gap * rng.choice((1, 1, 2))
            if rng.random() > .2:
                out.append((at, min(length, 32 - at), pos, at % 8 == 0))
            pos = max(-2, min(9, pos + rng.choice((-2, -1, -1, 1, 1, 2))))
            at += length
        return out

    phrases = {s: phrase() for s in "AB"}
    for bar, degree in enumerate(bars):
        root, start = degree - 1, bar * 16 * step
        chord = [pitch(root + i, 1) for i in (0, 2, 4)]
        section = "B" if 8 <= bar % 24 < 16 else "A"

        if pattern == "hold":
            for i, n in enumerate(chord):
                place(tone(chord_sound, n, 16 * step), start, .11, (i - 1) * .3)
        elif pattern == "pulse":
            for s in (0, 3, 6, 8, 11, 14):
                for i, n in enumerate(chord):
                    place(tone(chord_sound, n, 2 * step), start + s * step, .085, (i - 1) * .3)
        elif pattern == "strum":
            for s in (0, 4, 6, 10, 12, 14):
                for i, n in enumerate(chord + [chord[0] + 12]):
                    place(tone(chord_sound, n, 4 * step), start + s * step + i * 500, .08, (i - 1.5) * .2)
        else:  # arpeggio
            notes = chord + [chord[0] + 12]
            for s in range(0, 16, 2):
                place(tone(chord_sound, notes[(0, 1, 2, 3, 2, 1, 2, 1)[s // 2]], 4 * step), start + s * step, .13,
                      (s % 4 - 1) * .2)

        for s, length in {"slow": ((0, 16),), "beat": ((0, 6), (6, 2), (8, 8)),
                          "eight": tuple((s, 2) for s in range(0, 16, 2))}[bass]:
            place(tone("bass", pitch(root, -1 if key > 53 else 0), length * step), start + s * step, .2)

        intro = bar < 2                                        # start a little emptier
        if not intro:
            for at, length, move, strong in phrases[section]:
                if (bar % 2) * 16 <= at < (bar % 2) * 16 + 16:
                    degree_ = root + (move - move % 2 if strong else move)  # strong beats sit on the chord
                    place(tone(lead, pitch(degree_, 2), max(length, 2) * step), start + (at % 16) * step,
                          .1 if lead in ("square", "lead") else .15, .15)
        for piece, steps in BEATS[beat].items():
            if intro and piece in ("snare", "kick"):
                continue
            for s in steps:
                swing = step // 5 if beat in ("lofi", "hiphop") and s % 4 == 2 else 0
                place(drum(piece), start + s * step + swing,
                      {"kick": .42, "snare": .2, "hat": .12, "sleigh": .16, "boom": .5}[piece],
                      .25 if piece in ("hat", "sleigh") else 0)

    # a soft echo for space, wrapped around the loop like everything else
    mix += .18 * np.roll(mix[:, ::-1], step * 3, axis=0) + .08 * np.roll(mix, step * 6, axis=0)
    mix = np.tanh(mix * 1.1)
    return mix * (.89 / max(1e-6, float(np.abs(mix).max())))


def name_of(file):
    """The track name when this is (or was, on any computer) a built-in track's file, else ""."""
    parts = str(file).replace("\\", "/").split("/")
    if len(parts) < 3 or parts[-3] != os.path.basename(FOLDER) or not parts[-2].startswith("v"):
        return ""
    name = os.path.splitext(parts[-1])[0]
    return name if any(name == n for _, n in tracks()) else ""


def beat(name):
    """Seconds in one beat of a track, exactly as it was composed."""
    for (low, high), *_, names in MOODS.values():
        if name in names:
            tempo = low + (high - low) * names.index(name) // max(1, len(names) - 1)
            return 4 * int(RATE * 60 / tempo / 4) / RATE


def beat_cuts(spans, seconds, fps=30):
    """New clip lengths so that each cut lands on a beat.

    spans is [(length, longest possible length)]. A clip is shortened to the beat before its cut,
    or lengthened to the next one when it would get shorter than two beats and has footage left.
    Cuts stay on whole frames, so the export does not drift.
    """
    out, at = [], 0.0
    for length, longest in spans:
        k = int((at + length) / seconds + 1e-6)
        end = round(k * seconds * fps) / fps
        if end - at < 2 * seconds - 1 / fps:
            k = int((at + 2 * seconds) / seconds - 1e-6) + 1
            end = round(k * seconds * fps) / fps
        new = end - at if end - at <= longest + 1e-6 else length
        out.append(new)
        at += new
    return out


def path(name):
    """The WAV file of a built-in track, made now if this is its first use."""
    out = file_for(name)
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        data = (compose(name) * 32767).astype("<i2")
        part = out + ".part"
        with wave.open(part, "wb") as f:
            f.setnchannels(2); f.setsampwidth(2); f.setframerate(RATE)
            f.writeframes(data.tobytes())
        os.replace(part, out)                                  # never leave half a file
    return out
