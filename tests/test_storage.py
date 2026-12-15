import os
import tempfile
import types
import unittest
from pathlib import Path

from backend.storage import GIB_KB, delete_leftover, drives, find_leftovers, is_low

SHORTCUT = 3000000000


def fake_statvfs(sizes):
    def statvfs(point):
        if point not in sizes:
            raise OSError("not mounted")
        total_kb, free_kb = sizes[point]
        return types.SimpleNamespace(f_frsize=1024, f_blocks=total_kb, f_bavail=free_kb)
    return statvfs


class DriveTests(unittest.TestCase):
    def test_low_space_threshold(self):
        self.assertTrue(is_low(3 * GIB_KB, 64 * GIB_KB))      # under 5%
        self.assertFalse(is_low(4 * GIB_KB, 64 * GIB_KB))
        self.assertTrue(is_low(9 * GIB_KB, 1024 * GIB_KB))    # under the 10 GB cap
        self.assertFalse(is_low(11 * GIB_KB, 1024 * GIB_KB))

    def test_internal_and_removable_drives(self):
        mounts = [
            ("/dev/nvme0n1p6", "/"), ("/dev/nvme0n1p8", "/home"), ("tmpfs", "/tmp"),
            ("/dev/nvme0n1p8", "/var"),  # same device again
            ("/dev/mmcblk0p1", "/run/media/deck/SD Card"), ("/dev/sda1", "/run/media/deck/gone"),
        ]
        sizes = {"/": (5 * GIB_KB, GIB_KB), "/home": (500 * GIB_KB, 100 * GIB_KB),
                 "/run/media/deck/SD Card": (256 * GIB_KB, 2 * GIB_KB)}
        result = drives(mounts, "/home/deck", statvfs=fake_statvfs(sizes))
        self.assertEqual([(d["label"], d["low"]) for d in result], [("internal", False), ("SD Card", True)])
        self.assertEqual(result[1]["free_kb"], 2 * GIB_KB)


class LeftoverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "home"
        steam = self.home / ".local/share/Steam/steamapps"
        sd = Path(self.temp.name) / "sd"
        for library in (steam, sd / "steamapps"):
            (library / "compatdata").mkdir(parents=True)
            (library / "shadercache").mkdir(parents=True)
        (steam / "libraryfolders.vdf").write_text(
            '"libraryfolders"\n{\n "0"\n {\n  "path"\t\t"%s"\n }\n "1"\n {\n  "path"\t\t"%s"\n }\n}\n'
            % (self.home / ".local/share/Steam", sd))
        # Installed: 10 here, 20 on the SD card.
        (steam / "appmanifest_10.acf").write_text("")
        (sd / "steamapps/appmanifest_20.acf").write_text("")

        def folder(library, kind, name, size):
            path = library / kind / name
            path.mkdir()
            (path / "data.bin").write_bytes(b"x" * size)
            return path
        folder(steam, "compatdata", "10", 100)          # installed
        folder(steam, "compatdata", "20", 100)          # installed on another library
        self.prefix = folder(steam, "compatdata", "30", 400 * 1024)
        self.shader = folder(sd / "steamapps", "shadercache", "40", 200 * 1024)
        folder(steam, "compatdata", str(SHORTCUT), 100)  # non-Steam shortcut
        folder(steam, "compatdata", "0", 100)
        folder(steam, "shadercache", "50", 100)          # running game: kept
        (steam / "compatdata/notes").mkdir()
        os.symlink(self.prefix, steam / "shadercache" / "60")

    def tearDown(self):
        self.temp.cleanup()

    def test_finds_only_folders_of_uninstalled_games(self):
        found = find_leftovers(self.home, keep={50})
        self.assertEqual([(item["appid"], item["kind"], item["size_kb"]) for item in found],
                         [(30, "compatdata", 400), (40, "shadercache", 200)])

    def test_delete_only_accepts_current_leftovers(self):
        self.assertEqual(delete_leftover(self.home, str(self.shader)), 200)
        self.assertFalse(self.shader.exists())
        for path in (str(self.shader), str(self.home), str(self.prefix.parent / "10"), "/"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    delete_leftover(self.home, path)
        with self.assertRaises(ValueError):
            delete_leftover(self.home, str(self.prefix), keep={30})
        self.assertTrue(self.prefix.exists())

    def test_no_steam_folder(self):
        self.assertEqual(find_leftovers(Path(self.temp.name) / "nobody"), [])


if __name__ == "__main__":
    unittest.main()
