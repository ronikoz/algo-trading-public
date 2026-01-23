from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Dict, Optional, Tuple, TypeVar


T = TypeVar("T")


@dataclass
class CacheEntry:
    value: object
    timestamp: datetime


class TTLCache:
    def __init__(self, ttl_seconds: int = 300, maxsize: int = 512):
        self.ttl = timedelta(seconds=ttl_seconds)
        self.maxsize = maxsize
        self._store: "OrderedDict[str, CacheEntry]" = OrderedDict()

    def get(self, key: str) -> Optional[T]:
        entry = self._store.get(key)
        if not entry:
            return None
        if datetime.utcnow() - entry.timestamp > self.ttl:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return entry.value  # type: ignore[return-value]

    def set(self, key: str, value: T) -> T:
        self._store[key] = CacheEntry(value=value, timestamp=datetime.utcnow())
        self._store.move_to_end(key)
        self._prune()
        return value

    def get_or_set(self, key: str, loader: Callable[[], T]) -> T:
        cached = self.get(key)
        if cached is not None:
            return cached
        value = loader()
        return self.set(key, value)

    def _prune(self) -> None:
        while len(self._store) > self.maxsize:
            self._store.popitem(last=False)
