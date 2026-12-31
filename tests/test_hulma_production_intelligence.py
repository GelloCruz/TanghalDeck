import _paths  # noqa: F401
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hulma"))
import unittest
import numpy as np
import hulma_production_intelligence as pi

class ProductionIntelligenceTests(unittest.TestCase):
    def clip(self, name, sharp=10, luma=120, motion=8, env=None):
        media = {'name':name, 'rate':2, 'sharp':np.full(20,sharp), 'luma':np.full(20,luma),
                 'motion':np.full(20,motion), 'env':np.asarray(env if env is not None else np.full(200,.1)), 'audio':True}
        return {'media':media,'path':name,'start':0,'end':5}

    def test_rank_takes_prefers_clear_balanced_take(self):
        rows=pi.rank_takes([self.clip('soft.mp4',sharp=2,luma=35),self.clip('clear.mp4',sharp=12,luma=120)])
        self.assertEqual(rows[0]['name'],'clear.mp4')

    def test_audio_report_flags_quiet_audio(self):
        rows=pi.audio_report([self.clip('quiet.mp4',env=np.full(100,.001))])
        self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]['needs_cleanup'])

    def test_caption_format_only_changes_auto_text_layers(self):
        layers=[{'kind':'text','auto':True},{'kind':'text','auto':False},{'kind':'image','auto':True}]
        self.assertEqual(pi.format_caption_layers(layers,1.2,250),1)
        self.assertEqual(layers[0]['scale'],1.2)
        self.assertNotIn('scale',layers[1])

if __name__=='__main__': unittest.main()
