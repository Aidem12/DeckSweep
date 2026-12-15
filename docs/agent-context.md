# Agent context — DeckSweep

## Status

Version 0.1.0, not released. Tested only in WSL (unit tests, a real-process test with a
fake reaper, and the built frontend with a simulated Decky). Not yet tried on a Steam Deck.

## Decisions

- Scope: close frozen games and their leftovers, plus a read-only view of memory and
  pressure stall information. Dropped on purpose: `drop_caches` (more stutter), `ionice`
  real-time class (no effect without BFQ, can starve the system), CPU governor and GPU
  clocks (shared APU power budget, duplicates SteamOS settings, conflicts with PowerTools),
  `vm.swappiness` (CryoUtilities already handles it).
- No `root` flag: games run as the desktop user, so signals work without it. Process
  priorities (`renice`) would need root and are left for a later, measured version.
- `/proc` is read directly instead of psutil (no compiled dependencies).
- Not aimed at the Decky store.
- Gameplay warnings poll /proc every 30 s (cheap) instead of relying on the frontend, so they
  work with the Quick Access menu closed. Thresholds live in `backend/watchdog.py`.
- Leftover folders are only deleted on request, one by one, after a confirmation.

## To check on a Steam Deck

- `AppId=` in reaper's command line and `SteamAppId`/`SteamGameId` for Steam games, Proton
  games and non-Steam shortcuts (shortcut ids are 32-bit; `SteamGameId` is `appid << 32 | flags`).
- `SteamClient.Apps.TerminateApp(gameId, false)` with `appStore`'s `m_gameid` for shortcuts.
- `RegisterForAppLifetimeNotifications` firing with `bRunning: false` after a game closes.
- The confirmation dialog buttons with the controller, and the toast tap opening Decky.
- Whether any Steam helper outside `steam`'s tree carries a game id (false leftovers).
- Background CPU warnings: no false alarms from Steam/Decky helpers that are not protected.
- Memory warning threshold (10% PSI avg60) against a game that really stutters.
- Mount points of the microSD card and the library paths in `libraryfolders.vdf`.
