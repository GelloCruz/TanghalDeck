import _paths  # noqa: F401
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'hulma'))
import hulma_storyboard as storyboard


def test_highlight_score_is_bounded_and_explained():
    media = {'rate': 1, 'motion': np.array([4., 10., 20.]), 'sharp': np.array([8., 9., 10.]),
             'luma': np.array([110., 120., 130.]), 'spread': np.array([40., 50., 60.])}
    card = {'start': 0, 'end': 3, 'description': 'A group singing together', 'actions': ['singing']}
    storyboard._highlight(card, media)
    assert 0 <= card['highlight_score'] <= 100
    assert card['highlight_reason']


def test_story_role_suggests_context_before_action_and_detail():
    cards = [
        {'description': 'Close-up of hands playing an instrument', 'setting': '', 'actions': [], 'objects': []},
        {'description': 'Wide shot of the stage and audience', 'setting': '', 'actions': [], 'objects': []},
        {'description': 'A person singing on stage', 'setting': '', 'actions': [], 'objects': []},
    ]
    roles = [storyboard._story_role(card) for card in cards]
    assert roles[1] <= roles[2] <= roles[0]


def test_build_storyboard_samples_continuous_footage(monkeypatch):
    import hulma_ai_vision
    monkeypatch.setattr(hulma_ai_vision, 'extract_frame', lambda path, timestamp, max_width=768: 'encoded-frame')
    monkeypatch.setattr(hulma_ai_vision, 'describe_frame', lambda image, model=None, timestamp=0: {
        'description': f'People working at {timestamp:.1f}s', 'people': ['people'], 'objects': ['tools'],
        'actions': ['working'], 'setting': 'outdoors', 'visual_notes': '', 'confidence': 'medium'})
    import numpy as np
    media = {'path': 'sample.mp4', 'name': 'Sample.mp4', 'dur': 35.7, 'rate': 1,
             'motion': np.ones(36) * 8, 'sharp': np.ones(36) * 8,
             'luma': np.ones(36) * 120, 'spread': np.ones(36) * 40}
    clip = {'media': media, 'path': 'sample.mp4', 'start': 0, 'end': 35.7}
    result = storyboard.build_storyboard([(0, clip)], model='qwen2.5vl:3b', segment_seconds=7, max_segments=18)
    assert len(result['cards']) == 6
    assert result['cards'][0]['start'] == 0
    assert result['cards'][-1]['end'] == 35.7
    assert len(result['suggested_order']) == len(result['cards'])
