from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class Suggestion:
    action: str
    score: float
    confidence: str
    reasons: List[str]


def suggest_action(
    score: float,
    signals: Dict[str, Dict[str, Optional[float]]],
    buy_threshold: float = 75.0,
    hold_threshold: float = 55.0,
) -> Suggestion:
    momentum = signals.get("momentum", {})
    trend = signals.get("trend", {})

    momentum_3m = None
    returns = momentum.get("returns") if isinstance(momentum, dict) else None
    if isinstance(returns, dict):
        momentum_3m = returns.get("3m")

    trend_slope = None
    if isinstance(trend, dict):
        trend_slope = trend.get("slope")

    trend_positive = trend_slope is not None and trend_slope > 0
    trend_negative = trend_slope is not None and trend_slope < 0
    momentum_positive = momentum_3m is not None and momentum_3m > 0
    momentum_negative = momentum_3m is not None and momentum_3m < 0

    reasons = [f"Score {score:.1f}"]
    if momentum_3m is not None:
        reasons.append(f"Momentum 3m {momentum_3m:.2%}")
    if trend_slope is not None:
        reasons.append(f"Trend slope {trend_slope:.4f}")

    if score >= buy_threshold and trend_positive and momentum_positive:
        return Suggestion("Buy", score, "High", reasons)

    if score < hold_threshold and trend_negative and momentum_negative:
        return Suggestion("Sell", score, "Medium", reasons)

    return Suggestion("Hold", score, "Medium", reasons)
