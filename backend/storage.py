"""Free space of the drives games live on, and leftovers of uninstalled games.

Leftovers are folders that Steam keeps after a game is uninstalled:
``steamapps/shadercache/<appid>`` (rebuilt if the game comes back) and
``steamapps/compatdata/<appid>`` (the Proton prefix, which may hold saves of
games without Steam Cloud).
"""

import os
import re
import shutil
from pathlib import Path

GIB_KB = 1024 * 1024
KINDS = ("shadercache", "compatdata")
# Non-Steam shortcuts have ids with the high bit set and no manifest: never leftovers.
SHORTCUT_IDS = 1 << 31


def is_low(free_kb, total_kb):
    """Almost full: under 5% free, capped at 10 GB on big drives."""
    return free_kb < min(10 * GIB_KB, total_kb * 0.05)


def drives(mounts, home, statvfs=os.statvfs):
    """The drive holding the home folder ("internal") and removable drives
    under /run/media (microSD cards, USB drives)."""
    home = str(home)
    home_mount = max((point for _, point in mounts
                      if home == point or home.startswith(point.rstrip("/") + "/")),
                     key=len, default=None)
    result = []
    devices = set()
    for device, point in mounts:
        if point != home_mount and not point.startswith("/run/media/"):
            continue
        if device in devices:
            continue
        try:
            stat = statvfs(point)
        except OSError:
            continue
        total_kb = stat.f_blocks * stat.f_frsize // 1024
        if total_kb == 0:
            continue
        devices.add(device)
        free_kb = stat.f_bavail * stat.f_frsize // 1024
        result.append({
            "label": "internal" if point == home_mount else Path(point).name,
            "path": point,
            "free_kb": free_kb,
            "total_kb": total_kb,
            "low": is_low(free_kb, total_kb),
        })
    return result


def steam_root(home):
    for candidate in (Path(home) / ".local/share/Steam", Path(home) / ".steam/steam"):
        if (candidate / "steamapps").is_dir():
            return candidate
    return None


def libraries(home):
    """Every Steam library folder: the main one plus libraryfolders.vdf entries."""
    root = steam_root(home)
    if root is None:
        return []
    found = [root]
    for vdf in (root / "steamapps/libraryfolders.vdf", root / "config/libraryfolders.vdf"):
        try:
            text = vdf.read_text(errors="replace")
        except OSError:
            continue
        for path in re.findall(r'"path"\s+"([^"]+)"', text):
            found.append(Path(path.replace("\\\\", "\\")))
    unique = []
    for path in found:
        if (path / "steamapps").is_dir() and all(not _same(path, other) for other in unique):
            unique.append(path)
    return unique


def _same(first, second):
    try:
        return os.path.samefile(first, second)
    except OSError:
        return first == second


def installed(libs):
    ids = set()
    for library in libs:
        try:
            names = os.listdir(library / "steamapps")
        except OSError:
            continue
        for name in names:
            match = re.fullmatch(r"appmanifest_(\d+)\.acf", name)
            if match:
                ids.add(int(match.group(1)))
    return ids


def folder_size_kb(path):
    total = 0
    for directory, _dirs, files in os.walk(path, followlinks=False):
        for name in files:
            try:
                total += os.lstat(os.path.join(directory, name)).st_size
            except OSError:
                pass
    return total // 1024


def find_leftovers(home, keep=(), sizes=True):
    """Folders of games that are no longer installed. ``keep``: app ids that
    must stay (for example, games running right now)."""
    libs = libraries(home)
    present = installed(libs) | set(keep)
    result = []
    for library in libs:
        for kind in KINDS:
            base = library / "steamapps" / kind
            try:
                entries = list(os.scandir(base))
            except OSError:
                continue
            for entry in entries:
                if not entry.name.isdigit():
                    continue
                appid = int(entry.name)
                if appid == 0 or appid >= SHORTCUT_IDS or appid in present:
                    continue
                if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
                    continue
                result.append({
                    "appid": appid,
                    "kind": kind,
                    "path": entry.path,
                    "size_kb": folder_size_kb(entry.path) if sizes else 0,
                })
    result.sort(key=lambda item: -item["size_kb"])
    return result


def delete_leftover(home, path, keep=()):
    """Delete one folder, only if it is still a leftover. Returns the KB freed."""
    for item in find_leftovers(home, keep=keep, sizes=False):
        if item["path"] == path:
            size = folder_size_kb(path)
            shutil.rmtree(path)
            return size
    raise ValueError("Not a leftover folder")
