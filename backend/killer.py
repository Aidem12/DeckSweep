"""Close a group of processes step by step: wait, SIGTERM, freeze, SIGKILL.

Each process is identified by (pid, start_time) and signalled through a pidfd,
so a PID reused by another program is never hit.
"""

import asyncio
import os
import signal
import time

POLL = 0.25
KILL_WAIT = 2.0
FREEZE_ROUNDS = 3


class Handle:
    """A process opened through a pidfd (or verified PID when pidfd is missing)."""

    def __init__(self, procfs, proc):
        self.procfs = procfs
        self.proc = proc
        self.fd = None
        self.gone = False
        try:
            self.fd = os.pidfd_open(proc.pid)
        except ProcessLookupError:
            self.gone = True
            return
        except (AttributeError, OSError):
            self.fd = None
        # After opening, the PID must still belong to the same process.
        if self._current() is None:
            self.close()
            self.gone = True

    def _current(self):
        current = self.procfs.process(self.proc.pid)
        if current is None or current.start_time != self.proc.start_time:
            return None
        return current

    def state(self):
        """Current state, or None once it ended (a zombie counts as ended)."""
        if self.gone:
            return None
        current = self._current()
        if current is None or current.state in ("Z", "X"):
            self.gone = True
            self.close()
            return None
        return current.state

    def send(self, sig):
        if self.gone:
            return False
        try:
            if self.fd is not None:
                signal.pidfd_send_signal(self.fd, sig)
            elif self._current() is not None:
                os.kill(self.proc.pid, sig)
            else:
                self.gone = True
                return False
        except ProcessLookupError:
            self.gone = True
            return False
        except PermissionError:
            return False
        return True

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


class Sweep:
    """``targets()`` returns the processes still to close; it is read again
    before each step, so children started in the meantime are included."""

    def __init__(self, procfs, targets, opener=Handle, sleep=asyncio.sleep, clock=None):
        self.procfs = procfs
        self.targets = targets
        self.opener = opener
        self.sleep = sleep
        self.clock = clock or time.monotonic
        self.handles = {}
        self.seen = set()

    def _refresh(self):
        new = []
        for proc in self.targets():
            if proc.state in ("Z", "X") or proc.key in self.handles:
                continue
            handle = self.opener(self.procfs, proc)
            self.handles[proc.key] = handle
            self.seen.add(proc.key)
            new.append(handle)
        return new

    def _alive(self):
        return [handle for handle in self.handles.values() if handle.state() is not None]

    async def _wait(self, seconds):
        deadline = self.clock() + seconds
        while self._alive() and self.clock() < deadline:
            await self.sleep(POLL)
        return self._alive()

    async def run(self, steam_wait=0.0, grace=0.0):
        self._refresh()
        try:
            # 1. Steam was asked to close the game: give it time.
            if steam_wait > 0 and self._alive():
                self._refresh()
                await self._wait(steam_wait)
            # 2. Polite request.
            if grace > 0:
                self._refresh()
                if self._alive():
                    for handle in self._alive():
                        handle.send(signal.SIGTERM)
                    await self._wait(grace)
            # 3. Freeze everything so no parent starts new children, then kill.
            for _ in range(FREEZE_ROUNDS):
                fresh = self._refresh()
                for handle in self._alive():
                    handle.send(signal.SIGSTOP)
                if not fresh:
                    break
            survivors = self._alive()
            if survivors:
                for handle in survivors:
                    if not handle.send(signal.SIGKILL):
                        handle.send(signal.SIGCONT)
                await self._wait(KILL_WAIT)
            return self._result()
        finally:
            for handle in self.handles.values():
                handle.close()

    def _result(self):
        stuck = []
        for handle in self.handles.values():
            state = handle.state()
            if state is not None:
                stuck.append({"pid": handle.proc.pid, "name": handle.proc.label, "state": state})
        # Zombies that remain have a parent outside the group: report them too.
        zombies = [
            {"pid": proc.pid, "name": proc.label, "state": "Z"}
            for proc in self.targets() if proc.state == "Z"
        ]
        return {
            "closed": len(self.seen) - len(stuck),
            "stuck": stuck + zombies,
        }
