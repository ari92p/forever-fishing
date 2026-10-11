import unittest
from unittest.mock import Mock

import numpy as np
from fishing_bot.feedback import classify


class CommonFeedbackTests(unittest.TestCase):
    def test_repeat_loot_is_new(self):
        line = "Ihr erhaltet Beute: [Fisch]"
        result = classify(np.zeros((200, 300, 3), np.uint8), [line], Mock(side_effect=[[], [line, line]]))
        self.assertEqual(result["outcome"], "confirmed")

    def test_old_loot_stays_unknown(self):
        line = "Ihr erhaltet Beute: [Fisch]"
        result = classify(np.zeros((200, 300, 3), np.uint8), [line], Mock(side_effect=[[], [line]]))
        self.assertEqual(result["outcome"], "unverified")

    def test_warning_overrides_loot(self):
        read = Mock(return_value=["Es hat kein Fisch angebissen!"])
        result = classify(np.zeros((200, 300, 3), np.uint8), [], read)
        self.assertEqual(result["outcome"], "false_bite")
        self.assertEqual(read.call_count, 1)
