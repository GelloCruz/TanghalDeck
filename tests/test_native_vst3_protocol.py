"""Protocol-layout and input-validation tests; no Windows VST3 binary is required."""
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

    def test_rejects_three_dimensional_audio(self):
        import numpy as np

        host = self.make_uninitialized_bridge()
        with self.assertRaisesRegex(ValueError, "two-dimensional"):
            host.process_block(np.zeros((32, 2, 1), dtype=np.float32))


if __name__ == "__main__":
    unittest.main()
