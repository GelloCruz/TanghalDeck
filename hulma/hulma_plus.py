"""Proxy preview, relinking, mirror, blurred background, mosaic and subtitles."""
import hashlib, os, re, threading
from pathlib import Path
import hulma_music
from PySide6.QtWidgets import *
import hulma_engine as engine

_queued, _one = set(), threading.Lock()


def preview_path(path):
    """A small copy of a big video for smooth preview; the original until it is ready. Export never uses it."""
    try:
        key = hashlib.sha1(f"{os.path.abspath(path)}{os.path.getmtime(path)}".encode()).hexdigest()[:16]
    except OSError:
        return path
    folder = Path(os.environ.get("APPDATA") or Path.home()) / "Hulma" / "proxy"
    out = folder / f"{key}.mp4"
    if out.exists():
        return str(out)
    if key not in _queued:
        _queued.add(key)

        def work():
            with _one:                                      # one at a time, so the PC stays usable
                info = engine.ffmpeg("-i", path).stderr.decode("utf-8", "replace")
                size = re.search(r"Video:.*? (\d{3,5})x(\d{3,5})", info)
                if not size or max(map(int, size.groups())) <= 1280:
                    return
                folder.mkdir(parents=True, exist_ok=True)
                temp = folder / f"{key}.part.mp4"
                done = engine.ffmpeg("-i", path, "-vf", "scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2",
                                     "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", "-g", "15", "-c:a", "aac", str(temp))
                if not done.returncode:
                    os.replace(temp, out)
        threading.Thread(target=work, daemon=True).start()
    return path


def relink(ed, d):
    """Ask where the missing files of a project went. Files moved together are found by themselves."""
    spots = [(c, k) for c in d["clips"] for k in ("path", "bgimg")]
    spots += [(x, "path") for x in d.get("layers", []) + d.get("sounds", [])] + [(d, "voiceover"), (d, "music")]
    found, folders = {}, []
    for item, key in spots:
        old = item.get(key)
        if not old or os.path.exists(old):
            continue
        if old not in found and hulma_music.name_of(old):      # built-in music is simply made again
            found[old] = hulma_music.path(hulma_music.name_of(old))
        if old not in found:
            name = os.path.basename(old)
            new = next((p for p in (os.path.join(f, name) for f in folders) if os.path.exists(p)), "")
            if not new:
                new = QFileDialog.getOpenFileName(ed, f"Missing {name}. Locate the file (Cancel to skip)", "")[0]
            found[old] = new
            if new:
                folders.append(os.path.dirname(new))
        if found[old]:
            item[key] = found[old]
    return any(found.values())


def seconds(stamp):
    h, m, s = stamp.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def stamp(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def import_srt(ed):
    path = QFileDialog.getOpenFileName(ed, "Import subtitle", "", "Subtitle (*.srt)")[0]
    if not path:
        return
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    pattern = r"(\d+:\d\d:\d\d[,.]\d+)\s*-->\s*(\d+:\d\d:\d\d[,.]\d+)[^\n]*\n(.*?)(?=\n\s*\n|\Z)"
    rows = re.findall(pattern, text.replace("\r", ""), re.S)
    if not rows:
        return ed.log('No subtitles were found in the file.')
    ed.remember()
    for a, b, words in rows:
        ed.layers.append(dict(kind="text", path="", text=" ".join(re.sub(r"<[^>]+>", "", words).split()), start=seconds(a),
                              dur=max(.2, seconds(b) - seconds(a)), x=0.0, y=0.0, scale=1.0, auto=True))
    ed.extra.sync(); ed.stage.refresh()
    ed.log(f"{len(rows)} subtitle(s) imported.")


def export_srt(ed):
    texts = [l for l in ed.layers if l["kind"] == "text"]
    rows = sorted([l for l in texts if l.get("auto")] or texts, key=lambda l: l["start"])
    if not rows:
        return ed.log('There is no text or caption to export.')
    path = QFileDialog.getSaveFileName(ed, "Export subtitle", "hulma.srt", "Subtitle (*.srt)")[0]
    if path:
        Path(path).write_text("".join(f"{n}\n{stamp(l['start'])} --> {stamp(l['start'] + l['dur'])}\n{l['text']}\n\n"
                                      for n, l in enumerate(rows, 1)), encoding="utf-8")
        ed.log(f"Exported the {len(rows)} subtitle.")


def build_tab(ed):
    tab = QWidget(); box = QVBoxLayout(tab)
    index = ed.tabs.count()
    for key, name in (("flip", "Mirror (left-right)"), ("flipv", 'Flip (upside down)'),
                      ("blurbg", 'Blurred background (whole video visible)')):
        check = QCheckBox(name)
        check.clicked.connect(lambda on, k=key: not ed.busy() and (ed.remember(), ed.set_value(k, on)))
        box.addWidget(check); ed.checks[key] = (check, index)
    for name, style in (("+ Mosaic (mukha, plaka)", "Mosaic"), ("+ Blur", "Blur")):
        box.addWidget(ed.button(name, lambda s=style: ed.extra.add("blur", text=s, scale=.15, ratio=1.0), edits=True))
    box.addWidget(ed.button("Import .srt", lambda: import_srt(ed), edits=True))
    box.addWidget(ed.button("Export .srt", lambda: export_srt(ed), edits=True))
    box.addStretch()
    ed.tabs.addTab(tab, 'More')
