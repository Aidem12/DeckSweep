import unittest

from backend.procfs import CLOCK_TICKS, Process
from backend.sessions import CpuTracker, Session
from backend.watchdog import MEMORY_REPEAT, Watchdog


def proc(pid, name, ticks=0, uid=1000, state="S"):
    return Process(pid=pid, ppid=1, name=name, state=state, start_time=pid, cpu_ticks=ticks,
                   rss_kb=1024, uid=uid, cmdline=(name,))


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.now = [0.0]
        self.dog = Watchdog(1000, own_pid=99, cpu=CpuTracker(clock=lambda: self.now[0]))
        self.game = proc(10, "Game.exe")

    def check(self, others, seconds, memory=None, running=True):
        self.now[0] += seconds
        processes = {p.pid: p for p in [self.game, *others]}
        sessions = [Session(1, running, [self.game])]
        return self.dog.check_game(processes, sessions, memory, self.now[0])

    def test_warns_once_about_the_busiest_background_process(self):
        first = [proc(20, "browser"), proc(21, "updater"), proc(22, "steam"), proc(23, "root", uid=0),
                 proc(99, "us")]
        self.assertEqual(self.check(first, 0), [])
        # 30 s later: browser used 60% of a core, updater 40%, Steam (protected) 300%.
        busy = [proc(20, "browser", 18 * CLOCK_TICKS), proc(21, "updater", 12 * CLOCK_TICKS),
                proc(22, "steam", 90 * CLOCK_TICKS), proc(23, "root", 90 * CLOCK_TICKS, uid=0),
                proc(99, "us", 90 * CLOCK_TICKS)]
        self.assertEqual(self.check(busy, 30), [("background_hog", "browser", 60)])
        later = [proc(20, "browser", 36 * CLOCK_TICKS), proc(21, "updater", 24 * CLOCK_TICKS)]
        self.assertEqual(self.check(later, 30), [("background_hog", "updater", 40)])
        even_later = [proc(20, "browser", 54 * CLOCK_TICKS), proc(21, "updater", 36 * CLOCK_TICKS)]
        self.assertEqual(self.check(even_later, 30), [])

    def test_nothing_is_reported_without_a_running_game(self):
        self.check([proc(20, "browser")], 0)
        self.assertEqual(self.check([proc(20, "browser", 30 * CLOCK_TICKS)], 30, memory=50, running=False), [])

    def test_memory_warning_repeats_at_most_every_ten_minutes(self):
        self.assertEqual(self.check([], 0, memory=4.9), [])
        self.assertEqual(self.check([], 30, memory=12.4), [("memory_pressure", 12)])
        self.assertEqual(self.check([], 30, memory=20), [])
        self.assertEqual(self.check([], MEMORY_REPEAT, memory=20), [("memory_pressure", 20)])

    def test_storage_warns_once_until_space_comes_back(self):
        low = [{"label": "SD Card", "path": "/run/media/sd", "free_kb": 1, "low": True}]
        ok = [{"label": "SD Card", "path": "/run/media/sd", "free_kb": 9, "low": False}]
        self.assertTrue(self.dog.storage_due(0))
        self.assertEqual(self.dog.check_storage(low, 0), [("disk_low", "SD Card", 1)])
        self.assertFalse(self.dog.storage_due(60))
        self.assertEqual(self.dog.check_storage(low, 600), [])
        self.assertEqual(self.dog.check_storage(ok, 1200), [])
        self.assertEqual(self.dog.check_storage(low, 1800), [("disk_low", "SD Card", 1)])


if __name__ == "__main__":
    unittest.main()
