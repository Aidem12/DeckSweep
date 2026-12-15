"""Group the user's processes by the Steam game that started them.

Steam starts every game, including non-Steam shortcuts, through ``reaper``
(``reaper SteamLaunch AppId=NNN -- ...``). Reaper is a subreaper, so orphaned
children stay under it. Processes that escape the tree (double fork, D-Bus,
``setsid``) keep the environment, so ``SteamAppId``/``SteamGameId`` find them.
A game with processes but no reaper is a leftover of a game Steam closed.
"""

import time
from dataclasses import dataclass, field

from backend.procfs import CLOCK_TICKS

# Never offered or signalled, even when they match a game.
PROTECTED = frozenset({
    "systemd", "steam", "steamwebhelper", "gamescope", "gamescope-wl", "gamescopereaper",
    "Xwayland", "pipewire", "pipewire-pulse", "wireplumber", "dbus-daemon", "dbus-broker",
    "PluginLoader", "sshd", "plasmashell", "kwin_wayland", "kwin_x11", "sddm",
})
ENV_KEYS = ("SteamAppId", "SteamGameId")


def launch_appid(process):
    """AppId of a Steam reaper process, or None."""
    if process.name != "reaper" or "SteamLaunch" not in process.cmdline:
        return None
    for part in process.cmdline:
        if part.startswith("AppId="):
            try:
                appid = int(part[6:])
            except ValueError:
                return None
            return appid if appid > 0 else None
    return None


def env_appid(env):
    """AppId from SteamAppId, or from SteamGameId (shortcuts: appid << 32)."""
    for key in ENV_KEYS:
        try:
            value = int(env.get(key, ""))
        except ValueError:
            continue
        if value > 0xFFFFFFFF:
            value >>= 32
        if value > 0:
            return value
    return None


@dataclass
class Session:
    appid: int
    running: bool  # its reaper is still alive
    processes: list = field(default_factory=list)


def find_sessions(processes, uid, environ):
    """Sessions of one user's processes. ``environ(pid, keys)`` reads variables."""
    owned = {pid: proc for pid, proc in processes.items() if proc.uid == uid}
    children = {}
    for proc in owned.values():
        children.setdefault(proc.ppid, []).append(proc.pid)

    sessions = {}
    claimed = set()
    for proc in owned.values():
        appid = launch_appid(proc)
        if appid is None or proc.pid in claimed:
            continue
        session = sessions.setdefault(appid, Session(appid, True))
        stack = [proc.pid]
        while stack:
            pid = stack.pop()
            if pid in claimed:
                continue
            claimed.add(pid)
            current = owned[pid]
            if current.name not in PROTECTED:
                session.processes.append(current)
            stack.extend(children.get(pid, ()))

    # Steam and its parents also lead to reaper: never match them by environment.
    ancestors = set()
    for proc in owned.values():
        if launch_appid(proc) is not None:
            parent = processes.get(proc.ppid)
            while parent is not None and parent.pid not in ancestors:
                ancestors.add(parent.pid)
                parent = processes.get(parent.ppid)

    def under_steam(proc):
        # Steam's own helpers (shader pre-caching, for example) may carry a
        # game's id; escaped game processes hang from init or systemd instead.
        seen = set()
        parent = processes.get(proc.ppid)
        while parent is not None and parent.pid not in seen:
            if parent.name == "steam":
                return True
            seen.add(parent.pid)
            parent = processes.get(parent.ppid)
        return False

    for proc in owned.values():
        if (proc.pid in claimed or proc.pid in ancestors or proc.name in PROTECTED
                or under_steam(proc)):
            continue
        appid = env_appid(environ(proc.pid, ENV_KEYS))
        if appid is not None:
            sessions.setdefault(appid, Session(appid, False)).processes.append(proc)

    return [session for session in sessions.values() if session.processes]


class CpuTracker:
    """CPU percentage between two snapshots (100% = one full core)."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.previous = {}
        self.previous_time = None

    def sample(self, processes):
        now = self.clock()
        elapsed = None if self.previous_time is None else now - self.previous_time
        usage = {}
        current = {}
        for proc in processes:
            current[proc.key] = proc.cpu_ticks
            before = self.previous.get(proc.key)
            if elapsed and elapsed > 0 and before is not None:
                usage[proc.key] = max(0.0, (proc.cpu_ticks - before) / CLOCK_TICKS / elapsed * 100)
        self.previous = current
        self.previous_time = now
        return usage


def session_label(session):
    """Fallback name: the largest process, preferring Windows executables."""
    ranked = sorted(session.processes, key=lambda proc: (
        not proc.label.lower().endswith(".exe"), proc.name == "reaper", -proc.rss_kb))
    return ranked[0].label


def describe(session, usage):
    processes = sorted(session.processes, key=lambda proc: -proc.rss_kb)
    return {
        "appid": session.appid,
        "running": session.running,
        "label": session_label(session),
        "rss_kb": sum(proc.rss_kb for proc in processes),
        "cpu": round(sum(usage.get(proc.key, 0.0) for proc in processes), 1),
        "processes": [{
            "pid": proc.pid,
            "start_time": proc.start_time,
            "name": proc.label,
            "state": proc.state,
            "rss_kb": proc.rss_kb,
            "cpu": round(usage.get(proc.key, 0.0), 1),
        } for proc in processes],
    }
