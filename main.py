import asyncio
import contextlib
import os
import pwd
import time

import decky

from backend.killer import Sweep
from backend.procfs import ProcFS
from backend.sessions import PROTECTED, CpuTracker, describe, find_sessions, session_label
from backend.settings import SweepSettings
from backend.storage import delete_leftover, drives, find_leftovers
from backend import watchdog
from backend.watchdog import Watchdog, background

# Seconds after Steam reports a closed game before looking for leftovers.
LEFTOVER_DELAY = 8
MODES = ("steam", "term", "kill")
# Processes outside games listed in the panel.
BACKGROUND_ROWS = 5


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
        processes = self.procfs.snapshot()
        sessions = sorted(find_sessions(processes, self.uid, self.procfs.environ),
                          key=lambda session: (not session.running, session.appid))
        others = [proc for proc, _ in background(processes, sessions, self.uid, {},
                                                exclude={os.getpid()})]
        usage = self.cpu.sample([proc for session in sessions for proc in session.processes] + others)
        busiest = sorted((proc for proc in others if usage.get(proc.key, 0.0) >= 1.0),
                         key=lambda proc: -usage[proc.key])[:BACKGROUND_ROWS]
        return {
            "sessions": [describe(session, usage) for session in sessions],
            "background": [{
                "pid": proc.pid, "start_time": proc.start_time, "name": proc.label,
                "state": proc.state, "rss_kb": proc.rss_kb, "cpu": round(usage[proc.key], 1),
            } for proc in busiest],
            "pressure": self.procfs.pressure(),
            "memory": self.procfs.memory(),
            "storage": drives(self.procfs.mounts(), self.home),
            "busy": sorted(self.jobs),
        }

    async def find_leftover_files(self):
        keep = {session.appid for session in self._sessions()}
        return await asyncio.to_thread(find_leftovers, self.home, keep)

    async def delete_leftover_files(self, path):
        if type(path) is not str:
            raise ValueError("Invalid path")
        keep = {session.appid for session in self._sessions()}
        freed = await asyncio.to_thread(delete_leftover, self.home, path, keep)
        decky.logger.info(f"Deleted {path} ({freed} KB)")
        return freed

    async def _watch(self):
        """Gameplay warnings: one read of /proc every 30 s."""
        while True:
            try:
                if self.config["perf_warnings"]:
                    now = time.monotonic()
                    events = []
                    if self.watchdog.storage_due(now):
                        events += self.watchdog.check_storage(
                            drives(self.procfs.mounts(), self.home), now)
                    processes = self.procfs.snapshot()
                    sessions = find_sessions(processes, self.uid, self.procfs.environ)
                    events += self.watchdog.check_game(
                        processes, sessions, self.procfs.pressure("avg60")["memory"], now)
                    for event in events:
                        decky.logger.info(f"Warning: {event}")
                        await decky.emit(*event)
            except asyncio.CancelledError:
                raise
            except Exception:
                decky.logger.exception("Error while checking performance")
            await asyncio.sleep(watchdog.INTERVAL)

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
        self.home = getattr(decky, "DECKY_USER_HOME", None) or os.path.expanduser("~")
        self.watchdog = Watchdog(self.uid, os.getpid())
        self.watch_task = asyncio.create_task(self._watch())
        decky.logger.info(f"DeckSweep loaded (uid {self.uid})")

    async def _unload(self):
        tasks = [*getattr(self, "jobs", {}).values(), *getattr(self, "watchers", {}).values()]
        if getattr(self, "watch_task", None) is not None:
            tasks.append(self.watch_task)
            self.watch_task = None
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        decky.logger.info("DeckSweep unloaded")

    async def _uninstall(self):
        decky.logger.info("DeckSweep uninstalled")
