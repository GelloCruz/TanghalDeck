"""Hulma's engine: reads footage, plans an edit, and renders it. No window code in here.

The planner works on measurements (loudness, picture change, brightness, sharpness, colour).
It does not understand what is said or shown, and it runs fully offline."""
import hulma_fx
import random, wave
import hashlib, itertools, os, re, shutil, subprocess
from pathlib import Path
import numpy as np

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ENV_RATE = 20                       # loudness readings per second
SW, SH = 96, 54                     # size of the sampled pictures
_uid = itertools.count(1)
IMAGES = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
SIZES = [(1920, 1080), (1080, 1920), (1080, 1080), (1080, 1350)]     # 16:9, 9:16, 1:1, 4:5

STYLES = {
    # gap: shortest silence removed, shot: longest shot before the framing changes
    "Vlog":         dict(gap=0.45, shot=5.0, zoom=1.14, sat=1.12, contrast=1.04, warmth=0.015, fade=0.35, target=0),
    "Cinematic":    dict(gap=0.90, shot=9.0, zoom=1.07, sat=0.94, contrast=1.10, warmth=0.030, fade=0.80, target=0),
    "Talking head": dict(gap=0.40, shot=7.0, zoom=1.18, sat=1.04, contrast=1.02, warmth=0.008, fade=0.25, target=0),
    "Highlights":   dict(gap=0.40, shot=4.0, zoom=1.12, sat=1.15, contrast=1.08, warmth=0.015, fade=0.40, target=30),
    "TikTok / Reels":  dict(gap=0.30, shot=3.0, zoom=1.20, sat=1.18, contrast=1.08, warmth=0.010, fade=0.20, target=0),
    "Christmas party": dict(gap=0.60, shot=5.0, zoom=1.12, sat=1.15, contrast=1.05, warmth=0.040, fade=0.50, target=0),
    "Wedding":         dict(gap=0.90, shot=8.0, zoom=1.08, sat=0.98, contrast=0.98, warmth=0.030, fade=0.90, target=0),
    "Tutorial":        dict(gap=0.50, shot=8.0, zoom=1.15, sat=1.02, contrast=1.03, warmth=0.000, fade=0.20, target=0),
}


def ffmpeg(*args):
    import imageio_ffmpeg
    return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-y", *args],
                          capture_output=True, creationflags=NO_WINDOW)


def ffmpeg_progress(args, seconds, report):
    """Like ffmpeg(), but calls report(percent) while it works."""
    import imageio_ffmpeg, tempfile
    with tempfile.TemporaryFile() as errors:
        job = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-y", "-progress", "pipe:1",
                                "-nostats", *args], stdout=subprocess.PIPE, stderr=errors, creationflags=NO_WINDOW)
        try:
            for line in job.stdout:
                name, _, value = line.decode("ascii", "replace").strip().partition("=")
                if name == "out_time_us" and value.isdigit():
                    report(min(99, int(int(value) / 1e4 / max(seconds, .1))))
        except BaseException:               # cancelled: stop ffmpeg too
            job.kill(); job.wait()
            raise
        job.wait()
        errors.seek(0)
        return subprocess.CompletedProcess(args, job.returncode, b"", errors.read())


def samples(path):
    """A 16 kHz mono WAV as numbers, so the speech model does not need its own audio reader."""
    with wave.open(path, "rb") as f:
        return np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768.0


def clock(t):
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


# ---------------------------------------------------------------- reading footage
def still_video(path):
    folder = Path(os.environ.get("APPDATA") or Path.home()) / "Hulma" / "stills"
    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{os.path.abspath(path)}{os.path.getmtime(path)}".encode()).hexdigest()[:16]
    out = folder / f"{key}.mp4"
    if not out.exists():
        temp = folder / f"{key}.part.mp4"
        done = ffmpeg("-loop", "1", "-framerate", "10", "-i", path, "-t", "60", "-vf",
                      "scale='min(1920,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease,"
                      "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
                      "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-g", "10", str(temp))
        if done.returncode:
            raise ValueError('Could not open the picture.')
        os.replace(temp, out)
    return str(out)


def read_frames(args, expected, progress):
    """Like ffmpeg(*args).stdout for raw frames, reporting 0..1 as they arrive."""
    import imageio_ffmpeg
    proc = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *args],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    data = bytearray()
    with proc:
        try:
            while chunk := proc.stdout.read(SW * SH * 3):
                data += chunk
                progress(min(1.0, len(data) / (SW * SH * 3) / max(1.0, expected)))
        except BaseException:
            proc.kill()
            raise
    return bytes(data)


def load_media(path, progress=None):
    """Measure one video once. Every clip cut from it shares this."""
    if path.lower().endswith(IMAGES):
        media = load_media(still_video(path), progress)
        return dict(media, source=path, name=os.path.basename(path), default=5.0)
    info = ffmpeg("-i", path).stderr.decode("utf-8", "replace")
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if not found or "Video:" not in info:
        raise ValueError("This is not a video that can be opened.")
    h, m, s = found.groups()
    dur = int(h) * 3600 + int(m) * 60 + float(s)
    rate = min(4.0, 2400 / max(dur, 1))
    args = ("-i", path, "-an", "-vf", f"fps={rate},scale={SW}:{SH}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
    if progress:                                     # pictures are most of the work: 0-90%
        raw = read_frames(args, dur * rate, lambda done: progress(int(done * 90)))
    else:
        raw = ffmpeg(*args).stdout
    count = len(raw) // (SW * SH * 3)
    if not count:
        raise ValueError("No picture could be read from this video.")
    frames = np.frombuffer(raw[:count * SW * SH * 3], np.uint8).reshape(count, SH, SW, 3)
    env = np.zeros(0, np.float32)
    if "Audio:" in info:
        pcm = np.frombuffer(ffmpeg("-i", path, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-").stdout,
                            np.int16).astype(np.float32) / 32768
        step = 8000 // ENV_RATE
        n = len(pcm) // step
        if n:
            env = np.sqrt((pcm[:n * step].reshape(n, step) ** 2).mean(axis=1))
    luma = frames[..., 0] * .299 + frames[..., 1] * .587 + frames[..., 2] * .114
    motion = np.zeros(count)
    if count > 1:
        motion[1:] = np.abs(np.diff(luma, axis=0)).mean(axis=(1, 2))
    sharp = np.abs(np.diff(luma, axis=2)).mean(axis=(1, 2))
    return dict(path=path, name=os.path.basename(path), dur=dur, rate=rate, frames=frames, env=env,
                audio=len(env) > 0, luma=luma.mean(axis=(1, 2)), spread=luma.std(axis=(1, 2)),
                motion=motion, sharp=sharp, rgb=frames.mean(axis=(1, 2)))


def new_clip(media, start=0.0, end=None):
    return dict(uid=next(_uid), media=media, path=media["path"], start=start,
                end=media.get("default", media["dur"]) if end is None else end, x=0.0, y=0.0, scale=1.0, rot=0.0, opacity=1.0,
                speed=1.0, bright=0.0, contrast=1.0, sat=1.0, warmth=0.0, stab=False, voice=False,
                text="", fadein=0.0, fadeout=0.0, trans="", tdur=0.6, mute=False, vol=1.0, chroma="", sim=0.18, bgimg="", keys=(), flip=False, flipv=False, blurbg=False, cl=0.0, cr=0.0, ct=0.0, cb=0.0)


def copy_clip(c, **changes):
    return dict(c, uid=next(_uid), **{"trans": "", **changes})


def at_key(c, t):
    """(scale, x, y) at source time t."""
    keys = c["keys"]
    return tuple(float(np.interp(t, [k[0] for k in keys], [k[i] for k in keys])) for i in (1, 2, 3))


def key_expr(c, i, time):
    """The same line between keyframes, written for FFmpeg."""
    keys = c["keys"]

    def tree(a, b):                     # halves, so hundreds of keyframes stay shallow
        if b - a == 1:
            p, q = keys[a], keys[b]
            return f"{p[i]:.4f}+{q[i] - p[i]:.4f}*({time}-{p[0]:.3f})/{max(q[0] - p[0], .001):.3f}"
        m = (a + b) // 2
        return f"if(lt({time},{keys[m][0]:.3f}),{tree(a, m)},{tree(m, b)})"
    if len(keys) == 1:
        return f"{keys[0][i]:.4f}"
    return (f"if(lt({time},{keys[0][0]:.3f}),{keys[0][i]:.4f},"
            f"if(lt({time},{keys[-1][0]:.3f}),{tree(0, len(keys) - 1)},{keys[-1][i]:.4f}))")


def tempo(speed):
    """atempo goes no lower than half speed, so slower speeds are chained."""
    out = []
    while speed < .5:
        out.append("atempo=0.5")
        speed /= .5
    return out + [f"atempo={speed}"]


def when_audio(c):
    return f"({c['start']:.3f}+t*{c['speed']})"


def length(c):
    return (c["end"] - c["start"]) / c["speed"]


def span(media, key, a, b):
    """The readings of one measurement between two source times."""
    data = media[key]
    i = int(a * media["rate"])
    return data[min(i, len(data) - 1):max(i + 1, int(b * media["rate"]))]


# ---------------------------------------------------------------- planning
def loud_ranges(media, a, b, gap):
    """Parts of [a, b] worth keeping by sound, or None when the sound gives no basis for cutting."""
    env = media["env"][int(a * ENV_RATE):int(b * ENV_RATE)]
    if len(env) < ENV_RATE:
        return None
    db = 20 * np.log10(env + 1e-5)
    floor, peak = np.percentile(db, 8), np.percentile(db, 92)
    if peak - floor < 12 or peak < -50:
        return None
    loud = db > max(floor + (peak - floor) * .35, -55)
    ranges, begin = [], None
    for i, on in enumerate([*loud, False]):
        if on and begin is None:
            begin = i
        elif not on and begin is not None:
            s, e = a + begin / ENV_RATE - .12, a + i / ENV_RATE + .18
            if ranges and s - ranges[-1][1] < gap:
                ranges[-1][1] = e
            else:
                ranges.append([s, e])
            begin = None
    out = [(max(a, s), min(b, e)) for s, e in ranges if e - s > .45]
    if out:
        if out[0][0] - a < gap:
            out[0] = (a, out[0][1])
        if b - out[-1][1] < gap:
            out[-1] = (out[-1][0], b)
    return out or None


def black_ranges(media, a, b):
    rate, out, begin = media["rate"], [], None
    first = int(a * rate)
    values = span(media, "luma", a, b)
    for i, v in enumerate([*values, 255]):
        if v < 14 and begin is None:
            begin = i
        elif v >= 14 and begin is not None:
            s, e = (first + begin) / rate, (first + i) / rate
            if e - s >= .5:
                out.append((max(a, s), min(b, e)))
            begin = None
    return out


def subtract(ranges, holes):
    for hs, he in holes:
        ranges = [(s, e) for a, b in ranges for s, e in ((a, min(b, hs)), (max(a, he), b)) if e - s > .3]
    return ranges


def shot_points(media, a, b, longest):
    """Where to cut inside a kept range: real scene changes first, then break up very long shots."""
    rate, motion = media["rate"], media["motion"]
    typical = float(np.median(motion)) if len(motion) else 0
    points = []
    for i in range(int(a * rate) + 1, min(int(b * rate), len(motion))):
        t = i / rate
        if motion[i] > max(28, typical * 4) and t - (points[-1] if points else a) > 1.0 and b - t > 1.0:
            points.append(t)
    edges, extra = [a, *points, b], []
    for s, e in zip(edges, edges[1:]):
        pieces = int((e - s) // longest)
        for k in range(1, pieces + 1):
            want = s + (e - s) * k / (pieces + 1)
            env = media["env"][int((want - .8) * ENV_RATE):int((want + .8) * ENV_RATE)]
            if len(env):                                    # cut in the quietest moment nearby
                want = max(a, want - .8) + float(env.argmin()) / ENV_RATE
            if s + 1 < want < e - 1:
                extra.append(want)
    return sorted(points + extra), set(points)


def score(media, a, b):
    """How lively and clear a piece looks and sounds. Higher is better."""
    value = min(float(span(media, "motion", a, b).mean()), 30) / 30
    value += min(float(span(media, "sharp", a, b).mean()), 14) / 14
    value -= abs(float(span(media, "luma", a, b).mean()) - 120) / 200
    env = media["env"][int(a * ENV_RATE):int(b * ENV_RATE)]
    if len(env):
        value += min(float(env.mean()) * 6, 1.2)
    return value


def grade(c, style):
    """Colour settings worked out from what the pictures measure."""
    m, a, b = c["media"], c["start"], c["end"]
    luma, spread = float(span(m, "luma", a, b).mean()), float(span(m, "spread", a, b).mean())
    r, _, blue = span(m, "rgb", a, b).mean(axis=0)
    return dict(bright=round(float(np.clip((118 - luma) / 255 * .5, -.10, .12)), 3),
                contrast=round(float(np.clip(52 / max(spread, 1), .97, 1.12)) * style["contrast"], 3),
                sat=style["sat"],
                warmth=round(float(np.clip((blue - r) / 255 * .25, -.04, .04)) + style["warmth"], 3))


def plan_auto_edit(clips, style_name, title="", target=None):
    """Turn the timeline into a list of small steps, in the order a person would do them.

    Steps are (kind, data, message). Kinds: note, scan, split, remove, set."""
    style = dict(STYLES[style_name])
    for key in ("gap", "shot"):
        style[key] *= random.uniform(.75, 1.3)          # a different rhythm each time
    style["zoom"] = 1 + (style["zoom"] - 1) * random.uniform(.6, 1.6)
    target = style["target"] if target is None else target
    steps, kept = [], []
    total = sum(map(length, clips))
    steps.append(("note", {}, f"Okay, {style_name} style. First I will watch the {total:.0f} seconds of footage."))

    for c in list(clips):
        m, a, b = c["media"], c["start"], c["end"]
        steps.append(("scan", dict(uid=c["uid"]), f"Analyzing {m['name']}: sound, motion, light."))
        ranges = loud_ranges(m, a, b, style["gap"])
        silent = ranges is None
        ranges = [(a, b)] if silent else ranges
        black = black_ranges(m, a, b)
        ranges = subtract(ranges, black)
        if silent and m["audio"]:
            steps.append(("note", {}, 'There are no clear gaps in its sound, so I will not cut by audio.'))
        parts = []                                          # (start, end, keep, why, scene_change)
        at = a
        for s, e in ranges:
            if s - at > .05:
                why = 'black screen' if any(x < s and y > at for x, y in black) else "silence"
                parts.append((at, s, False, why, False))
            points, scenes = shot_points(m, s, e, style["shot"])
            edges = [s, *points, e]
            parts += [(x, y, True, "", y in scenes) for x, y in zip(edges, edges[1:])]
            at = e
        if b - at > .05:
            parts.append((at, b, False, 'silent or empty', False))
        if not parts:
            parts = [(a, b, False, 'nothing usable here', False)]

        uid = c["uid"]
        for i, (s, e, keep, why, scene) in enumerate(parts):
            if i + 1 < len(parts):
                rest = next(_uid)
                reason = 'new scene' if scene else 'split here'
                steps.append(("split", dict(uid=uid, at=e, new=rest), f"Cut at {clock(e)}, {reason}."))
            if keep:
                kept.append(dict(uid=uid, media=m, start=s, end=e, speed=c["speed"]))
            else:
                steps.append(("remove", dict(uid=uid), f"Removing {e - s:.1f}s: {why}."))
            if i + 1 < len(parts):
                uid = rest

    if target and sum(map(length, kept)) > target:
        best, used = set(), 0.0
        for c in sorted(kept, key=lambda c: -score(c["media"], c["start"], c["end"])):
            if used + length(c) <= target + 1.5:
                best.add(c["uid"])
                used += length(c)
        if not best:                                        # every piece is longer than the target
            top = max(kept, key=lambda c: score(c["media"], c["start"], c["end"]))
            best = {top["uid"]}
        steps.append(("note", {}, f"I will pick the best parts to reach about {target}s."))
        for c in kept:
            if c["uid"] not in best:
                steps.append(("remove", dict(uid=c["uid"]), f"Left out of the highlights: {length(c):.1f}s of this."))
        kept = [c for c in kept if c["uid"] in best]

    if not kept:
        return [("note", {}, 'I found nothing worth keeping, so I will not touch your video.')]

    steps.append(("note", {}, 'Now color. Balancing light and white balance per shot.'))
    for i, c in enumerate(kept):
        values = grade(c, style)
        steps.append(("set", dict(uid=c["uid"], values=values),
                      f"Shot {i + 1}: exposure {values['bright']:+.2f}, contrast {values['contrast']:.2f}."))

    punched = 0
    for i in range(1, len(kept)):
        near = kept[i - 1]["media"] is kept[i]["media"]
        if near and i % 2:                                  # hide the jump cut with a closer framing
            steps.append(("set", dict(uid=kept[i]["uid"], values=dict(scale=style["zoom"])),
                          'Punch-in to hide the jump cut.' if not punched else 'Punch-in again.'))
            punched += 1
    for c in kept:
        if c["media"]["audio"]:
            steps.append(("set", dict(uid=c["uid"], values=dict(voice=True)),
                          'Cleaning the audio and evening out the volume.'))

    if title:
        first = kept[0]
        if length(first) > 4.5:
            cut = first["start"] + 3.0 * first["speed"]
            rest = next(_uid)
            steps.append(("split", dict(uid=first["uid"], at=cut, new=rest, carry=True),
                          'Splitting the first shot for the title.'))
            kept[:1] = [dict(first, end=cut), dict(first, uid=rest, start=cut)]
            first = kept[0]
        steps.append(("set", dict(uid=first["uid"], values=dict(text=title)), f"Title: “{title}”"))

    steps.append(("set", dict(uid=kept[0]["uid"], values=dict(fadein=style["fade"])), 'Fade in at the start.'))
    steps.append(("set", dict(uid=kept[-1]["uid"], values=dict(fadeout=style["fade"])), 'Fade out at the end.'))
    for prev, nxt in zip(kept, kept[1:]):
        if prev["media"] is not nxt["media"]:
            steps.append(("set", dict(uid=prev["uid"], values=dict(fadeout=.25)), 'Dip to black before changing videos.'))
            steps.append(("set", dict(uid=nxt["uid"], values=dict(fadein=.25)), 'Next video coming in.'))

    # slow zoom keyframes, a different direction and strength on each shot
    moved = 0
    for c in kept:
        if length(c) < 2:
            continue
        near, far = 1.0, random.uniform(1.06, style["zoom"] + .04)
        if random.random() < .5:
            near, far = far, near
        steps.append(("set", dict(uid=c["uid"], values=dict(keys=[[c["start"], near, 0.0, 0.0], [c["end"], far, 0.0, 0.0]])),
                      "Keyframes: slow zoom." if not moved else "Another slow zoom."))
        moved += 1
    # a transition on every few cuts, so they do not all look alike
    kinds = random.sample(["fade", "zoomin", "slideleft", "wipeleft", "fadeblack", "circleclose", "slideup"], 7)
    for n, c in enumerate(kept[2::3]):
        steps.append(("set", dict(uid=c["uid"], values=dict(trans=kinds[n % 7], tdur=.4)), "Adding a transition."))

    final = sum(map(length, kept))
    steps.append(("note", {}, f"Done. From {total:.0f}s down to {final:.0f}s. Play it, and press Ctrl+Z if you do not like it."))
    return steps


def apply_step(clips, kind, data):
    """Change the timeline by one step. Returns the index touched, or -1."""
    index = next((i for i, c in enumerate(clips) if c["uid"] == data.get("uid")), -1)
    if index < 0:
        return -1
    c = clips[index]
    if kind == "split" and c["start"] < data["at"] < c["end"]:
        rest = dict(c, uid=data["new"], start=data["at"], text="", fadein=0.0, trans="")
        c["end"], c["fadeout"] = data["at"], 0.0
        clips.insert(index + 1, rest)
    elif kind == "remove":
        del clips[index]
        index = min(index, len(clips) - 1)
    elif kind == "set":
        c.update(data["values"])
    return index


# ---------------------------------------------------------------- colour (same numbers in preview and export)
def tone_table(c):
    """One 256-entry table each for red, green and blue."""
    v = np.arange(256, dtype=np.float32)
    base = (v - 128) * c["contrast"] + 128 + c["bright"] * 255
    return [np.clip(base + shift * 255, 0, 255).astype(np.uint8) for shift in (c["warmth"], 0.0, -c["warmth"])]


def saturation_matrix(s):
    weights = np.array([.299, .587, .114])
    return (1 - s) * np.tile(weights, (3, 1)) + s * np.eye(3)


def colour_filters(c):
    if (c["bright"], c["contrast"], c["sat"], c["warmth"]) == (0, 1, 1, 0):
        return []
    lut = ":".join(f"{ch}='clip((val-128)*{c['contrast']}+128+{(c['bright'] + shift) * 255:.3f},0,255)'"
                   for ch, shift in (("r", c["warmth"]), ("g", 0), ("b", -c["warmth"])))
    m = saturation_matrix(c["sat"])
    mix = ":".join(f"{a}{b}={m[i][j]:.4f}" for i, a in enumerate("rgb") for j, b in enumerate("rgb"))
    return ["format=rgba", f"lutrgb={lut}", f"colorchannelmixer={mix}"]


# ---------------------------------------------------------------- export
def gpu_encoder():
    """The first hardware H.264 encoder that really works on this PC, or None."""
    for name, quality in (("h264_nvenc", lambda q: ["-preset", "p4", "-cq", str(q), "-b:v", "0"]),
                          ("h264_qsv", lambda q: ["-global_quality", str(q)]),
                          ("h264_amf", lambda q: ["-rc", "cqp", "-qp_i", str(q), "-qp_p", str(q)])):
        if not ffmpeg("-f", "lavfi", "-i", "color=s=640x360:d=0.1", "-pix_fmt", "yuv420p", "-c:v", name, "-f", "null", "-").returncode:
            return name, quality
    return None


def project_length(clips, layers):
    """The clips, or longer if a layer goes on after them."""
    video = sum(map(length, clips))
    return max([video] + [l["start"] + l["dur"] for l in layers])


LAYERS_PER_PASS = 150                   # keeps the command short enough for Windows


def stays_still(l):
    """Text or a picture that only appears and disappears."""
    return (l["kind"] in ("text", "image") and not any(l.get(key) for key in ("anim", "fadein", "fadeout", "keys", "blurbg")))


def ink_box(picture):
    """(left, top, width, height) of what is not see-through in a QImage, or None."""
    from PySide6.QtGui import QImage
    img = picture.convertToFormat(QImage.Format_RGBA8888)
    alpha = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())[:, 3:img.width() * 4:4]
    rows, cols = np.flatnonzero(alpha.any(axis=1)), np.flatnonzero(alpha.any(axis=0))
    if not rows.size:
        return None
    left, top = int(cols[0]) & ~1, int(rows[0]) & ~1
    return left, top, int(cols[-1]) + 1 - left, int(rows[-1]) + 1 - top


def export(clips, out, vertical, tmp, text_picture, voiceover="", music="", progress=lambda done, total: None, layers=(), sounds=(), height=1080, crf=20, cancel=None, size=None, duck=.75, fps=30, gpu=False, peek=""):
    """Render every clip to the same format, join them, then mix in voiceover and music."""
    k = height / 1080
    W, H = (round(n * k / 2) * 2 for n in (size or SIZES[int(vertical)]))
    showing = [l for l in layers if l["start"] < project_length(clips, layers) and not (l.get("capbg") and clips)]
    passes, held = 0, 0                 # still words and pictures share a pass; see flush() below
    for l in showing:
        held = held + 1 if stays_still(l) else 0
        passes += held % LAYERS_PER_PASS == 1 if held else 1
    steps = (len(clips) + 1 + (not clips) + any(c["trans"] for c in clips[1:]) + bool(voiceover or sounds)
             + passes + (project_length(clips, layers) > sum(map(length, clips)) + .01))
    done_steps = 0
    # the percent follows seconds of video to render, not the number of steps; copying is nearly free
    total_long = project_length(clips, layers)
    full_passes = (steps - len(clips) - 1 - (not clips) - bool(voiceover or sounds))
    work = max(.1, sum(map(length, clips)) + total_long * (full_passes + (.02 if clips else 1)
                                                           + (.05 if voiceover or sounds else 0)))
    done_work = 0.0
    encoder = gpu_encoder() if gpu else None

    def run(*args):
        nonlocal done_steps, done_work
        import imageio_ffmpeg
        progress(int(min(done_work, work) / work * steps * 1000), steps * 1000)
        args = list(args)
        if encoder and "libx264" in args:
            i = args.index("libx264") - 1
            args[i:i + 6] = ["-c:v", encoder[0], *encoder[1](crf)]        # replaces codec, preset and crf
        log = os.path.join(tmp, "ffmpeg.log")
        meter = os.path.join(tmp, "progress.txt")
        seconds = float(args[args.index("-t", args.index("-map")) + 1]) if "-map" in args and "-t" in args[args.index("-map"):] \
            else project_length(clips, layers)
        copying = any(a in ("-c", "-c:v") and args[i + 1] == "copy" for i, a in enumerate(args[:-1]))
        cost = seconds * ((.05 if voiceover or sounds else 1) if copying and "-filter_complex" in args else .02 if copying else 1)
        if os.path.isfile(meter):
            os.remove(meter)            # the last step's numbers must not count for this one
        if peek and "-filter_complex" in args:      # a second, tiny output: what the export looks like right now
            graph = args[args.index("-filter_complex") + 1]
            label = next((args[i + 1] for i, a in enumerate(args[:-1])
                          if a == "-map" and args[i + 1].startswith("[") and args[i + 1] not in ("[a]", "[safe]")), None)
            if label:
                args[args.index("-filter_complex") + 1] = (
                    f"{graph};{label}split[kept][look];[look]fps=2,scale=360:-2:out_range=full,format=yuvj420p[peek]")
                args[next(i for i, a in enumerate(args) if a == label and args[i - 1] == "-map")] = "[kept]"
                args += ["-map", "[peek]", "-t", f"{seconds:.3f}", "-update", "1", "-q:v", "5", "-f", "image2", peek]
        if "-filter_complex" in args:
            at = args.index("-filter_complex")
            if len(args[at + 1]) > 6000:        # Windows limits the length of a command
                script = Path(tmp, "graph.txt"); script.write_text(args[at + 1], encoding="utf-8")
                old = imageio_ffmpeg.get_ffmpeg_version() < "7"
                args[at:at + 2] = ["-filter_complex_script" if old else "-/filter_complex", str(script)]
        with open(log, "wb") as errors:
            job = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-y", "-progress", meter, *args],
                                   stdout=subprocess.DEVNULL, stderr=errors, creationflags=NO_WINDOW)
            while True:
                try:
                    job.wait(.2)
                    break
                except subprocess.TimeoutExpired:
                    if cancel and cancel.is_set():
                        job.kill()
                    made = re.findall(r"out_time_us=(\d+)", Path(meter).read_text("ascii", "replace")[-600:]
                                      if os.path.isfile(meter) else "")
                    if made:
                        part = min(.99, int(made[-1]) / 1e6 / max(seconds, .1))
                        progress(int(min(done_work + part * cost, work) / work * steps * 1000), steps * 1000)
        if cancel and cancel.is_set():
            raise RuntimeError('Cancelled.')
        if job.returncode:
            raise RuntimeError(Path(log).read_text("utf-8", "replace")[-600:])
        done_steps += 1
        done_work += cost

    parts = []
    for n, c in enumerate(clips):
        dur = length(c)
        inputs = ["-ss", f"{c['start']:.3f}", "-t", f"{c['end'] - c['start']:.3f}", "-i", c["path"]]
        fit = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}" if vertical and not c["blurbg"]
               else f"scale={W}:{H}:force_original_aspect_ratio=decrease")
        video = (["deshake"] if c["stab"] else []) + [fit]
        mirror = ["hflip"] * c["flip"] + ["vflip"] * c["flipv"]
        video += mirror
        if c["chroma"]:
            video += ["format=yuva420p", f"chromakey=0x{c['chroma'][1:]}:{c['sim']}:0.05", "format=rgba"]
        video += colour_filters(c)
        for cube_key in [key for key in ("lut", "gradecube") if c.get(key)]:
            cube = Path(c[cube_key]).as_posix().replace(":", "\\:")
            video.append(f"lut3d=file='{cube}'")
        angle = c["rot"] * 3.14159265 / 180
        l, r, t, b = c["cl"], c["cr"], c["ct"], c["cb"]
        if l or r or t or b:                # cut the edges, then pad with clear pixels so nothing moves
            kw, kh = 1 - l - r, 1 - t - b
            video += ["format=rgba", f"crop=iw*{kw}:ih*{kh}:iw*{l}:ih*{t}",
                      f"pad=trunc(iw/{kw})+2:trunc(ih/{kh})+2:trunc(iw*{l / kw}):trunc(ih*{t / kh}):color=black@0"]
        video.append("format=rgba")
        video.append(f"colorchannelmixer=aa={c['opacity']}")     # must stay ahead of an animated zoom
        if c["rot"]:                        # turned before zooming, so an animated zoom stays valid
            video.append(f"rotate={angle}:ow=rotw({angle}):oh=roth({angle}):c=none")
        if c["keys"]:
            zoom = key_expr(c, 1, f"(t+{c['start']:.3f})")
            video.append(f"scale=w='trunc(iw*({zoom})/2)*2':h=-2:eval=frame")
        else:
            video.append(f"scale=trunc(iw*{c['scale']}/2)*2:-2")
        video += [f"setpts=(PTS-STARTPTS)/{c['speed']}", f"fps={fps}"]
        count, back = 1, f"color=black:s={W}x{H}:r={fps}"
        if c["bgimg"]:
            inputs += ["-loop", "1", "-framerate", str(fps), "-i", c["bgimg"]]
            back = f"[1:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
            count = 2
        elif c["blurbg"]:
            soft = [f"scale={W // 8}:{H // 8}:force_original_aspect_ratio=increase", f"crop={W // 8}:{H // 8}",
                    *mirror, "boxblur=4:2", f"scale={W}:{H}", "setsar=1", f"setpts=(PTS-STARTPTS)/{c['speed']}", f"fps={fps}"]
            back = f"[0:v]{','.join(soft)}"
        px, py = f"{c['x'] * k}", f"{c['y'] * k}"
        if c["keys"]:
            when = f"({c['start']:.3f}+t*{c['speed']})"
            px, py = (f"({key_expr(c, i, when)})*{k}" for i in (2, 3))
        graph = (f"{back}[bg];[0:v]{','.join(video)}[fg];"
                 f"[bg][fg]overlay=x='(W-w)/2+{px}':y='(H-h)/2+{py}':eof_action=endall:shortest=1")
        if c["text"]:
            png = os.path.join(tmp, f"text{n}.png")
            text_picture(c["text"], W, H).save(png)
            inputs += ["-i", png]
            graph += f"[base];[base][{count}:v]overlay"
            count += 1
        if c["fadein"]:
            graph += f",fade=t=in:st=0:d={min(c['fadein'], dur):.3f}"
        if c["fadeout"]:
            graph += f",fade=t=out:st={max(0, dur - c['fadeout']):.3f}:d={min(c['fadeout'], dur):.3f}"
        graph += ",format=yuv420p[v]"
        # very short audio fades at both ends stop clicks at the cuts
        edges = [f"afade=t=in:d={max(.02, c['fadein']):.3f}",
                 f"afade=t=out:st={max(0, dur - max(.02, c['fadeout'])):.3f}:d={max(.02, c['fadeout']):.3f}"]
        if c["media"]["audio"]:
            sound = tempo(c["speed"]) + (["highpass=f=80", "afftdn", "loudnorm"] if c["voice"] else [])
            sound += [f"volume={0 if c['mute'] else c['vol']}"]
            if c.get("vkeys"):
                sound.append(f"volume=volume='{key_expr(dict(keys=c['vkeys']), 1, when_audio(c))}':eval=frame")
            sound.append("alimiter=limit=0.95:level=false")
            graph += f";[0:a]{','.join(sound + ['aresample=48000', *edges, 'apad'])}[a]"
            amap = "[a]"
        else:
            inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            amap = f"{count}:a"
        part = os.path.join(tmp, f"part{n}.mp4")
        run(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", amap, "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-c:a", "aac", "-ar", "48000", "-ac", "2", part)
        parts.append(part)

    listing = os.path.join(tmp, "parts.txt")
    Path(listing).write_text("".join("file '%s'\n" % Path(p).as_posix().replace("'", "'\\''") for p in parts),
                             encoding="utf-8")
    joined = os.path.join(tmp, "joined.mp4")
    video, total = sum(map(length, clips)), project_length(clips, layers)
    if clips:
        run("-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", joined)
    else:                               # only layers: they play over black
        run("-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={fps}", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", joined)
        video = total
    encode = ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-c:a", "copy", "-t", f"{total:.3f}"]
    if any(c["trans"] for c in clips[1:]):
        # the old clip's last frame is held during the transition, so no timing shifts
        inputs, graph, last, at = [], [], "v0", 0.0
        for n, (c, part) in enumerate(zip(clips, parts)):
            inputs += ["-i", part]
            graph.append(f"[{n}:v]settb=AVTB,fps={fps},setpts=PTS-STARTPTS[v{n}]")
            if n:
                d = min(c["tdur"], length(c)) if c["trans"] else 1 / fps
                graph.append(f"[{last}]tpad=stop_mode=clone:stop_duration={d:.3f}[h{n}];"
                             f"[h{n}][v{n}]xfade=transition={hulma_fx.xfade_name(c['trans'])}:duration={d:.3f}:offset={at:.3f}[x{n}]")
                last = f"x{n}"
            at += length(c)
        mixed = os.path.join(tmp, "mixed.mp4")
        run(*inputs, "-i", joined, "-filter_complex", ";".join(graph), "-map", f"[{last}]",
            "-map", f"{len(parts)}:a", *encode, mixed)
        joined = mixed
    if total > video + .01:             # layers go on after the clips: add black and silence under them
        longer = os.path.join(tmp, "longer.mp4")
        run("-i", joined, "-vf", f"tpad=stop_mode=add:stop_duration={total - video:.3f}:color=black", "-af", "apad",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-t", f"{total:.3f}", longer)
        joined = longer
    held = []                           # (inputs, scale filters, x, y, shown from, shown until)

    def flush():
        """All the collected words and pictures go on in one pass, not one render each."""
        nonlocal joined
        if not held:
            return
        inputs, graph, last = [], [], "0:v"
        for i, (source, size, x, y, a, b) in enumerate(held, 1):
            inputs += ["-i", source]
            graph.append(f"[{i}:v]{size}[f{i}];[{last}][f{i}]overlay={x}:{y}:eof_action=repeat:"
                         f"enable='between(t,{a:.3f},{b - .001:.3f})'[o{i}]")
            last = f"o{i}"
        graph.append(f"[{last}]format=yuv420p[v]")
        target = os.path.join(tmp, f"held{done_steps}.mp4")
        run("-i", joined, *inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "0:a", *encode, target)
        joined = target
        held.clear()

    for n, l in enumerate(layers):
        a, b = l["start"], l["start"] + l["dur"]
        if a >= total or (l.get("capbg") and clips):    # caption screen: only when there is no video
            continue
        if not stays_still(l):
            flush()                         # keeps the layers in their stacking order
        if l["kind"] == "blur":             # hide a part of the picture
            w = max(16, min(W, int(W * l["scale"]) // 2 * 2))
            h = max(16, min(H, int(W * l["scale"] * l["ratio"]) // 2 * 2))
            left = int(min(max((W - w) / 2 + l["x"] * k, 0), W - w))
            top = int(min(max((H - h) / 2 + l["y"] * k, 0), H - h))
            hide = (f"scale={max(2, w // 24)}:{max(2, h // 24)},scale={w}:{h}:flags=neighbor" if l["text"] == "Mosaic"
                    else f"scale={max(2, w // 8)}:{max(2, h // 8)},boxblur=2:2,scale={w}:{h}")
            target = os.path.join(tmp, f"over{n}.mp4")
            if l.get("keys"):               # tracked: the hidden area moves, its size stays
                when = f"(t-{a:.3f})"
                left = f"'clip({(W - w) / 2}+({key_expr(l, 2, when)})*{k},0,{W - w})'"
                top = f"'clip({(H - h) / 2}+({key_expr(l, 3, when)})*{k},0,{H - h})'"
            run("-i", joined, "-filter_complex",
                f"[0:v]split[main][part];[part]crop={w}:{h}:{left}:{top},{hide}[fg];"
                f"[main][fg]overlay={left}:{top}:enable='between(t,{a:.3f},{b:.3f})',format=yuv420p[v]",
                "-map", "[v]", "-map", "0:a", *encode, target)
            joined = target
            continue
        x, y = f"(W-w)/2+{l['x'] * k}", f"(H-h)/2+{l['y'] * k}"
        if l["kind"] == "text":
            source = os.path.join(tmp, f"layer{n}.png")
            picture = text_picture(l["text"], W, H, l.get("font", "Arial"), l)
            if stays_still(l) and not l.get("rot"):     # keep only the part with letters: much less to blend
                box = ink_box(picture)
                if box:
                    bx, by, bw, bh = box
                    picture = picture.copy(bx, by, bw, bh)
                    x = f"{(W - W * l['scale']) / 2 + l['x'] * k + bx * l['scale']:.1f}"
                    y = f"{(H - H * l['scale']) / 2 + l['y'] * k + by * l['scale']:.1f}"
            picture.save(source)
            extra, size = ["-loop", "1", "-i", source], f"scale='max(2,trunc(iw*{l['scale']}/2)*2)':-2"
            anim = l.get("anim", "")
            if anim:
                size += f",format=rgba,fade=t=in:st={a:.3f}:d=0.4:alpha=1"
            slide = f"{200 * k}*max(0,1-(t-{a:.3f})/0.4)"
            x += f"-{slide}" if anim == "right" else ""
            y += f"+{slide}" if anim == "up" else ""
            x, y = f"'{x}'", f"'{y}'"
        else:
            extra = ["-itsoffset", f"{a:.3f}", "-ss", f"{l.get('src', 0.0):.3f}", "-i", l["path"]] if l["kind"] == "video" else ["-i", l["path"]]
            size = f"scale=trunc({W * l['scale']}/2)*2:-2"
            if l.get("keys"):               # animated size and place; times count from the layer's start
                when = f"(t-{a:.3f})"
                size = f"scale=w='trunc({W}*({key_expr(l, 1, when)})/2)*2':h=-2:eval=frame"
                x = f"'(W-w)/2+({key_expr(l, 2, when)})*{k}'"
                y = f"'(H-h)/2+({key_expr(l, 3, when)})*{k}'"
                if l["kind"] == "image":
                    extra = ["-loop", "1", "-framerate", str(fps), *extra]
            look = dict(dict(bright=0.0, contrast=1.0, sat=1.0, warmth=0.0), **l)
            moving = l["kind"] == "video"
            before = ["deshake"] * bool(moving and l.get("stab"))
            before += ["hflip"] * bool(l.get("flip")) + ["vflip"] * bool(l.get("flipv"))
            before += colour_filters(look)
            for cube_key in [key for key in ("lut", "gradecube") if l.get(key)]:
                cube = Path(l[cube_key]).as_posix().replace(":", "\\:")
                before.append(f"lut3d=file='{cube}'")
            cl, cr, ct, cb = (l.get(key, 0.0) for key in ("cl", "cr", "ct", "cb"))
            if cl or cr or ct or cb:
                kw, kh = 1 - cl - cr, 1 - ct - cb
                before += ["format=rgba", f"crop=iw*{kw}:ih*{kh}:iw*{cl}:ih*{ct}",
                           f"pad=trunc(iw/{kw})+2:trunc(ih/{kh})+2:trunc(iw*{cl / kw}):trunc(ih*{ct / kh}):color=black@0"]
            if moving and l.get("speed", 1.0) != 1:
                before.append(f"setpts=(PTS-STARTPTS)/{l['speed']}+{a:.3f}/TB")
            soft = ([f for f in before if not f.startswith(("crop", "pad"))] +
                    [f"scale={W // 8}:{H // 8}:force_original_aspect_ratio=increase", f"crop={W // 8}:{H // 8}",
                     "boxblur=4:2", f"scale={W}:{H}", "setsar=1"])
            if before:
                size = ",".join(before) + "," + size
            if l.get("chroma"):
                size = f"format=yuva420p,chromakey=0x{l['chroma'][1:]}:{l.get('sim', .18)}:0.05,format=rgba,{size}"
        after = []                      # see-through, turn and fades apply to text too
        if l.get("opacity", 1.0) < 1:
            after.append(f"colorchannelmixer=aa={l['opacity']}")
        if l.get("rot"):
            angle = l["rot"] * 3.14159265 / 180
            after.append(f"rotate={angle}:ow=rotw({angle}):oh=roth({angle}):c=none")
        for way, st in (("in", a), ("out", b - l.get("fadeout", 0.0))):
            if l.get(f"fade{way}"):
                after.append(f"fade=t={way}:st={max(0.0, st):.3f}:d={min(l[f'fade{way}'], b - a):.3f}:alpha=1")
        if after:
            size += ",format=rgba," + ",".join(after)
        if l["kind"] == "image" and "-loop" not in extra and (l.get("fadein") or l.get("fadeout")):
            extra = ["-loop", "1", "-framerate", str(fps), *extra]          # a fade needs more than one frame
        # a still picture has only one frame, so it must be held; a looped one must stop with the video
        ending = ("eof_action=pass" if l["kind"] != "image" else "shortest=1" if "-loop" in extra else "eof_action=repeat")
        if stays_still(l):
            held.append((extra[-1], size, x, y, a, b))
            if len(held) >= LAYERS_PER_PASS:
                flush()
            continue
        target = os.path.join(tmp, f"over{n}.mp4")
        shown = f"{ending}:enable='between(t,{a:.3f},{b:.3f})'"
        graph = f"[1:v]{size}[fg];[0:v][fg]overlay={x}:{y}:{shown},format=yuv420p[v]"
        if l["kind"] in ("image", "video") and l.get("blurbg"):
            graph = (f"[1:v]split[s][c];[c]{','.join(soft)}[back];[0:v][back]overlay=0:0:{shown}[mid];"
                     f"[s]{size}[fg];[mid][fg]overlay={x}:{y}:{shown},format=yuv420p[v]")
        run("-i", joined, *extra, "-filter_complex", graph,
            "-map", "[v]", "-map", "0:a", *encode, target)
        joined = target
    flush()
    if not (voiceover or sounds):
        shutil.move(joined, out)
        return
    inputs, graph, talk, beds, n = ["-i", joined], [], ["[0:a]"], [], 1
    if voiceover:
        inputs += ["-i", voiceover]
        graph.append(f"[{n}:a]aresample=48000[vo]")
        talk.append("[vo]")
        n += 1
    for s in sounds:
        if s["at"] >= total:
            continue
        d = min(s["dur"], total - s["at"])
        inputs += (["-stream_loop", "-1"] if s["kind"] == "music" else []) + [
            "-ss", f"{s['start']:.3f}", "-t", f"{d * s['speed']:.3f}", "-i", s["path"]]
        clean = ["highpass=f=80", "afftdn", "loudnorm"] if s.get("voice") else []
        chain = [*tempo(s["speed"]), *clean, "aresample=48000", "aformat=channel_layouts=stereo", f"volume={s['vol']}"]
        if s.get("vkeys"):
            chain.append(f"volume=volume='{key_expr(dict(keys=s['vkeys']), 1, 't')}':eval=frame")
        if s["fadein"]:
            chain.append(f"afade=t=in:d={min(s['fadein'], d):.3f}")
        if s["fadeout"]:
            chain.append(f"afade=t=out:st={max(0, d - s['fadeout']):.3f}:d={min(s['fadeout'], d):.3f}")
        chain.append(f"adelay={int(s['at'] * 1000)}:all=1")
        graph.append(f"[{n}:a]{','.join(chain)}[s{n}]")
        (beds if s["kind"] == "music" and not s.get("noduck") else talk).append(f"[s{n}]")
        n += 1

    def mix(names, label):
        graph.append(f"{''.join(names)}amix=inputs={len(names)}:duration=longest:normalize=0,apad,atrim=0:{total:.3f}[{label}]")

    mix(talk, "talk")
    end = "[talk]"
    if beds:                                # the music gets quieter while someone talks
        mix(beds, "bed")
        graph.append(f"[talk]asplit=2[main][key];[bed][key]sidechaincompress=threshold=0.03:ratio=20:attack=80:release=500:mix={duck:.2f}[duck];"
                     "[main][duck]amix=inputs=2:duration=first:normalize=0[a]")
        end = "[a]"
    graph.append(f"{end}alimiter=limit=0.95:level=false[safe]")
    end = "[safe]"
    run(*inputs, "-filter_complex", ";".join(graph), "-map", "0:v", "-map", end, "-c:v", "copy", "-c:a", "aac",
        "-t", f"{total:.3f}", out)
