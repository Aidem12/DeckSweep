import tempfile
import unittest
from pathlib import Path

from backend.procfs import CLOCK_TICKS, ProcFS
from backend.sessions import CpuTracker, describe, env_appid, find_sessions, launch_appid
from tests.fakeproc import reaper_cmdline, write_process

SHORTCUT = 3000000000


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        game = {"SteamAppId": "1234", "SteamGameId": "1234"}
        write_process(root, 1, 0, "systemd", uid=0)
        # Steam is the reaper's parent and even carries a game id: never included.
        write_process(root, 100, 1, "steam", environ={"SteamAppId": "7"})
        write_process(root, 101, 100, "bash", environ={"SteamAppId": "7"})
        write_process(root, 150, 100, "steamwebhelper", environ=game)
        # Steam's shader pre-caching for the game: a Steam helper, not a game process.
        write_process(root, 160, 100, "fossilize_repla", environ=game)
        write_process(root, 161, 160, "fossilize_repla", environ=game)
        write_process(root, 200, 100, "reaper", cmdline=reaper_cmdline(1234))
        write_process(root, 201, 200, "pv-adverb")
        write_process(root, 202, 201, "Game.exe", rss_pages=5000,
                      cmdline=["Z:\\Games\\Game.exe"], environ=game)
        write_process(root, 203, 201, "pipewire")  # protected, but its children are not
        write_process(root, 204, 203, "helper")
        # Escaped from the tree (double fork): found through the environment.
        write_process(root, 210, 1, "wineserver", environ=game)
        # Another user's process with the same environment: ignored.
        write_process(root, 211, 1, "intruder", uid=0, environ=game)
        # Leftover of a closed non-Steam shortcut (SteamGameId = appid << 32 | flags).
        write_process(root, 300, 1, "launcher.exe", environ={
            "SteamAppId": "0", "SteamGameId": str((SHORTCUT << 32) | 0x02000000)})
        # A reaper without a valid AppId does not start a session.
        write_process(root, 400, 100, "reaper", cmdline=["reaper", "SteamLaunch", "AppId=0"])
        write_process(root, 401, 400, "orphan")
        self.procfs = ProcFS(root)

    def tearDown(self):
        self.temp.cleanup()

    def sessions(self):
        found = find_sessions(self.procfs.snapshot(), 1000, self.procfs.environ)
        return {session.appid: session for session in found}

    def test_groups_the_reaper_tree_and_escaped_processes(self):
        sessions = self.sessions()
        self.assertEqual(set(sessions), {1234, SHORTCUT})
        game = sessions[1234]
        self.assertTrue(game.running)
        self.assertEqual(sorted(proc.pid for proc in game.processes), [200, 201, 202, 204, 210])

    def test_leftovers_have_no_reaper(self):
        leftover = self.sessions()[SHORTCUT]
        self.assertFalse(leftover.running)
        self.assertEqual([proc.pid for proc in leftover.processes], [300])

    def test_appid_parsing(self):
        proc = self.procfs.process(200)
        self.assertEqual(launch_appid(proc), 1234)
        self.assertIsNone(launch_appid(self.procfs.process(400)))
        self.assertIsNone(launch_appid(self.procfs.process(202)))
        self.assertEqual(env_appid({"SteamAppId": "0", "SteamGameId": "42"}), 42)
        self.assertIsNone(env_appid({"SteamAppId": "x"}))
        self.assertIsNone(env_appid({}))

    def test_describe_prefers_the_windows_executable(self):
        info = describe(self.sessions()[1234], {})
        self.assertEqual(info["label"], "Game.exe")
        self.assertEqual(info["processes"][0]["name"], "Game.exe")
        self.assertEqual(info["rss_kb"], sum(proc["rss_kb"] for proc in info["processes"]))
        self.assertEqual(info["cpu"], 0)

    def test_cpu_percentage_between_samples(self):
        now = [10.0]
        tracker = CpuTracker(clock=lambda: now[0])
        first = self.procfs.process(202)
        self.assertEqual(tracker.sample([first]), {})
        later = first.__class__(**{**first.__dict__, "cpu_ticks": first.cpu_ticks + CLOCK_TICKS})
        now[0] = 12.0
        self.assertEqual(tracker.sample([later]), {first.key: 50.0})


if __name__ == "__main__":
    unittest.main()
