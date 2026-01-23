import random

import numpy as np
from rich.console import Console

try:
    from ib_insync import IB, Option, Stock

    _IB_IMPORT_ERROR = None
except Exception as exc:
    IB = None
    Option = None
    Stock = None
    _IB_IMPORT_ERROR = exc

console = Console()


class IBClient:
    def __init__(self, host="127.0.0.1", port=7497, client_id=None):
        if IB is None:
            raise ImportError(
                "ib_insync is required for IBKR support"
            ) from _IB_IMPORT_ERROR

        self.ib = IB()
        self.host = host
        self.port = port
        self.client_id = (
            client_id if client_id is not None else random.randint(1000, 9999)
        )
        self.connected = False

    def connect(self):
        """Connects to IBKR TWS/Gateway"""
        try:
            self.ib.connect(self.host, self.port, clientId=self.client_id)
            self.connected = True
            return True
        except Exception as e:
            # console.print(f"[yellow]Could not connect to IBKR (Port {self.port})...[/yellow]")
            return False

    def disconnect(self):
        if self.connected:
            self.ib.disconnect()
            self.connected = False

    def get_stock_data(self, ticker):
        """Fetches market price and implied volatility estimate"""
        if not self.connected:
            return None, None

        try:
            stock = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(stock)

            # Request market data
            # 100=Option Volume, 101=Option Open Interest, 106=Option Implied Volatility

            # Default to Live (1)
            self.ib.reqMarketDataType(1)
            ticker_data = self.ib.reqMktData(stock, "100,101,106", False, False)
            self.ib.sleep(2)

            # If we get no data, it might represent a permission error that didn't raise Exception yet
            # but usually error 10089 comes via error handler.
            # We'll check if price is NaN.
            if np.isnan(ticker_data.marketPrice()):
                # Try switching to Delayed (3)
                # console.print("[yellow]Live data empty, trying Delayed data...[/yellow]")
                self.ib.reqMarketDataType(3)
                ticker_data = self.ib.reqMktData(stock, "100,101,106", False, False)
                self.ib.sleep(2)

            price = ticker_data.marketPrice()
            self.ib.cancelMktData(ticker_data.contract)

            # Helper to safely get IV
            iv = None
            if hasattr(ticker_data, "modelOptionImpliedVolatility"):
                iv = ticker_data.modelOptionImpliedVolatility

            # Validations
            if price is not None and np.isnan(price):
                price = None
            if iv is not None and (np.isnan(iv) or iv <= 0):
                iv = None

            return price, iv

        except Exception as e:
            # Check for common permission error (code 10089) which implies we need to fallback
            if "10089" in str(e):
                # console.print(f"[yellow]IBKR Data Permission Warning: {e}[/yellow]")
                # Retry with delayed? The error is usually async.
                # For now, if we catch it here, we return None and let main fallback to yfinance.
                pass

            # console.print(f"[red]Error fetching IBKR data for {ticker}: {e}[/red]")
            return None, None

    def get_options_chain(self, ticker):
        """
        Fetches full options chain for nearest monthly expiry.
        Returns: list of (strike, right, expiry, iv, price)
        """
        if not self.connected:
            return None, None

        try:
            stock = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(stock)

            # Get chains
            chains = self.ib.reqSecDefOptParams(
                stock.symbol, "", stock.secType, stock.conId
            )

            # Basic logic to find 'SMART' exchange chain
            chain = next(c for c in chains if c.exchange == "SMART")

            # Find closest standard monthly expiry (simple heuristic: look for 3rd Fridays or just 30-45 dte)
            # For MVP, just grab the one ~30 days out
            import datetime

            target_date = datetime.datetime.now() + datetime.timedelta(days=30)

            expirations = sorted(list(chain.expirations))
            closest_expiry = min(
                expirations,
                key=lambda x: abs(
                    (datetime.datetime.strptime(x, "%Y%m%d") - target_date).days
                ),
            )

            # Prepare contracts for that expiry
            strikes = [s for s in chain.strikes if s % 5 == 0]
            # Let's take a slice around current price if possible, but we need price first.
            # For now, requesting all strikes for that expiry might be heavy.

            return chain, closest_expiry

        except Exception as e:
            console.print(f"[red]Error fetching options chain: {e}[/red]")
            return None, None


# Singleton-ish usage helper
def is_ibkr_available() -> bool:
    return IB is not None


def get_ib_client():
    if IB is None:
        return None
    client = IBClient()
    connected = client.connect()
    return client if connected else None
