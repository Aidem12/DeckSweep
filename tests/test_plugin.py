import asyncio
import logging
import sys
import tempfile
import types
import unittest
from pathlib import Path

from tests.fakeproc import reaper_cmdline, write_process

# Simulated Decky module: records the emitted events.
events = []


async def emit(*args):
    events.append(args)


decky = types.SimpleNamespace(
    emit=emit, logger=logging.getLogger("decksweep-test"),
    DECKY_PLUGIN_SETTINGS_DIR=None, DECKY_USER="deck",
)
sys.modules["decky"] = decky

import main  # noqa: E402
from backend.procfs import ProcFS  # noqa: E402


class FakeSweep:
    """Records what would be closed instead of signalling the fake PIDs."""
    calls = []

    def __init__(self, procfs, targets):
        self.targets = targets

    async def run(self, steam_wait=0.0, grace=0.0):
        procs = self.targets()
        FakeSweep.calls.append(([proc.pid for proc in procs], steam_wait, grace))
        return {"closed": len(procs), "stuck": []}


class PluginTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name) / "proc"
        write_process(root, 100, 1, "steam")
        write_process(root, 200, 100, "reaper", cmdline=reaper_cmdline(1234))
        write_process(root, 201, 200, "Game.exe", start=777, cmdline=["C:\\Game.exe"])
        write_process(root, 300, 1, "left.exe", environ={"SteamAppId": "99"})
        write_process(root, 400, 1, "root-owned", uid=0)
        decky.DECKY_PLUGIN_SETTINGS_DIR = str(Path(self.temp.name) / "settings")
        events.clear()
        FakeSweep.calls.clear()
        self.patches = (main.Sweep, main.LEFTOVER_DELAY, main.target_uid)
        main.Sweep, main.LEFTOVER_DELAY, main.target_uid = FakeSweep, 0, lambda: 1000
        self.plugin = main.Plugin()
        await self.plugin._main()
        self.plugin.procfs = ProcFS(root)

    async def asyncTearDown(self):
        await self.plugin._unload()
        main.Sweep, main.LEFTOVER_DELAY, main.target_uid = self.patches
        self.temp.cleanup()

    async def settle(self):
        for _ in range(5):
            await asyncio.sleep(0)

    async def test_snapshot_lists_games_and_leftovers(self):
        snapshot = await self.plugin.get_snapshot()
        sessions = {session["appid"]: session for session in snapshot["sessions"]}
        self.assertEqual(list(sessions), [1234, 99])
        self.assertTrue(sessions[1234]["running"])
        self.assertFalse(sessions[99]["running"])
        self.assertEqual(sessions[1234]["label"], "Game.exe")
        self.assertEqual(snapshot["busy"], [])
        # Steam is protected, root's process belongs to another user: no background rows.
        self.assertEqual(snapshot["background"], [])
        self.assertEqual(snapshot["storage"], [])

    async def test_leftover_folders_of_uninstalled_games(self):
        home = Path(self.temp.name) / "home"
        steamapps = home / ".local/share/Steam/steamapps"
        for appid in ("1234", "555"):
            (steamapps / "compatdata" / appid).mkdir(parents=True)
        self.plugin.home = str(home)
        # 1234 is running (no manifest yet): kept. 555 is a leftover.
        found = await self.plugin.find_leftover_files()
        self.assertEqual([item["appid"] for item in found], [555])
        self.assertEqual(await self.plugin.delete_leftover_files(found[0]["path"]), 0)
        self.assertFalse((steamapps / "compatdata/555").exists())
        with self.assertRaises(ValueError):
            await self.plugin.delete_leftover_files(str(steamapps / "compatdata/1234"))
        with self.assertRaises(ValueError):
            await self.plugin.delete_leftover_files(None)

    async def test_close_modes_use_the_saved_waits(self):
        for mode, expected in (("steam", (6, 3)), ("term", (0, 3)), ("kill", (0, 0))):
            self.assertEqual(await self.plugin.terminate_session(1234, "My Game", mode), "app:1234")
            await self.settle()
            self.assertEqual(FakeSweep.calls[-1], ([200, 201], *expected))
        self.assertEqual(events[-1], ("sweep_result", "My Game", 2, [], False))

    async def test_invalid_requests(self):
        with self.assertRaises(ValueError):
            await self.plugin.terminate_session(1234, "x", "nuke")
        with self.assertRaises(ValueError):
            await self.plugin.terminate_session("1234", "x", "kill")
        self.assertIsNone(await self.plugin.terminate_session(5555, "x", "kill"))
        # Wrong start time (reused PID), another user, or no process at all.
        self.assertIsNone(await self.plugin.terminate_process(201, 1, "x", False))
        self.assertIsNone(await self.plugin.terminate_process(400, 100, "x", True))
        self.assertIsNone(await self.plugin.terminate_process(999, 100, "x", True))
        self.assertEqual(FakeSweep.calls, [])

    async def test_close_one_process(self):
        key = await self.plugin.terminate_process(201, 777, "", True)
        self.assertEqual(key, "pid:201:777")
        await self.settle()
        self.assertEqual(FakeSweep.calls, [([201], 0, 0)])
        self.assertEqual(events, [("sweep_result", "Game.exe", 1, [], False)])

    async def test_leftovers_after_steam_closes_a_game(self):
        await self.plugin.app_exited(99, "Old Game")
        await self.settle()
        self.assertEqual(len(events), 1)
        name, appid, label, count, rss_kb = events[0]
        self.assertEqual((name, appid, label, count), ("leftovers_found", 99, "Old Game", 1))
        self.assertGreater(rss_kb, 0)
        # Nothing left: no warning.
        await self.plugin.app_exited(5555, "")
        await self.settle()
        self.assertEqual(len(events), 1)

    async def test_leftover_warning_can_be_turned_off(self):
        saved = await self.plugin.save_settings(
            {"watch_leftovers": False, "auto_clean": True, "perf_warnings": True, "steam_wait": 6, "term_grace": 3})
        self.assertFalse(saved["watch_leftovers"])
        await self.plugin.app_exited(99, "Old Game")
        await self.settle()
        self.assertEqual(events, [])
        self.assertEqual((await self.plugin.get_settings())["watch_leftovers"], False)
        self.assertEqual(FakeSweep.calls, [])

    async def test_leftovers_can_be_cleaned_automatically(self):
        await self.plugin.save_settings(
            {"watch_leftovers": True, "auto_clean": True, "perf_warnings": True, "steam_wait": 6, "term_grace": 4})
        await self.plugin.app_exited(99, "Old Game")
        await self.settle()
        # No Steam wait (Steam already closed it): SIGTERM with the saved grace, then SIGKILL.
        self.assertEqual(FakeSweep.calls, [([300], 0, 4)])
        self.assertEqual(events, [("sweep_result", "Old Game", 1, [], True)])


if __name__ == "__main__":
    unittest.main()
