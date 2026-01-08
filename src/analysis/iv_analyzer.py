import numpy as np
import yfinance as yf
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from datetime import datetime, timedelta
import sys

console = Console()

def get_iv_rank_and_skew(ticker: str, provider=None):
    """
    Analyzes IV Rank and Skew using DataProvider.
    """
    if provider is None:
        from src.models.data_provider import YFinanceProvider
        provider = YFinanceProvider()
        
    try:
        # 1. IV Rank (using Historical Volatility Proxy from provider)
        # Note: Provider.get_historical_volatility returns a DataFrame with 'HV'
        hist_data = provider.get_historical_volatility(ticker)
        
        iv_rank = 0
        iv_percentile_text = "N/A"
        current_iv = provider.get_implied_volatility(ticker)
        
        hv_min_str = "??"
        hv_max_str = "??"

        if not hist_data.empty and 'HV' in hist_data.columns:
            hv_min = hist_data['HV'].min()
            hv_max = hist_data['HV'].max()
            current_hv = hist_data['HV'].iloc[-1]
            
            # If current_iv is 0 (missing), we might use current_hv?
            if current_iv == 0: current_iv = current_hv
            
            # Rank Calculation
            if hv_max > hv_min:
                iv_rank = ((current_iv - hv_min) / (hv_max - hv_min)) * 100
            
            if iv_rank < 20: iv_percentile_text = "[green]Cheap (Buy Vol)[/green]"
            elif iv_rank > 80: iv_percentile_text = "[red]Expensive (Sell Vol)[/red]"
            else: iv_percentile_text = "Normal"
            
            hv_min_str = f"{hv_min:.2%}"
            hv_max_str = f"{hv_max:.2%}"

        # 2. Skew Analysis
        skew_text = "Skew Data Unavailable"
        
        chain_dates = provider.get_chain_dates(ticker)
        if chain_dates:
            target_date = datetime.now() + timedelta(days=30)
            
            # Helper to find closest expiry date
            def parse_date(d):
                for fmt in ["%Y-%m-%d", "%Y%m%d"]:
                    try: return datetime.strptime(d, fmt)
                    except: continue
                return datetime.max
            
            closest_expiry = min(chain_dates, key=lambda x: abs((parse_date(x) - target_date).days))
            
            # Get Chain
            chain = provider.get_option_chain(ticker, closest_expiry)
            if chain and chain.contracts:
                calls = [c for c in chain.contracts if c.right == 'C']
                puts = [c for c in chain.contracts if c.right == 'P']
                S = chain.underlying_price
                
                # Helper to find IV at strike
                def get_iv_at_strike(contracts, target_k):
                    if not contracts: return 0
                    c = min(contracts, key=lambda x: abs(x.strike - target_k))
                    return c.iv

                c_iv = get_iv_at_strike(calls, S * 1.05) # 5% OTM Call (approx 25 delta upside?)
                p_iv = get_iv_at_strike(puts, S * 0.95)  # 5% OTM Put
                
                if c_iv > 0 and p_iv > 0:
                     skew = p_iv - c_iv 
                     if skew > 0.02: skew_msg = "Bearish (Puts > Calls)"
                     elif skew < -0.02: skew_msg = "Bullish (Calls > Puts)"
                     else: skew_msg = "Neutral"
                     
                     skew_text = (
                         f"Put IV (Bear): {p_iv:.2%}\n"
                         f"Call IV (Bull): {c_iv:.2%}\n"
                         f"Signal: [bold]{skew_msg}[/bold]"
                     )
        
        # Build Panel
        from rich.console import Group
        
        stats_table = Table(box=None, show_header=False, padding=(0,2))
        stats_table.add_row("Current Price", f"${provider.get_current_price(ticker):.2f}")
        stats_table.add_row("Current IV", f"{current_iv:.2%}")
        stats_table.add_row("1y HV High/Low", f"{hv_max_str} / {hv_min_str}")
        stats_table.add_row("IV Rank (Proxy)", f"{iv_rank:.1f} ({iv_percentile_text})")
        stats_table.add_row("Sensitivity", "Comparing Current IV to 1y Historical Volatility")

        skew_panel = Panel(skew_text, title="Skew Analysis (OTM)", border_style="dim")
        
        main_panel = Panel(
            Group(
                stats_table,
                skew_panel
            ),
            title=f"[bold magenta]{ticker.upper()} Sentiment[/bold magenta]",
            border_style="magenta"
        )
        
        return main_panel

    except Exception as e:
        return Panel(f"[red]Error in Sentiment Analysis: {e}[/red]")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        panel = get_iv_rank_and_skew(sys.argv[1])
        if panel: console.print(panel)
    else:
        print("Usage: python3 src/analysis/iv_analyzer.py <TICKER>")
