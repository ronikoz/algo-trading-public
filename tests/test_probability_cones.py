import unittest

import pandas as pd

from src.analysis.probability_cones import compute_probability_cones
from src.models.data_provider import DataProvider


class StubProvider(DataProvider):
    def get_current_price(self, ticker: str) -> float:
        return 100.0

    def get_implied_volatility(self, ticker: str) -> float:
        return 0.2

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0, 101.0], "HV": [0.2, 0.2]})

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0, 101.0]})

    def get_chain_dates(self, ticker: str):
        return []

    def get_option_chain(self, ticker: str, expiry: str):
        return None


class TestProbabilityCones(unittest.TestCase):
    def test_compute_probability_cones(self):
        provider = StubProvider()
        result = compute_probability_cones("TEST", provider)
        self.assertTrue(result.ok)
        self.assertEqual(len(result.data["ranges"]), 3)


if __name__ == "__main__":
    unittest.main()
