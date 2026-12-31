"""Source-level regression checks for Phase 2 timeline behavior.

These tests intentionally avoid importing PySide6 so they can run in a
headless CI environment; interactive widget behavior still needs Windows GUI QA.
"""
import _paths  # noqa: F401
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = (ROOT / "hulma" / "hulma_editor.py").read_text(encoding="utf-8")
MORE = (ROOT / "hulma" / "hulma_more.py").read_text(encoding="utf-8")
TRACKS = (ROOT / "hulma" / "hulma_tracks.py").read_text(encoding="utf-8")
PROJECT = (ROOT / "hulma" / "hulma_project.py").read_text(encoding="utf-8")


def test_audio_tracks_are_separate_and_multi_instance():
    assert '("Music", "music")' in EDITOR
    assert '("Voiceover", "voice")' in EDITOR
    assert '("Sound Effects", "sfx")' in EDITOR
    assert '("Custom Audio", "custom")' in EDITOR
    assert '"voice": 1' in MORE and '"sfx": 2' in MORE
    assert 'ed.sounds.append(sound(kind, path, at' in MORE


def test_audio_clips_keep_trim_handles_and_duration_extension():
    assert '"right" if box.right() - x < 7' in MORE
    assert 's["dur"] = max(.2, min(limit, old["dur"] + d))' in MORE
    assert 'audio_end = max((float(a.get("at", 0)) + float(a.get("dur", 0))' in EDITOR


def test_scene_dividers_are_named_undoable_and_persisted():
    assert 'def add_scene(self):' in EDITOR
    assert 'self.scenes.append({"name": name[:80], "at": at})' in EDITOR
    assert 'self.scenes[:]' in EDITOR
    assert 'scenes=getattr(ed, "scenes", [])' in PROJECT
    assert 'data.get("scenes", [])' in EDITOR
    assert 'QPen(QColor(AMBER), 1.5, Qt.DashLine)' in EDITOR


def test_timeline_height_accounts_for_all_audio_tracks():
    assert 'len(self.AUDIO_ROWS)' in EDITOR
    assert 'len(tl.AUDIO_ROWS)' in TRACKS
