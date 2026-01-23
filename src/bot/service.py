import logging
import os
import time
from datetime import datetime
from typing import Dict, List, Optional, cast

import pandas as pd

from apscheduler.schedulers.background import BackgroundScheduler

from src.analysis.opportunity_engine import OpportunityEngine, load_universe_from_file
from src.analysis.suggestions import suggest_action
from src.bot.alert_engine import AlertEngine
from src.bot.charting import RANGE_MAP, generate_ta_chart
from src.bot.config import BotConfig
from src.bot.db import HistoryStore
from src.bot.history_provider import HistoryBackedProvider
from src.bot.history_tasks import download_daily_history, download_intraday_history
from src.bot.market_hours import MarketHours
from src.bot.telegram_bot import TelegramBot
from src.models.data_provider import YFinanceProvider


DEFAULT_UNIVERSE = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META"]


class BotService:
    def __init__(self, config: BotConfig) -> None:
        self.config = config
        self._ensure_db_path()
        self.store = HistoryStore(self.config.db_path)
        self.store.init_db()
        self.market_hours = MarketHours()
        self.base_provider = YFinanceProvider()
        self.provider = HistoryBackedProvider(self.store, self.base_provider)
        self.engine = OpportunityEngine(self.provider, profile=self.config.profile)
        self.alert_engine = AlertEngine(
            self.store,
            score_threshold=self.config.alert_score_threshold,
            score_delta=self.config.alert_score_delta,
            dedupe_hours=self.config.alert_dedupe_hours,
        )
        self.telegram = TelegramBot(
            self.config.telegram_token, self.config.telegram_chat_id, self
        )
        self.scheduler = BackgroundScheduler(timezone=self.market_hours.tz)
        self.universe = self._load_universe()
        self.last_scan_at: Optional[str] = None
        self.last_refresh_at: Optional[str] = None

    def _ensure_db_path(self) -> None:
        directory = os.path.dirname(self.config.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)

    def _load_universe(self) -> List[str]:
        if self.store.is_universe_empty():
            tickers = load_universe_from_file(self.config.universe_file)
            if not tickers:
                tickers = DEFAULT_UNIVERSE
            self.store.seed_universe(
                [ticker.upper() for ticker in tickers], source="file"
            )

        records = self.store.get_universe()
        return [record["symbol"].upper() for record in records]

    def add_to_universe(self, symbol: str, asset_type: str = "equity") -> None:
        self.store.add_universe_symbol(symbol, asset_type=asset_type, source="telegram")
        self.universe = self._load_universe()

    def remove_from_universe(self, symbol: str) -> None:
        self.store.remove_universe_symbol(symbol)
        self.universe = self._load_universe()

    def list_universe(self) -> List[str]:
        return self.universe

    def start(self) -> None:
        logging.info("Starting bot service")
        self.refresh_daily_history()
        self.scheduler.add_job(
            self.run_scan, "interval", minutes=self.config.scan_interval_min
        )
        self.scheduler.add_job(self.refresh_daily_history, "cron", hour=18, minute=15)
        self.scheduler.start()
        if self.config.telegram_token:
            self.telegram.run()
        else:
            logging.warning("Telegram not configured; running without bot")
            self._run_forever()

    def _run_forever(self) -> None:
        try:
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            logging.info("Shutting down")

    def refresh_daily_history(self) -> None:
        logging.info("Refreshing daily history")
        try:
            data = download_daily_history(self.universe, period="2y")
            for symbol, df in data.items():
                if df.empty:
                    continue
                columns = ["Close"]
                if "Volume" in df.columns:
                    columns.append("Volume")
                cleaned = cast(pd.DataFrame, df[columns].dropna())
                self.store.upsert_price_history(symbol, cleaned, source="yfinance")
            self.last_refresh_at = datetime.utcnow().isoformat()
        except Exception:
            logging.exception("Daily history refresh failed")

    def refresh_intraday_history(self) -> None:
        try:
            data = download_intraday_history(
                self.universe, period="10d", interval="60m"
            )
            for symbol, df in data.items():
                if df.empty:
                    continue
                columns = ["Close"]
                if "Volume" in df.columns:
                    columns.append("Volume")
                cleaned = cast(pd.DataFrame, df[columns].dropna())
                self.store.upsert_intraday_history(symbol, cleaned, source="yfinance")
        except Exception:
            logging.exception("Intraday refresh failed")

    def run_scan(self) -> None:
        if not self.market_hours.is_market_open():
            logging.info("Market closed; skipping scan")
            return

        logging.info("Running opportunity scan")
        try:
            self.refresh_intraday_history()
            results = self.engine.scan_universe(
                self.universe, limit=0, iv_top_n=self.config.iv_top_n
            )
            if not results:
                logging.warning("No results from scan")
                return

            results_payload = [self._result_to_dict(result) for result in results]
            alerts = self.alert_engine.evaluate(results_payload, self.config.profile)
            self.store.save_opportunity_scores(results_payload, self.config.profile)
            for alert in alerts:
                self.store.save_alert(alert["symbol"], alert["alert_type"], alert)
                self.telegram.send_alert(
                    self._format_alert(alert), ticker=alert.get("symbol")
                )

            self.last_scan_at = datetime.utcnow().isoformat()
            logging.info("Scan complete: %s results", len(results))
        except Exception:
            logging.exception("Scan failed")

    def _result_to_dict(self, result) -> Dict[str, object]:
        return {
            "ticker": result.ticker,
            "score": result.score,
            "profile": result.profile,
            "signals": result.signals,
            "quality": result.quality,
            "risk_tags": result.risk_tags,
            "explanations": result.explanations,
        }

    def _format_alert(self, alert: Dict[str, object]) -> str:
        alert_type = str(alert.get("alert_type", "alert"))
        symbol = str(alert.get("symbol", "UNKNOWN"))
        score_value = alert.get("score", 0.0)
        score = float(score_value) if isinstance(score_value, (int, float)) else 0.0
        signals = cast(Dict[str, Dict[str, Optional[float]]], alert.get("signals", {}))
        suggestion = suggest_action(score, signals)
        lines = [
            f"*{symbol}* - {alert_type.replace('_', ' ').title()}",
            f"Score: {score:.1f} | {suggestion.action} ({suggestion.confidence})",
        ]
        explanations_list = [
            str(item) for item in list(alert.get("explanations") or [])
        ]
        if explanations_list:
            lines.append("Signals: " + ", ".join(explanations_list))
        risk_tags_list = [str(item) for item in list(alert.get("risk_tags") or [])]
        if risk_tags_list:
            lines.append("Risk: " + ", ".join(risk_tags_list))
        return "\n".join(lines)

    def status_text(self) -> str:
        last_scan = self.last_scan_at or "never"
        last_refresh = self.last_refresh_at or "never"
        return (
            "Status\n"
            f"Profile: {self.config.profile}\n"
            f"Universe: {len(self.universe)} tickers\n"
            f"Last scan: {last_scan}\n"
            f"Last refresh: {last_refresh}"
        )

    def opportunities_text(self) -> str:
        results = self.store.get_latest_scores(
            self.config.profile, self.config.scan_limit
        )
        if not results:
            return "No opportunities available."

        lines = ["Top Opportunities"]
        for idx, result in enumerate(results, start=1):
            suggestion = suggest_action(result["score"], result.get("signals", {}))
            lines.append(
                f"{idx}. {result['ticker']} - {result['score']:.1f} ({suggestion.action})"
            )
        return "\n".join(lines)

    def signals_text(self, ticker: str) -> str:
        result = self.engine.score_ticker(ticker)
        if not result:
            return "No signal data available."
        suggestion = suggest_action(result.score, result.signals)
        lines = [
            f"Signals for {ticker}",
            f"Score: {result.score:.1f} | {suggestion.action} ({suggestion.confidence})",
        ]
        for name, data in result.signals.items():
            lines.append(f"- {name}: {data['score']:.1f}")
        if result.risk_tags:
            lines.append("Risk: " + ", ".join(result.risk_tags))
        return "\n".join(lines)

    def get_latest_opportunities(self, limit: int = 10) -> List[Dict[str, object]]:
        results = self.store.get_latest_scores(self.config.profile, limit)
        enriched: List[Dict[str, object]] = []
        for result in results:
            suggestion = suggest_action(result["score"], result.get("signals", {}))
            enriched.append(
                {
                    "ticker": result["ticker"],
                    "score": result["score"],
                    "quality": result.get("quality"),
                    "signals": result.get("signals", {}),
                    "suggestion": suggestion,
                }
            )
        return enriched

    def chart_bytes(self, ticker: str, range_key: str = "6m") -> bytes:
        days = RANGE_MAP.get(range_key, 126)
        history = self.store.get_price_history(ticker, days=max(days, 260))
        if history.empty:
            history = self.provider.get_price_history(ticker, days=max(days, 260))
            if not history.empty:
                self.store.upsert_price_history(ticker, history, source="yfinance")
        chart = generate_ta_chart(history, ticker, range_key=range_key)
        return chart.getvalue()

    def alerts_text(self) -> str:
        alerts = self.store.get_recent_alerts(limit=5)
        if not alerts:
            return "No recent alerts."
        lines = ["Recent Alerts"]
        for alert in alerts:
            lines.append(
                f"{alert['timestamp']} - {alert['symbol']} ({alert['alert_type']})"
            )
        return "\n".join(lines)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    config = BotConfig.from_env()
    service = BotService(config)
    service.start()


if __name__ == "__main__":
    main()
