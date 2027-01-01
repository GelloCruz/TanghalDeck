import sys, unittest
from pathlib import Path

root = Path(__file__).parents[1]
sys.path[:0] = [str(root), str(root / "TanghalDeck" / "audio"), str(root / "TanghalDeck" / "remote")]
import _paths
import remote_access
import virtual_instrument as vi


class InstrumentRemoteTests(unittest.TestCase):
    def test_needs_its_own_permission(self):
        self.assertEqual(remote_access.needed({"op": "instrument", "action": "next"}), ("instruments",))

    def test_only_listed_actions_run(self):
        self.assertEqual(vi.remote_action("track:2"), "Play only track 2")
        self.assertEqual(vi.remote_action("mute:0"), "Emergency mute")
        self.assertIsNone(vi.remote_action("track:9"))
        self.assertIsNone(vi.remote_action("load:x"))


if __name__ == "__main__":
    unittest.main()
