import unittest
from typing import cast

import numpy as np
import pandas as pd

from src.analysis.signals import compute_mean_reversion, compute_momentum, compute_trend


class TestSignals(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range(end=pd.Timestamp.today(), periods=260)
        close = np.linspace(100, 150, 260)
        volume = np.full(260, 1_000_000)
        self.history = pd.DataFrame({"Close": close, "Volume": volume}, index=dates)

    def test_momentum_score_positive(self):
        result = compute_momentum(self.history)
        score = cast(float, result["score"])
        self.assertGreater(score, 50.0)

    def test_trend_score_positive(self):
        result = compute_trend(self.history)
        score = cast(float, result["score"])
        self.assertGreater(score, 50.0)

    def test_mean_reversion_score_exists(self):
        result = compute_mean_reversion(self.history)
        self.assertIsNotNone(result["score"])


if __name__ == "__main__":
    unittest.main()
