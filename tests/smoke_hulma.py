"""Run before a release:  python tests/smoke_hulma.py

Opens Hulma without showing it, edits a generated video, adds music, exports,
and saves and reopens the project. Your own settings and autosave are not touched.
"""
import os
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="hulma-test-")
os.environ["APPDATA"] = TMP                          # the autosave goes here
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt":                                  # offscreen Qt has no fonts of its own
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
sys.path[:0] = [os.path.join(ROOT, "hulma"), ROOT]
import _paths  # noqa: E402,F401

errors = []


def hook(kind, value, trace):                        # errors inside Qt events would otherwise be silent
    errors.append("".join(traceback.format_exception(kind, value, trace)))


sys.excepthook = hook


def main():
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QMessageBox

    app = QApplication.instance() or QApplication(sys.argv[:1])
    import hulma_editor, hulma_engine as engine, hulma_layout, hulma_music, hulma_music_panel
    import hulma_project, hulma_project_intelligence, hulma_setup

    settings = lambda *_: QSettings(os.path.join(TMP, "settings.ini"), QSettings.IniFormat)
    for module in (hulma_layout, hulma_music_panel, hulma_project_intelligence):
        module.QSettings = settings
    hulma_music.FOLDER = os.path.join(TMP, "TanghalDeck Music")

    def asked(*args, **_):
        errors.append(f"An unexpected message box appeared: {args[1:3]}")
        return QMessageBox.No

    QMessageBox.question = QMessageBox.warning = QMessageBox.critical = QMessageBox.information = asked

    def wait(until, seconds=120):
        end = time.time() + seconds
        app.processEvents()
        while not until() and time.time() < end:
            app.processEvents()
            time.sleep(.02)
        assert until(), "timed out"

    def step(name):
        assert not errors, "\n".join(errors)
        print("OK  ", name, flush=True)

    ed = hulma_editor.Editor()
    ed.show()
    for _ in range(20):
        app.processEvents()
        time.sleep(.05)
    step("editor opens")

    video = os.path.join(TMP, "clip.mp4")
    made = engine.ffmpeg("-y", "-f", "lavfi", "-i", "testsrc=d=12:s=320x180", "-f", "lavfi", "-i", "sine=d=12",
                         "-shortest", video)
    assert os.path.exists(video), made.stderr.decode("utf-8", "replace")
    ed.clips = [engine.new_clip(engine.load_media(video))]
    ed.select(0)
    step("video loads")

    hulma_setup.Setup(ed).deleteLater()
    step("Auto Edit choices screen")

    ed.music_panel.auto.setCurrentIndex(0)
    ed.auto_edit("Vlog")
    wait(lambda: not ed.director.running and not ed.busy())
    assert any(s["kind"] == "music" for s in ed.sounds), "Auto Edit added no music"
    step("Auto Edit with music")

    out = os.path.join(TMP, "out.mp4")
    engine.export(ed.clips, out, False, TMP, lambda *_: None, sounds=ed.sounds, height=360)
    assert os.path.getsize(out) > 1000, "the export is empty"
    step("export")

    # a talking video has hundreds of caption layers: they must share render passes, not take one each
    import hulma_templates
    words = [dict(text=f"salita{i}", start=i * .05, dur=.05) for i in range(200)]
    info = dict(hook_top="Unang linya", hook_bottom="pangalawa", cta_top="Follow", cta_bottom="for more", badges=[])
    hulma_templates.build(ed, words, info, "Viral Talk")
    passes = []
    began = time.time()
    engine.export(ed.clips, out, True, TMP, hulma_editor.text_picture, layers=ed.layers, height=360,
                  progress=lambda done, total: passes.append(total), peek=os.path.join(TMP, "peek.jpg"))
    assert passes[-1] // 1000 < 20 and time.time() - began < 180, "caption layers are not being batched"
    assert os.path.getsize(os.path.join(TMP, "peek.jpg")) > 500, "no export preview picture"
    for name in hulma_templates.TEMPLATES:
        assert hulma_templates.switch(ed, name), name
        assert len(hulma_templates.words_of(ed)) == len(words), f"{name} lost words"
    step("templates and many-layer export")

    # snap to export: a short bright click counts, a long tone does not
    import numpy as np, hulma_snap, hulma_copystyle
    noise = np.random.default_rng(1).standard_normal
    room = (noise(32000) * .003).astype(np.float32)
    click = (np.diff(noise(641)) * np.exp(-np.arange(640) / 80)).astype(np.float32)
    room[16000:16640] += click / np.abs(click).max() * .6
    tone = np.r_[np.zeros(16000), .6 * np.sin(np.arange(16000) * 1.2)].astype(np.float32)
    assert hulma_snap.Detector().feed(room) and not hulma_snap.Detector().feed(tone), "snap detector"
    step("snap detector")

    # copying a style from a video file, and using it
    style = hulma_copystyle.analyze(video)
    hulma_templates.extras.SAVE = hulma_templates.extras.Path(TMP) / "autosave.json"
    name = hulma_templates.keep_copied(style)
    assert hulma_templates.switch(ed, name), "the copied style could not be applied"
    step("copy a video's style")

    text, count = hulma_project.data(ed), len(ed.clips)
    assert hulma_project.load(ed, text) == 0 and len(ed.clips) == count, "the project did not reopen"
    app.processEvents()
    step("save and reopen project")


if __name__ == "__main__":
    code = 0
    try:
        main()
        print("\nAll Hulma tests passed.")
    except BaseException:
        traceback.print_exc()
        print("\n".join(errors), file=sys.stderr)
        print("\nHULMA TEST FAILED", file=sys.stderr)
        code = 1
    sys.stdout.flush(); sys.stderr.flush()
    os._exit(code)                                    # do not wait for the editor's background threads
