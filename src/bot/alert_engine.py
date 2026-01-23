from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List


class AlertEngine:
    def __init__(
        self,
        store,
        score_threshold: float = 75,
        score_delta: float = 10,
        dedupe_hours: int = 6,
    ) -> None:
        self.store = store
        self.score_threshold = score_threshold
        self.score_delta = score_delta
        self.dedupe_window = timedelta(hours=dedupe_hours)

    def evaluate(
        self, results: Iterable[Dict[str, Any]], profile: str
    ) -> List[Dict[str, Any]]:
        alerts: List[Dict[str, Any]] = []
        for result in results:
            symbol = result["ticker"]
            current_score = result["score"]
            previous = self.store.get_latest_score(symbol, profile)
            previous_score = previous["score"] if previous else None

            signals = result.get("signals", {})
            previous_signals = previous.get("signals", {}) if previous else {}

            if current_score >= self.score_threshold:
                if self._can_alert(symbol, "score_threshold"):
                    alerts.append(
                        self._build_alert(
                            symbol,
                            "score_threshold",
                            result,
                            {
                                "message": "Score crossed threshold",
                                "score": current_score,
                            },
                        )
                    )

            if previous_score is not None:
                delta = current_score - previous_score
                if delta >= self.score_delta and self._can_alert(symbol, "score_delta"):
                    alerts.append(
                        self._build_alert(
                            symbol,
                            "score_delta",
                            result,
                            {
                                "message": "Score jumped",
                                "score": current_score,
                                "delta": delta,
                            },
                        )
                    )

            if self._signal_flip(previous_signals, signals) and self._can_alert(
                symbol, "signal_flip"
            ):
                alerts.append(
                    self._build_alert(
                        symbol,
                        "signal_flip",
                        result,
                        {"message": "Trend or momentum flipped positive"},
                    )
                )

        return alerts

    def _signal_flip(self, previous: Dict[str, Any], current: Dict[str, Any]) -> bool:
        prev_momentum = self._get_momentum(previous)
        curr_momentum = self._get_momentum(current)
        prev_trend = self._get_trend_slope(previous)
        curr_trend = self._get_trend_slope(current)

        momentum_flip = prev_momentum is not None and curr_momentum is not None
        trend_flip = prev_trend is not None and curr_trend is not None

        momentum_signal = momentum_flip and prev_momentum < 0 < curr_momentum
        trend_signal = trend_flip and prev_trend < 0 < curr_trend
        return momentum_signal or trend_signal

    def _get_momentum(self, signals: Dict[str, Any]) -> Any:
        momentum = signals.get("momentum", {})
        returns = momentum.get("returns", {}) if isinstance(momentum, dict) else {}
        return returns.get("3m")

    def _get_trend_slope(self, signals: Dict[str, Any]) -> Any:
        trend = signals.get("trend", {})
        if isinstance(trend, dict):
            return trend.get("slope")
        return None

    def _build_alert(
        self,
        symbol: str,
        alert_type: str,
        result: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "symbol": symbol,
            "alert_type": alert_type,
            "timestamp": datetime.utcnow().isoformat(),
            "payload": payload,
            "score": result["score"],
            "signals": result.get("signals", {}),
            "risk_tags": result.get("risk_tags", []),
            "explanations": result.get("explanations", []),
            "quality": result.get("quality", "unknown"),
        }

    def _can_alert(self, symbol: str, alert_type: str) -> bool:
        last_alert = self.store.get_last_alert(symbol, alert_type)
        if not last_alert:
            return True

        try:
            last_time = datetime.fromisoformat(last_alert)
        except ValueError:
            return True

        return datetime.utcnow() - last_time >= self.dedupe_window
