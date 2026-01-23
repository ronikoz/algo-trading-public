import tempfile
import unittest
from datetime import datetime

import pandas as pd

from src.bot.db import HistoryStore


class TestHistoryStore(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(delete=False)
        self.store = HistoryStore(self.temp_db.name)
        self.store.init_db()

    def tearDown(self):
        self.temp_db.close()

    def test_price_history_roundtrip(self):
        dates = pd.date_range(end=datetime.utcnow(), periods=5)
        df = pd.DataFrame(
            {"Close": [100, 101, 102, 103, 104], "Volume": [1, 2, 3, 4, 5]}, index=dates
        )
        self.store.upsert_price_history("TEST", df, source="unit")

        history = self.store.get_price_history("TEST", days=5)
        self.assertEqual(len(history), 5)
        self.assertAlmostEqual(history["Close"].iloc[-1], 104)

    def test_scores_and_alerts(self):
        payload = {
            "ticker": "TEST",
            "score": 80.0,
            "profile": "balanced",
            "signals": {"momentum": {"score": 70.0}},
            "quality": "high",
        }
        self.store.save_opportunity_scores([payload], profile="balanced")
        latest = self.store.get_latest_score("TEST", "balanced")
        self.assertIsNotNone(latest)
        timestamp = self.store.get_latest_score_timestamp("balanced")
        self.assertIsNotNone(timestamp)

        self.store.save_alert("TEST", "score_threshold", {"score": 80.0})
        alerts = self.store.get_recent_alerts(limit=1)
        self.assertEqual(alerts[0]["symbol"], "TEST")

    def test_universe_crud(self):
        self.assertTrue(self.store.is_universe_empty())
        self.store.add_universe_symbol("SPY", asset_type="etf")
        self.assertFalse(self.store.is_universe_empty())
        universe = self.store.get_universe()
        self.assertEqual(universe[0]["symbol"], "SPY")
        self.store.remove_universe_symbol("SPY")
        self.assertTrue(self.store.is_universe_empty())

    def test_universe_invalid_entries(self):
        self.store.add_universe_symbol("   ")
        self.store.add_universe_symbol("")
        self.assertTrue(self.store.is_universe_empty())
        self.store.seed_universe(["  ", "AAPL ", ""], source="seed")
        universe = self.store.get_universe()
        self.assertEqual(len(universe), 1)
        self.assertEqual(universe[0]["symbol"], "AAPL")


if __name__ == "__main__":
    unittest.main()
