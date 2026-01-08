import numpy as np
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from scipy.stats import norm
from datetime import datetime, timedelta
console = Console()

class GreeksAnalyzer:
    def __init__(self, ticker):
        self.ticker = ticker
        self.risk_free_rate = 0.045 # Approx current rate

    def _black_scholes_gamma(self, S, K, T, r, sigma):
        """Estimate Gamma if IBKR data is missing"""
        if T <= 0 or sigma <= 0: return 0
        d1 = (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
        gamma = norm.pdf(d1) / (S * sigma * np.sqrt(T))
        return gamma


    def analyze_gex(self, provider=None):
        """
        Calculates Total Net Gamma Exposure (GEX) using DataProvider.
        """
        if provider is None:
            # Fallback to YFinance Provider if no provider passed (legacy)
            from src.models.data_provider import YFinanceProvider
            provider = YFinanceProvider()

        try:
            with console.status(f"[bold green]Fetching Option Chain for {self.ticker} (GEX Calc)...[/bold green]"):
                
                # Get Chain Dates
                dates = provider.get_chain_dates(self.ticker)
                if not dates:
                    return Panel(f"[red]No options found for {self.ticker}[/red]")
                
                # Target Closest Expiry
                # Use simple parsing
                target_date = datetime.now() + timedelta(days=30)
                def parse_date(d):
                    for fmt in ["%Y-%m-%d", "%Y%m%d"]:
                        try: return datetime.strptime(d, fmt)
                        except: continue
                    return datetime.max
                    
                expiry = min(dates, key=lambda x: abs((parse_date(x) - target_date).days))
                
                # Get Full Chain
                chain = provider.get_option_chain(self.ticker, expiry)
                if not chain:
                    return Panel("[red]Could not fetch option chain.[/red]")
                
                S = chain.underlying_price
                if S == 0:
                     # Try fallback price fetch
                     S = provider.get_current_price(self.ticker)
                
                total_gex = 0
                total_oi_calls = 0
                total_oi_puts = 0
                
                for contract in chain.contracts:
                     # Calculate Time to Expiry
                     try:
                         exp_date = parse_date(contract.expiry)
                         T_days = (exp_date - datetime.now()).days
                         T = max(T_days, 1) / 365.0
                     except:
                         T = 30/365.0
                         
                     # Gamma Calc
                     iv = contract.iv
                     if iv <= 0: iv = 0.001 # prevent div by zero
                     
                     gamma = self._black_scholes_gamma(S, contract.strike, T, self.risk_free_rate, iv)
                     
                     contribution = contract.oi * gamma * S * 100
                     
                     if contract.right == 'C':
                         total_oi_calls += contract.oi
                         total_gex += contribution
                     else:
                         total_oi_puts += contract.oi
                         total_gex -= contribution
                         
                # Interpretation
                regime = "High Volatility (Acc.)" if total_gex < 0 else "Low Volatility (Stubborn)"
                color = "red" if total_gex < 0 else "green"
                
                panel = Panel(
                     f"Net Gamma Exposure: [bold {color}]${total_gex/1_000_000:.2f}M[/bold {color}]\n"
                     f"Regime: [bold]{regime}[/bold]\n"
                     f"Call OI: {total_oi_calls} | Put OI: {total_oi_puts}",
                     title=f"GEX Tracker (Expiry {expiry})",
                     border_style=color
                )
                return panel

        except Exception as e:
            console.print(f"[red]GEX Analysis Error: {e}[/red]")
            return None
