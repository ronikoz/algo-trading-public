from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import Header, Footer, Static, Input, Button, Label, Digits
from textual.reactive import reactive
from rich.panel import Panel
from rich.align import Align
from rich.text import Text

# Import analysis modules
# Note: These return Rich Panels
from src.analysis.iv_analyzer import get_iv_rank_and_skew
from src.analysis.probability_cones import calculate_probability_cones
from src.analysis.greeks_flow import GreeksAnalyzer
from src.models.ib_client import get_ib_client
from src.models.ib_provider import IBKRProvider
from src.models.data_provider import YFinanceProvider

class Dashboard(Container):
    """The main dashboard view."""
    
    def compose(self) -> ComposeResult:
        yield Horizontal(
            Vertical(id="left_col", classes="column"),
            Vertical(id="right_col", classes="column"),
        )

class AlgoTradingApp(App):
    """Textual TUI for Algo Trading Bot."""

    CSS = """
    Screen {
        layout: vertical;
    }

    Header {
        dock: top;
        height: 3;
        content-align: center middle;
    }

    Footer {
        dock: bottom;
    }

    #sidebar {
        dock: left;
        width: 20;
        height: 100%;
        background: $panel;
        border-right: vkey $accent;
    }

    .column {
        width: 1fr;
        height: 1fr;
        margin: 1;
    }
    
    #ticker_input {
        dock: top;
        margin: 1;
    }
    
    .panel_view {
        height: 1fr;
        border: solid green;
    }
    
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("d", "toggle_dark", "Toggle Dark Mode"),
        ("r", "refresh", "Refresh Data"),
    ]

    ticker = reactive("SPY")
    data_provider = None

    def on_mount(self) -> None:
        self.title = "Algo Trading Bot"
        self.sub_title = "Connected: YFinance (Default)"
        
        # Initialize Provider (Default to YFinance for now to be safe)
        self.data_provider = YFinanceProvider()

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(placeholder="Enter Ticker (e.g. SPY)", id="ticker_input")
        yield Dashboard(id="dashboard")
        yield Footer()

    async def on_input_submitted(self, message: Input.Submitted) -> None:
        """Handle ticker submission."""
        self.ticker = message.value.upper()
        self.sub_title = f"Analyzing: {self.ticker}"
        self.refresh_dashboard()

    def action_refresh(self) -> None:
        self.refresh_dashboard()

    def refresh_dashboard(self) -> None:
        """Refreshes the dashboard with current ticker data."""
        dashboard = self.query_one("#dashboard")
        left_col = dashboard.query_one("#left_col")
        right_col = dashboard.query_one("#right_col")
        
        # Clear existing
        left_col.remove_children()
        right_col.remove_children()
        
        # 1. Sentiment (Top Left)
        sentiment_panel = get_iv_rank_and_skew(self.ticker, self.data_provider)
        if sentiment_panel:
            left_col.mount(Static(sentiment_panel, classes="panel_view"))
        else:
             left_col.mount(Static(Panel("Sentiment Unavailable"), classes="panel_view"))

        # 2. Cones (Bottom Left)
        cones_panel = calculate_probability_cones(self.ticker, self.data_provider)
        if cones_panel:
            left_col.mount(Static(cones_panel, classes="panel_view"))
        else:
             left_col.mount(Static(Panel("Cones Unavailable"), classes="panel_view"))

        # 3. GEX (Right)
        # Note: GEX might be slow, ideally run in worker
        analyzer = GreeksAnalyzer(self.ticker)
        gex_panel = analyzer.analyze_gex(self.data_provider)
        if gex_panel:
            right_col.mount(Static(gex_panel, classes="panel_view"))
        else:
            right_col.mount(Static(Panel("GEX Unavailable"), classes="panel_view"))

if __name__ == "__main__":
    app = AlgoTradingApp()
    app.run()
