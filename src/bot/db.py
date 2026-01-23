import json
import sqlite3
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd


class HistoryStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS price_history (
                    symbol TEXT NOT NULL,
                    date TEXT NOT NULL,
                    close REAL NOT NULL,
                    volume REAL,
                    source TEXT,
                    PRIMARY KEY (symbol, date)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS price_history_intraday (
                    symbol TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    close REAL NOT NULL,
                    volume REAL,
                    source TEXT,
                    PRIMARY KEY (symbol, timestamp)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS opportunity_scores (
                    symbol TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    score REAL NOT NULL,
                    profile TEXT NOT NULL,
                    quality TEXT,
                    signals_json TEXT,
                    PRIMARY KEY (symbol, timestamp, profile)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    symbol TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    alert_type TEXT NOT NULL,
                    payload_json TEXT,
                    PRIMARY KEY (symbol, timestamp, alert_type)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS universe (
                    symbol TEXT NOT NULL PRIMARY KEY,
                    asset_type TEXT,
                    source TEXT,
                    created_at TEXT
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_scores_symbol ON opportunity_scores(symbol)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alerts_symbol ON alerts(symbol)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_universe_symbol ON universe(symbol)"
            )

    def upsert_price_history(
        self,
        symbol: str,
        history: pd.DataFrame,
        source: str,
        table: str = "price_history",
    ) -> None:
        if history.empty:
            return

        rows = []
        for index, row in history.iterrows():
            date_value = index.date().isoformat()
            close = float(row["Close"])
            volume = None
            if "Volume" in history.columns and pd.notna(row["Volume"]):
                volume = float(row["Volume"])
            rows.append((symbol, date_value, close, volume, source))

        with self._connect() as conn:
            conn.executemany(
                f"""
                INSERT OR REPLACE INTO {table} (symbol, date, close, volume, source)
                VALUES (?, ?, ?, ?, ?)
                """,
                rows,
            )

    def upsert_intraday_history(
        self, symbol: str, history: pd.DataFrame, source: str
    ) -> None:
        if history.empty:
            return

        rows = []
        for index, row in history.iterrows():
            ts_value = index.to_pydatetime().replace(tzinfo=None).isoformat()
            close = float(row["Close"])
            volume = None
            if "Volume" in history.columns and pd.notna(row["Volume"]):
                volume = float(row["Volume"])
            rows.append((symbol, ts_value, close, volume, source))

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO price_history_intraday
                (symbol, timestamp, close, volume, source)
                VALUES (?, ?, ?, ?, ?)
                """,
                rows,
            )

    def get_price_history(
        self, symbol: str, days: int = 260, table: str = "price_history"
    ) -> pd.DataFrame:
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT date, close, volume
                FROM {table}
                WHERE symbol = ?
                ORDER BY date DESC
                LIMIT ?
                """,
                (symbol, days),
            ).fetchall()

        if not rows:
            return pd.DataFrame()

        data = [dict(row) for row in rows]
        df = pd.DataFrame(data)
        df["date"] = pd.to_datetime(df["date"])
        df.set_index("date", inplace=True)
        df.rename(columns={"close": "Close", "volume": "Volume"}, inplace=True)
        return df.sort_index()

    def get_latest_price(self, symbol: str) -> Optional[float]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT close FROM price_history_intraday
                WHERE symbol = ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                (symbol,),
            ).fetchone()

        if row:
            return float(row["close"])
        return None

    def save_opportunity_scores(
        self, results: Iterable[Dict[str, Any]], profile: str
    ) -> None:
        timestamp = datetime.utcnow().isoformat()
        rows = []
        for result in results:
            signals_json = json.dumps(result.get("signals", {}), default=str)
            rows.append(
                (
                    result["ticker"],
                    timestamp,
                    result["score"],
                    profile,
                    result.get("quality"),
                    signals_json,
                )
            )

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO opportunity_scores
                (symbol, timestamp, score, profile, quality, signals_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def get_latest_score(self, symbol: str, profile: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT score, timestamp, signals_json
                FROM opportunity_scores
                WHERE symbol = ? AND profile = ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                (symbol, profile),
            ).fetchone()

        if not row:
            return None

        signals = json.loads(row["signals_json"]) if row["signals_json"] else {}
        return {
            "score": float(row["score"]),
            "timestamp": row["timestamp"],
            "signals": signals,
        }

    def get_latest_scores(self, profile: str, limit: int = 10) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            latest = conn.execute(
                """
                SELECT MAX(timestamp) as ts
                FROM opportunity_scores
                WHERE profile = ?
                """,
                (profile,),
            ).fetchone()

            if not latest or not latest["ts"]:
                return []

            rows = conn.execute(
                """
                SELECT symbol, score, quality, signals_json
                FROM opportunity_scores
                WHERE profile = ? AND timestamp = ?
                ORDER BY score DESC
                LIMIT ?
                """,
                (profile, latest["ts"], limit),
            ).fetchall()

        results = []
        for row in rows:
            results.append(
                {
                    "ticker": row["symbol"],
                    "score": float(row["score"]),
                    "quality": row["quality"],
                    "signals": json.loads(row["signals_json"])
                    if row["signals_json"]
                    else {},
                }
            )
        return results

    def get_latest_score_timestamp(self, profile: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT MAX(timestamp) as ts
                FROM opportunity_scores
                WHERE profile = ?
                """,
                (profile,),
            ).fetchone()

        if row and row["ts"]:
            return row["ts"]
        return None

    def save_alert(self, symbol: str, alert_type: str, payload: Dict[str, Any]) -> None:
        timestamp = datetime.utcnow().isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO alerts
                (symbol, timestamp, alert_type, payload_json)
                VALUES (?, ?, ?, ?)
                """,
                (symbol, timestamp, alert_type, json.dumps(payload)),
            )

    def get_last_alert(self, symbol: str, alert_type: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT timestamp FROM alerts
                WHERE symbol = ? AND alert_type = ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                (symbol, alert_type),
            ).fetchone()

        return row["timestamp"] if row else None

    def get_recent_alerts(self, limit: int = 5) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT symbol, timestamp, alert_type, payload_json
                FROM alerts
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        results = []
        for row in rows:
            payload = json.loads(row["payload_json"]) if row["payload_json"] else {}
            results.append(
                {
                    "symbol": row["symbol"],
                    "timestamp": row["timestamp"],
                    "alert_type": row["alert_type"],
                    "payload": payload,
                }
            )
        return results

    def is_universe_empty(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) as count FROM universe").fetchone()
        return not row or row["count"] == 0

    def seed_universe(self, symbols: List[str], source: str = "seed") -> None:
        if not symbols:
            return
        timestamp = datetime.utcnow().isoformat()
        cleaned = [symbol.strip().upper() for symbol in symbols if symbol.strip()]
        if not cleaned:
            return
        rows = [(symbol, "equity", source, timestamp) for symbol in cleaned]
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO universe (symbol, asset_type, source, created_at)
                VALUES (?, ?, ?, ?)
                """,
                rows,
            )

    def get_universe(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT symbol, asset_type, source FROM universe ORDER BY symbol ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def add_universe_symbol(
        self, symbol: str, asset_type: str = "equity", source: str = "manual"
    ) -> None:
        cleaned = symbol.strip().upper()
        if not cleaned:
            return
        timestamp = datetime.utcnow().isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO universe (symbol, asset_type, source, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (cleaned, asset_type, source, timestamp),
            )

    def remove_universe_symbol(self, symbol: str) -> None:
        cleaned = symbol.strip().upper()
        if not cleaned:
            return
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM universe WHERE symbol = ?",
                (cleaned,),
            )
