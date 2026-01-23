from typing import Dict, List

import pandas as pd
import yfinance as yf


def download_daily_history(
    symbols: List[str], period: str = "2y"
) -> Dict[str, pd.DataFrame]:
    if not symbols:
        return {}

    try:
        data = yf.download(
            tickers=" ".join(symbols),
            period=period,
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            progress=False,
        )
    except Exception:
        return {}

    return _split_history(data, symbols)


def download_intraday_history(
    symbols: List[str], period: str = "10d", interval: str = "60m"
) -> Dict[str, pd.DataFrame]:
    if not symbols:
        return {}

    try:
        data = yf.download(
            tickers=" ".join(symbols),
            period=period,
            interval=interval,
            group_by="ticker",
            auto_adjust=False,
            progress=False,
        )
    except Exception:
        return {}

    return _split_history(data, symbols)


def _split_history(data: pd.DataFrame, symbols: List[str]) -> Dict[str, pd.DataFrame]:
    results: Dict[str, pd.DataFrame] = {}
    if data.empty:
        return results

    if isinstance(data.columns, pd.MultiIndex):
        for symbol in symbols:
            if symbol in data.columns.levels[0]:
                df = data[symbol].copy()
                results[symbol] = df
        return results

    if len(symbols) == 1:
        results[symbols[0]] = data.copy()
    return results
