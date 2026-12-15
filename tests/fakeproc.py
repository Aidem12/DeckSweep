"""Build a fake /proc tree in a temporary directory for the tests."""

from pathlib import Path

from backend.procfs import PAGE_KB


def write_process(root, pid, ppid, name, *, state="S", start=100, utime=10, stime=5,
                  rss_pages=256, uid=1000, cmdline=None, environ=None):
    directory = Path(root) / str(pid)
    directory.mkdir(parents=True, exist_ok=True)
    # Fields after the name, as in proc(5): state, ppid, ... starttime (22), vsize, rss (24).
    fields = [state, ppid, pid, pid, 0, -1, 0, 0, 0, 0, 0, utime, stime, 0, 0, 20, 0, 1, 0,
              start, 0, rss_pages, 0]
    (directory / "stat").write_text(f"{pid} ({name}) " + " ".join(str(f) for f in fields) + "\n")
    (directory / "status").write_text(f"Name:\t{name}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
    parts = cmdline if cmdline is not None else [name]
    (directory / "cmdline").write_bytes(b"".join(part.encode() + b"\0" for part in parts))
    env = environ or {}
    (directory / "environ").write_bytes(
        b"".join(f"{key}={value}".encode() + b"\0" for key, value in env.items()))
    return rss_pages * PAGE_KB


def reaper_cmdline(appid):
    return ["/home/deck/.steam/ubuntu12_32/reaper", "SteamLaunch", f"AppId={appid}", "--", "run"]
