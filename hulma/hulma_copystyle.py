"""Copy the editing style of a video you like, from a link or a file.

What is measured: how often it cuts, where the captions sit, their size, colour and words at a time,
yellow badges, black bars and the colour grade. Fonts, animations and motion graphics are not copied,
and nothing from the other video itself ever goes into yours."""
import json
import os
import re
import tempfile

import numpy as np

import hulma_engine as engine

LONGEST = 90            # seconds of the reference that are looked at
FPS = 4


def is_link(text):
    return bool(re.match(r"https?://\S+$", text.strip()))


def fetch(link, folder, progress=lambda text: None):
    """Download the picture of a video at a link (YouTube, TikTok, Facebook, and others yt-dlp knows)."""
    try:
        import imageio_ffmpeg
        import yt_dlp
    except ImportError:
        raise RuntimeError("A link needs yt-dlp: pip install yt-dlp")

    def moved(state):
        if state.get("status") == "downloading":
            progress(f"Dina-download… {state.get('_percent_str', '').strip()}")

    options = dict(format="bv*[height<=720]/b[height<=720]/b", outtmpl=os.path.join(folder, "reference.%(ext)s"),
                   noplaylist=True, quiet=True, no_warnings=True, noprogress=True, max_filesize=300 * 1024 * 1024,
                   ffmpeg_location=imageio_ffmpeg.get_ffmpeg_exe(), progress_hooks=[moved], socket_timeout=30)
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            downloader.download([link.strip()])
    except Exception as error:
        raise RuntimeError("Couldn't download the link (it may be private, need a login, or yt-dlp is outdated). "
                           f"You can also choose the video file.\n\n{str(error)[-300:]}")
    found = [f for f in os.listdir(folder) if f.startswith("reference.") and not f.endswith(".part")]
    if not found:
        raise RuntimeError("No video was downloaded from the link.")
    return os.path.join(folder, found[0])


def frames_of(path):
    info = engine.ffmpeg("-i", path).stderr.decode("utf-8", "replace")
    size = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", info)
    if not size:
        raise RuntimeError("This file has no picture.")
    tall = int(size.group(2)) > int(size.group(1))
    w, h = (270, 480) if tall else (480, 270)
    raw = engine.ffmpeg("-t", str(LONGEST), "-i", path, "-an", "-vf",
                        f"fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-").stdout
    count = len(raw) // (w * h * 3)
    if count < FPS * 3:
        raise RuntimeError("The video is too short (it needs at least 3 seconds).")
    return np.frombuffer(raw[:count * w * h * 3], np.uint8).reshape(count, h, w, 3)


def colour_of(frames):
    """(brightness, contrast, saturation, warmth) of a stack of frames, each 0..1."""
    x = frames[::max(1, len(frames) // 40), ::4, ::4].astype(np.float32) / 255
    luma = x @ np.array([.299, .587, .114], np.float32)
    high = x.max(axis=-1)
    return [float(luma.mean()), float(luma.std()), float(((high - x.min(axis=-1)) / np.maximum(high, .05)).mean()),
            float((x[..., 0] - x[..., 2]).mean())]


def captions_of(frames):
    """Where the changing, centred, outlined text is: dict(cy, size, color, words) or None."""
    import cv2
    n, h, w, _ = frames.shape
    masks = []
    for f in frames:
        hsv = cv2.cvtColor(f, cv2.COLOR_RGB2HSV)
        hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        white = (val > 225) & (sat < 50)
        yellow = (val > 190) & (sat > 140) & (hue >= 18) & (hue <= 36)
        dark = cv2.dilate((val < 110).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        masks.append((((white | yellow) & dark).astype(np.uint8), yellow))
    still = sum(m.astype(np.float32) for m, _ in masks) / n > .6          # logos and fixed screens
    bands = {}
    for i, (mask, yellow) in enumerate(masks):
        mask = mask * ~still
        joined = cv2.dilate(mask, np.ones((3, 9), np.uint8))
        count, _, stats, centres = cv2.connectedComponentsWithStats(joined)
        for box in range(1, count):
            x, y, bw, bh, _ = stats[box]
            cx, cy = centres[box]
            letters = mask[y:y + bh, x:x + bw]
            if not (abs(cx / w - .5) < .07 and .012 < bh / h < .09 and .06 < bw / w < .92 and bw > bh * 1.4
                    and .12 < letters.mean() < .75):
                continue
            band = bands.setdefault(int(cy / h * 25), dict(seen={}, rows=[]))
            text = cv2.resize(letters * 255, (32, 8))
            band["seen"][i] = text
            band["rows"].append((cy / h, (bh - 2) / h, bw / w, float(yellow[y:y + bh, x:x + bw][letters > 0].mean())))
    best = None
    for band in bands.values():
        order = sorted(band["seen"])
        changes = sum(np.abs(band["seen"][a].astype(int) - band["seen"][b].astype(int)).mean() > 25
                      for a, b in zip(order, order[1:]))
        score = len(order) * changes
        if len(order) >= n * .25 and changes >= 3 and (best is None or score > best[0]):
            best = score, band["rows"]
    if not best:
        return None
    cy, size, wide, yellow = np.median(np.array(best[1]), axis=0)
    return dict(cy=round(float(cy), 3), size=float(size), color="#ffe600" if yellow > .5 else "#ffffff",
                words=1 if wide < .3 else 2 if wide < .5 else 3)


def badges_of(frames):
    """True when solid yellow labels show up now and then."""
    import cv2
    seen = 0
    for f in frames:
        hsv = cv2.cvtColor(f, cv2.COLOR_RGB2HSV)
        yellow = cv2.inRange(hsv, (18, 140, 180), (36, 255, 255))
        yellow = cv2.morphologyEx(yellow, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        count, _, stats, centres = cv2.connectedComponentsWithStats(yellow)
        h, w = yellow.shape
        seen += any(bw > bh * 2.5 and .02 < bh / h < .08 and bw / w > .2 and area > bw * bh * .7
                    and abs(centres[i][0] / w - .5) < .08
                    for i, (_, _, bw, bh, area) in enumerate(stats[1:], 1))
    return seen >= max(3, len(frames) * .02)


def cuts_of(path):
    """Hard cuts, from ffmpeg's scene score: camera shake does not count as one."""
    log = engine.ffmpeg("-t", str(LONGEST), "-i", path, "-an", "-vf", "select='gt(scene,0.25)',showinfo",
                        "-f", "null", "-").stderr.decode("utf-8", "replace")
    found, last = 0, -1.0
    for at in map(float, re.findall(r"pts_time:([\d.]+)", log)):
        if at - last >= .5:
            found, last = found + 1, at
    return found


def analyze(path):
    frames = frames_of(path)
    n, h, w, _ = frames.shape
    cuts = cuts_of(path)
    edge = max(2, h // 20)
    dark = [(f[:edge].max() < 30 and f[-edge:].max() < 30) for f in frames]
    return dict(shot=round(n / FPS / (cuts + 1), 2), cuts=cuts, colour=colour_of(frames),
                caption=captions_of(frames), badges=bool(badges_of(frames)), bars=bool(sum(dark) > n * .8))


def template_of(style):
    """The measurements as an entry for hulma_templates.TEMPLATES."""
    import hulma_templates as templates
    from hulma_text import T
    cap = style.get("caption") or dict(cy=.76, size=.028, color="#ffffff", words=1)
    size = min(1.6, max(.6, cap["size"] * 1920 / 62))

    def design(color, scale, cy, bg="", edge="#000000"):
        return T("tpl", "", "Segoe UI Black", color, outline=edge, bg=bg, scale=scale, cy=cy, anim="", width=8)

    badge = (design("#111111", .75, max(.2, cap["cy"] - .1), bg="#ffd60a", edge="") if style["badges"]
             else design("#ffffff", .8, max(.2, cap["cy"] - .1)))
    every = min(12.0, max(2.0, style["shot"]))
    return dict(templates._template(
        f"Copied style: a cut every ~{style['shot']:.0f}s, {cap['words']} words", cap["words"],
        design(cap["color"], size, cap["cy"]), design("#ffffff", 1.5, .13), design("#ffe600", 1.7, .19), badge,
        punch=style["cuts"] > 0, bars=style["bars"]), every=every, ref=style["colour"])


def copy(source, progress=lambda text: None):
    """(style measurements) from a link or a file. A downloaded video is deleted right after."""
    with tempfile.TemporaryDirectory(prefix="hulma_ref_") as folder:
        path = fetch(source, folder, progress) if is_link(source) else source
        if not os.path.isfile(path):
            raise RuntimeError("File not found.")
        progress("Studying the style…")
        return analyze(path)


# ------------------------------------------------------------------ the window
def ask(ed, source=""):
    """Get a link or a file from the user, then learn and apply its style."""
    from PySide6.QtWidgets import QFileDialog, QInputDialog
    from hulma_jobs import Job
    if ed.busy():
        return
    if not source:
        source, ok = QInputDialog.getText(ed, "Copy an editing style",
                                          "Paste the video link (leave blank to choose a file):")
        if not ok:
            return
        source = source.strip() or QFileDialog.getOpenFileName(ed, "Video to copy", "",
                                                               "Video (*.mp4 *.mov *.mkv *.webm *.avi *.m4v)")[0]
    if not source:
        return
    stop = Job()
    ed.tasks.start("style", "Copying the style", None, stop.set)
    ed.log("Hulma: Watching the video to copy its style…")

    def work():
        try:
            found, error = copy(source, lambda text: stop.post(ed.log, text) if "%" not in text else stop.check()), ""
        except Exception as problem:
            found, error = None, str(problem)
        stop.post(learned, ed, found, error)
    stop.start(work)


def learned(ed, style, error):
    import hulma_templates as templates
    ed.tasks.finish("style", not error)
    if error:
        return ed.log(f"Couldn't copy the style. {error}")
    name = templates.keep_copied(style)
    cap = style["caption"]
    ed.log(f"{name}: a cut every ~{style['shot']:.0f}s; " +
           (f"captions {cap['words']} words, {'dilaw' if cap['color'] == '#ffe600' else 'puti'}, "
            f"{cap['cy'] * 100:.0f}% from the top" if cap else "no captions found (using the default)") +
           f"{'; yellow badge' if style['badges'] else ''}{'; black bars' if style['bars'] else ''}.")
    ed.pro.box.addItem(name)
    ed.pro.box.setCurrentText(name)
    if ed.clips or ed.library.count():
        ed.pro.run(name)
