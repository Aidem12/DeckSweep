"""Warnings while playing: background CPU use, full memory and low storage.

``Watchdog.tick`` is pure: it receives what main.py read and returns the
events to emit, so the thresholds and repeat rules are easy to test.
"""

from backend.sessions import PROTECTED, CpuTracker

# Seconds between checks. Each check is one read of /proc.
INTERVAL = 30
# A process outside the game using this much CPU (100 = one full core) on average.
HOG_CPU = 30.0
# Share of time some task waited for memory over the last minute.
MEMORY_PRESSURE = 10.0
# Repeat a memory warning at most this often (seconds).
MEMORY_REPEAT = 600
# Storage changes slowly: check it at most this often (seconds).
STORAGE_EVERY = 600


def background(processes, sessions, uid, usage, exclude=()):
    """The user's processes outside every game, with their CPU use."""
    in_games = {proc.key for session in sessions for proc in session.processes}
    return [
        (proc, usage.get(proc.key, 0.0)) for proc in processes.values()
        if proc.uid == uid and proc.key not in in_games and proc.name not in PROTECTED
        and proc.pid not in exclude and proc.state not in ("Z", "X")
    ]


class Watchdog:
    def __init__(self, uid, own_pid, cpu=None):
        self.uid = uid
        self.own_pid = own_pid
        self.cpu = cpu or CpuTracker()
        self.warned_hogs = set()
        self.memory_warned_at = None
        self.low_drives = set()
        self.storage_checked_at = None

    def storage_due(self, now):
        return self.storage_checked_at is None or now - self.storage_checked_at >= STORAGE_EVERY

    def check_storage(self, drives, now):
        self.storage_checked_at = now
        events = []
        for drive in drives:
            if drive["low"] and drive["path"] not in self.low_drives:
                events.append(("disk_low", drive["label"], drive["free_kb"]))
            if drive["low"]:
                self.low_drives.add(drive["path"])
            else:
                self.low_drives.discard(drive["path"])
        return events

    def check_game(self, processes, sessions, memory_pressure, now):
        """Only while a game runs: outside games nothing is reported."""
        if not any(session.running for session in sessions):
            self.cpu = CpuTracker(self.cpu.clock)
            self.warned_hogs.clear()
            return []
        events = []
        candidates = background(processes, sessions, self.uid, {}, exclude={self.own_pid})
        usage = self.cpu.sample([proc for proc, _ in candidates])
        hogs = sorted(
            ((proc, usage[proc.key]) for proc, _ in candidates
             if usage.get(proc.key, 0.0) >= HOG_CPU and proc.key not in self.warned_hogs),
            key=lambda item: -item[1],
        )
        if hogs:
            # One warning per check: the busiest process.
            proc, cpu = hogs[0]
            self.warned_hogs.add(proc.key)
            events.append(("background_hog", proc.label, round(cpu)))
        if memory_pressure is not None and memory_pressure >= MEMORY_PRESSURE and (
                self.memory_warned_at is None or now - self.memory_warned_at >= MEMORY_REPEAT):
            self.memory_warned_at = now
            events.append(("memory_pressure", round(memory_pressure)))
        return events
