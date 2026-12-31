"""Guards the VST3 wiring: scanner, capture path and the mixer's VST button."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import numpy

import camera_live
import vst_host

ROOT = Path(__file__).resolve().parents[1]


class Half:
    closed = False

    def process(self, data):
        return data * 0.5

    def close(self):
        self.closed = True


class VSTWiringTests(unittest.TestCase):
    def test_scanner_lists_bundles_once(self):
        with tempfile.TemporaryDirectory() as folder:
            inner = Path(folder) / "Vendor" / "Comp.vst3" / "Contents" / "x86_64-win"
            inner.mkdir(parents=True)
            (inner / "Comp.vst3").write_bytes(b"")
            found = [p for p in vst_host.scan_vst3_plugins([folder]) if p["path"].startswith(str(Path(folder).resolve()))]
        self.assertEqual([p["name"] for p in found], ["Comp"])

    def test_channel_applies_and_closes_chain(self):
        dry = numpy.full((64, 2), 0.4, dtype="float32")
        plain = camera_live.Channel("", False, [])
        plain.take(numpy, dry.copy())
        wet = camera_live.Channel("", False, [])
        chain = Half()
        wet.set_vst_chain(chain)
        wet.take(numpy, dry.copy())
        numpy.testing.assert_allclose(wet.chunks[-1], plain.chunks[-1] * 0.5, rtol=1e-5)
        wet.close_vst()
        self.assertTrue(chain.closed)
        self.assertIsNone(wet.vst_chain)

    def test_mixer_keeps_vst_button_and_attach(self):
        source = (ROOT / "TanghalDeck/audio/mixer_view.py").read_text(encoding="utf-8")
        for needed in ('QPushButton("VST")', "vst_host.create_chain", "channel.set_vst_chain"):
            self.assertIn(needed, source)


if __name__ == "__main__":
    unittest.main()
