import sys
import unittest
from unittest.mock import patch

import numpy as np


@unittest.skipUnless(sys.platform == "darwin", "native Mac feedback adapter")
class FeedbackTests(unittest.TestCase):
    def test_second_identical_fish_is_new_loot(self):
        from fishing_bot.feedback_mac import classify
        line = "Ihr erhaltet Beute: [Roher Langzahniger Matschschnapper]"
        with patch("fishing_bot.feedback_mac.recognize", side_effect=[[], [line, line]]):
            result = classify(np.zeros((200, 300, 3), dtype=np.uint8), [line])
        self.assertEqual(result["outcome"], "confirmed")

    def test_existing_loot_is_not_counted_again(self):
        from fishing_bot.feedback_mac import classify
        line = "Ihr erhaltet Beute: [Roher Langzahniger Matschschnapper]"
        with patch("fishing_bot.feedback_mac.recognize", side_effect=[[], [line]]):
            result = classify(np.zeros((200, 300, 3), dtype=np.uint8), [line])
        self.assertEqual(result["outcome"], "unverified")

    def test_early_click_warning_overrides_old_loot(self):
        from fishing_bot.feedback_mac import classify
        with patch("fishing_bot.feedback_mac.recognize", return_value=["Es hat kein Fisch angebissen!"]):
            result = classify(np.zeros((200, 300, 3), dtype=np.uint8), [])
        self.assertEqual(result["outcome"], "false_bite")
