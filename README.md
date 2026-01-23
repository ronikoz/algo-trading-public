# Algo Trading Bot (TUI Edition)

A terminal-based algorithmic trading dashboard focused on identifying equity opportunities. This tool provides sentiment analysis, probability cones with ML enhancements, GEX tracking, and a ranked opportunity scanner.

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
    - Uses Black-Scholes gamma estimates for exposure calculations.
    - Optional IBKR integration for deeper chain coverage (opt-in).
- **Opportunity Scanner**:
    - Ranked list of tickers by a balanced signal profile (trend, momentum, mean-reversion, volatility, liquidity).
    - Explanations for why a ticker scored highly.
    - Buy/Sell/Hold suggestions based on score + signal alignment.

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
   *(Includes `textual`, `scikit-learn`, `ccxt`, `yfinance`, `rich`, `apscheduler`, `python-telegram-bot`, `fastapi`, `uvicorn`, `jinja2`, `matplotlib`)*

3. Optional IBKR support:
   ```bash
   python3 -m pip install -r requirements-ibkr.txt
   ```

## Usage

### Launch TUI
Run the interactive dashboard:
```bash
python3 -m src.cli.main tui
```

### Examples
- **US Equity**: Type `NVDA` -> View Cones, Sentiment, ML Prediction, and GEX Flip Point.
- **Crypto**: Type `BTC/USDT` -> View Cones, ML Prediction, and Volatility Stats (GEX hidden).

### CLI Commands
You can also run individual analysis modules via CLI:
```bash
python3 -m src.cli.main cones SPY
python3 -m src.cli.main sentiment SPY
python3 -m src.cli.main gex SPY
python3 -m src.cli.main opportunities --profile balanced --limit 10
python3 -m src.cli.main signals NVDA
```

### Opportunity Universe
- Default list: `data/universe_default.txt`
- Override with `--universe "AAPL,MSFT,NVDA"` or `--universe-file path/to/file.txt`

### Always-On Service (Telegram Alerts)
Run the background service locally:
```bash
python3 -m src.bot.service
```

The service stores history and scores in SQLite (`data/history.db`) for alerts and queries.

### Web Dashboard
Run the web dashboard locally (read-only):
```bash
uvicorn src.web.app:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser.

The web UI works even if Telegram credentials are not configured.

Environment variables:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`
- `PROFILE` (default: balanced)
- `SCAN_INTERVAL_MIN` (default: 60)
- `DB_PATH` (default: `data/history.db`)

Telegram commands:
- `/status`
- `/opportunities`
- `/signals TICKER`
- `/alerts`
- `/chart TICKER [3m|6m|1y]`
- `/add TICKER`
- `/remove TICKER`

### Telegram Inline Menu
Use `/start` or `/menu` to open the inline button menu for opportunities, charts, and universe management.

### Docker
```bash
docker build -t opportunity-bot .
docker run --rm -e TELEGRAM_BOT_TOKEN=... -e TELEGRAM_CHAT_ID=... -v $(pwd)/data:/app/data opportunity-bot
```

Or with compose:
```bash
docker compose up --build
```

The compose stack exposes the web dashboard at `http://localhost:8000`.

## Data Providers
- **YFinance**: Default for US Equities (Free).
- **CCXT**: Default for Crypto (Free).
- **Interactive Brokers**: Optional data source (install `requirements-ibkr.txt` and use `--source ibkr`).

## Current Capabilities
- Opportunity scanning with balanced profile defaults
- SQLite-backed history storage and alert evaluation
- Telegram bot commands and inline menu navigation
- Technical analysis charts with MA/RSI/MACD/Bollinger overlays
- Buy/Sell/Hold suggestions surfaced in alerts and charts
- Read-only web dashboard for monitoring opportunities
- IBKR optional data source for deeper chain coverage

## In Development
- Inline universe search with ticker validation
- Multi-chat support and per-chat profiles
- Enhanced alert rules (sector triggers, regime shifts)

## Roadmap
- Backtesting module with forward-return attribution
- Portfolio simulation and strategy optimization
- Sector/ETF heatmaps and macro overlays
- Web dashboard companion for remote monitoring
