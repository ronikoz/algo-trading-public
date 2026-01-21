import typer
import sys
import os

# Ensure src is in path for imports
sys.path.append(os.path.join(os.path.dirname(__file__), "../.."))

from src.analysis.probability_cones import calculate_probability_cones
from src.analysis.iv_analyzer import get_iv_rank_and_skew
from src.models.binomial import BinomialTreePricer
from src.analysis.greeks_flow import GreeksAnalyzer
from src.models.ib_client import get_ib_client
from rich.console import Console

app = typer.Typer(help="Algo Trading CLI - American Markets Edition")
console = Console()

@app.command()
def cones(ticker: str):
    """
    Generate Probability Cones (1σ, 2σ, 3σ) for Price Prediction.
    """
    calculate_probability_cones(ticker)

@app.command()
def sentiment(ticker: str):
    """
    Analyze Market Sentiment via IV Rank and Volatility Skew.
    """
    get_iv_rank_and_skew(ticker)

@app.command()
def gex(ticker: str):
    """
    Analyze Gamma Exposure (GEX) to predict volatility regime.
    """
    client = get_ib_client()
    if not client:
        console.print("[red]GEX requires IBKR connection.[/red]")
        return
    
    analyzer = GreeksAnalyzer(ticker)
    analyzer.analyze_gex(client)
    client.disconnect()

@app.command()
def valuation(ticker: str):
    """
    Calculate Fair Value using Binomial Model (American Options).
    """
    # Fetch data first
    from src.analysis.iv_analyzer import fetch_data  # Reuse existing fetcher or new one
    # We need IV and Price. Ideally from IBKR.
    # For MVP, logic is slightly complex to auto-pick strike/expiry.
    # We will just print "Binomial Module Loaded - Use Scan for auto-calc" for now
    # or implement a simple spot check.
    pass

@app.command()
def scan(ticker: str):
    """
    Run full analysis (Cones, Sentiment, GEX) for a ticker.
    """
    console.rule(f"[bold red]Full Scan: {ticker.upper()}[/bold red]")
    
    # 1. IBKR Connection (Shared)
    client = get_ib_client()
    
    # 2. Sentiment
    sentiment_panel = get_iv_rank_and_skew(ticker)
    if sentiment_panel: console.print(sentiment_panel)
    console.print("\n")
    
    # 3. Probability Cones
    cones_panel = calculate_probability_cones(ticker)
    if cones_panel: console.print(cones_panel)
    console.print("\n")

    # 4. Greeks Flow (Phase 2)
    if client:
        analyzer = GreeksAnalyzer(ticker)
        gex_panel = analyzer.analyze_gex(client)
        if gex_panel: console.print(gex_panel)
        client.disconnect()
    else:
        console.print("[dim]Skipping GEX (No IBKR Connection)[/dim]")

@app.command()
def dashboard(ticker: str, source: str = "auto"):
    """
    Launches the Unified Algorithmic Trading Dashboard.
    Source: 'auto' (Try IBKR -> YF), 'ibkr', 'yf'
    """
    from src.cli.dashboard import render_dashboard
    from src.models.data_provider import YFinanceProvider
    from src.models.ib_provider import IBKRProvider
    from src.models.ib_client import get_ib_client, IB
    
    provider = None
    client = None
    
    # Provider Selection Logic
    if source in ["auto", "ibkr"]:
        try:
             client = get_ib_client()
             if client and client.connected:
                 provider = IBKRProvider(client)
                 console.print("[green]Using IBKR Data Provider[/green]")
             else:
                 if source == "ibkr":
                     console.print("[red]IBKR Connection Failed. Aborting.[/red]")
                     return
        except Exception as e:
             console.print(f"[yellow]IBKR Init Error: {e}[/yellow]")
    
    if not provider:
        console.print("[yellow]Using YFinance Provider (Free Mode)[/yellow]")
        provider = YFinanceProvider()

    render_dashboard(ticker, provider)
    
    if client:
        client.disconnect()


@app.command()
def tui():
    """
    Launch the interactive Textual TUI Dashboard.
    """
    from src.tui.app import AlgoTradingApp
    app = AlgoTradingApp()
    app.run()

if __name__ == "__main__":
    app()
