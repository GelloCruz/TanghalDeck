"""Audio engine queue policy tests; no physical audio device is required."""
import _paths  # noqa: F401
import queue
import unittest

import numpy as np

import asio_capture


class AudioQueueTests(unittest.TestCase):
    def test_asio_overflow_drops_oldest_block_and_keeps_latest(self):
        blocks = queue.Queue(maxsize=2)
        blocks.put(np.array([[1.0]], dtype=np.float32))
        blocks.put(np.array([[2.0]], dtype=np.float32))

        overflowed = asio_capture._put_latest(blocks, np.array([[3.0]], dtype=np.float32))

        self.assertTrue(overflowed)
        np.testing.assert_array_equal(blocks.get_nowait(), [[2.0]])
        np.testing.assert_array_equal(blocks.get_nowait(), [[3.0]])

    def test_asio_queue_write_does_not_report_overflow_when_space_exists(self):
        blocks = queue.Queue(maxsize=2)
        overflowed = asio_capture._put_latest(blocks, np.array([[7.0]], dtype=np.float32))

        self.assertFalse(overflowed)
        np.testing.assert_array_equal(blocks.get_nowait(), [[7.0]])

    def test_asio_queue_overflow_never_blocks_and_remains_bounded(self):
        blocks = queue.Queue(maxsize=1)
        for value in range(20):
            asio_capture._put_latest(blocks, np.array([[value]], dtype=np.float32))

        self.assertEqual(blocks.qsize(), 1)
        np.testing.assert_array_equal(blocks.get_nowait(), [[19.0]])


if __name__ == "__main__":
    unittest.main()
