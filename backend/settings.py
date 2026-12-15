import json
import os
import tempfile
from pathlib import Path

DEFAULT_SETTINGS = {
    # Check for leftover processes after Steam reports that a game ended.
    "watch_leftovers": True,
    # Close those leftovers without asking (needs watch_leftovers).
    "auto_clean": False,
    # Warn while playing: background CPU use, full memory, almost full storage.
    "perf_warnings": True,
    # Seconds Steam gets to close a game before DeckSweep sends SIGTERM.
    "steam_wait": 6,
    # Seconds between SIGTERM and SIGKILL.
    "term_grace": 3,
}
RANGES = {"steam_wait": (0, 20), "term_grace": (1, 10)}


class SweepSettings:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / "settings.json"

    def validate(self, settings):
        if not isinstance(settings, dict) or set(settings) != set(DEFAULT_SETTINGS):
            raise ValueError("Invalid settings fields")
        for key in ("watch_leftovers", "auto_clean", "perf_warnings"):
            if type(settings[key]) is not bool:
                raise ValueError(f"Invalid value: {key}")
        for key, (minimum, maximum) in RANGES.items():
            value = settings[key]
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"Invalid value: {key}")
        return settings.copy()

    def load(self):
        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
            if isinstance(data, dict):
                # Keep saved values when a new version adds settings.
                data = {**DEFAULT_SETTINGS, **{k: v for k, v in data.items() if k in DEFAULT_SETTINGS}}
            return self.validate(data)
        except (OSError, ValueError, TypeError):
            return DEFAULT_SETTINGS.copy()

    def save(self, settings):
        settings = self.validate(settings)
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.directory,
                prefix=".settings-", suffix=".tmp", delete=False,
            ) as file:
                temporary_path = Path(file.name)
                json.dump(settings, file, indent=2)
                file.write("\n")
            os.replace(temporary_path, self.path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return settings.copy()
