import numpy as np
import yfinance as yf
from rich.console import Console
from rich.table import Table
from datetime import datetime, timedelta
import sys




def calculate_probability_cones(ticker: str, provider=None):
    """
    Generates probability cones using DataProvider.
    """
    if provider is None:
        # Fallback to YFinance Provider if no provider passed (legacy)
        from src.models.data_provider import YFinanceProvider
        provider = YFinanceProvider()

    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    from rich.console import Group # Fixed import

    try:
        price = provider.get_current_price(ticker)
        iv = provider.get_implied_volatility(ticker)
        
        if price == 0:
            return Panel(f"[red]Could not fetch data for {ticker}[/red]")
            
        # If IV is 0 (missing), warn but proceed if possible? No, we need IV.
        if iv == 0:
             # Try default?
             iv = 0.40
             title = f"Price: ${price:.2f} | IV: [red]Missing (Using 40%)[/red]"
        else:
             title = f"Price: [bold]${price:.2f}[/bold] | IV: [bold yellow]{iv:.2%}[/bold yellow]"

    except Exception as e:
        return Panel(f"[red]Error: {e}[/red]")

    # ML Analysis
    ml_text = ""
    try:
        from src.analysis.ml_predictor import PricePredictor
        predictor = PricePredictor(ticker, provider)
        prediction = predictor.predict_trend(days_ahead=30)
        
        if prediction:
            p_price = prediction['predicted_price']
            slope = prediction['slope']
            r2 = prediction['r_squared']
            
            trend_color = "green" if slope > 0 else "red"
            trend_arrow = "↑" if slope > 0 else "↓"
            
            ml_text = (
                f"\n[bold underline]ML Trend Projection (Linear Reg)[/bold underline]\n"
                f"Predicted (30d): [bold {trend_color}]${p_price:.2f}[/bold {trend_color}] ({trend_arrow})\n"
                f"Trend Strength (R²): {r2:.2f}\n"
            )
    except Exception as e:
        ml_text = f"\n[dim]ML Prediction Failed: {e}[/dim]\n"

    # Periods to project: 7 days (Weekly), 30 days (Monthly), 60 days (Quarterly-ish)
    periods = [7, 30, 60]
    
    # Table Setup
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Period", style="cyan", justify="right")
    table.add_column("1σ (68%)", justify="center")
    table.add_column("2σ (95%)", justify="center")
    table.add_column("3σ (99.7%)", justify="center")

    target_ranges = {}

    for days in periods:
        # Formula: Range = Price * IV * sqrt(days / 365)
        time_factor = np.sqrt(days / 365.0)
        
        # FIX: Ensure min sigma move to prevent stop == limit
        min_move = price * 0.005 # at least 0.5% move
        sigma_move = max(price * iv * time_factor, min_move)

        # Calculate Sigma Levels
        # 1 Sigma
        s1_low = price - sigma_move
        s1_high = price + sigma_move
        
        # 2 Sigma
        s2_low = price - (2 * sigma_move)
        s2_high = price + (2 * sigma_move)
        
        # 3 Sigma
        s3_low = price - (3 * sigma_move)
        s3_high = price + (3 * sigma_move)

        # Store 30-day targets for the summary
        if days == 30:
            target_ranges['profit'] = s1_high
            target_ranges['stop'] = s1_low

        table.add_row(
            f"{days} Days",
            f"${s1_low:.2f} - ${s1_high:.2f}",
            f"[yellow]${s2_low:.2f} - ${s2_high:.2f}[/yellow]",
            f"[red]${s3_low:.2f} - ${s3_high:.2f}[/red]"
        )

    # Summary Text
    summary_text = (
        f"\n[bold underline]Trading Targets (30 Days)[/bold underline]\n"
        f"🎯 [green]Profit Target (1σ High): ${target_ranges.get('profit', 0):.2f}[/green]\n"
        f"🛑 [red]Stop Loss (1σ Low):     ${target_ranges.get('stop', 0):.2f}[/red]\n"
        f"{ml_text}" 
        f"\n[dim]Note: Cones assume log-normal distribution. Market events can exceed 3σ.[/dim]"
    )
    
    panel = Panel(
        Group(
             title,
             table, 
             summary_text
        ),
        title=f"[bold cyan]{ticker.upper()}[/bold cyan] Probability Cones",
        border_style="cyan"
    )
    
    return panel

if __name__ == "__main__":
    if len(sys.argv) > 1:
        layout = calculate_probability_cones(sys.argv[1])
        if layout:
            console.print(layout)
    else:
        print("Usage: python3 src/analysis/probability_cones.py <TICKER>")
