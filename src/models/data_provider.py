
from abc import ABC, abstractmethod
from typing import List, Tuple, Optional, Dict, Any
from dataclasses import dataclass
import datetime
import pandas as pd
import numpy as np
import yfinance as yf

@dataclass
class OptionContract:
    symbol: str
    expiry: str
    strike: float
    right: str # 'C' or 'P'
    bid: float = 0.0
    ask: float = 0.0
    last: float = 0.0
    iv: float = 0.0
    oi: int = 0
    gamma: float = 0.0 # To be calculated if not provided
    delta: float = 0.0

@dataclass
class ChainData:
    ticker: str
    expiry: str
    contracts: List[OptionContract]
    underlying_price: float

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
    def get_chain_dates(self, ticker: str) -> List[str]:
        pass

    @abstractmethod
    def get_option_chain(self, ticker: str, expiry: str) -> Optional[ChainData]:
        pass

class YFinanceProvider(DataProvider):
    def get_current_price(self, ticker: str) -> float:
        tk = yf.Ticker(ticker)
        try:
            # Try fast access
            price = tk.fast_info['last_price']
            if price is not None: return price
        except:
            pass
        # Fallback
        hist = tk.history(period='1d')
        if hist.empty: return 0.0
        return hist['Close'].iloc[-1]

    def get_implied_volatility(self, ticker: str) -> float:
        # YF doesn't give a direct "ATM IV" field easily without Chain.
        # We will approximate it. 
        # Strategy: Fetch nearest expiry chain, average IV of ATM Call/Put.
        tk = yf.Ticker(ticker)
        try:
            exps = tk.options
            if not exps: return 0.0
            
            # Use nearest monthly? No nearest is fine.
            # But avoid today if 0dte?
            target_exp = exps[1] if len(exps) > 1 else exps[0]
            
            chain = tk.option_chain(target_exp)
            S = self.get_current_price(ticker)
            
            # Find ATM Call
            calls = chain.calls
            if calls.empty: return 0.0
            
            # Find closest strike
            idx = (calls['strike'] - S).abs().idxmin()
            atm_iv = calls.loc[idx, 'impliedVolatility']
            
            return atm_iv
        except Exception:
            return 0.0

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        tk = yf.Ticker(ticker)
        hist = tk.history(period="1y")
        if hist.empty: return pd.DataFrame()
        
        # Calc HV
        hist['Log Ret'] = np.log(hist['Close'] / hist['Close'].shift(1))
        hist['HV'] = hist['Log Ret'].rolling(window=30).std() * np.sqrt(252)
        
        return hist[['Close', 'HV']].dropna()

    def get_chain_dates(self, ticker: str) -> List[str]:
        tk = yf.Ticker(ticker)
        return list(tk.options)

    def get_option_chain(self, ticker: str, expiry: str) -> Optional[ChainData]:
        try:
            tk = yf.Ticker(ticker)
            chain = tk.option_chain(expiry)
            S = self.get_current_price(ticker)
            
            contracts = []
            
            # Process Calls
            for _, row in chain.calls.iterrows():
                # Cleanup YF data
                iv = row.get('impliedVolatility', 0)
                if pd.isna(iv): iv = 0
                oi = row.get('openInterest', 0)
                if pd.isna(oi): oi = 0
                
                c = OptionContract(
                    symbol=row.get('contractSymbol', f"{ticker}C{row['strike']}"),
                    expiry=expiry,
                    strike=row['strike'],
                    right='C',
                    bid=row.get('bid', 0),
                    ask=row.get('ask', 0),
                    last=row.get('lastPrice', 0),
                    iv=iv,
                    oi=int(oi),
                )
                contracts.append(c)
                
            # Process Puts
            for _, row in chain.puts.iterrows():
                # Cleanup
                iv = row.get('impliedVolatility', 0)
                if pd.isna(iv): iv = 0
                oi = row.get('openInterest', 0)
                if pd.isna(oi): oi = 0

                p = OptionContract(
                    symbol=row.get('contractSymbol', f"{ticker}P{row['strike']}"),
                    expiry=expiry,
                    strike=row['strike'],
                    right='P',
                    bid=row.get('bid', 0),
                    ask=row.get('ask', 0),
                    last=row.get('lastPrice', 0),
                    iv=iv,
                    oi=int(oi),
                )
                contracts.append(p)
                
            return ChainData(ticker, expiry, contracts, S)
            
        except Exception as e:
            # print(f"YF Provider Error: {e}")
            return None
