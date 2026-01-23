import unittest
from typing import cast

import numpy as np
import pandas as pd

from src.analysis.opportunity_engine import OpportunityEngine, OpportunityResult
from src.models.data_provider import DataProvider


class StubProvider(DataProvider):
    def __init__(self, history: pd.DataFrame):
        self.history = history

    def get_current_price(self, ticker: str) -> float:
        return float(self.history["Close"].iloc[-1])

    def get_implied_volatility(self, ticker: str) -> float:
        return 0.25

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        hist = self.history.copy()
        hist["HV"] = 0.2
        return pd.DataFrame(hist[["Close", "HV"]])

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return self.history

    def get_chain_dates(self, ticker: str):
        return []

    def get_option_chain(self, ticker: str, expiry: str):
        return None


class TestOpportunityEngine(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range(end=pd.Timestamp.today(), periods=260)
        close = np.linspace(100, 140, 260)
        volume = np.full(260, 1_500_000)
        self.history = pd.DataFrame({"Close": close, "Volume": volume}, index=dates)

    def test_score_ticker(self):
        provider = StubProvider(self.history)
        engine = OpportunityEngine(provider, profile="balanced")
        result = engine.score_ticker("TEST")
        self.assertIsNotNone(result)
        scored = cast(OpportunityResult, result)
        self.assertGreater(scored.score, 0)


if __name__ == "__main__":
    unittest.main()
