import _paths  # noqa: F401
import os, sys, pytest
ROOT=os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "hulma"))
from hulma_creative_library_core import TEMPLATES, title_layer, validate_asset
from hulma_project_intelligence_core import inspect_project


def test_template_catalog_has_expected_categories_and_valid_transitions():
    assert {x['id'] for x in TEMPLATES} >= {'worship_recap','testimony','social_reel'}
    assert all(x['transition'] in {'fade','wipeleft','zoomin','slideleft'} for x in TEMPLATES)


def test_title_layer_is_editable_and_bounded():
    layer=title_layer('Opening',-3,99,(1920,1080))
    assert layer['kind']=='text' and layer['text']=='Opening'
    assert layer['start']==0 and layer['dur']==5
    assert layer['template_asset'] is True


def test_asset_validation_rejects_empty_and_unsupported_style():
    with pytest.raises(ValueError): validate_asset('', 'Hello')
    with pytest.raises(ValueError): validate_asset('Name','Hello','Executable')
    assert validate_asset(' Verse ','Be still','Bible verse')['name']=='Verse'


def test_project_intelligence_flags_missing_media_and_invalid_duration(tmp_path):
    missing=str(tmp_path/'missing.mp4')
    report=inspect_project([{'path':missing,'start':4,'end':2,'speed':1}],[],[])
    assert any('media unavailable' in title for _,title,_ in report['issues'])
    assert any('invalid duration' in title for _,title,_ in report['issues'])


def test_project_intelligence_recommends_title_and_music_review(tmp_path):
    media=tmp_path/'clip.mp4'; media.write_bytes(b'x')
    report=inspect_project([{'path':str(media),'start':0,'end':8,'speed':1}],[],[])
    titles=[x[0] for x in report['recommendations']]
    assert 'Add an opening title' in titles
    assert 'Review background music' in titles


def test_project_intelligence_does_not_mutate_project():
    clips=[{'path':'missing','start':0,'end':5,'speed':1}]
    before=[dict(x) for x in clips]
    inspect_project(clips,[],[])
    assert clips==before
