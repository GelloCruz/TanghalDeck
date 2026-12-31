"""Protocol-layout and input-validation tests; no Windows VST3 binary is required."""
import _paths  # noqa: F401
import unittest

import native_vst3_bridge as bridge


class NativeVST3ProtocolTests(unittest.TestCase):
    def test_shared_memory_layout_matches_protocol_v2(self):
        self.assertEqual(bridge._HEADER.size, 288)
        self.assertEqual(bridge._INPUT_OFFSET, 288)
        self.assertEqual(bridge._OUTPUT_OFFSET, 288 + 512 * 8 * 4)
        self.assertEqual(bridge._BLOCK_BYTES, 288 + 512 * 8 * 4 * 2)
        self.assertEqual(bridge._VERSION, 2)
        self.assertEqual(bridge._MAX_CHANNELS, 8)
        self.assertEqual(bridge._MAX_FRAMES, 512)

    def make_uninitialized_bridge(self, channels=2):
        # Input validation happens before any Windows IPC handles are accessed.
        instance = bridge.NativeVST3Bridge.__new__(bridge.NativeVST3Bridge)
        instance.channels = channels
        return instance

    def test_rejects_audio_with_wrong_dimensions(self):
        import numpy as np

        host = self.make_uninitialized_bridge()
        with self.assertRaisesRegex(ValueError, "two-dimensional"):
            host.process_block(np.zeros(128, dtype=np.float32))

    def test_rejects_blocks_larger_than_shared_memory_capacity(self):
        import numpy as np

        host = self.make_uninitialized_bridge()
        with self.assertRaisesRegex(ValueError, "Expected 1-512 frames"):
            host.process_block(np.zeros((513, 2), dtype=np.float32))

    def test_rejects_channel_count_that_does_not_match_plugin_bus(self):
        import numpy as np

        host = self.make_uninitialized_bridge(channels=2)
        with self.assertRaisesRegex(ValueError, "2 channel"):
            host.process_block(np.zeros((128, 1), dtype=np.float32))

    def test_rejects_empty_audio_blocks(self):
        import numpy as np

        host = self.make_uninitialized_bridge()
        with self.assertRaisesRegex(ValueError, "Expected 1-512 frames"):
            host.process_block(np.zeros((0, 2), dtype=np.float32))

    def test_detects_native_host_exit_before_accessing_ipc(self):
        import numpy as np

        class ExitedProcess:
            def poll(self):
                return 17

        host = self.make_uninitialized_bridge()
        host.process = ExitedProcess()
        with self.assertRaisesRegex(RuntimeError, "exited unexpectedly.*17"):
            host.process_block(np.zeros((128, 2), dtype=np.float32))

    def test_close_waits_for_host_exit_before_releasing_ipc_resources(self):
        from unittest.mock import Mock
        import subprocess

        events = []
        class Mapping:
            def close(self):
                events.append("mapping-close")

        class OrderedProcess:
            def poll(self):
                return None
            def wait(self, timeout):
                events.append("process-wait")
                return 0

        host = self.make_uninitialized_bridge()
        host._kernel = Mock()
        host._kernel.SetEvent.side_effect = lambda _handle: events.append("stop-signal")
        host._kernel.CloseHandle.side_effect = lambda _handle: events.append("handle-close")
        host._stop = object()
        host._input = object()
        host._output = object()
        host._mapping = Mapping()
        host.process = OrderedProcess()

        host.close()

        self.assertEqual(events[0], "stop-signal")
        self.assertEqual(events[1], "process-wait")
        self.assertEqual(events[2], "mapping-close")
        self.assertEqual(events.count("handle-close"), 3)
        self.assertIsNone(host._mapping)
        self.assertIsNone(host._stop)
        self.assertIsNone(host._input)
        self.assertIsNone(host._output)

    def test_close_is_safe_to_call_more_than_once(self):
        from unittest.mock import Mock

        host = self.make_uninitialized_bridge()
        host._kernel = Mock()
        host._stop = host._input = host._output = None
        host._mapping = None
        host.process = None

        host.close()
        host.close()

        host._kernel.CloseHandle.assert_not_called()
        host._kernel.SetEvent.assert_not_called()

    def test_close_kills_host_if_graceful_shutdown_and_terminate_fail(self):
        from unittest.mock import Mock
        import subprocess

        class StuckProcess:
            def __init__(self):
                self.wait_calls = 0
                self.terminated = False
                self.killed = False

            def poll(self):
                return None if not self.killed else -9

            def wait(self, timeout):
                self.wait_calls += 1
                if self.wait_calls <= 2:
                    raise subprocess.TimeoutExpired("host", timeout)
                return -9

            def terminate(self):
                self.terminated = True

            def kill(self):
                self.killed = True

        host = self.make_uninitialized_bridge()
        host._kernel = Mock()
        host._stop = None
        host._mapping = None
        host._input = host._output = None
        host.process = StuckProcess()

        host.close()

        self.assertTrue(host.process.terminated)
        self.assertTrue(host.process.killed)
        self.assertEqual(host.process.wait_calls, 3)

    def test_rejects_three_dimensional_audio(self):
        import numpy as np

        host = self.make_uninitialized_bridge()
        with self.assertRaisesRegex(ValueError, "two-dimensional"):
            host.process_block(np.zeros((32, 2, 1), dtype=np.float32))


if __name__ == "__main__":
    unittest.main()
