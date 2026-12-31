import _paths  # noqa: F401
import os, subprocess, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hulma"))
import numpy as np
from PySide6.QtWidgets import QApplication
APP = QApplication.instance() or QApplication([])
import hulma_engine as engine, hulma_fx, hulma_studio, hulma_style, hulma_text


def test_new_transition_masks_stay_in_range():
    Y, X = np.mgrid[0:108, 0:192].astype(float)
    names = dict(X=X, Y=Y, W=192, H=108, mod=np.fmod, floor=np.floor, sin=np.sin, abs=np.abs,
                 hypot=np.hypot, atan2=np.arctan2, min=np.minimum, max=np.maximum)
    for key, mask in hulma_fx.MASKS.items():
        m = eval(hulma_fx._full(mask), {}, names)
        assert m.min() >= -0.01 and m.max() <= 1.01, key


def test_every_custom_transition_renders_in_ffmpeg():
    for name in hulma_fx.CUSTOM:
        kind = "x_" + name.lower().replace(" ", "_")
        made = engine.ffmpeg("-f", "lavfi", "-i", "color=red:s=64x36:d=1:r=10", "-f", "lavfi", "-i",
                             "color=blue:s=64x36:d=1:r=10", "-filter_complex",
                             f"[0][1]xfade=transition={hulma_fx.xfade_name(kind)}:duration=0.4:offset=0.3",
                             "-f", "null", "-")
        assert made.returncode == 0, name


def test_counts_and_new_art_draws():
    elements = [(n, d) for group in hulma_studio.LOOKS.values() for n, d in group]
    assert len({n for n, _ in elements}) == len(elements)
    for _, draw in elements:
        hulma_studio.art(draw, 160, 90)
    texts = [t["name"] for group in hulma_text.CATEGORIES.values() for t in group]
    assert len(set(texts)) == len(texts)
    for name in hulma_fx.EFFECTS:
        hulma_fx.sample(name)
    print(len(elements), len(texts), len(hulma_fx.EFFECTS), len(hulma_fx.TRANSITIONS), len(hulma_style.LOOKS))
