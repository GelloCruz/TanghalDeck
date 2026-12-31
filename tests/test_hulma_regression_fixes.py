import _paths  # noqa: F401
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hulma"))
import importlib
import sys
import types


def test_color_recommendations_resolves_named_style_profile(monkeypatch):
    calls = []
    fake_engine = types.SimpleNamespace(
        STYLES={"Cinematic": {"contrast": 1.1, "sat": 0.9}},
        grade=lambda clip, profile: calls.append(profile) or {"bright": 0.0},
    )
    monkeypatch.setitem(sys.modules, "hulma_engine", fake_engine)
    module = importlib.import_module("hulma_production_intelligence")
    result = module.color_recommendations([{"path": "sample.mp4", "media": {"name": "sample"}}], "Cinematic")
    assert len(result) == 1
    assert calls == [fake_engine.STYLES["Cinematic"]]
    assert result[0]["values"] == {"bright": 0.0}


def test_color_recommendations_rejects_unknown_style(monkeypatch):
    fake_engine = types.SimpleNamespace(STYLES={}, grade=lambda clip, profile: {})
    monkeypatch.setitem(sys.modules, "hulma_engine", fake_engine)
    module = importlib.import_module("hulma_production_intelligence")
    assert module.color_recommendations([{"path": "sample.mp4"}], "Not a look") == []


def test_editor_source_has_media_bin_import_clip_menu_and_pointer_zoom():
    from pathlib import Path
    source = Path(__file__).parents[1].joinpath("hulma", "hulma_editor.py").read_text(encoding="utf-8")
    assert "self.media_only.update(os.path.normcase(os.path.abspath(path)) for path in paths)" in source
    assert "source_path = media.get(\"source\") or media[\"path\"]" in source
    assert "def _clip_context_menu(self, index, global_pos):" in source
    assert 'menu.addAction("Delete clip")' in source
    assert "def restore_anchor():" in source


def test_saved_workflow_browser_can_inspect_run_and_delete_workflows():
    from pathlib import Path
    source = Path(__file__).parents[1].joinpath("hulma", "hulma_project_intelligence.py").read_text(encoding="utf-8")
    assert "def saved_workflows_dialog(parent, ed):" in source
    assert 'browse=QPushButton("View saved workflows…")' in source
    assert 'ed.agent.start("run " + row["name"]' in source
    assert "def delete_workflow(name):" in source
