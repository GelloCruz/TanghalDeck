"""Protocol-layout regression tests; these run without loading Windows VST3 binaries."""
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


if __name__ == "__main__":
    unittest.main()
