import ccxt
import pandas as pd
import numpy as np
from typing import List, Optional
from src.models.data_provider import DataProvider, ChainData

class CCXTProvider(DataProvider):
    def __init__(self, exchange_id='binance'):
        self.exchange_id = exchange_id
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
        try:
            if "/" not in ticker:
                # Basic normalization: standard crypto is often traded against USDT or USD
                ticker = f"{ticker}/USDT"
            
            ticker = self._normalize_symbol(ticker)
            ticker_data = self.exchange.fetch_ticker(ticker)
            return ticker_data['last']
        except Exception as e:
            # print(f"CCXT Error: {e}")
            return 0.0

    def get_implied_volatility(self, ticker: str) -> float:
        """
        Returns 0 or simple HV proxy since spot exchanges don't provide IV.
        Future: Integrate Deribit for real IV.
        For now: Return 30-day Historical Volatility as IV proxy.
        """
        try:
            hist = self.get_historical_volatility(ticker, days=30)
            if not hist.empty and 'HV' in hist.columns:
                 # Return the latest annualized HV as proxy
                 return hist['HV'].iloc[-1]
            return 0.0
        except:
            return 0.0

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        """
        Fetches OHLCV and calculates Historical Volatility.
        """
        try:
            if "/" not in ticker:
                ticker = f"{ticker}/USDT"
            
            ticker = self._normalize_symbol(ticker)
            
            # Fetch daily candles
            # Limit = days + buffer
            ohlcv = self.exchange.fetch_ohlcv(ticker, timeframe='1d', limit=days+30)
            
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            
            # Calc HV
            df['Log Ret'] = np.log(df['close'] / df['close'].shift(1))
            # Annualize (Crypto trades 365 days)
            df['HV'] = df['Log Ret'].rolling(window=30).std() * np.sqrt(365)
            
            # Rename for compatibility
            df.rename(columns={'close': 'Close'}, inplace=True)
            return df[['Close', 'HV']].dropna()
            
        except Exception as e:
            # print(f"CCXT Hist Error: {e}")
            return pd.DataFrame()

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
