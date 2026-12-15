import json
import tempfile
import unittest
from pathlib import Path

from backend.settings import DEFAULT_SETTINGS, SweepSettings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = SweepSettings(Path(self.temp.name) / "settings")

    def tearDown(self):
        self.temp.cleanup()

    def test_defaults_without_a_file(self):
        self.assertEqual(self.settings.load(), DEFAULT_SETTINGS)

    def test_save_and_load(self):
        values = {"watch_leftovers": False, "auto_clean": True, "perf_warnings": False,
                  "steam_wait": 0, "term_grace": 10}
        self.assertEqual(self.settings.save(values), values)
        self.assertEqual(self.settings.load(), values)

    def test_invalid_values_are_rejected(self):
        for change in ({"watch_leftovers": 1}, {"auto_clean": "yes"}, {"perf_warnings": None}, {"steam_wait": 21}, {"term_grace": 0},
                       {"term_grace": 2.5}, {"steam_wait": True}, {"extra": 1}):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    self.settings.save({**DEFAULT_SETTINGS, **change})
        with self.assertRaises(ValueError):
            self.settings.save({"watch_leftovers": True})

    def test_missing_keys_keep_saved_values_and_broken_files_reset(self):
        self.settings.directory.mkdir(parents=True)
        self.settings.path.write_text(json.dumps({"term_grace": 7, "old": 1}))
        self.assertEqual(self.settings.load(), {**DEFAULT_SETTINGS, "term_grace": 7})
        self.settings.path.write_text("{broken")
        self.assertEqual(self.settings.load(), DEFAULT_SETTINGS)
        self.settings.path.write_text(json.dumps({"term_grace": 99}))
        self.assertEqual(self.settings.load(), DEFAULT_SETTINGS)


if __name__ == "__main__":
    unittest.main()
