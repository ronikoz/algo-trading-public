import os
from dataclasses import dataclass


@dataclass
class BotConfig:
    db_path: str
    universe_file: str
    profile: str
    scan_interval_min: int
    alert_score_threshold: float
    alert_score_delta: float
    alert_dedupe_hours: int
    iv_top_n: int
    scan_limit: int
    telegram_token: str
    telegram_chat_id: str

    @classmethod
    def from_env(cls) -> "BotConfig":
        return cls(
            db_path=os.getenv("DB_PATH", "data/history.db"),
            universe_file=os.getenv("UNIVERSE_FILE", "data/universe_default.txt"),
            profile=os.getenv("PROFILE", "balanced"),
            scan_interval_min=int(os.getenv("SCAN_INTERVAL_MIN", "60")),
            alert_score_threshold=float(os.getenv("ALERT_SCORE_THRESHOLD", "75")),
            alert_score_delta=float(os.getenv("ALERT_SCORE_DELTA", "10")),
            alert_dedupe_hours=int(os.getenv("ALERT_DEDUPE_HOURS", "6")),
            iv_top_n=int(os.getenv("IV_TOP_N", "10")),
            scan_limit=int(os.getenv("SCAN_LIMIT", "10")),
            telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
        )
