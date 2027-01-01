"""Focused tests for the VST3 chain adapter; no real plugin is required."""
import _paths  # noqa: F401
import sys
import threading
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



class FakeNativeBridge:
    def __init__(self, _exe, _path, _rate):
        self.channels = 2
        self.calls = []
        self.closed = False

    def process_block(self, audio):
        self.calls.append(len(audio))
        return audio * 0.5

    def close(self):
        self.closed = True


class NativeVSTChainTests(unittest.TestCase):
    def test_reconnect_transfers_vst_chain_and_signature_to_replacement_channel(self):
        from vst_host import transfer_channel_vst_chain

        class ChannelStub:
            def __init__(self, chain=None, signature=None):
                self._vst_lock = threading.RLock()
                self.vst_chain = chain
                self._vst_signature = signature

        chain = object()
        old = ChannelStub(chain, ("plugin-a",))
        replacement = ChannelStub()

        moved = transfer_channel_vst_chain(old, replacement)

        self.assertTrue(moved)
        self.assertIsNone(old.vst_chain)
        self.assertIsNone(old._vst_signature)
        self.assertIs(replacement.vst_chain, chain)
        self.assertEqual(replacement._vst_signature, ("plugin-a",))

    def test_reconnect_without_vst_chain_is_safe(self):
        from vst_host import transfer_channel_vst_chain

        class ChannelStub:
            def __init__(self):
                self._vst_lock = threading.RLock()
                self.vst_chain = None

        old, replacement = ChannelStub(), ChannelStub()
        self.assertFalse(transfer_channel_vst_chain(old, replacement))
        self.assertIsNone(replacement.vst_chain)

    def test_channel_chain_replacement_waits_for_active_processing(self):
        import threading
        import time
        class Chain:
            def __init__(self):
                self.closed = False
            def close(self):
                self.closed = True

        class ChannelStub:
            def __init__(self):
                self._vst_lock = threading.RLock()
                self.vst_chain = None

            def set_vst_chain(self, chain):
                vst_host.replace_channel_vst_chain(self, chain)

        channel = ChannelStub()
        old_chain, new_chain = Chain(), Chain()
        channel.vst_chain = old_chain
        entered = threading.Event()
        finished = threading.Event()

        def replace():
            channel.set_vst_chain(new_chain)
            finished.set()

        with channel._vst_lock:
            worker = threading.Thread(target=replace)
            worker.start()
            time.sleep(0.05)
            self.assertFalse(finished.is_set())
            self.assertFalse(old_chain.closed)

        worker.join(timeout=1)
        self.assertTrue(finished.is_set())
        self.assertTrue(old_chain.closed)
        self.assertIs(channel.vst_chain, new_chain)

    def test_native_chain_splits_1024_frame_capture_into_supported_blocks(self):
        bridge_module = types.ModuleType("native_vst3_bridge")
        bridge_module.NativeVST3Bridge = FakeNativeBridge
        with patch.dict(sys.modules, {"native_vst3_bridge": bridge_module}):
            chain = vst_host.NativeVST3Chain(
                [{"path": "Fake.vst3", "enabled": True}], "host.exe"
            )
        source = np.ones((1024, 2), dtype=np.float32)

        output = chain.process(source)

        np.testing.assert_allclose(output, 0.5)
        self.assertEqual(chain.plugins[0]["bridge"].calls, [512, 512])
        chain.close()
        self.assertIsNone(chain.plugins[0]["bridge"])


    def test_native_mono_plugin_is_adapted_to_stereo_mixer_strip(self):
        class MonoBridge(FakeNativeBridge):
            def __init__(self, exe, path, rate):
                super().__init__(exe, path, rate)
                self.channels = 1
                self.received_shapes = []

            def process_block(self, audio):
                self.received_shapes.append(audio.shape)
                return audio * 0.5

        bridge_module = types.ModuleType("native_vst3_bridge")
        bridge_module.NativeVST3Bridge = MonoBridge
        with patch.dict(sys.modules, {"native_vst3_bridge": bridge_module}):
            chain = vst_host.NativeVST3Chain(
                [{"path": "Mono.vst3", "enabled": True}], "host.exe"
            )
        source = np.column_stack((
            np.full(128, 0.2, dtype=np.float32),
            np.full(128, 0.6, dtype=np.float32),
        ))

        output = chain.process(source)

        np.testing.assert_allclose(output, 0.2)
        self.assertEqual(chain.plugins[0]["bridge"].received_shapes, [(128, 1)])
        chain.close()

    def test_factory_keeps_pedalboard_fallback_when_native_host_is_missing(self):
        with patch.object(vst_host, "find_native_host", return_value=None):
            chain = vst_host.create_chain([{"path": "Fake.vst3"}])
        self.assertIsInstance(chain, vst_host.VSTChain)

    def test_native_failed_plugin_can_be_restarted_without_rebuilding_chain(self):
        class FlakyBridge(FakeNativeBridge):
            starts = 0
            def __init__(self, exe, path, rate):
                super().__init__(exe, path, rate)
                type(self).starts += 1
            def process_block(self, audio):
                if type(self).starts == 1:
                    raise RuntimeError("simulated host crash")
                return audio * 0.5

        bridge_module = types.ModuleType("native_vst3_bridge")
        bridge_module.NativeVST3Bridge = FlakyBridge
        with patch.dict(sys.modules, {"native_vst3_bridge": bridge_module}):
            chain = vst_host.NativeVST3Chain(
                [{"path": "Recover.vst3", "enabled": True}], "host.exe"
            )
            source = np.full((64, 2), 0.4, dtype=np.float32)
            np.testing.assert_array_equal(chain.process(source), source)
            recovered, failures = chain.retry_failed_plugins()
            self.assertEqual((recovered, failures), (1, []))
            np.testing.assert_allclose(chain.process(source), 0.2)
            self.assertTrue(chain.plugins[0]["enabled"])
            self.assertFalse(chain.plugins[0]["failed"])
            chain.close()

    def test_retry_skips_user_disabled_plugins(self):
        class ShouldNotStartBridge:
            def __init__(self, *_args):
                raise AssertionError("disabled plugin must not be relaunched")
        bridge_module = types.ModuleType("native_vst3_bridge")
        bridge_module.NativeVST3Bridge = ShouldNotStartBridge
        with patch.dict(sys.modules, {"native_vst3_bridge": bridge_module}):
            chain = vst_host.NativeVST3Chain(
                [{"path": "Off.vst3", "enabled": False}], "host.exe"
            )
            self.assertEqual(chain.retry_failed_plugins(), (0, []))
            chain.close()

    def test_native_plugin_failure_bypasses_and_preserves_dry_audio(self):
        class BrokenBridge(FakeNativeBridge):
            def process_block(self, audio):
                raise TimeoutError("simulated timeout")

        bridge_module = types.ModuleType("native_vst3_bridge")
        bridge_module.NativeVST3Bridge = BrokenBridge
        with patch.dict(sys.modules, {"native_vst3_bridge": bridge_module}):
            chain = vst_host.NativeVST3Chain(
                [{"path": "Fake.vst3", "enabled": True}], "host.exe"
            )
        source = np.full((128, 2), 0.25, dtype=np.float32)

        output = chain.process(source)

        np.testing.assert_array_equal(output, source)
        self.assertFalse(chain.plugins[0]["enabled"])
        self.assertTrue(any("processing bypassed" in error for error in chain.errors))


    def test_native_plugin_with_unsupported_bus_layout_is_closed_and_disabled(self):
        class SurroundBridge(FakeNativeBridge):
            def __init__(self, exe, path, rate):
                super().__init__(exe, path, rate)
                self.channels = 6

        bridge_module = types.ModuleType("native_vst3_bridge")
        bridge_module.NativeVST3Bridge = SurroundBridge
        with patch.dict(sys.modules, {"native_vst3_bridge": bridge_module}):
            chain = vst_host.NativeVST3Chain(
                [{"path": "Surround.vst3", "enabled": True}], "host.exe"
            )

        plugin = chain.plugins[0]
        self.assertFalse(plugin["enabled"])
        self.assertIsNone(plugin["bridge"])
        self.assertTrue(any("6-channel" in error for error in chain.errors))

    def test_native_disabled_plugin_is_not_started(self):
        class ShouldNotStartBridge:
            def __init__(self, *_args):
                raise AssertionError("disabled plugin must not be launched")

        bridge_module = types.ModuleType("native_vst3_bridge")
        bridge_module.NativeVST3Bridge = ShouldNotStartBridge
        with patch.dict(sys.modules, {"native_vst3_bridge": bridge_module}):
            chain = vst_host.NativeVST3Chain(
                [{"path": "Disabled.vst3", "enabled": False}], "host.exe"
            )

        self.assertFalse(chain.plugins[0]["enabled"])
        self.assertIsNone(chain.plugins[0]["bridge"])
        self.assertEqual(chain.errors, [])

if __name__ == "__main__":
    unittest.main()


def test_multi_plugin_file_picks_the_wanted_kind(monkeypatch):
    import sys
    import types
    import vst_host

    def load(path, plugin_name=None):
        if plugin_name is None:
            raise ValueError('pass a "plugin_name" parameter')
        return types.SimpleNamespace(name=plugin_name, is_instrument=plugin_name == "Synth")
    fake = types.SimpleNamespace(load_plugin=load, VST3Plugin=types.SimpleNamespace(
        get_plugin_names_for_file=lambda path: ["Echo", "Synth"]))
    monkeypatch.setitem(sys.modules, "pedalboard", fake)
    assert vst_host.load_plugin_fast("shell.vst3", instrument=True).name == "Synth"
    assert vst_host.load_plugin_fast("shell.vst3", instrument=False).name == "Echo"


def test_scan_keeps_the_result_when_the_helper_hangs(monkeypatch):
    import json
    import subprocess
    from pathlib import Path
    import plugin_manager

    def hangs(command, timeout):
        Path(command[-1]).write_text(json.dumps({"kind": "instrument", "manufacturer": "", "error": ""}))
        raise subprocess.TimeoutExpired(command, timeout)
    monkeypatch.setattr(plugin_manager.subprocess, "run", hangs)
    assert plugin_manager.scan_one("drums.vst3")["kind"] == "instrument"


def test_rescan_keeps_an_instrument_opened_with_browse(monkeypatch, tmp_path):
    import plugin_manager
    import vst_host

    file = tmp_path / "Mine.vst3"
    file.write_bytes(b"x")
    monkeypatch.setattr(vst_host, "scan_vst3_plugins", lambda folders=(): [])
    manager = plugin_manager.Manager(tmp_path / "plugins.json")
    manager.remember(str(file))
    manager.scan()
    assert [i["name"] for i in manager.instruments()] == ["Mine"]
