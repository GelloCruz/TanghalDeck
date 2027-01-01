import sys, unittest
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parents[1] / "TanghalDeck" / "audio"))
import virtual_instrument as vi


class EngineTests(unittest.TestCase):
    def test_midi_reaches_instrument_and_audio_is_scaled(self):
        seen = []
        engine = vi.Engine()
        self.assertFalse(engine.feed(0x643C90))          # nothing loaded: app keeps it

        def plugin(messages, **kw):
            seen.extend(m for m, _ in messages)
            return np.ones((2, kw["buffer_size"]), dtype=np.float32)

        engine.plugin = plugin
        self.assertTrue(engine.feed(0x643C90))
        self.assertFalse(engine.feed(0x7F14B0))          # other CCs stay mappable
        out = engine.render(64)
        self.assertEqual(seen, [bytes([0x90, 60, 100])])
        self.assertEqual(out.shape, (64, 2))
        self.assertAlmostEqual(float(out[0, 0]), 0.8, places=5)

    def test_failing_plugin_goes_silent(self):
        engine = vi.Engine()
        engine.plugin = lambda *a, **k: 1 / 0
        self.assertFalse(engine.render(32).any())
        self.assertIsNone(engine.plugin)




class RoutingTests(unittest.TestCase):
    def test_channel_filter_transpose_and_pan(self):
        engine = vi.Engine()
        engine.plugin = lambda m, **kw: np.ones((2, kw["buffer_size"]), dtype=np.float32)
        engine.channel, engine.transpose, engine.pan = 1, 12, 1.0
        self.assertFalse(engine.feed(0x643C91))            # channel 2 is ignored
        engine.feed(0x643C90)
        engine.transpose = 0                               # changed while the key is down
        engine.feed(0x003C80)
        self.assertEqual([m[1] for m in engine.queue], [72, 72])
        out = engine.render(32)
        self.assertEqual(float(out[0, 0]), 0.0)
        self.assertGreater(float(out[0, 1]), 0.7)


class RackTests(unittest.TestCase):
    def test_layers_switching_and_mute(self):
        rack = vi.Rack()
        for track in rack.tracks[:2]:
            track.engine.plugin = lambda m, **kw: np.full((2, kw["buffer_size"]), 0.25, dtype=np.float32)
        self.assertAlmostEqual(float(rack.render(32)[0, 0]), 0.4, places=5)
        rack.only(1)
        rack.feed(0x643C90)
        self.assertEqual([len(t.engine.queue) for t in rack.tracks[:2]], [0, 1])
        rack.feed(0x003C80)                      # note-off still reaches the switched-off track
        self.assertEqual(len(rack.tracks[0].engine.queue), 1)
        rack.muted = True
        self.assertFalse(rack.render(32).any())


if __name__ == "__main__":
    unittest.main()
