import numpy as np
from rich.panel import Panel
from scipy.stats import norm
from datetime import datetime, timedelta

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


    def _calculate_total_gex(self, S, chain):
        """Helper to total GEX at a specific price S."""
        total_gex = 0
        
        for contract in chain.contracts:
             try:
                 # Re-calc T based on contract expiry (approx constant for sim)
                 # In a real sim, T changes slightly, but we assume S change is instant
                 T = 30.0/365.0 # simplified for simulation speed or use contract.expiry logic if available
                 if contract.iv <= 0: iv = 0.001
                 else: iv = contract.iv
                 
                 gamma = self._black_scholes_gamma(S, contract.strike, T, self.risk_free_rate, iv)
                 contribution = contract.oi * gamma * S * 100
                 
                 if contract.right == 'C':
                     total_gex += contribution
                 else:
                     total_gex -= contribution
             except: continue
             
        return total_gex

    def _find_zero_gamma(self, current_price, chain):
        """Scans for Zero Gamma Level."""
        # Search range: +/- 15%
        lower = current_price * 0.85
        upper = current_price * 1.15
        
        # Coarse scan
        prices = np.linspace(lower, upper, 20)
        gex_values = [self._calculate_total_gex(p, chain) for p in prices]
        
        # Find sign change
        zero_price = None
        for i in range(len(gex_values)-1):
            if np.sign(gex_values[i]) != np.sign(gex_values[i+1]):
                # Interpolate
                y1, y2 = gex_values[i], gex_values[i+1]
                x1, x2 = prices[i], prices[i+1]
                # Linear interp where y=0
                # y - y1 = m(x - x1) -> 0 - y1 = (y2-y1)/(x2-x1) * (x - x1)
                if (y2 - y1) != 0:
                    zero_price = x1 - y1 * (x2 - x1) / (y2 - y1)
                break
                
        return zero_price

    def analyze_gex(self, provider=None):
        """
        Calculates Total Net Gamma Exposure (GEX) using DataProvider.
        """
        if provider is None:
            # Fallback to YFinance Provider if no provider passed (legacy)
            from src.models.data_provider import YFinanceProvider
            provider = YFinanceProvider()

        try:
            # Get Chain Dates
            dates = provider.get_chain_dates(self.ticker)
            if not dates:
                return Panel(f"[red]No options found for {self.ticker}[/red]")
            
            # Target Closest Expiry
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
                    S = provider.get_current_price(self.ticker)
            
            # Calc Current GEX
            total_gex = 0
            total_oi_calls = 0
            total_oi_puts = 0
            
            # We iterate manually here for OI stats, could reuse helper if we returned stats
            for contract in chain.contracts:
                    try:
                        exp_date = parse_date(contract.expiry)
                        T_days = (exp_date - datetime.now()).days
                        T = max(T_days, 1) / 365.0
                    except:
                        T = 30/365.0
                        
                    iv = contract.iv
                    if iv <= 0: iv = 0.001
                    
                    gamma = self._black_scholes_gamma(S, contract.strike, T, self.risk_free_rate, iv)
                    contribution = contract.oi * gamma * S * 100
                    
                    if contract.right == 'C':
                        total_oi_calls += contract.oi
                        total_gex += contribution
                    else:
                        total_oi_puts += contract.oi
                        total_gex -= contribution
            
            # Find Zero Gamma
            zero_level = self._find_zero_gamma(S, chain)
            zero_text = "N/A"
            if zero_level:
                dist = zero_level - S
                zero_text = f"${zero_level:.2f} ({dist:+.2f})"

            # Interpretation
            regime = "High Volatility (Acc.)" if total_gex < 0 else "Low Volatility (Stubborn)"
            color = "red" if total_gex < 0 else "green"
            
            panel = Panel(
                    f"Net Gamma: [bold {color}]${total_gex/1_000_000:.2f}M[/bold {color}]\n"
                    f"Regime:   [bold]{regime}[/bold]\n"
                    f"Flip Lvl: [bold yellow]{zero_text}[/bold yellow]\n"
                    f"Call OI:  {total_oi_calls} | Put OI: {total_oi_puts}",
                    title=f"GEX Tracker (Expiry {expiry})",
                    border_style=color
            )
            return panel

        except Exception as e:
            return Panel(f"[red]GEX Analysis Error: {e}[/red]")
