import json
import unittest

from src.bot.telegram_bot import TelegramBot, _inline_alert_markup


class DummyService:
    def status_text(self):
        return "status"

    def opportunities_text(self):
        return "opps"

    def signals_text(self, ticker: str):
        return f"signals {ticker}"

    def alerts_text(self):
        return "alerts"

    def get_latest_opportunities(self, limit: int = 10):
        return []

    def list_universe(self):
        return []

    def add_to_universe(self, symbol: str, asset_type: str = "equity"):
        return None

    def remove_from_universe(self, symbol: str):
        return None

    def chart_bytes(self, ticker: str, range_key: str = "6m"):
        return b""


class TestTelegramCallbacks(unittest.TestCase):
    def test_parse_callback(self):
        bot = TelegramBot("", "", DummyService())
        action, payload, extra = bot._parse_callback("signals|AAPL")
        self.assertEqual(action, "signals")
        self.assertEqual(payload, "AAPL")
        self.assertIsNone(extra)

        action, payload, extra = bot._parse_callback("chart|AAPL|6m")
        self.assertEqual(action, "chart")
        self.assertEqual(payload, "AAPL")
        self.assertEqual(extra, "6m")

        action, payload, extra = bot._parse_callback(None)
        self.assertEqual(action, "")
        self.assertIsNone(payload)
        self.assertIsNone(extra)

    def test_inline_alert_markup(self):
        markup = _inline_alert_markup("AAPL")
        payload = json.loads(markup)
        self.assertIn("inline_keyboard", payload)


if __name__ == "__main__":
    unittest.main()
