# Always-On Opportunity Bot: Comprehensive Implementation Plan

## Plan Overview
- Always-on Docker service with alert-based Telegram notifications
- SQLite history as the source of truth for signals and alerts
- 60-minute scans during US market hours
- Balanced profile default for opportunity ranking

---

## Phase 1 — Foundation + Technical Debt Cleanup (Prereq)
**Goal:** Stabilize the codebase before adding always-on behaviors.

- **Provider contract hardening**
  - Ensure `DataProvider` includes `get_price_history` and `get_historical_volatility` with consistent schema.
  - Standardize all provider returns (`Close`, optional `Volume`) and consistent date index handling.
- **Imports + packaging debt**
  - Remove `sys.path` hacks by converting `src` into a proper package (add `__init__.py` and optional `pyproject.toml`).
  - Fix typing mismatches and LSP warnings to reduce runtime surprises.
- **Dependency hygiene**
  - Keep IBKR optional and isolated (no default install).
  - Add explicit dependencies for the new service: `python-telegram-bot`, `apscheduler` (or a minimal scheduler), and `pytz`/`zoneinfo`.
- **Error handling**
  - Replace broad `except` in data retrieval with structured errors (fetch vs compute).
  - Ensure analysis modules return structured result objects with `ok`, `warnings`, `quality`.

**Deliverables**
- Clean provider interface and consistent return types
- No hidden imports; predictable module boundaries
- Explicit dependencies for runtime service

---

## Phase 2 — SQLite History Layer
**Goal:** Persistent history for signals and alerts.

- **Database schema**
  - `price_history(symbol, date, close, volume, source)`
  - `price_history_intraday(symbol, timestamp, close, volume, source)` (optional for hourly scans)
  - `indicators(symbol, timestamp, metric, value, profile)`
  - `opportunity_scores(symbol, timestamp, score, profile, quality, signals_json)`
  - `alerts(symbol, timestamp, alert_type, payload_json)`
- **Indexes**
  - `(symbol, date)` on history tables for fast lookups
  - `(symbol, timestamp)` on scores and alerts for dedupe
- **Data access layer**
  - Create a small `db.py` with reusable `fetch`, `upsert`, and `latest` helpers
  - Add upsert logic for daily history and intraday updates

**Deliverables**
- `data/history.db` created automatically on first run
- Read/write helpers used by all services

---

## Phase 3 — History Collection & Backfill
**Goal:** Consistent, reliable historical data.

- **Daily history refresh**
  - Batch download using `yfinance.download` for the entire universe at once
  - Upsert last 1–2 years of daily OHLCV into SQLite
- **Intraday updates for 60‑min scans**
  - Use `interval=60m` data for last 5–10 days (yfinance limit)
  - Update `price_history_intraday` at every scan; derive “latest price” from this table
- **Gap detection**
  - Identify missing dates per ticker and backfill
  - Log gaps and continue gracefully

**Deliverables**
- History refresh task with batch download
- Intraday updater used in hourly scans

---

## Phase 4 — Opportunity Engine Enhancements (Investing Focus)
**Goal:** Make the scan more useful for opportunity discovery.

- **Balanced profile default**
  - Ensure weighting is configurable per profile
  - Balanced = trend + momentum + mean‑reversion + volatility + liquidity
- **Signal refinements**
  - Momentum: 1M/3M/6M returns from daily data
  - Trend: MA alignment and slope from daily data
  - Mean reversion: RSI + z‑score
  - Volatility premium: IV rank where available, otherwise “unknown” (lower weight)
  - Liquidity: 20‑day avg volume
- **Two‑pass scanning (performance)**
  - Pass 1: price‑only signals for whole universe (fast)
  - Pass 2: IV/skew/GEX for top N subset (more expensive)
- **Persist scores**
  - Store all scan results in `opportunity_scores` for alert evaluation and reporting

**Deliverables**
- Fast scanning even with large universes
- Rich scoring with clear explanations

---

## Phase 5 — Alert Engine (Telegram, Alert‑Based)
**Goal:** Notify only when something meaningful happens.

- **Alert rules (default)**
  - Score >= 75 (new opportunity)
  - Score delta >= +10 since last scan
  - Signal flip: trend/momentum from negative to positive
- **Deduping**
  - No repeated alerts within 6 hours for the same ticker+rule
- **Alert payload**
  - Score, key signals, risk tags, and a short explanation
- **Telegram commands**
  - `/status` — uptime + last scan + last refresh
  - `/opportunities` — top N ranked
  - `/signals TICKER` — signal breakdown
  - `/alerts` — recent alerts

**Deliverables**
- Automated alerting + manual query support

---

## Phase 6 — Scheduler + Market Hours
**Goal:** Run every 60 minutes only during market hours.

- **Market hours logic**
  - Use `exchange_calendars` or `pandas_market_calendars` to check NYSE hours
  - Fallback to weekday + 9:30–16:00 ET if calendar not available
- **Job schedule**
  - Every 60 minutes during open hours
  - Daily history refresh after market close
- **Graceful backoff**
  - If a scan fails, log error and retry next interval

**Deliverables**
- Market‑aware scheduler with hourly scans

---

## Phase 7 — Always‑On Service Runner
**Goal:** One entrypoint that orchestrates everything.

- `src/bot/service.py`
  - Initializes config, db, provider, telegram client
  - Schedules jobs and runs loop
- Config options (env vars)
  - `PROFILE=balanced`
  - `SCAN_INTERVAL_MIN=60`
  - `UNIVERSE_FILE=/app/data/universe_default.txt`
  - `TELEGRAM_BOT_TOKEN`
  - `TELEGRAM_CHAT_ID`
- Runtime state
  - Last scan timestamp, last refresh timestamp, last alert per ticker

**Deliverables**
- Single service entrypoint for Docker

---

## Phase 8 — Dockerization
**Goal:** Run always‑on in background.

- Add `Dockerfile` and optional `docker-compose.yml`
- Mount `/app/data` volume for DB and universe file
- Add a health check (e.g., a status command in the service)

**Deliverables**
- `docker run` one‑liner and compose example

---

## Phase 9 — Observability
**Goal:** Visibility into what the bot is doing.

- Structured logging for scans, history refresh, alerts
- Scan summary stats: number of tickers scored, failures, time spent
- Optional daily summary to Telegram (toggle)

**Deliverables**
- Predictable logs + operational insight

---

## Phase 10 — Tests + Validation
**Goal:** Safety and correctness.

- Unit tests:
  - DB upsert and retrieval
  - Alert dedupe logic
  - Market hours logic
- Integration tests:
  - Simulated scan with stub provider and expected alert output

**Deliverables**
- Automated checks for core workflows

---

## Phase 11 — Docs + Runbook
**Goal:** Easy deployment and maintenance.

- README sections for:
  - Telegram setup
  - Docker deployment
  - Config options
  - Troubleshooting (rate limits, missing data)
- Include operational checklist

**Deliverables**
- Clear deployment instructions and maintenance guidance

---

## Defaults (tunable)
- Alert threshold: `score >= 75`
- Score delta: `>= +10`
- Dedup window: `6 hours`
- Top N for pass‑2 deep scoring: `10`
- Market hours: NYSE, 9:30–16:00 ET weekdays
