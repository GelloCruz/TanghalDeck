import _paths  # noqa: F401
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'hulma'))

import numpy as np
import hulma_ai_analysis


class VisualAnalysisTests(unittest.TestCase):
    def media(self):
        frames = np.zeros((100, 54, 96, 3), dtype=np.uint8)
        frames[:50] = 35
        frames[50:] = 220
        return {
            'name': 'synthetic.mp4', 'dur': 10.0, 'rate': 10.0, 'frames': frames,
            'motion': np.zeros(100),
            'luma': np.r_[np.full(50, 35.0), np.full(50, 220.0)],
            'sharp': np.full(100, 8.0), 'spread': np.full(100, 20.0),
        }

    def test_detects_major_scene_change(self):
        report = hulma_ai_analysis.analyze_media(self.media())
        self.assertGreaterEqual(report['scene_count'], 2)
        self.assertEqual(report['analysis_type'], 'offline visual measurements')

    def test_scene_ranges_are_ordered_and_cover_clip(self):
        report = hulma_ai_analysis.analyze_media(self.media())
        scenes = report['scenes']
        self.assertEqual(scenes[0]['start'], 0.0)
        self.assertEqual(scenes[-1]['end'], 10.0)
        for left, right in zip(scenes, scenes[1:]):
            self.assertAlmostEqual(left['end'], right['start'], places=2)

    def test_rejects_empty_range(self):
        with self.assertRaises(ValueError):
            hulma_ai_analysis.analyze_media(self.media(), 4, 4)


if __name__ == '__main__':
    unittest.main()
