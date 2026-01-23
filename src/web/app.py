import os
from pathlib import Path
from typing import Dict, List, Optional, Mapping

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.analysis.opportunity_engine import OpportunityEngine
from src.analysis.suggestions import Suggestion, suggest_action
from src.bot.charting import RANGE_MAP, generate_ta_chart
from src.bot.db import HistoryStore
from src.bot.history_provider import HistoryBackedProvider
from src.models.data_provider import YFinanceProvider


BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Opportunity Dashboard")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

PROFILE = os.getenv("PROFILE", "balanced")
DB_PATH = os.getenv("DB_PATH", "data/history.db")

store = HistoryStore(DB_PATH)
store.init_db()
provider = HistoryBackedProvider(store, YFinanceProvider())
engine = OpportunityEngine(provider, profile=PROFILE)


def _latest_scan_timestamp() -> Optional[str]:
    return store.get_latest_score_timestamp(PROFILE)


def _build_opportunities(limit: int = 12) -> List[Dict[str, object]]:
    results = store.get_latest_scores(PROFILE, limit)
    enriched: List[Dict[str, object]] = []
    for result in results:
        suggestion = suggest_action(result["score"], result.get("signals", {}))
        signal_tags = _top_signal_tags(result.get("signals", {}))
        enriched.append(
            {
                "ticker": result["ticker"],
                "score": result["score"],
                "quality": result.get("quality"),
                "signals": result.get("signals", {}),
                "suggestion": suggestion,
                "signal_tags": signal_tags,
            }
        )
    return enriched


def _top_signal_tags(signals: Dict[str, Dict[str, object]]) -> List[Dict[str, object]]:
    items = []
    for name, data in signals.items():
        if not isinstance(data, dict):
            continue
        score = data.get("score")
        if isinstance(score, (int, float)):
            items.append({"name": name, "score": score})
    items.sort(key=lambda x: x["score"], reverse=True)
    return items[:3]


def _signal_rows(
    signals: Mapping[str, Mapping[str, object]],
) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for name, data in signals.items():
        if not isinstance(data, dict):
            continue
        detail_items = []
        for key, value in data.items():
            if key == "score" or value is None:
                continue
            if isinstance(value, (int, float)):
                detail_items.append(f"{key}: {value:.2f}")
            else:
                detail_items.append(f"{key}: {value}")
        rows.append(
            {
                "name": name,
                "score": data.get("score", 0),
                "details": ", ".join(detail_items),
            }
        )
    return rows


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    opportunities = _build_opportunities(limit=10)
    alerts = store.get_recent_alerts(limit=6)
    universe = store.get_universe()
    context = {
        "request": request,
        "opportunities": opportunities,
        "alerts": alerts,
        "universe_count": len(universe),
        "latest_scan": _latest_scan_timestamp(),
        "profile": PROFILE,
    }
    return templates.TemplateResponse("index.html", context)


@app.get("/ticker/{symbol}", response_class=HTMLResponse)
def ticker_detail(request: Request, symbol: str, range: str = "6m"):
    symbol = symbol.upper()
    range_key = range if range in RANGE_MAP else "6m"

    result = engine.score_ticker(symbol)
    if not result:
        context = {
            "request": request,
            "symbol": symbol,
            "error": "No signal data available.",
            "profile": PROFILE,
        }
        return templates.TemplateResponse("ticker.html", context)

    suggestion = suggest_action(result.score, result.signals)
    context = {
        "request": request,
        "symbol": symbol,
        "score": result.score,
        "quality": result.quality,
        "suggestion": suggestion,
        "risk_tags": result.risk_tags,
        "signals": _signal_rows(result.signals),
        "chart_url": f"/chart/{symbol}?range={range_key}",
        "range_key": range_key,
        "profile": PROFILE,
    }
    return templates.TemplateResponse("ticker.html", context)


@app.get("/alerts", response_class=HTMLResponse)
def alert_list(request: Request):
    alerts = store.get_recent_alerts(limit=25)
    context = {
        "request": request,
        "alerts": alerts,
        "profile": PROFILE,
    }
    return templates.TemplateResponse("alerts.html", context)


@app.get("/universe", response_class=HTMLResponse)
def universe_list(request: Request):
    universe = store.get_universe()
    context = {
        "request": request,
        "universe": universe,
        "profile": PROFILE,
    }
    return templates.TemplateResponse("universe.html", context)


@app.get("/chart/{symbol}")
def chart(symbol: str, range: str = "6m"):
    symbol = symbol.upper()
    range_key = range if range in RANGE_MAP else "6m"
    days = RANGE_MAP.get(range_key, 126)

    history = store.get_price_history(symbol, days=max(days, 260))
    if history.empty:
        history = provider.get_price_history(symbol, days=max(days, 260))
        if not history.empty:
            store.upsert_price_history(symbol, history, source="yfinance")

    if history.empty:
        raise HTTPException(status_code=404, detail="Chart data unavailable")

    buffer = generate_ta_chart(history, symbol, range_key=range_key)
    return StreamingResponse(buffer, media_type="image/png")
