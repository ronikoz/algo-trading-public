# Algo Trading Bot (TUI Edition)

A terminal-based algorithmic trading dashboard for analyzing US Equities and Cryptocurrencies. This tool provides real-time sentiment analysis, probability cones with ML enhancements, and Gamma Exposure (GEX) tracking.

## Features

### 📊 TUI Dashboard
- **Interactive Interface**: Built with `Textual` for a seamless terminal experience.
- **Auto-Detection**: Automatically detects Stock vs. Crypto tickers.

### 🧠 Analysis Modules
- **Sentiment Analysis**: IV Rank, Volatility Skew, and Percentiles.
- **Probability Cones**: 
    - 1σ, 2σ, and 3σ price projections based on volatility.
    - **ML Trends**: Integrated Linear Regression model (`scikit-learn`) to predict 30-day price direction and strength (R²).
- **GEX Tracker** (Equities Only):
    - **Net Gamma Exposure**: Total market maker gamma inventory.
    - **Flip Level (Zero Gamma)**: The theoretical price level where volatility regime shifts.
    - requires **Interactive Brokers (IBKR)** for full accuracy (TWS/Gateway must be running).

### ₿ Crypto Support
- **Multi-Exchange**: Powered by `ccxt` (Binance, Kraken, Bybit, etc.).
- **Smart Adaptations**: Uses Historical Volatility as a proxy for IV on Spot pairs.
- **Format**: Supports standard pairs like `BTC/USDT`, `ETH/USD`.

## Installation

1. Clone the repository.
2. Install dependencies:
   ```bash
   python3 -m pip install -r requirements.txt
   ```
   *(Includes `textual`, `scikit-learn`, `ccxt`, `yfinance`, `rich`, `ib_insync`)*

## Usage

### Launch TUI
Run the interactive dashboard:
```bash
python3 src/cli/main.py tui
```

### Examples
- **US Equity**: Type `NVDA` -> View Cones, Sentiment, ML Prediction, and GEX Flip Point.
- **Crypto**: Type `BTC/USDT` -> View Cones, ML Prediction, and Volatility Stats (GEX hidden).

### CLI Commands
You can also run individual analysis modules via CLI:
```bash
python3 src/cli/main.py cones SPY
python3 src/cli/main.py sentiment SPY
python3 src/cli/main.py gex SPY
```

## Data Providers
- **YFinance**: Default for US Equities (Free).
- **CCXT**: Default for Crypto (Free).
- **Interactive Brokers**: Required for detailed Options/GEX analysis.
