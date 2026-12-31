"""Parameter controls and saved settings, using a fake plugin host."""
import _paths  # noqa: F401
import os
import struct
import sys
import types
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import native_vst3_bridge
import vst_host


class FakeBridge:
    channels = 2

    def __init__(self, *_):
        self.state = b"default"

    def set_state(self, state):
        if state == b"bad":
            raise RuntimeError("rejected")
        self.state = state

    def get_state(self):
        return self.state

    def set_parameter(self, parameter_id, value):
        self.state = struct.pack("<Id", parameter_id, value)
        return f"{value:.2f}"

    def parameters(self):
        return [{"id": 7, "title": "Gain", "units": "dB", "steps": 0, "value": 0.5, "text": "0"}]

    def close(self):
        pass


def chain_for(entries):
    module = types.ModuleType("native_vst3_bridge")
    module.NativeVST3Bridge = FakeBridge
    with patch.dict(sys.modules, {"native_vst3_bridge": module}):
        return vst_host.NativeVST3Chain(entries, "host.exe")


class VSTControlTests(unittest.TestCase):
    def test_settings_survive_a_reload(self):
        first = chain_for([{"path": "Comp.vst3"}])
        first.set_parameter("Comp.vst3", 7, 0.25)
        saved = first.capture_state("Comp.vst3")
        second = chain_for([{"path": "Comp.vst3", "state": saved}])
        self.assertEqual(second.capture_state("Comp.vst3"), saved)

    def test_bad_saved_state_keeps_plugin_running(self):
        chain = chain_for([{"path": "Comp.vst3", "state": "YmFk"}])
        self.assertTrue(chain.plugins[0]["enabled"])
        self.assertIn("not restored", chain.errors[0])

    def test_disabled_plugin_has_no_controls(self):
        chain = chain_for([{"path": "Comp.vst3", "enabled": False}])
        with self.assertRaises(RuntimeError):
            chain.parameters("Comp.vst3")

    def test_control_header_matches_native_struct(self):
        self.assertEqual(native_vst3_bridge._CONTROL.size, 16)

    def test_controls_window_returns_state(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication, QSlider
        import vst_controls

        app = QApplication.instance() or QApplication([])
        chain = chain_for([{"path": "Comp.vst3"}])

        def drive():
            dialog = app.activeModalWidget()
            dialog.findChild(QSlider).setValue(250)
            dialog.reject()

        QTimer.singleShot(0, drive)
        saved = vst_controls.edit(None, chain, "Comp.vst3")
        self.assertEqual(saved, chain.capture_state("Comp.vst3"))
        self.assertNotEqual(saved, chain_for([{"path": "Comp.vst3"}]).capture_state("Comp.vst3"))


if __name__ == "__main__":
    unittest.main()
