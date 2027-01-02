"""A saved .tdeck carries everything: the slides with their settings, and every picture,
video and sound they use, so it opens the same on another PC."""
import hashlib, json, os, re, shutil, threading, time, zipfile
from pathlib import Path

MARK = "tdeck-media:"
WORDS = ("text", "notes")               # what the user typed is never taken for a file name


def swap(value, change, key=None):
    """A copy of the slides with `change` applied to every string that is not typed words."""
    if isinstance(value, dict):
        return {k: swap(v, change, k) for k, v in value.items()}
    if isinstance(value, list):
        return [swap(v, change, key) for v in value]
    return change(value) if isinstance(value, str) and key not in WORDS else value


def digest(path):
    mark = hashlib.sha1()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            mark.update(block)
    return mark.hexdigest()[:12]


def write(path, slides):
    """Save the package. Returns the media files that could not be found."""
    files, missing = {}, []

    def pack(text):
        if not os.path.isabs(text):
            return text
        if not os.path.isfile(text):
            if os.path.splitext(text)[1]:
                missing.append(text)
            return text
        if text not in files:
            files[text] = f"media/{digest(text)}_{Path(text).name}"
        return MARK + files[text]

    deck = swap(slides, pack)
    temp = Path(f"{path}.{threading.get_ident()}.tmp")
    try:
        with zipfile.ZipFile(temp, "w") as package:       # media is already compressed: just store it
            package.writestr("deck.json", json.dumps(deck), compress_type=zipfile.ZIP_DEFLATED)
            for source, name in {name: (source, name) for source, name in files.items()}.values():
                package.write(source, name)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return sorted(set(missing))


def read(path, data_dir):
    """Slides from a .tdeck, old (text only) or new (package)."""
    if not zipfile.is_zipfile(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))
    folder = Path(data_dir) / "deck_packages"
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as package:
        def unpack(text):
            if not text.startswith(MARK):
                return text
            name = text[len(MARK):]
            info = package.getinfo(name)
            target = folder / Path(name).name              # never outside this folder
            if not target.is_file() or target.stat().st_size != info.file_size:
                temp = target.with_name(target.name + ".tmp")
                with package.open(info) as source, open(temp, "wb") as out:
                    shutil.copyfileobj(source, out)
                temp.replace(target)
            return str(target)
        return swap(json.loads(package.read("deck.json")), unpack)


def import_copy(source, data_dir, taken=()):
    """Bring a deck file into the app under a name nothing else has: Lesson, Lesson (1), Lesson (2)…"""
    folder = Path(data_dir) / "my_decks"
    folder.mkdir(parents=True, exist_ok=True)
    source = Path(source)
    taken = set(taken) | {f.stem.casefold() for f in folder.glob("*.tdeck")}
    name, n = source.stem, 0
    while name.casefold() in taken:
        n += 1
        name = f"{re.sub(r' [(][0-9]+[)]$', '', source.stem)} ({n})"
    target = folder / f"{name}.tdeck"
    shutil.copyfile(source, target)
    return str(target)


# ----- clean up copies that no deck uses any more -----
COPY_FOLDERS = ("deck_images", "deck_imports", "deck_packages", "deck_videos")
KEEP_DAYS = 7


def clean_unused(data_dir):
    """Move media copies that nothing refers to into data/deck_trash, emptied after KEEP_DAYS.

    Run only at start-up, when there is no undo history or running show that still needs a file.
    The person's own files, outside these folders, are never touched."""
    data = Path(data_dir)
    trash = data / "deck_trash"
    try:
        for old in trash.glob("*"):
            if time.time() - old.stat().st_mtime > KEEP_DAYS * 86400:
                old.unlink()
        used = []                               # the text of everything that can name a media file
        for file in data.rglob("*"):
            kind = file.suffix.lower()
            if kind in (".json", ".bak") or (kind == ".tdeck" and not zipfile.is_zipfile(file)):
                used.append(file.read_text(encoding="utf-8", errors="ignore"))
        used = "\n".join(used)
        for name in COPY_FOLDERS:
            for file in (data / name).glob("*"):
                if file.is_file() and file.name not in used and json.dumps(file.name)[1:-1] not in used:
                    trash.mkdir(exist_ok=True)
                    file.replace(trash / file.name)
                    os.utime(trash / file.name)     # the days are counted from now
    except OSError as exc:                      # when in doubt, leave the files where they are
        print("Clean up:", exc)
