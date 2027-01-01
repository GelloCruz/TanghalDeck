"""Named instrument setups (e.g. one per service) kept beside instrument.json."""
import re
import shutil


def folder(current):
    return current.with_name("setups")


def names(current):
    return sorted((p.stem for p in folder(current).glob("*.json")), key=str.casefold)


def _file(current, name):
    clean = re.sub(r'[<>:"/\\|?*]', "", name).strip(" .")
    if not clean:
        raise ValueError("Type a name for the setup.")
    return folder(current) / f"{clean}.json"


def store(current, name):
    target = _file(current, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(current, target)
    return target.stem


def apply(current, name):
    temp = current.with_suffix(".tmp")
    shutil.copyfile(_file(current, name), temp)
    temp.replace(current)


def set_startup(current, name):
    """An empty name turns startup loading off."""
    marker = folder(current) / "startup.txt"
    if not name:
        marker.unlink(missing_ok=True)
        return
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(name, encoding="utf-8")


def startup(current):
    try:
        name = (folder(current) / "startup.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return name if name in names(current) else ""
