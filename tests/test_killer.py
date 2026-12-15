import asyncio
import signal
import unittest

from backend.killer import Sweep
from backend.procfs import Process


def make(pid, name="game", state="S"):
    return Process(pid=pid, ppid=1, name=name, state=state, start_time=pid * 10, cpu_ticks=0,
                   rss_kb=1024, uid=1000, cmdline=(name,))


class World:
    """Simulated processes. Behaviour: polite (ends on SIGTERM), stubborn
    (ignores SIGTERM), stuck (state D: not even SIGKILL ends it)."""

    def __init__(self):
        self.processes = {}
        self.signals = []
        self.now = 0.0
        self.on_tick = None
        self.on_term = None

    def add(self, proc, behaviour="polite"):
        self.processes[proc.key] = {"proc": proc, "behaviour": behaviour, "alive": True}

    def targets(self):
        return [entry["proc"] for entry in self.processes.values() if entry["alive"]]

    def handle(self, _procfs, proc):
        return FakeHandle(self, proc)

    async def sleep(self, seconds):
        self.now += seconds
        if self.on_tick:
            self.on_tick(self)

    def clock(self):
        return self.now


class FakeHandle:
    def __init__(self, world, proc):
        self.world = world
        self.proc = proc

    def state(self):
        entry = self.world.processes[self.proc.key]
        return entry["proc"].state if entry["alive"] and entry["proc"].state != "Z" else None

    def send(self, sig):
        entry = self.world.processes[self.proc.key]
        if not entry["alive"]:
            return False
        self.world.signals.append((self.proc.pid, sig))
        behaviour = entry["behaviour"]
        if sig == signal.SIGTERM:
            if self.world.on_term:
                self.world.on_term(self.world)
            if behaviour == "polite":
                entry["alive"] = False
        elif sig == signal.SIGKILL and behaviour != "stuck":
            entry["alive"] = False
        return True

    def close(self):
        pass


def run(world, **kwargs):
    async def main():
        sweep = Sweep(None, world.targets, opener=world.handle, sleep=world.sleep, clock=world.clock)
        return await sweep.run(**kwargs)
    return asyncio.run(main())


def sent(world, sig):
    return [pid for pid, value in world.signals if value == sig]


class SweepTests(unittest.TestCase):
    def test_steam_closes_the_game_without_signals(self):
        world = World()
        world.add(make(10))
        world.add(make(11))

        def steam_finishes(current):
            if current.now >= 1.0:
                for entry in current.processes.values():
                    entry["alive"] = False
        world.on_tick = steam_finishes
        result = run(world, steam_wait=6, grace=3)
        self.assertEqual(world.signals, [])
        self.assertEqual(result, {"closed": 2, "stuck": []})
        self.assertLess(world.now, 2.0)

    def test_polite_processes_end_with_sigterm(self):
        world = World()
        world.add(make(10))
        result = run(world, grace=3)
        self.assertEqual(world.signals, [(10, signal.SIGTERM)])
        self.assertEqual(result, {"closed": 1, "stuck": []})

    def test_stubborn_processes_are_frozen_and_killed(self):
        world = World()
        world.add(make(10), "stubborn")
        world.add(make(11))
        result = run(world, steam_wait=2, grace=3)
        self.assertEqual(sent(world, signal.SIGTERM), [10, 11])
        self.assertEqual(sent(world, signal.SIGSTOP), [10])
        self.assertEqual(sent(world, signal.SIGKILL), [10])
        # Steam's wait and the SIGTERM grace both ran out.
        self.assertGreaterEqual(world.now, 5.0)
        self.assertEqual(result, {"closed": 2, "stuck": []})

    def test_force_skips_the_polite_steps(self):
        world = World()
        world.add(make(10))
        result = run(world)
        self.assertEqual([sig for _, sig in world.signals], [signal.SIGSTOP, signal.SIGKILL])
        self.assertEqual(result["closed"], 1)

    def test_children_started_meanwhile_are_included(self):
        world = World()
        world.add(make(10), "stubborn")

        def spawn(current):
            if make(20).key not in current.processes:
                current.add(make(20), "stubborn")
        world.on_term = spawn
        result = run(world, grace=1)
        self.assertEqual(sent(world, signal.SIGKILL), [10, 20])
        self.assertEqual(result, {"closed": 2, "stuck": []})

    def test_processes_waiting_on_storage_are_reported(self):
        world = World()
        world.add(make(10, "Game.exe", "D"), "stuck")
        world.add(make(11))
        result = run(world, grace=1)
        self.assertEqual(result["closed"], 1)
        self.assertEqual(result["stuck"], [{"pid": 10, "name": "Game.exe", "state": "D"}])

    def test_zombies_are_not_signalled_but_reported(self):
        world = World()
        world.add(make(10, "defunct", "Z"), "stuck")
        result = run(world, grace=1)
        self.assertEqual(world.signals, [])
        self.assertEqual(result, {"closed": 0, "stuck": [{"pid": 10, "name": "defunct", "state": "Z"}]})


if __name__ == "__main__":
    unittest.main()
