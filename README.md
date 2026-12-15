# DeckSweep

Decky Loader plugin for Steam Deck that closes frozen games step by step and
cleans up the processes they leave behind.

## What it does

- **Games**: lists every game Steam started (Steam games and non-Steam
  shortcuts, emulators and launchers included) with its memory, CPU and
  processes.
- **Close**: asks Steam to close the game first, the same way as *Exit game*.
  Whatever is still running after the Steam wait gets `SIGTERM`; after the
  second wait, everything left is frozen (`SIGSTOP`) and ended (`SIGKILL`).
  *Force now* skips straight to the last step.
- **Leftovers**: processes that keep running after their game closed. When
  Steam reports a closed game, DeckSweep checks it a few seconds later and
  shows a notification if something stayed behind. With *Clean leftovers
  automatically* (off by default) it ends them without asking and reports
  what it closed.
- **System**: available memory and how long tasks spent waiting for CPU,
  memory or storage over the last 10 seconds (Linux pressure stall
  information). These waits are what shows up as stutter.

Processes waiting on storage or the GPU (state D) cannot be ended by any
signal: DeckSweep reports them instead of claiming they closed. A restart
frees them.

## How games are found

Steam starts every game through `reaper SteamLaunch AppId=…`. Everything under
that reaper belongs to the game. Processes that escape the tree keep the
`SteamAppId` / `SteamGameId` environment variables, so they are found too.
Steam's own helpers (for example shader pre-caching) are left alone.

Only the desktop user's processes are listed. Steam, gamescope, PipeWire,
systemd, Decky and other system processes are never offered or signalled.
Each process is signalled through a pidfd and checked against its start time,
so a PID reused by another program is never hit.

## What it does not do

No changes to the CPU governor, GPU clocks, TDP, swap, `vm.*` settings or
process priorities, and no "RAM cleaning" (`drop_caches`). On SteamOS these
either duplicate native settings or make stutter worse.

## Installation

Download the ZIP from the latest release and install it from Decky Loader's
developer settings (*Install plugin from ZIP*).

## Settings

| Setting | Default | Range |
| --- | --- | --- |
| Warn about leftovers | On | |
| Clean leftovers automatically | Off | |
| Wait for Steam | 6 s | 0–20 s |
| Wait before forcing (SIGTERM → SIGKILL) | 3 s | 1–10 s |

## Languages

English and Spanish, chosen from the Steam language.

## Development

```bash
pnpm install
pnpm run build
python3 -m unittest discover -s tests
node --test tests/frontend.test.mjs
python3 tools/package.py   # ZIP in out/
```

## License

BSD 3-Clause. Based on the Decky plugin template by Steam Deck Homebrew.
