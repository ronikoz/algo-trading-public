import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from src.bot.market_hours import MarketHours


class TestMarketHours(unittest.TestCase):
    def test_weekend_closed(self):
        market = MarketHours()
        saturday = datetime(2024, 6, 15, 12, 0, tzinfo=ZoneInfo("America/New_York"))
        self.assertFalse(market.is_market_open(saturday))


if __name__ == "__main__":
    unittest.main()
