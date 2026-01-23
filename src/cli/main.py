import os
from typing import List

import typer
from rich.console import Console
from rich.table import Table

from src.analysis.greeks_flow import GreeksAnalyzer
from src.analysis.iv_analyzer import get_iv_rank_and_skew
from src.analysis.opportunity_engine import OpportunityEngine, load_universe_from_file
from src.analysis.opportunity_profiles import DEFAULT_PROFILE, PROFILES
from src.analysis.probability_cones import calculate_probability_cones
from src.models.provider_factory import get_provider_context

app = typer.Typer(help="Algo Trading CLI - Opportunity Finder")
console = Console()

DEFAULT_UNIVERSE_FILE = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "universe_default.txt")
)

FALLBACK_UNIVERSE = [
    "SPY",
    "QQQ",
    "AAPL",
    "MSFT",
    "NVDA",
    "AMZN",
    "GOOGL",
    "META",
    "JPM",
    "XOM",
]


def _resolve_universe(universe: str, universe_file: str) -> List[str]:
    if universe:
        return [item.strip().upper() for item in universe.split(",") if item.strip()]

    file_universe = load_universe_from_file(universe_file)
    if file_universe:
        return [item.upper() for item in file_universe]

    return FALLBACK_UNIVERSE


@app.command()
def cones(ticker: str, source: str = "auto"):
    """
    Generate Probability Cones (1σ, 2σ, 3σ) for Price Prediction.
    """
    context = get_provider_context(ticker, source=source)
    panel = calculate_probability_cones(ticker, context.provider)
    console.print(panel)
    if context.client:
        context.client.disconnect()


@app.command()
def sentiment(ticker: str, source: str = "auto"):
    """
    Analyze Market Sentiment via IV Rank and Volatility Skew.
    """
    context = get_provider_context(ticker, source=source)
    panel = get_iv_rank_and_skew(ticker, context.provider)
    console.print(panel)
    if context.client:
        context.client.disconnect()


@app.command()
def gex(ticker: str, source: str = "equity"):
    """
    Analyze Gamma Exposure (GEX) to predict volatility regime.
    """
    context = get_provider_context(ticker, source=source)
    analyzer = GreeksAnalyzer(ticker)
    panel = analyzer.analyze_gex(context.provider)
    console.print(panel)
    if context.client:
        context.client.disconnect()


@app.command()
def scan(ticker: str, source: str = "equity"):
    """
    Run full analysis (Cones, Sentiment, GEX) for a ticker.
    """
    console.rule(f"[bold red]Full Scan: {ticker.upper()}[/bold red]")
    context = get_provider_context(ticker, source=source)

    sentiment_panel = get_iv_rank_and_skew(ticker, context.provider)
    console.print(sentiment_panel)
    console.print("\n")

    cones_panel = calculate_probability_cones(ticker, context.provider)
    console.print(cones_panel)
    console.print("\n")

    analyzer = GreeksAnalyzer(ticker)
    gex_panel = analyzer.analyze_gex(context.provider)
    console.print(gex_panel)

    if context.client:
        context.client.disconnect()


@app.command()
def valuation(ticker: str):
    """
    Calculate Fair Value using Binomial Model (American Options).
    """
    console.print(
        f"[yellow]Binomial valuation placeholder for {ticker.upper()}. "
        "Use the modeling module directly for detailed inputs.[/yellow]"
    )


@app.command()
def opportunities(
    profile: str = DEFAULT_PROFILE,
    limit: int = 10,
    universe: str = "",
    universe_file: str = DEFAULT_UNIVERSE_FILE,
):
    """
    Scan a universe and rank opportunity candidates.
    """
    if profile not in PROFILES:
        console.print(f"[yellow]Unknown profile '{profile}', using default.[/yellow]")
        profile = DEFAULT_PROFILE

    tickers = _resolve_universe(universe, universe_file)
    context = get_provider_context("SPY", source="equity")
    engine = OpportunityEngine(context.provider, profile=profile)
    results = engine.scan_universe(tickers, limit=limit)

    if not results:
        console.print("[red]No opportunities found. Check data availability.[/red]")
        return

    table = Table(title=f"Top Opportunities ({profile})")
    table.add_column("Rank", justify="right")
    table.add_column("Ticker", justify="left")
    table.add_column("Score", justify="right")
    table.add_column("Quality", justify="left")
    table.add_column("Signals", justify="left")
    table.add_column("Risk Tags", justify="left")

    for idx, result in enumerate(results, start=1):
        table.add_row(
            str(idx),
            result.ticker,
            f"{result.score:.1f}",
            result.quality,
            ", ".join(result.explanations),
            ", ".join(result.risk_tags) if result.risk_tags else "-",
        )

    console.print(table)


@app.command()
def signals(ticker: str, profile: str = DEFAULT_PROFILE, source: str = "equity"):
    """
    Show signal breakdown for a single ticker.
    """
    context = get_provider_context(ticker, source=source)
    engine = OpportunityEngine(context.provider, profile=profile)
    result = engine.score_ticker(ticker)

    if not result:
        console.print("[red]Insufficient data to score this ticker.[/red]")
        return

    table = Table(title=f"Signal Breakdown ({ticker.upper()})")
    table.add_column("Signal")
    table.add_column("Score", justify="right")
    table.add_column("Detail")

    for name, data in result.signals.items():
        detail_parts = []
        for key, value in data.items():
            if key == "score" or value is None:
                continue
            if isinstance(value, (int, float)):
                detail_parts.append(f"{key}={value:.2f}")
            else:
                detail_parts.append(f"{key}={value}")
        detail = ", ".join(detail_parts)
        table.add_row(name, f"{data['score']:.1f}", detail or "-")

    console.print(table)
    console.print(f"Score: {result.score:.1f} | Quality: {result.quality}")
    if result.risk_tags:
        console.print(f"Risk Tags: {', '.join(result.risk_tags)}")

    if context.client:
        context.client.disconnect()


@app.command()
def dashboard(ticker: str, source: str = "auto"):
    """
    Launches the Unified Algorithmic Trading Dashboard.
    Source: 'auto', 'equity', 'crypto', 'ibkr'
    """
    from src.cli.dashboard import render_dashboard

    context = get_provider_context(ticker, source=source)
    render_dashboard(ticker, context.provider)
    if context.client:
        context.client.disconnect()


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
