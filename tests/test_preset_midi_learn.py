import sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "TanghalDeck" / "audio"))
import preset_library
import virtual_instrument as vi


def sound(name, favorite=False):
    return {"name": name, "category": "Piano", "favorite": favorite, "path": "p", "state": ""}


class PresetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "presets.json"
        self.library = preset_library.Library(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_save_and_reload(self):
        self.library.items.append(sound("A"))
        self.library.save()
        self.assertEqual(preset_library.Library(self.path).items, [sound("A")])

    def test_damaged_file_is_kept(self):
        self.path.write_text("{bad", encoding="utf-8")
        self.assertEqual(preset_library.Library(self.path).items, [])
        self.assertTrue(self.path.with_suffix(".damaged").exists())

    def test_step_wraps_and_prefers_favorites(self):
        self.assertIsNone(self.library.step(None, 1))
        a, b, c = sound("A"), sound("B"), sound("C")
        self.library.items[:] = [c, a, b]
        self.assertEqual(self.library.step(None, 1), a)
        self.assertEqual(self.library.step(c, 1), a)
        self.assertEqual(self.library.step(a, -1), c)
        b["favorite"] = c["favorite"] = True
        self.assertEqual(self.library.step(a, 1), b)


class LearnTests(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(vi.learn_key(0x7F14B0), ("cc:0:20", 127))
        self.assertEqual(vi.learn_key(0x643C90), ("note:0:60", 100))
        self.assertEqual(vi.learn_key(0x403C80), ("note:0:60", 0))
        self.assertEqual(vi.learn_key(0x0000E0), (None, 0))

    def test_new_actions_can_be_learned(self):
        self.assertIn("Next saved sound", vi.ACTIONS)
        self.assertIn("Previous saved sound", vi.ACTIONS)


if __name__ == "__main__":
    unittest.main()
