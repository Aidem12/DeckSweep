"""Read process and memory information straight from /proc.

No third-party modules: everything comes from plain text files, so the plugin
does not need compiled dependencies such as psutil.
"""

import os
from dataclasses import dataclass
from pathlib import Path

CLOCK_TICKS = os.sysconf("SC_CLK_TCK")
PAGE_KB = os.sysconf("SC_PAGE_SIZE") // 1024


@dataclass(frozen=True)
class Process:
    pid: int
    ppid: int
    name: str  # kernel "comm": at most 15 characters
    state: str  # R, S, D, Z, T...
    start_time: int  # clock ticks after boot; with pid it identifies the process
    cpu_ticks: int  # user + system time
    rss_kb: int
    uid: int
    cmdline: tuple

    @property
    def key(self):
        return (self.pid, self.start_time)

    @property
    def label(self):
        """Readable name: the Windows executable for Wine processes."""
        if self.cmdline:
            first = self.cmdline[0].replace("\\", "/").rsplit("/", 1)[-1]
            if first.lower().endswith(".exe"):
                return first
        return self.name


def parse_stat(text):
    """Return (pid, name, fields after the name) from /proc/PID/stat."""
    # The name may contain spaces or parentheses: it ends at the last ")".
    head, _, tail = text.rpartition(")")
    pid, _, name = head.partition(" (")
    return int(pid), name, tail.split()


def parse_pressure(text, window="avg10"):
    """Return the "some" and "full" values of a /proc/pressure file for one
    window (avg10, avg60 or avg300)."""
    result = {}
    for line in text.splitlines():
        kind, *pairs = line.split()
        values = dict(pair.split("=", 1) for pair in pairs)
        if window in values:
            result[kind] = float(values[window])
    return result


class ProcFS:
    def __init__(self, root="/proc"):
        self.root = Path(root)

    def pids(self):
        try:
            names = os.listdir(self.root)
        except OSError:
            return []
        return [int(name) for name in names if name.isdigit()]

    def mounts(self):
        """(device, mount point) pairs from /proc/mounts."""
        try:
            lines = (self.root / "mounts").read_text().splitlines()
        except OSError:
            return []
        result = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                # Spaces and other characters are escaped as octal (\040).
                point = parts[1].encode().decode("unicode_escape")
                result.append((parts[0], point))
        return result

    def _read(self, pid, name):
        return (self.root / str(pid) / name).read_bytes()

    def process(self, pid):
        """Process or None if it ended (or cannot be read) in the meantime."""
        try:
            pid, name, fields = parse_stat(self._read(pid, "stat").decode("utf-8", "replace"))
            uid = None
            for line in self._read(pid, "status").decode("utf-8", "replace").splitlines():
                if line.startswith("Uid:"):
                    uid = int(line.split()[1])
                    break
            raw = self._read(pid, "cmdline")
        except (OSError, ValueError, IndexError):
            return None
        if uid is None or len(fields) < 22:
            return None
        # Field numbers in proc(5) minus 3: the list starts at "state".
        return Process(
            pid=pid,
            ppid=int(fields[1]),
            name=name,
            state=fields[0],
            start_time=int(fields[19]),
            cpu_ticks=int(fields[11]) + int(fields[12]),
            rss_kb=int(fields[21]) * PAGE_KB,
            uid=uid,
            cmdline=tuple(part.decode("utf-8", "replace") for part in raw.split(b"\0") if part),
        )

    def snapshot(self):
        processes = {}
        for pid in self.pids():
            process = self.process(pid)
            if process is not None:
                processes[process.pid] = process
        return processes

    def environ(self, pid, keys):
        """Selected environment variables; empty if they cannot be read."""
        try:
            raw = self._read(pid, "environ")
        except OSError:
            return {}
        found = {}
        for entry in raw.split(b"\0"):
            key, sep, value = entry.partition(b"=")
            if sep:
                name = key.decode("utf-8", "replace")
                if name in keys:
                    found[name] = value.decode("utf-8", "replace")
        return found

    def pressure(self, window="avg10"):
        """"some" percentages (avg10: last 10 s); None where PSI is not available."""
        result = {}
        for resource in ("cpu", "memory", "io"):
            try:
                values = parse_pressure((self.root / "pressure" / resource).read_text(), window)
            except (OSError, ValueError):
                values = {}
            result[resource] = values.get("some")
        return result

    def memory(self):
        values = {}
        try:
            for line in (self.root / "meminfo").read_text().splitlines():
                key, _, rest = line.partition(":")
                values[key] = int(rest.split()[0])
        except (OSError, ValueError, IndexError):
            return None
        if "MemTotal" not in values or "MemAvailable" not in values:
            return None
        return {
            "total_kb": values["MemTotal"],
            "available_kb": values["MemAvailable"],
            "swap_total_kb": values.get("SwapTotal", 0),
            "swap_free_kb": values.get("SwapFree", 0),
        }
