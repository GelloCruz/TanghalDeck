"""Edit a PowerPoint file in Deck Studio and save the changes back into that same file."""
import json, os, shutil, tempfile, zipfile
from pathlib import Path
from tkinter import messagebox


def can_edit(path):
    return str(path or "").lower().endswith(".pptx")


def from_studio(path):
    """A show that was sent from Deck Studio runs a temporary copy, not the person's own file."""
    path = Path(str(path or ""))
    return path.name == "presented.tdeck" or (
        path.name == "Deck Studio.pptx" and path.parent.parent == Path(tempfile.gettempdir()))


def stamp(path):
    """Changes whenever the file is saved. None while it cannot be read."""
    try:
        info = os.stat(path)
        return info.st_mtime_ns, info.st_size
    except (OSError, TypeError):
        return None


def at_risk(path):
    """What this file has that Deck Studio cannot carry over."""
    found = []
    try:
        with zipfile.ZipFile(path) as package:
            names = package.namelist()
            pages = b"".join(package.read(n) for n in names
                             if n.startswith("ppt/slides/") and n.endswith(".xml"))
        if b"<p:timing" in pages:
            found.append("animations")
        if b"<p:transition" in pages:
            found.append("slide transitions")
        if any(n.startswith("ppt/charts/") for n in names):
            found.append("charts")
        if any(n.startswith("ppt/diagrams/") for n in names):
            found.append("SmartArt")
    except (OSError, zipfile.BadZipFile):
        pass
    return found


def backup_path(path):
    path = Path(path)
    return path.with_name(f"{path.stem} (original backup).pptx")


def edit(app):
    """The "Edit this PowerPoint" button of the remote."""
    import deck_import, deck_maker
    path, mon, parent = app.ppt_path, app.ppt_mon, app.ppt_remote
    if from_studio(path):                           # the deck is in Deck Studio: the show keeps running
        return deck_maker.open_studio(app, mon)
    lost = at_risk(path)
    message = ("The slide show will stop and the file opens in Deck Studio.\n\n"
               f"When you press Save, {Path(path).name} itself is changed. A copy of the original is kept "
               f"beside it as \"{backup_path(path).name}\".\n\n"
               "Fonts, layouts and effects may look different after saving.")
    if lost:
        message += "\n\nThis file has " + ", ".join(lost) + ". These will NOT be kept in the saved file."
    if not messagebox.askokcancel("Edit this PowerPoint", message, parent=parent):
        return
    data_dir = deck_maker.sys.modules[type(app).__module__].DATA_DIR
    try:
        slides = deck_import.read(path, Path(data_dir) / "deck_imports")
    except Exception as exc:
        return messagebox.showerror("Edit this PowerPoint", f"Could not read this file.\n{exc}", parent=parent)
    app.stop_ppt()                                  # PowerPoint would keep the file locked
    deck_maker.open_studio(app, mon)
    import workspace
    studio = workspace.get(app).pages["powerpoint:deck"].studio
    studio.stop_edit()
    studio.load(slides, str(path))
    studio.history = []
    studio.status.config(text=f"Editing {Path(path).name}. Save writes your changes into this file.")


def save(studio):
    path = Path(studio.path)
    temp = path.with_name(f"~{path.stem}.saving.pptx")
    try:
        studio.win.config(cursor="watch")
        studio.win.update_idletasks()
        if path.exists() and not backup_path(path).exists():     # the first original is never replaced
            shutil.copy2(path, backup_path(path))
        studio.write_pptx(str(temp))
        os.replace(temp, path)
    except PermissionError:
        messagebox.showerror("Save", f"{path.name} is in use. Close it in PowerPoint, or end the slide show, "
                             "then save again.", parent=studio.win)
        return False
    except Exception as exc:
        messagebox.showerror("Save", str(exc), parent=studio.win)
        return False
    finally:
        studio.win.config(cursor="")
        temp.unlink(missing_ok=True)
    studio.saved = json.dumps(studio.slides)
    studio.disk = (studio.path, stamp(path))        # our own save is not a change to read back
    studio.record()
    studio.retitle()
    studio.status.config(text=f"Saved to {path.name}")
    return True
