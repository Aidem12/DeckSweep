# AGENTS.md — DeckSweep

Guide for agents (Claude, Codex, Copilot) working in this repository.

## Development environment

- Host: Windows (user `josev`), PowerShell. Run everything inside WSL.
- WSL: **Ubuntu 24.04** distribution, user `aidem1262`. Always use
  `wsl -d Ubuntu-24.04 -u aidem1262` (plain `wsl` may open the Docker Desktop distribution).
- Project: `/home/aidem1262/Proyectos/DeckSweep`
  (from Windows: `\\wsl.localhost\Ubuntu-24.04\home\aidem1262\Proyectos\DeckSweep`).
- Tools: Node.js 22, pnpm 9, Python 3.12, git and `gh` with GitHub credentials in WSL.
  - Node.js and pnpm come from **nvm** and only load in interactive shells: run Node
    commands with `bash -ic`, e.g.
    `wsl -d Ubuntu-24.04 -u aidem1262 -- bash -ic "cd ~/Proyectos/DeckSweep && pnpm run build"`.

## Repository

- Remote: `https://github.com/Aidem12/DeckSweep.git` (`origin`).
- `main` is the default branch; changes arrive through pull requests with a merge commit.
- Do not merge into `main`, publish releases or force push without authorization.
- Small commits using Conventional Commits.
- No AI attribution: no `Co-Authored-By` trailers for agents and no "Generated with" lines in
  commits or pull requests. The owner is the only contributor.
- Write code, comments, documentation and commit messages in English.
  User-facing text goes in `src/i18n.ts` in every supported language (en, es).

## Structure

- `main.py`: Decky API, close jobs and the leftover check.
- `backend/procfs.py`: reads `/proc` (processes, environment, PSI, meminfo). No psutil.
- `backend/sessions.py`: groups processes by game (reaper tree + `SteamAppId`/`SteamGameId`),
  protected names, CPU percentages.
- `backend/killer.py`: `Sweep`: Steam wait → SIGTERM → SIGSTOP → SIGKILL through pidfds.
- `backend/watchdog.py`: warnings while a game runs (background CPU, memory PSI avg60, low storage).
- `backend/storage.py`: drives (home + `/run/media`), leftovers of uninstalled games
  (`shadercache`/`compatdata` without an appmanifest; shortcut ids ≥ 2^31 are skipped).
- `backend/settings.py`: `watch_leftovers`, `auto_clean`, `perf_warnings`, `steam_wait` (0–20),
  `term_grace` (1–10).
- `src/index.tsx`: panel, confirmations, toasts, Steam app lifetime notifications.
- `src/i18n.ts`: texts and language detection.
- `tools/package.py`: installable ZIP in `out/` (needs `dist/index.js`).
- `tests/`: Python tests (fake `/proc`, simulated signals and a real-process test on Linux)
  and `tests/frontend.test.mjs` (built frontend with a simulated Decky and Steam).

## Backend API

- `get_snapshot()` → `{sessions, background, pressure, memory, storage, busy}`. The panel calls it every 2 s,
  only while it is open.
- `terminate_session(appid, name, mode)` with `mode` in `steam` (the frontend already called
  `SteamClient.Apps.TerminateApp`), `term` or `kill`. Returns a job key or `None`.
- `terminate_process(pid, start_time, name, force)`.
- `app_exited(appid, name)`: checks for leftovers 8 s later; with `auto_clean` it closes them
  (SIGTERM, then SIGKILL) instead of warning.
- `find_leftover_files()` and `delete_leftover_files(path)`: the path must still be a leftover.
- Background loop every 30 s (`perf_warnings`).
- Events: `sweep_result(name, closed, stuck | None, auto)`,
  `leftovers_found(appid, name, count, rss_kb)`, `background_hog(name, cpu)`,
  `memory_pressure(percent)` and `disk_low(label, free_kb)`.

## Validation

Run in an interactive shell (`bash -ic`) so nvm loads `node` and `pnpm`.

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile main.py backend/*.py
pnpm exec tsc --noEmit
pnpm run build
node --test tests/frontend.test.mjs
git diff --check
```

Do not claim something was validated on a Steam Deck if it was only tested in WSL.

## Releases

- Version in `package.json`; tag `vX.Y.Z` on `main`.
- Build from `main` with `pnpm run build` and `python3 tools/package.py`, then attach
  `out/DeckSweep-vX.Y.Z.zip` to the GitHub release. Bump the version for new changes.

## Working rules

- Check `git status --short` and the current branch before changing anything; no destructive operations.
- Only signal the desktop user's processes, never names in `PROTECTED`, and always through
  `Handle` (pidfd + start time).
- No changes to power, clocks, governors, swap, `vm.*` or priorities without a measured reason.
- The plugin runs without the `root` flag; add it only for a feature that needs it.
- No external services, telemetry or credentials.
- When giving commands to the user: say they go in the Ubuntu (WSL) terminal, not in PowerShell.
