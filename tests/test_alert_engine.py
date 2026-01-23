import tempfile
import unittest

from src.bot.alert_engine import AlertEngine
from src.bot.db import HistoryStore


class TestAlertEngine(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(delete=False)
        self.store = HistoryStore(self.temp_db.name)
        self.store.init_db()

    def tearDown(self):
        self.temp_db.close()

    def test_alert_threshold_and_delta(self):
        previous = {
            "ticker": "TEST",
            "score": 60.0,
            "profile": "balanced",
            "signals": {
                "momentum": {"returns": {"3m": -0.02}},
                "trend": {"slope": -0.01},
            },
            "quality": "medium",
        }
        self.store.save_opportunity_scores([previous], profile="balanced")

        current = {
            "ticker": "TEST",
            "score": 80.0,
            "signals": {
                "momentum": {"returns": {"3m": 0.05}},
                "trend": {"slope": 0.02},
            },
            "quality": "high",
            "risk_tags": [],
            "explanations": ["momentum: 70.0"],
        }

        engine = AlertEngine(
            self.store, score_threshold=75, score_delta=10, dedupe_hours=6
        )
        alerts = engine.evaluate([current], profile="balanced")

        types = {alert["alert_type"] for alert in alerts}
        self.assertIn("score_threshold", types)
        self.assertIn("score_delta", types)
        self.assertIn("signal_flip", types)


if __name__ == "__main__":
    unittest.main()
