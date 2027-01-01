import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "TanghalDeck" / "audio"))
import virtual_instrument as vi


class RoutingTests(unittest.TestCase):
    def test_midi_goes_only_to_matching_tracks(self):
        rack = vi.Rack([{"midi": "Keys [0]"}, {"midi": "Pads [1]"}])
        heard = []
        for i, track in enumerate(rack.tracks[:3]):
            track.engine.feed = lambda packed, i=i: heard.append(i) or True
        rack.tracks = rack.tracks[:3]
        rack.feed(0x643C90, "Keys [2]")
        self.assertEqual(heard, [0, 2])

    def test_routing_is_saved(self):
        data = vi.Track({"midi": "Keys", "out": "Phones"}).data()
        self.assertEqual((data["midi"], data["out"]), ("Keys", "Phones"))


if __name__ == "__main__":
    unittest.main()
