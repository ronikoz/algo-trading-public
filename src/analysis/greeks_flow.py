from datetime import datetime, timedelta

import numpy as np
from rich.panel import Panel
from scipy.stats import norm

from src.analysis.analysis_types import AnalysisResult, error_result
from src.models.data_provider import YFinanceProvider


class GreeksAnalyzer:
    def __init__(self, ticker):
        self.ticker = ticker
        self.risk_free_rate = 0.045

    def _black_scholes_gamma(self, S, K, T, r, sigma):
        if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
            return 0
        d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
        return norm.pdf(d1) / (S * sigma * np.sqrt(T))

    def _time_to_expiry(self, expiry: str) -> float:
        for fmt in ["%Y-%m-%d", "%Y%m%d"]:
            try:
                exp_date = datetime.strptime(expiry, fmt)
                days = max((exp_date - datetime.now()).days, 1)
                return days / 365.0
            except Exception:
                continue
        return 30.0 / 365.0

    def _calculate_total_gex(self, S, contracts):
        total_gex = 0
        for contract in contracts:
            try:
                T = self._time_to_expiry(contract.expiry)
                iv = contract.iv if contract.iv > 0 else 0.001
                gamma = self._black_scholes_gamma(
                    S, contract.strike, T, self.risk_free_rate, iv
                )
                contribution = contract.oi * gamma * S * 100
                if contract.right == "C":
                    total_gex += contribution
                else:
                    total_gex -= contribution
            except Exception:
                continue
        return total_gex

    def _find_zero_gamma(self, current_price, contracts):
        lower = current_price * 0.85
        upper = current_price * 1.15
        prices = np.linspace(lower, upper, 41)
        gex_values = [self._calculate_total_gex(p, contracts) for p in prices]

        zero_price = None
        method = "min_abs"

        for i in range(len(gex_values) - 1):
            if np.sign(gex_values[i]) != np.sign(gex_values[i + 1]):
                x1, x2 = prices[i], prices[i + 1]
                y1, y2 = gex_values[i], gex_values[i + 1]
                if y2 - y1 == 0:
                    zero_price = x1
                    break
                for _ in range(12):
                    mid = (x1 + x2) / 2
                    y_mid = self._calculate_total_gex(mid, contracts)
                    if np.sign(y_mid) == np.sign(y1):
                        x1, y1 = mid, y_mid
                    else:
                        x2, y2 = mid, y_mid
                zero_price = (x1 + x2) / 2
                method = "bisection"
                break

        if zero_price is None:
            abs_vals = [abs(v) for v in gex_values]
            idx = int(np.argmin(abs_vals))
            zero_price = float(prices[idx])

        return zero_price, method

    def compute_gex(self, provider=None) -> AnalysisResult:
        if provider is None:
            provider = YFinanceProvider()

        try:
            dates = provider.get_chain_dates(self.ticker)
            if not dates:
                return error_result(f"No options found for {self.ticker}.")

            target_date = datetime.now() + timedelta(days=30)

            def parse_date(d):
                for fmt in ["%Y-%m-%d", "%Y%m%d"]:
                    try:
                        return datetime.strptime(d, fmt)
                    except Exception:
                        continue
                return datetime.max

            expiry = min(dates, key=lambda x: abs((parse_date(x) - target_date).days))
            chain = provider.get_option_chain(self.ticker, expiry)
            if not chain or not chain.contracts:
                return error_result("Could not fetch option chain.")

            S = chain.underlying_price or provider.get_current_price(self.ticker)
            if S <= 0:
                return error_result("Underlying price unavailable.")

            contracts = chain.contracts
            if len(contracts) > 400:
                lower = S * 0.8
                upper = S * 1.2
                contracts = [c for c in contracts if lower <= c.strike <= upper]

            filtered_contracts = contracts
            total_gex = 0
            total_oi_calls = 0
            total_oi_puts = 0

            for contract in filtered_contracts:
                try:
                    T = self._time_to_expiry(contract.expiry)
                    iv = contract.iv if contract.iv > 0 else 0.001
                    gamma = self._black_scholes_gamma(
                        S, contract.strike, T, self.risk_free_rate, iv
                    )
                    contribution = contract.oi * gamma * S * 100

                    if contract.right == "C":
                        total_oi_calls += contract.oi
                        total_gex += contribution
                    else:
                        total_oi_puts += contract.oi
                        total_gex -= contribution
                except Exception:
                    continue

            zero_level, zero_method = self._find_zero_gamma(S, filtered_contracts)

            regime = (
                "High Volatility (Acc.)"
                if total_gex < 0
                else "Low Volatility (Stubborn)"
            )
            contract_count = len(filtered_contracts)
            quality = (
                "high"
                if contract_count >= 200
                else "medium"
                if contract_count >= 80
                else "low"
            )
            if chain.meta.get("partial"):
                quality = "medium" if quality == "high" else quality

            warnings = []
            if contract_count < 80:
                warnings.append(
                    "Limited option chain coverage; GEX confidence reduced."
                )

            return AnalysisResult(
                ok=True,
                data={
                    "total_gex": total_gex,
                    "regime": regime,
                    "zero_level": zero_level,
                    "zero_method": zero_method,
                    "call_oi": total_oi_calls,
                    "put_oi": total_oi_puts,
                    "expiry": expiry,
                    "price": S,
                    "contract_count": contract_count,
                },
                warnings=warnings,
                quality=quality,
            )
        except Exception as e:
            return error_result(f"GEX Analysis Error: {e}")

    def analyze_gex(self, provider=None):
        result = self.compute_gex(provider)
        return render_gex(result)


def render_gex(result: AnalysisResult) -> Panel:
    if not result.ok:
        message = result.errors[0] if result.errors else "Unknown error."
        return Panel(f"[red]{message}[/red]", title="GEX Tracker")

    data = result.data
    total_gex = data["total_gex"]
    color = "red" if total_gex < 0 else "green"
    zero_text = "N/A"
    if data.get("zero_level") is not None:
        dist = data["zero_level"] - data["price"]
        zero_text = f"${data['zero_level']:.2f} ({dist:+.2f})"

    warning_text = ""
    if result.warnings:
        warning_text = "\n[dim]Warnings: " + "; ".join(result.warnings) + "[/dim]"

    return Panel(
        f"Net Gamma: [bold {color}]${total_gex / 1_000_000:.2f}M[/bold {color}]\n"
        f"Regime:   [bold]{data['regime']}[/bold]\n"
        f"Flip Lvl: [bold yellow]{zero_text}[/bold yellow]\n"
        f"Call OI:  {data['call_oi']} | Put OI: {data['put_oi']}\n"
        f"Contracts: {data['contract_count']} | Quality: {result.quality}"
        f"{warning_text}",
        title=f"GEX Tracker (Expiry {data['expiry']})",
        border_style=color,
    )
