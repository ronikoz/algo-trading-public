from typing import Dict, Optional

import numpy as np
import pandas as pd


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def normalize_score(value: float, low: float, high: float) -> float:
    if high == low:
        return 50.0
    scaled = (value - low) / (high - low) * 100.0
    return _clamp(scaled)


def compute_momentum(price_history: pd.DataFrame) -> Dict[str, Optional[float]]:
    closes = price_history["Close"]
    last = closes.iloc[-1]
    periods = {"1m": 21, "3m": 63, "6m": 126}
    returns = {}
    scores = []

    for label, days in periods.items():
        if len(closes) <= days:
            returns[label] = None
            continue
        ret = (last / closes.iloc[-days - 1]) - 1
        returns[label] = float(ret)
        scores.append(normalize_score(ret, -0.2, 0.2))

    score = float(np.mean(scores)) if scores else 50.0
    return {"score": score, "returns": returns}


def compute_trend(price_history: pd.DataFrame) -> Dict[str, Optional[float]]:
    closes = price_history["Close"]
    score = 50.0

    ma20 = closes.rolling(20).mean().iloc[-1] if len(closes) >= 20 else None
    ma50 = closes.rolling(50).mean().iloc[-1] if len(closes) >= 50 else None
    ma200 = closes.rolling(200).mean().iloc[-1] if len(closes) >= 200 else None

    if ma20 is not None and closes.iloc[-1] > ma20:
        score += 10
    if ma20 is not None and ma50 is not None and ma20 > ma50:
        score += 10
    if ma50 is not None and ma200 is not None and ma50 > ma200:
        score += 10

    slope = None
    if len(closes) >= 60:
        slope = closes.rolling(50).mean().diff().iloc[-1]
        if slope is not None and slope > 0:
            score += 10
        elif slope is not None and slope < 0:
            score -= 10

    return {
        "score": _clamp(score),
        "ma20": float(ma20) if ma20 else None,
        "ma50": float(ma50) if ma50 else None,
        "ma200": float(ma200) if ma200 else None,
        "slope": float(slope) if slope is not None else None,
    }


def compute_rsi(closes: pd.Series, period: int = 14) -> Optional[float]:
    if len(closes) < period + 1:
        return None
    delta = closes.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.rolling(period).mean().iloc[-1]
    avg_loss = losses.rolling(period).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100 - (100 / (1 + rs)))


def compute_mean_reversion(price_history: pd.DataFrame) -> Dict[str, Optional[float]]:
    closes = price_history["Close"]
    rsi = compute_rsi(closes)
    zscore = None
    score = 50.0

    if len(closes) >= 20:
        window = closes.tail(20)
        zscore = (
            float((window.iloc[-1] - window.mean()) / window.std())
            if window.std() > 0
            else 0.0
        )

    if rsi is not None:
        if rsi < 30:
            score += 25
        elif rsi > 70:
            score -= 20

    if zscore is not None:
        if zscore < -1.5:
            score += 20
        elif zscore > 1.5:
            score -= 15

    return {
        "score": _clamp(score),
        "rsi": rsi,
        "zscore": zscore,
    }


def compute_volatility_premium(iv_rank: Optional[float]) -> Dict[str, Optional[float]]:
    if iv_rank is None:
        return {"score": 50.0, "iv_rank": None}
    return {"score": _clamp(iv_rank), "iv_rank": iv_rank}


def compute_liquidity(price_history: pd.DataFrame) -> Dict[str, Optional[float]]:
    if "Volume" not in price_history.columns:
        return {"score": 50.0, "avg_volume": None}

    avg_volume = float(price_history["Volume"].tail(20).mean())
    score = normalize_score(avg_volume, 100_000, 5_000_000)
    return {"score": score, "avg_volume": avg_volume}
