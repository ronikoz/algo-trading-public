import tempfile
import unittest
from datetime import datetime
from typing import List

import pandas as pd

from src.analysis.greeks_flow import GreeksAnalyzer
from src.analysis.iv_analyzer import compute_iv_rank_and_skew
from src.analysis.probability_cones import compute_probability_cones
from src.analysis.signals import compute_liquidity
from src.analysis.suggestions import suggest_action
from src.bot.alert_engine import AlertEngine
from src.bot.charting import generate_ta_chart
from src.bot.db import HistoryStore
from src.bot.market_hours import MarketHours
from src.models.data_provider import DataProvider


class ShortHistoryProvider(DataProvider):
    def __init__(self, history: pd.DataFrame):
        self.history = history

    def get_current_price(self, ticker: str) -> float:
        return 100.0

    def get_implied_volatility(self, ticker: str) -> float:
        return 0.2

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        hist = self.history.copy()
        hist["HV"] = 0.2
        return hist[["Close", "HV"]]

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return self.history

    def get_chain_dates(self, ticker: str) -> List[str]:
        return []

    def get_option_chain(self, ticker: str, expiry: str):
        return None


class MissingIvProvider(DataProvider):
    def get_current_price(self, ticker: str) -> float:
        return 100.0

    def get_implied_volatility(self, ticker: str) -> float:
        return 0.0

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0, 101.0], "HV": [0.25, 0.3]})

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0, 101.0]})

    def get_chain_dates(self, ticker: str) -> List[str]:
        return []

    def get_option_chain(self, ticker: str, expiry: str):
        return None


class MissingHistoryProvider(DataProvider):
    def get_current_price(self, ticker: str) -> float:
        return 100.0

    def get_implied_volatility(self, ticker: str) -> float:
        return 0.0

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame()

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame()

    def get_chain_dates(self, ticker: str) -> List[str]:
        return []

    def get_option_chain(self, ticker: str, expiry: str):
        return None


class ConstantHvProvider(DataProvider):
    def get_current_price(self, ticker: str) -> float:
        return 100.0

    def get_implied_volatility(self, ticker: str) -> float:
        return 0.2

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0, 101.0], "HV": [0.2, 0.2]})

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0, 101.0]})

    def get_chain_dates(self, ticker: str) -> List[str]:
        return []

    def get_option_chain(self, ticker: str, expiry: str):
        return None


class NoOptionsProvider(DataProvider):
    def get_current_price(self, ticker: str) -> float:
        return 100.0

    def get_implied_volatility(self, ticker: str) -> float:
        return 0.2

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0], "HV": [0.2]})

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        return pd.DataFrame({"Close": [100.0]})

    def get_chain_dates(self, ticker: str) -> List[str]:
        return []

    def get_option_chain(self, ticker: str, expiry: str):
        return None


class TestEdgeCases(unittest.TestCase):
    def test_liquidity_missing_volume(self):
        history = pd.DataFrame({"Close": [100, 101, 102]})
        result = compute_liquidity(history)
        self.assertEqual(result["score"], 50.0)
        self.assertIsNone(result["avg_volume"])

    def test_iv_fallback(self):
        provider = MissingIvProvider()
        result = compute_iv_rank_and_skew("TEST", provider, include_skew=False)
        self.assertTrue(result.ok)
        self.assertEqual(result.data["iv_source"], "hv_proxy")
        self.assertEqual(result.quality, "medium")
        self.assertGreater(len(result.warnings), 0)

    def test_iv_rank_constant_hv(self):
        provider = ConstantHvProvider()
        result = compute_iv_rank_and_skew("TEST", provider, include_skew=False)
        self.assertTrue(result.ok)
        self.assertEqual(result.data["iv_rank"], 0.0)
        self.assertEqual(result.data["iv_rank_label"], "N/A")

    def test_probability_cones_missing_iv_and_hv(self):
        provider = MissingHistoryProvider()
        result = compute_probability_cones("TEST", provider)
        self.assertFalse(result.ok)
        self.assertTrue(result.errors)

    def test_gex_no_options(self):
        analyzer = GreeksAnalyzer("TEST")
        provider = NoOptionsProvider()
        result = analyzer.compute_gex(provider)
        self.assertFalse(result.ok)

    def test_chart_empty_history(self):
        with self.assertRaises(ValueError):
            generate_ta_chart(pd.DataFrame(), "TEST")

    def test_alert_dedupe(self):
        temp_db = tempfile.NamedTemporaryFile(delete=False)
        store = HistoryStore(temp_db.name)
        store.init_db()

        store.save_alert("TEST", "score_threshold", {"score": 80.0})
        engine = AlertEngine(store, score_threshold=75, score_delta=10, dedupe_hours=6)
        alerts = engine.evaluate(
            [
                {
                    "ticker": "TEST",
                    "score": 80.0,
                    "signals": {},
                    "quality": "high",
                    "risk_tags": [],
                    "explanations": [],
                }
            ],
            profile="balanced",
        )
        self.assertEqual(len(alerts), 0)

    def test_market_hours_boundaries(self):
        market = MarketHours()
        market.calendar = None
        tz = market.tz
        open_time = datetime(2024, 6, 14, 9, 30, tzinfo=tz)
        close_time = datetime(2024, 6, 14, 16, 0, tzinfo=tz)
        after_close = datetime(2024, 6, 14, 16, 1, tzinfo=tz)
        self.assertTrue(market.is_market_open(open_time))
        self.assertTrue(market.is_market_open(close_time))
        self.assertFalse(market.is_market_open(after_close))

    def test_suggestion_defaults_hold(self):
        suggestion = suggest_action(60.0, {})
        self.assertEqual(suggestion.action, "Hold")


if __name__ == "__main__":
    unittest.main()
