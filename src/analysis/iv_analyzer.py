import sys
from datetime import datetime, timedelta

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table

from src.analysis.analysis_types import AnalysisResult, error_result
from src.models.data_provider import YFinanceProvider

console = Console()


def compute_iv_rank_and_skew(
    ticker: str, provider=None, include_skew: bool = True
) -> AnalysisResult:
    if provider is None:
        provider = YFinanceProvider()

    warnings = []
    assumptions = []

    price = provider.get_current_price(ticker)
    if price <= 0:
        return error_result(f"Could not fetch price for {ticker}.")

    hist_data = provider.get_historical_volatility(ticker)
    if hist_data.empty or "HV" not in hist_data.columns:
        return error_result("Historical volatility unavailable.")

    hv_min = float(hist_data["HV"].min())
    hv_max = float(hist_data["HV"].max())
    current_hv = float(hist_data["HV"].iloc[-1])

    current_iv = provider.get_implied_volatility(ticker)
    quality = "high"
    iv_source = "implied"

    if current_iv <= 0:
        current_iv = current_hv
        iv_source = "hv_proxy"
        quality = "medium"
        warnings.append("Implied volatility missing; using HV proxy.")
        assumptions.append("IV proxy uses the latest 30-day annualized HV.")

    iv_rank = 0.0
    iv_percentile_text = "N/A"
    if hv_max > hv_min:
        iv_rank = ((current_iv - hv_min) / (hv_max - hv_min)) * 100
        if iv_rank < 20:
            iv_percentile_text = "Cheap (Buy Vol)"
        elif iv_rank > 80:
            iv_percentile_text = "Expensive (Sell Vol)"
        else:
            iv_percentile_text = "Normal"

    skew_data = None
    if include_skew:
        chain_dates = provider.get_chain_dates(ticker)
        if chain_dates:
            target_date = datetime.now() + timedelta(days=30)

            def parse_date(d):
                for fmt in ["%Y-%m-%d", "%Y%m%d"]:
                    try:
                        return datetime.strptime(d, fmt)
                    except Exception:
                        continue
                return datetime.max

            closest_expiry = min(
                chain_dates,
                key=lambda x: abs((parse_date(x) - target_date).days),
            )
            chain = provider.get_option_chain(ticker, closest_expiry)
            if chain and chain.contracts:
                calls = [c for c in chain.contracts if c.right == "C"]
                puts = [c for c in chain.contracts if c.right == "P"]

                def get_iv_at_strike(contracts, target_k):
                    if not contracts:
                        return 0
                    c = min(contracts, key=lambda x: abs(x.strike - target_k))
                    return c.iv

                call_iv = get_iv_at_strike(calls, price * 1.05)
                put_iv = get_iv_at_strike(puts, price * 0.95)

                if call_iv > 0 and put_iv > 0:
                    skew = put_iv - call_iv
                    if skew > 0.02:
                        skew_msg = "Bearish (Puts > Calls)"
                    elif skew < -0.02:
                        skew_msg = "Bullish (Calls > Puts)"
                    else:
                        skew_msg = "Neutral"
                    skew_data = {
                        "put_iv": put_iv,
                        "call_iv": call_iv,
                        "signal": skew_msg,
                    }
                else:
                    warnings.append("Skew data unavailable for selected expiry.")
            else:
                warnings.append("Option chain unavailable for skew analysis.")

    return AnalysisResult(
        ok=True,
        data={
            "price": price,
            "current_iv": current_iv,
            "iv_source": iv_source,
            "hv_min": hv_min,
            "hv_max": hv_max,
            "iv_rank": iv_rank,
            "iv_rank_label": iv_percentile_text,
            "skew": skew_data,
        },
        warnings=warnings,
        assumptions=assumptions,
        quality=quality,
    )


def render_iv_rank_and_skew(result: AnalysisResult, ticker: str) -> Panel:
    if not result.ok:
        message = result.errors[0] if result.errors else "Unknown error."
        return Panel(f"[red]{message}[/red]", title="Sentiment")

    data = result.data
    stats_table = Table(box=None, show_header=False, padding=(0, 2))
    stats_table.add_row("Current Price", f"${data['price']:.2f}")
    stats_table.add_row("Current IV", f"{data['current_iv']:.2%}")
    stats_table.add_row(
        "1y HV High/Low", f"{data['hv_max']:.2%} / {data['hv_min']:.2%}"
    )
    stats_table.add_row(
        "IV Rank (Proxy)", f"{data['iv_rank']:.1f} ({data['iv_rank_label']})"
    )
    stats_table.add_row(
        "Sensitivity", "Comparing Current IV to 1y Historical Volatility"
    )

    skew_text = "Skew Data Unavailable"
    skew_data = data.get("skew")
    if skew_data:
        skew_text = (
            f"Put IV (Bear): {skew_data['put_iv']:.2%}\n"
            f"Call IV (Bull): {skew_data['call_iv']:.2%}\n"
            f"Signal: [bold]{skew_data['signal']}[/bold]"
        )
    skew_panel = Panel(skew_text, title="Skew Analysis (OTM)", border_style="dim")

    warning_text = ""
    if result.warnings:
        warning_text = "\n[dim]Warnings: " + "; ".join(result.warnings) + "[/dim]"

    assumptions_text = ""
    if result.assumptions:
        assumptions_text = (
            "\n[dim]Assumptions: " + "; ".join(result.assumptions) + "[/dim]"
        )

    return Panel(
        Group(stats_table, skew_panel, warning_text + assumptions_text),
        title=f"[bold magenta]{ticker.upper()} Sentiment[/bold magenta]",
        border_style="magenta",
    )


def get_iv_rank_and_skew(ticker: str, provider=None):
    result = compute_iv_rank_and_skew(ticker, provider)
    return render_iv_rank_and_skew(result, ticker)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        panel = get_iv_rank_and_skew(sys.argv[1])
        if panel:
            console.print(panel)
    else:
        print("Usage: python3 -m src.analysis.iv_analyzer <TICKER>")
