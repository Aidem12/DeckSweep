import tempfile
import unittest
from pathlib import Path

from backend.procfs import PAGE_KB, ProcFS, parse_pressure, parse_stat
from tests.fakeproc import write_process


class ProcFSTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.procfs = ProcFS(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_name_with_spaces_and_parentheses(self):
        pid, name, fields = parse_stat("42 (Game (x) .exe) R 7 42 42 0")
        self.assertEqual((pid, name, fields[:2]), (42, "Game (x) .exe", ["R", "7"]))

    def test_reads_a_process(self):
        write_process(self.root, 42, 7, "Game.exe", state="R", start=555, utime=30, stime=12,
                      rss_pages=1000, cmdline=["Z:\\games\\My Game\\Game.exe", "-dx11"])
        proc = self.procfs.process(42)
        self.assertEqual((proc.pid, proc.ppid, proc.state, proc.start_time), (42, 7, "R", 555))
        self.assertEqual(proc.cpu_ticks, 42)
        self.assertEqual(proc.rss_kb, 1000 * PAGE_KB)
        self.assertEqual(proc.uid, 1000)
        self.assertEqual(proc.label, "Game.exe")
        self.assertEqual(proc.key, (42, 555))

    def test_label_falls_back_to_the_kernel_name(self):
        write_process(self.root, 5, 1, "wineserver", cmdline=["/usr/bin/wineserver"])
        self.assertEqual(self.procfs.process(5).label, "wineserver")

    def test_vanished_or_broken_processes_are_skipped(self):
        write_process(self.root, 5, 1, "ok")
        (self.root / "6").mkdir()
        (self.root / "self").mkdir()
        self.assertIsNone(self.procfs.process(99))
        self.assertIsNone(self.procfs.process(6))
        self.assertEqual(list(self.procfs.snapshot()), [5])

    def test_environ_returns_only_requested_keys(self):
        write_process(self.root, 5, 1, "game", environ={"SteamAppId": "70", "HOME": "/home/deck"})
        self.assertEqual(self.procfs.environ(5, ("SteamAppId", "SteamGameId")), {"SteamAppId": "70"})
        self.assertEqual(self.procfs.environ(99, ("SteamAppId",)), {})

    def test_pressure(self):
        text = ("some avg10=2.50 avg60=1.00 avg300=0.50 total=100\n"
                "full avg10=0.75 avg60=0.10 avg300=0.00 total=10\n")
        self.assertEqual(parse_pressure(text), {"some": 2.5, "full": 0.75})
        self.assertEqual(parse_pressure(text, "avg60"), {"some": 1.0, "full": 0.1})
        (self.root / "pressure").mkdir()
        (self.root / "pressure" / "io").write_text(text)
        self.assertEqual(self.procfs.pressure(), {"cpu": None, "memory": None, "io": 2.5})
        self.assertEqual(self.procfs.pressure("avg60")["io"], 1.0)

    def test_mounts(self):
        (self.root / "mounts").write_text(
            "/dev/nvme0n1p8 /home ext4 rw 0 0\n"
            "/dev/mmcblk0p1 /run/media/deck/SD\\040Card ext4 rw 0 0\n")
        self.assertEqual(self.procfs.mounts(), [
            ("/dev/nvme0n1p8", "/home"), ("/dev/mmcblk0p1", "/run/media/deck/SD Card")])
        self.assertEqual(ProcFS(self.root / "missing").mounts(), [])

    def test_memory(self):
        (self.root / "meminfo").write_text(
            "MemTotal:       16000000 kB\nMemFree: 1000 kB\nMemAvailable:    9000000 kB\n"
            "SwapTotal: 1048576 kB\nSwapFree: 524288 kB\n")
        self.assertEqual(self.procfs.memory(), {
            "total_kb": 16000000, "available_kb": 9000000,
            "swap_total_kb": 1048576, "swap_free_kb": 524288,
        })
        self.assertIsNone(ProcFS(self.root / "missing").memory())


if __name__ == "__main__":
    unittest.main()
