"""Save/Open, keeping text and audio with their clips, and the export window."""
import copy, tempfile
import hulma_export_ui as export_ui
import json, os, shutil, threading
from PySide6.QtCore import Qt, QUrl, QEventLoop, QTimer
from PySide6.QtWidgets import *
import hulma_engine as engine
import hulma_link as link
import hulma_plus as plus
from hulma_uploads import TaskStack
from hulma_jobs import Job, Cancelled


def data(ed):
    return json.dumps(dict(clips=[{k: v for k, v in c.items() if k not in ("media", "uid")}
                                  | dict(path=c["media"].get("source", c["path"])) for c in ed.clips],
                           layers=ed.layers, sounds=ed.sounds, music=ed.music, voiceover=ed.voiceover,
                           vertical=ed.vertical, markers=ed.markers, scenes=getattr(ed, "scenes", []), duck=ed.duck, aspect=ed.aspect.currentIndex(), title=ed.name_box.text()))


class Loading(QDialog):
    """A small window with the loading bar; X or Esc cancels the reading."""
    def __init__(self, ed):
        super().__init__(ed)
        self.setWindowTitle("Opening project")
        self.setWindowFlags(Qt.Dialog | Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        self.setFixedWidth(380)
        self.tasks = TaskStack(ed.tasks.accent, ed.tasks.line)
        QVBoxLayout(self).addWidget(self.tasks)
        self.stop = Job()
        self.tasks.start("open", "Opening project", cancel=self.stop.set)

    def reject(self):
        self.stop.set()


def read_media(ed, paths):
    """Read the files away from the window so the bar keeps moving. path -> media, or None if it failed.
    Returns None altogether when cancelled."""
    if not paths:
        return {}
    found, state = {}, dict(percent=0, name="")

    def work():
        for n, path in enumerate(paths):
            def report(percent, n=n):
                box.stop.check()
                state["percent"] = int((n * 100 + percent) / len(paths))
            state["name"] = f"{os.path.basename(path)} ({n + 1}/{len(paths)})"
            try:
                report(0)
                found[path] = engine.load_media(path, report)
            except Cancelled:
                return
            except Exception:
                found[path] = None

    box, loop, timer = Loading(ed), QEventLoop(), QTimer()
    worker = threading.Thread(target=work, daemon=True)

    def check():
        card = box.tasks.cards.get("open")
        if card and state["name"]:
            card.name = state["name"]
        box.tasks.set("open", state["percent"])
        if box.stop.is_set() or not worker.is_alive():
            loop.quit()
    timer.timeout.connect(check)
    box.setModal(True); box.show()
    worker.start(); timer.start(50)
    loop.exec()
    cancelled = box.stop.is_set()
    timer.stop(); box.hide(); box.deleteLater()
    return None if cancelled else found


def load(ed, text):
    """Replace what is open with a saved project. Returns how many files are missing."""
    d, media, clips = json.loads(text), {}, []
    missing = 0
    ed.relinked = plus.relink(ed, d)
    # videos and pictures on V1 and on the upper tracks, each read once
    used = [c["path"] for c in d["clips"]] + [l["path"] for l in d.get("layers", []) if l.get("kind") in ("video", "image")]
    read = read_media(ed, list(dict.fromkeys(p for p in used if p and os.path.exists(p))))
    if read is None:
        return None
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        for c in d["clips"]:
            try:
                clips.append(dict(engine.new_clip(read[c["path"]]), **c) | dict(path=read[c["path"]]["path"]))
                media[c["path"]] = read[c["path"]]
            except Exception:
                missing += 1
        media.update({p: m for p, m in read.items() if m})      # so V2-only videos are in the media bin too
        for key in ("layers", "sounds"):
            found = [x for x in d.get(key, []) if not x["path"] or os.path.exists(x["path"])]
            missing += len(d.get(key, [])) - len(found)
            d[key] = found
        ed.library.clear(); ed.undo_stack.clear(); ed.redo_stack.clear()
        ed.current = -1
        ed.load_project(d, clips, list(media.values()))
        ed.layout_ = layout(ed)
    finally:
        QApplication.restoreOverrideCursor()
    return missing


def save(ed, ask=False):
    path = ed.project_path
    if ask or not path:
        path = QFileDialog.getSaveFileName(ed, "Save Project", path or "project.hulma", "Hulma project (*.hulma)")[0]
    if not path:
        return False
    try:
        text = data(ed)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)
    except OSError as error:
        QMessageBox.warning(ed, "Save", f"Could not save: {error}")
        return False
    ed.project_path, ed.saved = path, text
    import hulma_home
    hulma_home.remember(path)
    ed.log(f"Saved: {os.path.basename(path)}")
    ed.setWindowTitle(f"{os.path.basename(path)} - Hulma AI Editor")
    ed.statusBar().showMessage(f"Saved: {path}", 4000)
    return True


def may_discard(ed):
    """True when it is fine to leave the current project."""
    if not (ed.clips or ed.layers) or data(ed) == ed.saved:
        return True
    answer = QMessageBox.question(ed, "Hulma", 'Save your changes first?',
                                  QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
    return save(ed) if answer == QMessageBox.Save else answer == QMessageBox.Discard


def open_project(ed, path=None):
    if ed.busy() or ed.pending or not may_discard(ed):
        return
    path = path or QFileDialog.getOpenFileName(ed, "Open Project", "", "Hulma project (*.hulma)")[0]
    if not path:
        return
    try:
        with open(path, encoding="utf-8") as f:
            missing = load(ed, f.read())
    except Exception as error:
        return QMessageBox.warning(ed, "Open", f"Could not open: {error}")
    if missing is None:
        return ed.log("Opening cancelled.")
    import hulma_home
    hulma_home.remember(path)
    # with files missing, Save must not silently write over the full project
    ed.project_path, ed.saved = ("", "") if missing else (path, "" if ed.relinked else data(ed))
    if missing:
        ed.log(f"{missing} file(s) are missing or moved, so they were not included.")


# ---------------------------------------------------------------- following the clips
def snap(ed, t, points):
    """The nearest point within 8 pixels of t, else t itself."""
    if not ed.snap_box.isChecked():
        return t
    points = [*points, *ed.markers]
    near = min(points, key=lambda p: abs(p - t), default=t)
    return near if abs(near - t) * ed.timeline.scale() <= 8 else t


def layout(ed):
    out, at = [], 0.0
    for c in ed.clips:
        out.append((c["uid"], c["path"], c["start"], c["end"], c["speed"], at))
        at += engine.length(c)
    return out


def total(rows):
    return rows[-1][5] + (rows[-1][3] - rows[-1][2]) / rows[-1][4] if rows else 0.0


def moved(t, old, new):
    """Where the moment t is now, and whether that footage was removed."""
    for i, (uid, path, start, end, speed, at) in enumerate(old):
        if not at - 1e-6 <= t < at + (end - start) / speed - 1e-6:
            continue
        src = start + (t - at) * speed
        same = [r for r in new if r[1] == path and r[2] - .001 <= src < r[3]]
        for r in sorted(same, key=lambda r: r[0] != uid):
            return r[5] + (src - r[2]) / r[4], False
        for r in new:
            if r[0] == uid:                                 # trimmed away: go to the nearer edge
                return r[5] + (0 if src < r[2] else max(0, (r[3] - r[2]) / r[4] - .1)), True
        for later in old[i + 1:]:
            for r in new:
                if r[0] == later[0]:
                    return r[5], True
        return total(new), True
    return max(0.0, total(new) + t - total(old)), False


def follow(ed):
    if ed.timeline.drag and ed.timeline.drag[0] == "trim":      # wait until the trim is let go
        return
    old, new = ed.layout_, layout(ed)
    if old == new:
        return
    ed.layout_ = new
    if not old or not new:
        return
    ed.markers[:] = [moved(t, old, new)[0] for t in ed.markers]
    gone, live = [], link.owners(ed)
    # lyrics follow their song, not the video; overlays dropped on the upper lanes stay where they were put
    fixed = lambda l: l.get("song") or l.get("capbg") or l.get("pin")
    songs = {l["song"].rsplit("|", 1)[0] for l in ed.layers if l.get("song")}
    for item, key in [(l, "start") for l in ed.layers if not fixed(l)] + [(s, "at") for s in ed.sounds
                                  if s["kind"] != "music" and s["path"] not in songs and s.get("link") not in live]:
        item[key], removed = moved(item[key], old, new)
        if removed and item.get("auto"):
            gone.append(item)
    ed.layers[:] = [l for l in ed.layers if not any(l is g for g in gone)]
    ed.extra.sync(); ed.timeline.update()


# ---------------------------------------------------------------- export window
def export(ed, out, text_picture, picked=None):
    picked = picked or export_ui.settings(ed)
    if picked is None:
        return
    ed.tail_run = False
    ed.player.pause()
    cancel, temp_dir = threading.Event(), tempfile.mkdtemp(prefix="hulma_export_")
    if ed.progress:
        ed.progress.dismiss()
    ed.rendering, ed.cancel_export = True, cancel
    ed.progress = export_ui.Card(ed, out, cancel)
    # a private copy of everything, so that editing can go on while this renders
    own = lambda item: {k: v if k == "media" else copy.deepcopy(v) for k, v in item.items()}
    peek = os.path.join(temp_dir, "peek.jpg")
    ed.progress.peek = peek
    args = dict(picked, peek=peek, voiceover=ed.voiceover, layers=[own(l) for l in ed.layers],
                sounds=[own(s) for s in ed.sounds] + ed.pip.export_sounds(),
                progress=ed.progressed.emit, duck=ed.duck, cancel=cancel, size=ed.canvas)
    clips, vertical = [own(c) for c in ed.clips], ed.vertical

    def work():
        try:
            temp = os.path.join(temp_dir, "final.mp4")
            engine.export(clips, temp, vertical, temp_dir, text_picture, **args)
            kind = os.path.splitext(out)[1].lower()
            if kind in (".mp3", ".gif") and not cancel.is_set():
                other = os.path.join(temp_dir, "final" + kind)
                how = (["-vn", "-q:a", "2"] if kind == ".mp3" else
                       ["-vf", "fps=12,scale=480:-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse", "-loop", "0"])
                if engine.ffmpeg("-i", temp, *how, other).returncode:
                    raise RuntimeError('Could not convert the file.')
                temp = other
            if cancel.is_set():
                raise RuntimeError('Cancelled.')
            shutil.move(temp, out)
            ed.exported.emit(f"Saved:\n{out}", True)
        except Exception as error:
            ed.exported.emit('Export cancelled.' if cancel.is_set() else f"Export failed.\n\n{error}", False)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
    threading.Thread(target=work, daemon=True).start()
