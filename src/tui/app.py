import os

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.reactive import reactive
from textual.widgets import Footer, Header, Input, Static
from rich.panel import Panel
from rich.table import Table

from src.analysis.greeks_flow import GreeksAnalyzer
from src.analysis.iv_analyzer import get_iv_rank_and_skew
from src.analysis.opportunity_engine import OpportunityEngine, load_universe_from_file
from src.analysis.opportunity_profiles import DEFAULT_PROFILE
from src.analysis.probability_cones import calculate_probability_cones
from src.models.crypto_provider import CCXTProvider
from src.models.data_provider import YFinanceProvider
from src.models.provider_factory import is_crypto_ticker


DEFAULT_UNIVERSE_FILE = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "universe_default.txt")
)


class Dashboard(Vertical):
    """The main dashboard view."""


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
        ("o", "refresh_opportunities", "Refresh Opportunities"),
    ]

    ticker = reactive("SPY")
    data_provider = None
    opportunity_profile = reactive(DEFAULT_PROFILE)

    def on_mount(self) -> None:
        self.title = "Algo Trading Bot"
        self.sub_title = "Connected: YFinance (Default)"
        self.data_provider = YFinanceProvider()
        self._opportunities_panel = Panel(
            "Press 'o' to refresh opportunities.", title="Opportunities"
        )
        self.refresh_opportunities()

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(placeholder="Enter Ticker (e.g. SPY)", id="ticker_input")
        yield Horizontal(
            Vertical(id="left_col", classes="column"),
            Vertical(id="right_col", classes="column"),
            id="dashboard",
        )
        yield Footer()

    async def on_input_submitted(self, message: Input.Submitted) -> None:
        self.ticker = message.value.upper()
        if is_crypto_ticker(self.ticker):
            self.sub_title = f"Analyzing Crypto: {self.ticker}"
            self.data_provider = CCXTProvider()
        else:
            self.sub_title = f"Analyzing Equity: {self.ticker}"
            self.data_provider = YFinanceProvider()

        self.refresh_dashboard()

    def action_refresh(self) -> None:
        self.refresh_dashboard()

    def action_refresh_opportunities(self) -> None:
        self.refresh_opportunities()

    def refresh_opportunities(self) -> None:
        tickers = load_universe_from_file(DEFAULT_UNIVERSE_FILE)
        if not tickers:
            tickers = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]

        engine = OpportunityEngine(YFinanceProvider(), profile=self.opportunity_profile)
        results = engine.scan_universe(tickers, limit=5)

        if not results:
            self._opportunities_panel = Panel(
                "No opportunities found.", title="Opportunities"
            )
            return

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Rank", justify="right")
        table.add_column("Ticker")
        table.add_column("Score", justify="right")
        table.add_column("Quality")
        table.add_column("Signals")

        for idx, result in enumerate(results, start=1):
            table.add_row(
                str(idx),
                result.ticker,
                f"{result.score:.1f}",
                result.quality,
                ", ".join(result.explanations),
            )

        self._opportunities_panel = Panel(table, title="Top Opportunities")

        try:
            panel_widget = self.query_one("#opportunities_panel", Static)
            panel_widget.update(self._opportunities_panel)
        except Exception:
            pass

    def refresh_dashboard(self) -> None:
        dashboard = self.query_one("#dashboard")
        left_col = dashboard.query_one("#left_col")
        right_col = dashboard.query_one("#right_col")

        left_col.remove_children()
        right_col.remove_children()

        sentiment_panel = get_iv_rank_and_skew(self.ticker, self.data_provider)
        left_col.mount(Static(sentiment_panel, classes="panel_view"))

        cones_panel = calculate_probability_cones(self.ticker, self.data_provider)
        left_col.mount(Static(cones_panel, classes="panel_view"))

        if isinstance(self.data_provider, CCXTProvider):
            right_col.mount(
                Static(
                    Panel(
                        "GEX Analysis Unavailable for Spot Crypto\n(Requires Options Data)",
                        title="Crypto Stats",
                    ),
                    classes="panel_view",
                )
            )
        else:
            analyzer = GreeksAnalyzer(self.ticker)
            gex_panel = analyzer.analyze_gex(self.data_provider)
            right_col.mount(Static(gex_panel, classes="panel_view"))

        right_col.mount(
            Static(
                self._opportunities_panel,
                id="opportunities_panel",
                classes="panel_view",
            )
        )


if __name__ == "__main__":
    app = AlgoTradingApp()
    app.run()
