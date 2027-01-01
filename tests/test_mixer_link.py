import sys, time, unittest
from pathlib import Path
import numpy as np
root = Path(__file__).parents[1] / "TanghalDeck"
sys.path[:0] = [str(root / "audio"), str(root / "video")]
import mixer_link


class FakeMixer:
    alive, errors = True, []

    def __init__(self):
        self.channels = {}

    def set_channel(self, key, channel):
        self.channels[key] = channel


class LinkTests(unittest.TestCase):
    def test_audio_arrives_on_a_mixer_channel(self):
        got = []

        class Channel:
            def take(self, numpy, data):
                got.append(data)

        mixer, address = FakeMixer(), ("127.0.0.1", 47999)
        self.assertIsNotNone(mixer_link.serve(mixer, Channel, address))
        try:
            mixer_link.Sender(address).send(np.full((256, 2), 0.5, dtype=np.float32))
            for _ in range(100):
                if got:
                    break
                time.sleep(0.01)
            self.assertIn("instrument", mixer.channels)
            self.assertEqual(got[0].shape, (256, 2))
        finally:
            mixer.alive = False


if __name__ == "__main__":
    unittest.main()
