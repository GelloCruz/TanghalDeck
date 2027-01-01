import sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "TanghalDeck" / "audio"))
import plugin_manager
import setups


class Temp(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()


class SetupTests(Temp):
    def test_store_apply_and_startup(self):
        current = self.dir / "instrument.json"
        current.write_text("one", encoding="utf-8")
        setups.store(current, "Sunday AM")
        current.write_text("two", encoding="utf-8")
        setups.apply(current, "Sunday AM")
        self.assertEqual(current.read_text(encoding="utf-8"), "one")
        setups.set_startup(current, "Sunday AM")
        self.assertEqual(setups.startup(current), "Sunday AM")
        setups.set_startup(current, "")
        self.assertEqual(setups.startup(current), "")

    def test_empty_name_is_refused(self):
        with self.assertRaises(ValueError):
            setups.store(self.dir / "instrument.json", " .. ")


class PluginManagerTests(Temp):
    def test_disabled_plugins_are_hidden_after_reload(self):
        manager = plugin_manager.Manager(self.dir / "plugins.json")
        manager.plugins = {"a": {"name": "A", "kind": "instrument", "enabled": False},
                           "b": {"name": "B", "kind": "instrument", "enabled": True}}
        manager.save()
        reloaded = plugin_manager.Manager(manager.path)
        self.assertFalse(reloaded.usable("a"))
        self.assertEqual(reloaded.instruments(), [{"name": "B", "path": "b"}])




class FavoriteTests(Temp):
    def test_favorites_and_categories_filter(self):
        manager = plugin_manager.Manager(self.dir / "plugins.json")
        manager.plugins = {"a": {"name": "A", "kind": "instrument", "enabled": True}}
        self.assertEqual(manager.filtered("Favorites"), [])
        manager.mark("a", favorite=True, category="Piano")
        reloaded = plugin_manager.Manager(manager.path)
        self.assertEqual(len(reloaded.filtered("Favorites")), 1)
        self.assertEqual(len(reloaded.filtered("Piano")), 1)


if __name__ == "__main__":
    unittest.main()
