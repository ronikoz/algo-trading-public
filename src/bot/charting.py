from io import BytesIO
from typing import Dict

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

matplotlib.use("Agg")


RANGE_MAP: Dict[str, int] = {
    "3m": 63,
    "6m": 126,
    "1y": 252,
}


def generate_ta_chart(
    history: pd.DataFrame, ticker: str, range_key: str = "6m"
) -> BytesIO:
    days = RANGE_MAP.get(range_key, 126)
    df = history.tail(days).copy()
    if df.empty:
        raise ValueError("No history available for chart.")

    df["MA20"] = df["Close"].rolling(20).mean()
    df["MA50"] = df["Close"].rolling(50).mean()
    df["MA200"] = df["Close"].rolling(200).mean()

    rolling_std = df["Close"].rolling(20).std()
    df["BB_upper"] = df["MA20"] + (rolling_std * 2)
    df["BB_lower"] = df["MA20"] - (rolling_std * 2)

    delta = df["Close"].diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.rolling(14).mean()
    avg_loss = losses.rolling(14).mean()
    rs = avg_gain / avg_loss
    df["RSI"] = 100 - (100 / (1 + rs))

    exp12 = df["Close"].ewm(span=12, adjust=False).mean()
    exp26 = df["Close"].ewm(span=26, adjust=False).mean()
    df["MACD"] = exp12 - exp26
    df["MACD_signal"] = df["MACD"].ewm(span=9, adjust=False).mean()

    fig, axes = plt.subplots(
        3, 1, figsize=(10, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1, 1]}
    )

    axes[0].plot(df.index, df["Close"], label="Close", color="#1f77b4")
    axes[0].plot(df.index, df["MA20"], label="MA20", color="#ff7f0e")
    axes[0].plot(df.index, df["MA50"], label="MA50", color="#2ca02c")
    axes[0].plot(df.index, df["MA200"], label="MA200", color="#9467bd")
    axes[0].fill_between(
        df.index,
        df["BB_lower"],
        df["BB_upper"],
        color="#c7c7c7",
        alpha=0.2,
        label="Bollinger",
    )
    axes[0].set_title(f"{ticker.upper()} Price & Moving Averages ({range_key})")
    axes[0].legend(loc="upper left", fontsize=8)

    axes[1].plot(df.index, df["MACD"], label="MACD", color="#1f77b4")
    axes[1].plot(df.index, df["MACD_signal"], label="Signal", color="#ff7f0e")
    axes[1].axhline(0, color="#999999", linewidth=0.8)
    axes[1].set_title("MACD")
    axes[1].legend(loc="upper left", fontsize=8)

    axes[2].plot(df.index, df["RSI"], label="RSI", color="#d62728")
    axes[2].axhline(70, color="#999999", linestyle="--", linewidth=0.8)
    axes[2].axhline(30, color="#999999", linestyle="--", linewidth=0.8)
    axes[2].set_title("RSI")
    axes[2].legend(loc="upper left", fontsize=8)

    fig.tight_layout()
    buffer = BytesIO()
    fig.savefig(buffer, format="png", dpi=150)
    plt.close(fig)
    buffer.seek(0)
    return buffer
