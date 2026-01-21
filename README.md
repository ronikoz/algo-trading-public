# Algo Trading Bot (TUI Edition)

A terminal-based algorithmic trading dashboard for analyzing US Equities. This tool provides real-time sentiment analysis, probability cones, and Gamma Exposure (GEX) tracking.

## Features

- **TUI Dashboard**: Interactive terminal user interface.
- **Sentiment Analysis**: IV Rank and Volatility Skew.
- **Probability Cones**: 1σ, 2σ, and 3σ price projections.
- **GGE Tracker**: Net Gamma Exposure and regime identification (requires IBKR).

## Installation

1. Clone the repository.
2. Install dependencies:
   ```bash
   python3 -m pip install -r requirements.txt
   ```

## Usage

### Launch TUI
Run the interactive dashboard:
```bash
python3 src/cli/main.py tui
```

### CLI Commands
You can also run individual analysis modules via CLI:
```bash
python3 src/cli/main.py cones SPY
python3 src/cli/main.py sentiment SPY
python3 src/cli/main.py gex SPY
```

## Data Providers
- **YFinance**: Used by default (free).
- **Interactive Brokers (IBKR)**: Required for accurate GEX data. Ensure TWS/Gateway is running.
