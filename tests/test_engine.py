import threading
import unittest
import tempfile

from fishing_bot.config import Config
from fishing_bot.engine import Engine
from fishing_bot.learning import Learner
from scenes import scene, TEMPLATE


class SimulatedDesktop:
    def __init__(self, clock, bites=True):
        self.clock = clock
        self.bites = bites
        self.cast_at = None
        self.casts = 0
        self.clicks = []
        self.lost_focus = False

    def check(self):
        if self.lost_focus:
            raise RuntimeError("focus lost")

    def screenshot(self, region):
        self.check()
        elapsed = self.clock()-self.cast_at if self.cast_at is not None else -1
        own = 2 <= elapsed < 30
        splash = self.bites and elapsed > 6 and int(elapsed*12) % 2 == 0
        return scene(own=own, splash=splash and own)

    def cast(self, key):
        self.check()
        self.cast_at = self.clock()
        self.casts += 1

    def click(self, point, region):
        self.check()
        self.clicks.append(point)
        self.cast_at = None


class EngineTests(unittest.TestCase):
    def engine(self, bites=True):
        self.now = 0.0
        clock = lambda: self.now

        def sleep(duration):
            self.now += max(duration, 1e-6)

        desktop = SimulatedDesktop(clock, bites)
        stop = threading.Event()
        events = []
        engine = Engine(desktop, Config(), TEMPLATE, stop, lambda *event: events.append(event), clock, sleep)
        return engine, desktop, stop, events

    def test_complete_cast_find_bite_catch_loop(self):
        engine, desktop, _, events = self.engine()
        engine.run(max_cycles=3)
        self.assertEqual(engine.stats.catch_attempts, 3)
        self.assertEqual(len(desktop.clicks), 3)
        self.assertTrue(any(kind == "watching" for kind, _ in events))

    def test_no_bites_stop_after_bounded_failures(self):
        engine, desktop, _, _ = self.engine(bites=False)
        engine.config.max_failures = 2
        with self.assertRaisesRegex(RuntimeError, "Zu viele"):
            engine.run()
        self.assertEqual(desktop.casts, 2)
        self.assertEqual(desktop.clicks, [])

    def test_focus_loss_prevents_input(self):
        engine, desktop, _, _ = self.engine()
        desktop.lost_focus = True
        with self.assertRaisesRegex(RuntimeError, "focus"):
            engine.run()
        self.assertEqual(desktop.casts, 0)

    def test_stop_prevents_any_input(self):
        engine, desktop, stop, _ = self.engine()
        stop.set()
        engine.run()
        self.assertEqual(desktop.casts, 0)

    def test_stop_while_watching_prevents_click(self):
        engine, desktop, stop, _ = self.engine()
        engine.emit = lambda kind, _: stop.set() if kind == "watching" else None
        engine.run()
        self.assertEqual(desktop.clicks, [])

    def test_120_consecutive_cycles(self):
        engine, desktop, _, _ = self.engine()
        engine.run(max_cycles=120)
        self.assertEqual(engine.stats.catch_attempts, 120)
        self.assertEqual(engine.stats.missed, 0)
        self.assertEqual(len(desktop.clicks), 120)

    def test_deadline_passed_between_clock_reads(self):
        engine, _, _, _ = self.engine()
        reads = iter([0, 0, 1, 1])
        engine.clock = lambda: next(reads)
        durations = []
        engine.sleep = durations.append
        self.assertTrue(engine.wait(.5))
        self.assertEqual(durations, [0.0])

    def test_confirmed_feedback_is_counted_separately(self):
        engine, desktop, _, _ = self.engine()
        desktop.assess_catch = lambda: {"outcome": "confirmed", "evidence": ["loot"]}
        engine.run(max_cycles=2)
        self.assertEqual(engine.stats.confirmed_catches, 2)
        self.assertEqual(engine.stats.escaped, 0)

    def test_escaped_fish_is_not_counted_as_loot(self):
        engine, desktop, _, _ = self.engine()
        desktop.assess_catch = lambda: {"outcome": "escaped", "evidence": ["escaped"]}
        engine.run(max_cycles=2)
        self.assertEqual(engine.stats.escaped, 2)
        self.assertEqual(engine.stats.confirmed_catches, 0)

    def test_repeated_early_click_feedback_stops_bot(self):
        engine, desktop, _, _ = self.engine()
        engine.config.max_failures = 2
        desktop.assess_catch = lambda: {"outcome": "false_bite", "evidence": ["no fish"]}
        with self.assertRaisesRegex(RuntimeError, "Zu viele Einholversuche ohne aktiven Biss"):
            engine.run()
        self.assertEqual(engine.stats.false_bites, 2)
        self.assertEqual(desktop.casts, 2)

    def test_learning_is_used_and_saved_between_real_engine_cycles(self):
        engine, desktop, _, events = self.engine()
        desktop.assess_catch = lambda: {"outcome": "confirmed", "evidence": ["loot"]}
        with tempfile.TemporaryDirectory() as folder:
            engine.learner = Learner(folder)
            engine.run(max_cycles=4)
            saved = Learner(folder)
            self.assertEqual(sum(s["visits"] for s in saved.state["scenes"].values()), 4)
            self.assertEqual(len([e for e in events if e[0] == "learning"]), 4)
            self.assertEqual(engine.stats.confirmed_catches, 4)
