from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from src.analysis.iv_analyzer import compute_iv_rank_and_skew
from src.analysis.opportunity_profiles import DEFAULT_PROFILE, PROFILES
from src.analysis.signals import (
    compute_liquidity,
    compute_mean_reversion,
    compute_momentum,
    compute_trend,
    compute_volatility_premium,
)
from src.models.data_provider import DataProvider


@dataclass
class OpportunityResult:
    ticker: str
    score: float
    profile: str
    signals: Dict[str, Dict[str, Optional[float]]]
    quality: str
    risk_tags: List[str]
    explanations: List[str]


class OpportunityEngine:
    def __init__(self, provider: DataProvider, profile: str = DEFAULT_PROFILE):
        self.provider = provider
        self.profile = profile if profile in PROFILES else DEFAULT_PROFILE
        self.weights = PROFILES[self.profile]["weights"]
        self.settings = PROFILES[self.profile]["settings"]

    def score_ticker(self, ticker: str) -> Optional[OpportunityResult]:
        results = self.scan_universe([ticker], limit=1, iv_top_n=1)
        return results[0] if results else None

    def scan_universe(
        self, tickers: Iterable[str], limit: int = 10, iv_top_n: int = 10
    ) -> List[OpportunityResult]:
        base_results = []
        for ticker in tickers:
            if not ticker:
                continue
            symbol = ticker.strip().upper()
            try:
                history = self.provider.get_price_history(symbol, days=260)
            except Exception:
                continue
            if history.empty or len(history) < self.settings["min_history_days"]:
                continue

            signals = self._build_base_signals(history)
            signals["volatility"] = compute_volatility_premium(None)
            base_score, explanations = self._compute_weighted_score(signals)
            base_results.append(
                {
                    "ticker": symbol,
                    "signals": signals,
                    "score": base_score,
                    "explanations": explanations,
                }
            )

        base_results.sort(key=lambda x: x["score"], reverse=True)
        top_symbols = {item["ticker"] for item in base_results[:iv_top_n]}

        results: List[OpportunityResult] = []
        for base in base_results:
            symbol = base["ticker"]
            signals = base["signals"]
            iv_result = None
            iv_rank = None

            if symbol in top_symbols:
                try:
                    iv_result = compute_iv_rank_and_skew(
                        symbol, self.provider, include_skew=False
                    )
                except Exception:
                    iv_result = None
                iv_rank = (
                    iv_result.data.get("iv_rank")
                    if iv_result and iv_result.ok
                    else None
                )
                signals["volatility"] = compute_volatility_premium(iv_rank)

            weighted_score, explanations = self._compute_weighted_score(signals)
            quality = self._quality_from_iv(iv_result)
            risk_tags = self._risk_tags(signals, iv_rank, iv_result)

            results.append(
                OpportunityResult(
                    ticker=symbol,
                    score=float(weighted_score),
                    profile=self.profile,
                    signals=signals,
                    quality=quality,
                    risk_tags=risk_tags,
                    explanations=explanations,
                )
            )

        results.sort(key=lambda x: x.score, reverse=True)
        if limit <= 0:
            return results
        return results[:limit]

    def _build_base_signals(self, history) -> Dict[str, Dict[str, Optional[float]]]:
        return {
            "momentum": compute_momentum(history),
            "trend": compute_trend(history),
            "mean_reversion": compute_mean_reversion(history),
            "liquidity": compute_liquidity(history),
        }

    def _compute_weighted_score(
        self, signals: Dict[str, Dict[str, Optional[float]]]
    ) -> Tuple[float, List[str]]:
        weights = {
            key: weight for key, weight in self.weights.items() if signals.get(key)
        }
        if not weights:
            return 0.0, []

        total_weight = sum(weights.values())
        weighted_score = 0.0
        contributions = []

        for key, weight in weights.items():
            score = signals[key]["score"]
            weighted = score * (weight / total_weight)
            weighted_score += weighted
            contributions.append((key, weighted, score))

        contributions.sort(key=lambda x: x[1], reverse=True)
        explanations = [f"{k}: {s:.1f}" for k, _, s in contributions[:3]]
        return weighted_score, explanations

    def _quality_from_iv(self, iv_result) -> str:
        if iv_result is None:
            return "medium"
        if not iv_result.ok:
            return "low"
        if iv_result.quality == "medium":
            return "medium"
        return "high"

    def _risk_tags(
        self,
        signals: Dict[str, Dict[str, Optional[float]]],
        iv_rank: Optional[float],
        iv_result,
    ) -> List[str]:
        risk_tags = []
        avg_volume = signals["liquidity"].get("avg_volume")
        if avg_volume is not None and avg_volume < self.settings["min_avg_volume"]:
            risk_tags.append("low_liquidity")
        if not iv_result or not iv_result.ok:
            risk_tags.append("iv_unavailable")
        if iv_rank is not None and iv_rank > 85:
            risk_tags.append("high_iv")
        if iv_rank is not None and iv_rank < 15:
            risk_tags.append("low_iv")
        return risk_tags


def load_universe_from_file(path: str) -> List[str]:
    file_path = Path(path)
    if not file_path.exists():
        return []

    lines = [line.strip() for line in file_path.read_text().splitlines()]
    return [line for line in lines if line and not line.startswith("#")]
