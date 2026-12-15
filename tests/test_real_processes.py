"""End-to-end check with real processes (Linux only): a fake Steam reaper whose
children ignore SIGTERM, plus a child that escapes the tree with setsid."""

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from backend.killer import Handle, Sweep
from backend.procfs import ProcFS
from backend.sessions import find_sessions

APPID = 4242
SCRIPT = (
    # The escaped child: double fork through a subshell, keeps the environment.
    "( SteamAppId=%d setsid sleep 300 & ); "
    "trap '' TERM; sleep 300 & wait" % APPID
)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("setsid"), "needs Linux")
class RealProcessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        reaper = Path(self.temp.name) / "reaper"
        shutil.copy(shutil.which("bash"), reaper)
        self.procfs = ProcFS()
        self.uid = os.getuid()
        self.parent = subprocess.Popen([str(reaper), "-c", SCRIPT, "SteamLaunch", f"AppId={APPID}"])
        self.addCleanup(self.cleanup)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and len(self.processes()) < 3:
            time.sleep(0.05)

    def cleanup(self):
        for proc in self.processes():
            try:
                os.kill(proc.pid, 9)
            except ProcessLookupError:
                pass
        self.parent.kill()
        self.parent.wait()
        self.temp.cleanup()

    def session(self):
        for session in find_sessions(self.procfs.snapshot(), self.uid, self.procfs.environ):
            if session.appid == APPID:
                return session
        return None

    def processes(self):
        session = self.session()
        return session.processes if session else []

    def test_finds_and_closes_the_whole_game(self):
        session = self.session()
        self.assertIsNotNone(session)
        self.assertTrue(session.running)
        names = sorted(proc.name for proc in session.processes)
        # reaper + the sleep that ignores SIGTERM + the escaped sleep.
        self.assertEqual(names, ["reaper", "sleep", "sleep"])

        result = asyncio.run(Sweep(self.procfs, self.processes).run(grace=0.5))
        self.assertEqual(result, {"closed": 3, "stuck": []})
        self.assertEqual(self.processes(), [])

    def test_a_reused_pid_is_never_signalled(self):
        proc = self.processes()[0]
        stale = proc.__class__(**{**proc.__dict__, "start_time": proc.start_time + 1})
        handle = Handle(self.procfs, stale)
        self.assertIsNone(handle.state())
        self.assertFalse(handle.send(9))
        self.assertIsNotNone(self.procfs.process(proc.pid))


if __name__ == "__main__":
    unittest.main()
