"""Regression checks for Hulma media drag/drop ownership."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIO = (ROOT / "hulma" / "hulma_studio.py").read_text(encoding="utf-8")
DRAGDROP = (ROOT / "hulma" / "hulma_dragdrop.py").read_text(encoding="utf-8")


def test_media_library_has_one_timeline_drop_handler():
    # Studio handles its creative look grids; DragDrop handles the footage bin.
    assert "self.lists = []" in STUDIO
    assert "self.lists.append(w)" in STUDIO
    assert "ed.library.installEventFilter(self)" in DRAGDROP
    assert "if e.source() is not self.ed.library" in DRAGDROP
