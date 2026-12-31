"""An unplugged mixer must not stay listed or keep a dead PortAudio strip."""
import _paths  # noqa: F401
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import camera_qt


class ReplugTests(unittest.TestCase):
    def test_portaudio_copies_are_not_listed_or_restored(self):
        studio = MagicMock()
        studio.same_devices.side_effect = lambda names: names
        studio.audio_device_capabilities = [
            {"name": "Line (2- ProFX)", "input_channels": 2, "backend": "MME"}]
        studio.cfg = {"universal_audio_inputs": ["PORTAUDIO: Line (2- ProFX)", "Line (ProFX)"],
                      "known_inputs": ["Line (ProFX)"]}
        box = studio.pickers.__getitem__.return_value
        box.currentText.return_value = "(off)"
        box.count.return_value = 0
        with patch.object(camera_qt.asio_capture, "names", return_value=[]):
            camera_qt.Studio.apply_audio_devices(studio, ["Line (ProFX)"], [])
        self.assertEqual(studio.available_audio_inputs, ["Line (ProFX)"])
        self.assertEqual(studio.cfg["universal_audio_inputs"], ["Line (ProFX)"])
        studio.add_universal_audio_input.assert_called_once_with("Line (ProFX)", restore=True)


if __name__ == "__main__":
    unittest.main()
