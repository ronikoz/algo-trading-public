import unittest

from src.analysis.suggestions import suggest_action


class TestSuggestions(unittest.TestCase):
    def test_buy_suggestion(self):
        signals = {
            "momentum": {"returns": {"3m": 0.1}},
            "trend": {"slope": 0.02},
        }
        suggestion = suggest_action(80.0, signals)
        self.assertEqual(suggestion.action, "Buy")

    def test_sell_suggestion(self):
        signals = {
            "momentum": {"returns": {"3m": -0.1}},
            "trend": {"slope": -0.02},
        }
        suggestion = suggest_action(40.0, signals)
        self.assertEqual(suggestion.action, "Sell")


if __name__ == "__main__":
    unittest.main()
