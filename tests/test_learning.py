import json
from pathlib import Path
import tempfile
import unittest

from fishing_bot.learning import Learner
from scenes import scene, TEMPLATE


class LearningTests(unittest.TestCase):
    def test_confirmed_reference_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            learner = Learner(folder)
            learner.begin(scene(), .72)
            learner.finish("confirmed", TEMPLATE)
            reopened = Learner(folder)
            tuning = reopened.begin(scene(), .72)
            self.assertEqual(len(tuning["references"]), 1)
            self.assertEqual(reopened.state["scenes"][tuning["scene"]]["arms"][0]["rewards"], [1])

    def test_unknown_and_escape_never_reward_or_add_template(self):
        with tempfile.TemporaryDirectory() as folder:
            learner = Learner(folder)
            for outcome in ("escaped", "unverified"):
                tuning = learner.begin(scene(), .72)
                learner.finish(outcome, TEMPLATE)
            profile = learner.state["scenes"][tuning["scene"]]
            self.assertEqual(profile["templates"], [])
            self.assertFalse(any(a["rewards"] for a in profile["arms"]))

    def test_false_bite_rolls_back_two_casts(self):
        with tempfile.TemporaryDirectory() as folder:
            learner = Learner(folder)
            learner.begin(scene(), .72)
            learner.finish("confirmed")
            self.assertEqual(learner.begin(scene(), .72)["arm"], 1)
            learner.finish("false_bite")
            for _ in range(2):
                self.assertEqual(learner.begin(scene(), .72)["arm"], 0)
                learner.finish("confirmed")

    def test_rewards_history_and_images_are_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            learner = Learner(folder)
            for _ in range(100):
                learner.begin(scene(), .72)
                learner.finish("confirmed", TEMPLATE)
            self.assertLessEqual(len(list(Path(folder).glob("learned-*.png"))), 24)
            for profile in learner.state["scenes"].values():
                self.assertLessEqual(len(profile["templates"]), 4)
                self.assertTrue(all(len(a["rewards"]) <= 20 for a in profile["arms"]))

    def test_better_arm_is_selected_after_exploration(self):
        with tempfile.TemporaryDirectory() as folder:
            learner = Learner(folder)
            for _ in range(18):
                tuning = learner.begin(scene(), .72)
                learner.finish("confirmed" if tuning["arm"] == 1 else "missed")
            tuning = learner.begin(scene(), .72)
            self.assertEqual(tuning["arm"], 1)
            self.assertEqual(tuning["motion_gain"], .9)

    def test_scene_changes_do_not_reuse_references(self):
        with tempfile.TemporaryDirectory() as folder:
            learner = Learner(folder)
            learner.begin(scene(), .72)
            learner.finish("confirmed", TEMPLATE)
            self.assertEqual(learner.begin(scene(light=100), .72)["references"], [])
