from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd
import numpy as np
import yfinance as yf

from src.models.cache import TTLCache


@dataclass
class OptionContract:
    symbol: str
    expiry: str
    strike: float
    right: str  # 'C' or 'P'
    bid: float = 0.0
    ask: float = 0.0
    last: float = 0.0
    iv: float = 0.0
    oi: int = 0
    gamma: float = 0.0  # To be calculated if not provided
    delta: float = 0.0


@dataclass
class ChainData:
    ticker: str
    expiry: str
    contracts: List[OptionContract]
    underlying_price: float
    meta: Dict[str, Any] = field(default_factory=dict)


class DataProvider(ABC):
    @abstractmethod
    def get_current_price(self, ticker: str) -> float:
        pass

    @abstractmethod
    def get_implied_volatility(self, ticker: str) -> float:
        """Get ATM IV estimate"""
        pass

    @abstractmethod
    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        """Return DataFrame with 'Close' and 'HV' or similar"""
        pass

    @abstractmethod
    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        """Return DataFrame with 'Close' and optional 'Volume'"""
        pass

    @abstractmethod
    def get_chain_dates(self, ticker: str) -> List[str]:
        pass

    @abstractmethod
    def get_option_chain(self, ticker: str, expiry: str) -> Optional[ChainData]:
        pass


class YFinanceProvider(DataProvider):
    def __init__(self) -> None:
        self._price_cache = TTLCache(ttl_seconds=30, maxsize=512)
        self._history_cache = TTLCache(ttl_seconds=600, maxsize=256)
        self._chain_cache = TTLCache(ttl_seconds=900, maxsize=128)
        self._iv_cache = TTLCache(ttl_seconds=300, maxsize=256)

    def get_current_price(self, ticker: str) -> float:
        cache_key = f"price:{ticker}"
        cached = self._price_cache.get(cache_key)
        if cached is not None:
            return cached

        tk = yf.Ticker(ticker)
        try:
            fast_info = getattr(tk, "fast_info", {}) or {}
            price = fast_info.get("last_price")
            if price is not None:
                return self._price_cache.set(cache_key, float(price))
        except Exception:
            pass

        hist = tk.history(period="1d")
        if hist.empty:
            return self._price_cache.set(cache_key, 0.0)

        return self._price_cache.set(cache_key, float(hist["Close"].iloc[-1]))

    def get_implied_volatility(self, ticker: str) -> float:
        # YF doesn't give a direct "ATM IV" field easily without Chain.
        # We will approximate it.
        # Strategy: Fetch nearest expiry chain, average IV of ATM Call/Put.
        cache_key = f"iv:{ticker}"
        cached = self._iv_cache.get(cache_key)
        if cached is not None:
            return cached

        tk = yf.Ticker(ticker)
        try:
            exps = tk.options
            if not exps:
                return self._iv_cache.set(cache_key, 0.0)

            target_exp = exps[1] if len(exps) > 1 else exps[0]
            chain = tk.option_chain(target_exp)
            spot = self.get_current_price(ticker)
            calls = chain.calls
            puts = chain.puts

            if calls.empty or puts.empty or spot == 0:
                return self._iv_cache.set(cache_key, 0.0)

            call_idx = (calls["strike"] - spot).abs().idxmin()
            put_idx = (puts["strike"] - spot).abs().idxmin()

            call_iv = calls.loc[call_idx, "impliedVolatility"]
            put_iv = puts.loc[put_idx, "impliedVolatility"]
            ivs = [iv for iv in [call_iv, put_iv] if pd.notna(iv)]
            if not ivs:
                return self._iv_cache.set(cache_key, 0.0)

            atm_iv = float(np.mean(ivs))
            return self._iv_cache.set(cache_key, atm_iv)
        except Exception:
            return self._iv_cache.set(cache_key, 0.0)

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        cache_key = f"hv:{ticker}:{days}"
        cached = self._history_cache.get(cache_key)
        if cached is not None:
            return cached.copy()

        hist = self.get_price_history(ticker, days=days)
        if hist.empty:
            return self._history_cache.set(cache_key, pd.DataFrame())

        hist = hist.copy()
        hist["Log Ret"] = np.log(hist["Close"] / hist["Close"].shift(1))
        hist["HV"] = hist["Log Ret"].rolling(window=30).std() * np.sqrt(252)
        result = hist[["Close", "HV"]].dropna()
        return self._history_cache.set(cache_key, result)

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        cache_key = f"price_history:{ticker}:{days}"
        cached = self._history_cache.get(cache_key)
        if cached is not None:
            return cached.copy()

        tk = yf.Ticker(ticker)
        end = datetime.utcnow()
        start = end - timedelta(days=days + 5)
        hist = tk.history(start=start, end=end)
        if hist.empty:
            return self._history_cache.set(cache_key, pd.DataFrame())

        cols = ["Close"]
        if "Volume" in hist.columns:
            cols.append("Volume")
        result = hist[cols].dropna()
        return self._history_cache.set(cache_key, result)

    def get_chain_dates(self, ticker: str) -> List[str]:
        cache_key = f"chain_dates:{ticker}"
        cached = self._chain_cache.get(cache_key)
        if cached is not None:
            return list(cached)

        tk = yf.Ticker(ticker)
        dates = list(tk.options)
        self._chain_cache.set(cache_key, dates)
        return dates

    def get_option_chain(self, ticker: str, expiry: str) -> Optional[ChainData]:
        cache_key = f"chain:{ticker}:{expiry}"
        cached = self._chain_cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            tk = yf.Ticker(ticker)
            chain = tk.option_chain(expiry)
            S = self.get_current_price(ticker)

            contracts = []

            # Process Calls
            for _, row in chain.calls.iterrows():
                # Cleanup YF data
                iv = row.get("impliedVolatility", 0)
                if pd.isna(iv):
                    iv = 0
                oi = row.get("openInterest", 0)
                if pd.isna(oi):
                    oi = 0

                c = OptionContract(
                    symbol=row.get("contractSymbol", f"{ticker}C{row['strike']}"),
                    expiry=expiry,
                    strike=row["strike"],
                    right="C",
                    bid=row.get("bid", 0),
                    ask=row.get("ask", 0),
                    last=row.get("lastPrice", 0),
                    iv=iv,
                    oi=int(oi),
                )
                contracts.append(c)

            # Process Puts
            for _, row in chain.puts.iterrows():
                # Cleanup
                iv = row.get("impliedVolatility", 0)
                if pd.isna(iv):
                    iv = 0
                oi = row.get("openInterest", 0)
                if pd.isna(oi):
                    oi = 0

                p = OptionContract(
                    symbol=row.get("contractSymbol", f"{ticker}P{row['strike']}"),
                    expiry=expiry,
                    strike=row["strike"],
                    right="P",
                    bid=row.get("bid", 0),
                    ask=row.get("ask", 0),
                    last=row.get("lastPrice", 0),
                    iv=iv,
                    oi=int(oi),
                )
                contracts.append(p)

            chain_data = ChainData(
                ticker=ticker,
                expiry=expiry,
                contracts=contracts,
                underlying_price=S,
                meta={"source": "yfinance", "partial": False},
            )
            return self._chain_cache.set(cache_key, chain_data)

        except Exception as e:
            # print(f"YF Provider Error: {e}")
            return None
