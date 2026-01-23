import ccxt
import numpy as np
import pandas as pd
from typing import List, Optional

from src.models.cache import TTLCache
from src.models.data_provider import ChainData, DataProvider


class CCXTProvider(DataProvider):
    def __init__(self, exchange_id="binance"):
        self.exchange_id = exchange_id
        self._price_cache = TTLCache(ttl_seconds=30, maxsize=256)
        self._history_cache = TTLCache(ttl_seconds=600, maxsize=128)
        try:
            exchange_class = getattr(ccxt, exchange_id)
            self.exchange = exchange_class()
        except AttributeError:
            # Fallback
            self.exchange = ccxt.binance()

    def get_current_price(self, ticker: str) -> float:
        """
        Fetches the current price for a crypto pair (e.g., BTC/USDT).
        """
        cache_key = f"price:{ticker}"
        cached = self._price_cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            if "/" not in ticker:
                ticker = f"{ticker}/USDT"

            ticker = self._normalize_symbol(ticker)
            ticker_data = self.exchange.fetch_ticker(ticker)
            price = float(ticker_data.get("last") or 0.0)
            return self._price_cache.set(cache_key, price)
        except Exception:
            return self._price_cache.set(cache_key, 0.0)

    def get_implied_volatility(self, ticker: str) -> float:
        """
        Returns 0 or simple HV proxy since spot exchanges don't provide IV.
        Future: Integrate Deribit for real IV.
        For now: Return 30-day Historical Volatility as IV proxy.
        """
        try:
            hist = self.get_historical_volatility(ticker, days=30)
            if not hist.empty and "HV" in hist.columns:
                # Return the latest annualized HV as proxy
                return hist["HV"].iloc[-1]
            return 0.0
        except:
            return 0.0

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        """
        Fetches OHLCV and calculates Historical Volatility.
        """
        cache_key = f"hv:{ticker}:{days}"
        cached = self._history_cache.get(cache_key)
        if cached is not None:
            return cached.copy()

        try:
            if "/" not in ticker:
                ticker = f"{ticker}/USDT"

            ticker = self._normalize_symbol(ticker)
            ohlcv = self.exchange.fetch_ohlcv(ticker, timeframe="1d", limit=days + 30)

            df = pd.DataFrame(
                ohlcv,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            df.set_index("timestamp", inplace=True)

            df["Log Ret"] = np.log(df["close"] / df["close"].shift(1))
            df["HV"] = df["Log Ret"].rolling(window=30).std() * np.sqrt(365)

            df.rename(columns={"close": "Close", "volume": "Volume"}, inplace=True)
            result = df[["Close", "HV", "Volume"]].dropna()
            return self._history_cache.set(cache_key, result)

        except Exception:
            return self._history_cache.set(cache_key, pd.DataFrame())

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        cache_key = f"price_history:{ticker}:{days}"
        cached = self._history_cache.get(cache_key)
        if cached is not None:
            return cached.copy()

        try:
            if "/" not in ticker:
                ticker = f"{ticker}/USDT"

            ticker = self._normalize_symbol(ticker)
            ohlcv = self.exchange.fetch_ohlcv(ticker, timeframe="1d", limit=days + 30)
            df = pd.DataFrame(
                ohlcv,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            df.set_index("timestamp", inplace=True)
            df.rename(columns={"close": "Close", "volume": "Volume"}, inplace=True)
            result = df[["Close", "Volume"]].dropna()
            return self._history_cache.set(cache_key, result)
        except Exception:
            return self._history_cache.set(cache_key, pd.DataFrame())

    def get_chain_dates(self, ticker: str) -> List[str]:
        # Spot exchanges have no chain dates
        return []

    def get_option_chain(self, ticker: str, expiry: str) -> Optional[ChainData]:
        # Spot exchanges have no option chains
        return None

    def _normalize_symbol(self, ticker: str) -> str:
        """Ensures ticker format matches exchange expectations."""
        # CCXT usually expects "BTC/USDT"
        return ticker.upper()
