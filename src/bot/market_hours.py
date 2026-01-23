from datetime import datetime, time
from typing import Optional
from zoneinfo import ZoneInfo

try:
    import pandas_market_calendars as mcal
except Exception:  # pragma: no cover - optional fallback
    mcal = None


class MarketHours:
    def __init__(self, calendar: str = "NYSE", tz: str = "America/New_York"):
        self.tz = ZoneInfo(tz)
        self.calendar = mcal.get_calendar(calendar) if mcal else None

    def is_market_open(self, now: Optional[datetime] = None) -> bool:
        current = now or datetime.now(self.tz)
        if self.calendar:
            schedule = self.calendar.schedule(
                start_date=current.date(), end_date=current.date()
            )
            if schedule.empty:
                return False
            open_time = schedule.iloc[0]["market_open"].tz_convert(self.tz)
            close_time = schedule.iloc[0]["market_close"].tz_convert(self.tz)
            return open_time <= current <= close_time

        if current.weekday() >= 5:
            return False
        market_open = datetime.combine(current.date(), time(9, 30), tzinfo=self.tz)
        market_close = datetime.combine(current.date(), time(16, 0), tzinfo=self.tz)
        return market_open <= current <= market_close
