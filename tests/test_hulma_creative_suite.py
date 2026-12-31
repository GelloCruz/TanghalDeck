import _paths  # noqa: F401
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]


def test_creative_lab_is_registered_in_editor():
    source = (ROOT / 'hulma' / 'hulma_editor.py').read_text(encoding='utf-8')
    assert 'import hulma_creative_suite' in source
    assert 'hulma_creative_suite.CreativeSuite(self)' in source


def test_creative_suite_exposes_local_asset_and_workflow_actions():
    source = (ROOT / 'hulma' / 'hulma_creative_suite.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    methods = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert {'build_prompt', 'create_graphic', 'make_voiceover', 'add_blur', 'add_background', 'open_pip'} <= methods


def test_no_project_schema_migration_is_introduced():
    source = (ROOT / 'hulma' / 'hulma_creative_suite.py').read_text(encoding='utf-8')
    assert 'hulma_project' not in source
    assert 'project.save' not in source
