"""Focused tests for the VST3 chain adapter; no real plugin is required."""
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np

import vst_host


class FakeEffect:
    is_effect = True
    is_instrument = False

    def __init__(self, fail=False):
        self.fail = fail
        self.reset_values = []

    def process(self, audio, sample_rate, reset=False):
        self.reset_values.append(reset)
        if self.fail:
            raise RuntimeError("simulated plugin fault")
        return audio * 0.5


class FakeInstrument:
    is_effect = False
    is_instrument = True


class VSTChainTests(unittest.TestCase):
    def load_chain(self, plugin):
        pedalboard = types.ModuleType("pedalboard")
        pedalboard.load_plugin = lambda _path: plugin
        with patch.dict(sys.modules, {"pedalboard": pedalboard}):
            return vst_host.VSTChain([{"path": "Fake.vst3", "enabled": True}])

    def test_effect_is_loaded_and_processes_stereo_audio(self):
        plugin = FakeEffect()
        chain = self.load_chain(plugin)
        source = np.ones((128, 2), dtype=np.float32)

        output = chain.process(source)

        np.testing.assert_allclose(output, 0.5)
        self.assertEqual(plugin.reset_values, [False])
        self.assertEqual(chain.errors, [])

    def test_instrument_is_rejected(self):
        chain = self.load_chain(FakeInstrument())

        self.assertEqual(chain.plugins, [])
        self.assertTrue(any("instrument" in error.lower() for error in chain.errors))

    def test_faulty_plugin_is_bypassed_without_silencing_audio(self):
        chain = self.load_chain(FakeEffect(fail=True))
        source = np.full((64, 2), 0.25, dtype=np.float32)

        output = chain.process(source)

        np.testing.assert_array_equal(output, source)
        self.assertFalse(chain.plugins[0]["enabled"])
        self.assertTrue(any("processing bypassed" in error for error in chain.errors))


if __name__ == "__main__":
    unittest.main()
