import numpy as np
import pandas as pd

from src.models.data_provider import DataProvider


class HistoryBackedProvider(DataProvider):
    def __init__(self, store, base_provider: DataProvider) -> None:
        self.store = store
        self.base_provider = base_provider

    def get_current_price(self, ticker: str) -> float:
        price = self.store.get_latest_price(ticker)
        if price is not None:
            return price
        return self.base_provider.get_current_price(ticker)

    def get_implied_volatility(self, ticker: str) -> float:
        return self.base_provider.get_implied_volatility(ticker)

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        history = self.get_price_history(ticker, days=days)
        if history.empty:
            return self.base_provider.get_historical_volatility(ticker, days=days)

        history = history.copy()
        history["Log Ret"] = np.log(history["Close"] / history["Close"].shift(1))
        history["HV"] = history["Log Ret"].rolling(window=30).std() * np.sqrt(252)
        return history[["Close", "HV"]].dropna()

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        history = self.store.get_price_history(ticker, days=days)
        if not history.empty:
            return history

        history = self.base_provider.get_price_history(ticker, days=days)
        if not history.empty:
            self.store.upsert_price_history(ticker, history, "provider")
        return history

    def get_chain_dates(self, ticker: str):
        return self.base_provider.get_chain_dates(ticker)

    def get_option_chain(self, ticker: str, expiry: str):
        return self.base_provider.get_option_chain(ticker, expiry)
