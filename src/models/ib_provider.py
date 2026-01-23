from datetime import datetime, timedelta
from typing import List, Optional

import numpy as np
import pandas as pd

from .data_provider import ChainData, DataProvider, OptionContract
from .ib_client import IBClient


class IBKRProvider(DataProvider):
    def __init__(self, ib_client: IBClient):
        self.ib_client = ib_client

    def get_current_price(self, ticker: str) -> float:
        price, _ = self.ib_client.get_stock_data(ticker)
        return price if price else 0.0

    def get_implied_volatility(self, ticker: str) -> float:
        _, iv = self.ib_client.get_stock_data(ticker)
        return iv if iv else 0.0

    def get_historical_volatility(self, ticker: str, days: int = 252) -> pd.DataFrame:
        # IBKR Historic Data is complex. For now, fallback to YFinance proxy
        # as done in iv_analyzer.py originally. Or implement reqHistoricalData.
        # To avoid breaking existing logic which used YFinance for this part anyway,
        # we can use YFinance for history even in IBKR mode, OR implement IBKR history.
        # Let's keep it simple: Use the original iv_analyzer logic?
        # No, Provider must provide it.
        # Let's use YFinance for HV inside here for now as IBKR fallback is tricky.
        import yfinance as yf

        tk = yf.Ticker(ticker)
        end = datetime.utcnow()
        start = end - timedelta(days=days + 5)
        hist = tk.history(start=start, end=end)
        if hist.empty:
            return pd.DataFrame()

        hist["Log Ret"] = np.log(hist["Close"] / hist["Close"].shift(1))
        hist["HV"] = hist["Log Ret"].rolling(window=30).std() * np.sqrt(252)
        return hist[["Close", "HV"]].dropna()

    def get_price_history(self, ticker: str, days: int = 252) -> pd.DataFrame:
        import yfinance as yf

        tk = yf.Ticker(ticker)
        end = datetime.utcnow()
        start = end - timedelta(days=days + 5)
        hist = tk.history(start=start, end=end)
        if hist.empty:
            return pd.DataFrame()

        cols = ["Close"]
        if "Volume" in hist.columns:
            cols.append("Volume")
        return hist[cols].dropna()

    def get_chain_dates(self, ticker: str) -> List[str]:
        # IBKR get_options_chain returns details object which has expirations
        chain, _ = self.ib_client.get_options_chain(ticker)
        if chain:
            return sorted(list(chain.expirations))
        return []

    def get_option_chain(self, ticker: str, expiry: str) -> Optional[ChainData]:
        # This is the heavy part.
        # Integrating logic from GreeksAnalyzer.
        # For 'get_option_chain', we probably don't want to fetch ALL data immediately
        # if it takes 30s.
        # However, DataProvider contract implies we do.
        # We will implement a "Smart" version that might only fetch near-the-money
        # like we did in GEX analysis, OR we accept it's slow.

        # NOTE: GEX analysis did manual fetching.
        # We will reuse that logic or adapt.

        # For simplicity in this Refactor Step, we return None and let
        # the Analyzers handle IBKR specifically? No, that defeats abstraction.

        # Okay, let's implement the subset fetching here.

        print(f"IBKR: Fetching chain for {expiry} (this may take time)...")
        from ib_insync import Option

        chain_details, _ = self.ib_client.get_options_chain(ticker)
        if not chain_details:
            return None

        S = self.get_current_price(ticker)
        strikes = [k for k in chain_details.strikes if S * 0.80 <= k <= S * 1.20]

        # Limit strictly to save time for MVP
        strikes.sort()
        closest = min(range(len(strikes)), key=lambda i: abs(strikes[i] - S))
        s_idx_start = max(0, closest - 8)
        s_idx_end = min(len(strikes), closest + 9)
        strikes = strikes[s_idx_start:s_idx_end]

        contracts = []
        ib_contracts = []
        for K in strikes:
            ib_contracts.append(Option(ticker, expiry, K, "C", "SMART"))
            ib_contracts.append(Option(ticker, expiry, K, "P", "SMART"))

        self.ib_client.ib.qualifyContracts(*ib_contracts)

        # Request Snapshot
        # Use snapshot=False + cancel trick for Delayed Data safety
        tickers = [
            self.ib_client.ib.reqMktData(c, "101,106", False, False)
            for c in ib_contracts
        ]
        self.ib_client.ib.sleep(2.5)
        for t in tickers:
            self.ib_client.ib.cancelMktData(t.contract)

        res_contracts = []
        for t in tickers:
            right = t.contract.right
            iv = 0.0
            if (
                hasattr(t, "modelOptionImpliedVolatility")
                and t.modelOptionImpliedVolatility
            ):
                iv = t.modelOptionImpliedVolatility

            oi = 0
            if right == "C" and t.callOpenInterest:
                oi = t.callOpenInterest
            elif right == "P" and t.putOpenInterest:
                oi = t.putOpenInterest

            c = OptionContract(
                symbol=t.contract.localSymbol,
                expiry=expiry,
                strike=t.contract.strike,
                right=right,
                bid=t.bid if t.bid else 0,
                ask=t.ask if t.ask else 0,
                last=t.close if t.close else 0,
                iv=float(iv),
                oi=int(oi if oi else 0),
            )
            res_contracts.append(c)

        return ChainData(
            ticker=ticker,
            expiry=expiry,
            contracts=res_contracts,
            underlying_price=S,
            meta={"source": "ibkr", "partial": True},
        )
