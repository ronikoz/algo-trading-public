import sys

import numpy as np
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table

from src.analysis.analysis_types import AnalysisResult, error_result
from src.analysis.ml_predictor import PricePredictor
from src.models.data_provider import YFinanceProvider

console = Console()


def compute_probability_cones(ticker: str, provider=None) -> AnalysisResult:
    if provider is None:
        provider = YFinanceProvider()

    warnings = []
    assumptions = []

    price = provider.get_current_price(ticker)
    if price <= 0:
        return error_result(f"Could not fetch price for {ticker}.")

    iv = provider.get_implied_volatility(ticker)
    iv_source = "implied"
    quality = "high"

    if iv <= 0:
        hist = provider.get_historical_volatility(ticker, days=252)
        if hist.empty or "HV" not in hist.columns:
            return error_result("Implied volatility unavailable and HV proxy missing.")

        iv = float(hist["HV"].iloc[-1])
        iv_source = "hv_proxy"
        quality = "medium"
        warnings.append("Implied volatility missing; using HV proxy.")
        assumptions.append("HV proxy uses 30-day rolling annualized volatility.")

    ml_prediction = None
    try:
        predictor = PricePredictor(ticker, provider)
        ml_prediction = predictor.predict_trend(days_ahead=30)
        if not ml_prediction:
            warnings.append("ML prediction unavailable for this ticker.")
    except Exception:
        warnings.append("ML prediction failed.")

    periods = [7, 30, 60]
    ranges = []
    target_ranges = {}

    for days in periods:
        time_factor = np.sqrt(days / 365.0)
        min_move = price * 0.005
        sigma_move = max(price * iv * time_factor, min_move)

        s1_low = price - sigma_move
        s1_high = price + sigma_move
        s2_low = price - (2 * sigma_move)
        s2_high = price + (2 * sigma_move)
        s3_low = price - (3 * sigma_move)
        s3_high = price + (3 * sigma_move)

        if days == 30:
            target_ranges["profit"] = s1_high
            target_ranges["stop"] = s1_low

        ranges.append(
            {
                "days": days,
                "s1_low": s1_low,
                "s1_high": s1_high,
                "s2_low": s2_low,
                "s2_high": s2_high,
                "s3_low": s3_low,
                "s3_high": s3_high,
            }
        )

    return AnalysisResult(
        ok=True,
        data={
            "price": price,
            "iv": iv,
            "iv_source": iv_source,
            "ranges": ranges,
            "targets": target_ranges,
            "ml_prediction": ml_prediction,
        },
        warnings=warnings,
        assumptions=assumptions,
        quality=quality,
    )


def render_probability_cones(result: AnalysisResult, ticker: str) -> Panel:
    if not result.ok:
        message = result.errors[0] if result.errors else "Unknown error."
        return Panel(f"[red]{message}[/red]", title="Probability Cones")

    data = result.data
    price = data["price"]
    iv = data["iv"]
    iv_source = data.get("iv_source", "implied")

    if iv_source == "hv_proxy":
        title_line = f"Price: ${price:.2f} | IV: [red]{iv:.2%} (HV Proxy)[/red]"
    else:
        title_line = f"Price: [bold]${price:.2f}[/bold] | IV: [bold yellow]{iv:.2%}[/bold yellow]"

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Period", style="cyan", justify="right")
    table.add_column("1σ (68%)", justify="center")
    table.add_column("2σ (95%)", justify="center")
    table.add_column("3σ (99.7%)", justify="center")

    for item in data["ranges"]:
        table.add_row(
            f"{item['days']} Days",
            f"${item['s1_low']:.2f} - ${item['s1_high']:.2f}",
            f"[yellow]${item['s2_low']:.2f} - ${item['s2_high']:.2f}[/yellow]",
            f"[red]${item['s3_low']:.2f} - ${item['s3_high']:.2f}[/red]",
        )

    targets = data.get("targets", {})
    summary_text = (
        "\n[bold underline]Trading Targets (30 Days)[/bold underline]\n"
        f"🎯 [green]Profit Target (1σ High): ${targets.get('profit', 0):.2f}[/green]\n"
        f"🛑 [red]Stop Loss (1σ Low):     ${targets.get('stop', 0):.2f}[/red]"
    )

    ml_text = ""
    ml_prediction = data.get("ml_prediction")
    if ml_prediction:
        slope = ml_prediction["slope"]
        trend_color = "green" if slope > 0 else "red"
        trend_arrow = "↑" if slope > 0 else "↓"
        r2_val = ml_prediction.get("r_squared_val")
        r2_text = (
            f"{r2_val:.2f}"
            if r2_val is not None
            else f"{ml_prediction['r_squared_train']:.2f}"
        )
        ml_text = (
            "\n\n[bold underline]ML Trend Projection (Linear Reg)[/bold underline]\n"
            f"Predicted (30d): [bold {trend_color}]${ml_prediction['predicted_price']:.2f}[/bold {trend_color}] ({trend_arrow})\n"
            f"Trend Strength (R²): {r2_text}"
        )

    warning_text = ""
    if result.warnings:
        warning_text = "\n\n[dim]Warnings: " + "; ".join(result.warnings) + "[/dim]"

    assumptions_text = ""
    if result.assumptions:
        assumptions_text = (
            "\n[dim]Assumptions: " + "; ".join(result.assumptions) + "[/dim]"
        )

    footer_note = "\n[dim]Note: Cones assume log-normal distribution. Market events can exceed 3σ.[/dim]"

    panel = Panel(
        Group(
            title_line,
            table,
            summary_text + ml_text + warning_text + assumptions_text + footer_note,
        ),
        title=f"[bold cyan]{ticker.upper()}[/bold cyan] Probability Cones",
        border_style="cyan",
    )
    return panel


def calculate_probability_cones(ticker: str, provider=None):
    result = compute_probability_cones(ticker, provider)
    return render_probability_cones(result, ticker)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        panel = calculate_probability_cones(sys.argv[1])
        if panel:
            console.print(panel)
    else:
        print("Usage: python3 -m src.analysis.probability_cones <TICKER>")
