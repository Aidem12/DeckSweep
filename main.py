import asyncio
import contextlib
import os
import pwd

import decky

from backend.killer import Sweep
from backend.procfs import ProcFS
from backend.sessions import PROTECTED, CpuTracker, describe, find_sessions, session_label
from backend.settings import SweepSettings

# Seconds after Steam reports a closed game before looking for leftovers.
LEFTOVER_DELAY = 8
MODES = ("steam", "term", "kill")


def target_uid():
    """Only the desktop user's processes are listed or signalled."""
    uid = os.getuid()
    if uid != 0:
        return uid
    try:
        return pwd.getpwnam(decky.DECKY_USER).pw_uid
    except (KeyError, AttributeError):
        return 1000


def positive_int(value, name):
    if type(value) is not int or value <= 0:
        raise ValueError(f"Invalid {name}")
    return value


class Plugin:

    def _sessions(self):
        return find_sessions(self.procfs.snapshot(), self.uid, self.procfs.environ)

    def _session(self, appid):
        for session in self._sessions():
            if session.appid == appid:
                return session
        return None

    async def get_snapshot(self):
        sessions = sorted(self._sessions(), key=lambda session: (not session.running, session.appid))
        usage = self.cpu.sample([proc for session in sessions for proc in session.processes])
        return {
            "sessions": [describe(session, usage) for session in sessions],
            "pressure": self.procfs.pressure(),
            "memory": self.procfs.memory(),
            "busy": sorted(self.jobs),
        }

    async def terminate_session(self, appid, name="", mode="steam"):
        appid = positive_int(appid, "appid")
        if mode not in MODES:
            raise ValueError(f"Unknown mode: {mode}")
        key = f"app:{appid}"
        if key in self.jobs:
            return key
        session = self._session(appid)
        if session is None:
            return None
        steam_wait = self.config["steam_wait"] if mode == "steam" else 0
        grace = 0 if mode == "kill" else self.config["term_grace"]
        self._start(key, name or session_label(session), self._targets(appid), steam_wait, grace)
        return key

    def _targets(self, appid):
        def targets():
            current = self._session(appid)
            return current.processes if current is not None else []
        return targets

    async def terminate_process(self, pid, start_time, name="", force=False):
        pid = positive_int(pid, "pid")
        if type(start_time) is not int or type(force) is not bool:
            raise ValueError("Invalid process")

        def targets():
            proc = self.procfs.process(pid)
            if (proc is None or proc.start_time != start_time or proc.uid != self.uid
                    or proc.name in PROTECTED):
                return []
            return [proc]

        found = targets()
        if not found:
            return None
        key = f"pid:{pid}:{start_time}"
        if key not in self.jobs:
            self._start(key, name or found[0].label, targets, 0, 0 if force else self.config["term_grace"])
        return key

    def _start(self, key, name, targets, steam_wait, grace, auto=False):
        self.jobs[key] = asyncio.create_task(self._sweep(key, name, targets, steam_wait, grace, auto))

    async def _sweep(self, key, name, targets, steam_wait, grace, auto=False):
        # auto: leftovers cleaned without asking (auto_clean setting).
        try:
            result = await Sweep(self.procfs, targets).run(steam_wait=steam_wait, grace=grace)
            decky.logger.info(f"Closed {name}: {result['closed']} processes, {len(result['stuck'])} left")
            await decky.emit("sweep_result", name, result["closed"], result["stuck"], auto)
        except asyncio.CancelledError:
            raise
        except Exception:
            decky.logger.exception(f"Error while closing {name}")
            await decky.emit("sweep_result", name, 0, None, auto)
        finally:
            self.jobs.pop(key, None)

    async def app_exited(self, appid, name=""):
        appid = positive_int(appid, "appid")
        if not self.config["watch_leftovers"] or appid in self.watchers:
            return
        self.watchers[appid] = asyncio.create_task(self._check_leftovers(appid, name))

    async def _check_leftovers(self, appid, name):
        try:
            await asyncio.sleep(LEFTOVER_DELAY)
            # A close already in progress reports its own result.
            if f"app:{appid}" in self.jobs:
                return
            session = self._session(appid)
            if session is not None and self.config["auto_clean"]:
                # Steam already closed the game: SIGTERM, then SIGKILL.
                decky.logger.info(f"Cleaning leftovers of {appid}: {len(session.processes)} processes")
                self._start(f"app:{appid}", name or session_label(session), self._targets(appid),
                            0, self.config["term_grace"], auto=True)
            elif session is not None:
                rss_kb = sum(proc.rss_kb for proc in session.processes)
                decky.logger.info(f"Leftovers of {appid}: {len(session.processes)} processes")
                await decky.emit("leftovers_found", appid, name or session_label(session),
                                 len(session.processes), rss_kb)
        except asyncio.CancelledError:
            raise
        except Exception:
            decky.logger.exception("Error while checking leftovers")
        finally:
            self.watchers.pop(appid, None)

    async def get_settings(self):
        return self.config.copy()

    async def save_settings(self, settings: dict):
        self.config = self.settings.save(settings)
        return self.config.copy()

    async def _main(self):
        self.procfs = ProcFS()
        self.uid = target_uid()
        self.cpu = CpuTracker()
        self.jobs = {}
        self.watchers = {}
        self.settings = SweepSettings(decky.DECKY_PLUGIN_SETTINGS_DIR)
        self.config = self.settings.load()
        decky.logger.info(f"DeckSweep loaded (uid {self.uid})")

    async def _unload(self):
        tasks = [*getattr(self, "jobs", {}).values(), *getattr(self, "watchers", {}).values()]
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        decky.logger.info("DeckSweep unloaded")

    async def _uninstall(self):
        decky.logger.info("DeckSweep uninstalled")
