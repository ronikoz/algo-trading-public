from rich.layout import Layout
from rich.panel import Panel
from rich.console import Console
from rich.live import Live
from rich.align import Align
from rich.text import Text

from src.analysis.probability_cones import calculate_probability_cones
from src.analysis.iv_analyzer import get_iv_rank_and_skew
from src.analysis.greeks_flow import GreeksAnalyzer
from src.models.ib_client import get_ib_client
from src.models.binomial import BinomialTreePricer

console = Console()

def make_layout() -> Layout:
    """Define the grid layout."""
    layout = Layout(name="root")
    
    layout.split(
        Layout(name="header", size=3),
        Layout(name="main", ratio=1),
        Layout(name="footer", size=3)
    )
    
    layout["main"].split_row(
        Layout(name="left", ratio=1),
        Layout(name="right", ratio=1),
    )
    
    layout["left"].split_column(
        Layout(name="top_left"),
        Layout(name="bottom_left"),
    )
    
    layout["right"].split_column(
        Layout(name="top_right"),
        Layout(name="bottom_right"),
    )
    
    return layout

def render_dashboard(ticker: str, provider):
    """
    Renders the Textual Dashboard.
    """
    layout = make_layout()
    layout["header"].update(Panel(Align.center(Text(f"ALGO TRADING DASHBOARD: {ticker.upper()}", style="bold white")), style="on blue"))
    
    # 1. Fetch Data & Generate Panels
    # Provider is passed from main.py
    
    # --- Top Left: Sentiment (IV & Skew) ---
    with console.status("Fetching Sentiment..."):
        from src.analysis.iv_analyzer import get_iv_rank_and_skew
        sentiment_panel = get_iv_rank_and_skew(ticker, provider)
        if sentiment_panel:
            layout["top_left"].update(sentiment_panel)
        else:
            layout["top_left"].update(Panel("Sentiment Data Unavailable"))

    # --- Bottom Left: Probability Cones ---
    with console.status("Calculating Cones..."):
        from src.analysis.probability_cones import calculate_probability_cones
        cones_panel = calculate_probability_cones(ticker, provider)
        if cones_panel:
            layout["bottom_left"].update(cones_panel)
        else:
             layout["bottom_left"].update(Panel("Cones Calculation Failed"))

    # --- Top Right: GEX Tracker ---
    # Need to instantiate or use static? GreeksAnalyzer is a class.
    with console.status("Analyzing GEX..."):
        from src.analysis.greeks_flow import GreeksAnalyzer
        analyzer = GreeksAnalyzer(ticker)
        # Pass provider to analyze_gex
        gex_panel = analyzer.analyze_gex(provider)
        
        if gex_panel:
            layout["right"].split_column(
                Layout(gex_panel, name="top_right"),
                Layout(name="bottom_right")
            )
        else:
            layout["right"].split_column(
                Layout(Panel("GEX Analysis Failed"), name="top_right"),
                Layout(name="bottom_right")
            )

    # --- Bottom Right: Valuation (Placeholder) ---
    # Binomial Tool
    # For now static placeholder or call simple val
    layout["bottom_right"].update(Panel(
        Align.center(
             "[bold]Fair Value Model[/bold]\n"
             "Binomial Valuation\n"
             "Run 'valuation NVDA' for detailed calc"
        ),
        title="Fair Value Model"
    ))

    # Footer
    layout["footer"].update(Panel(Align.center("Press Ctrl+C to Exit"), style="dim"))

    console.print(layout)
    pass

