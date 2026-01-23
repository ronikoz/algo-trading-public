from dataclasses import dataclass
from typing import Optional, Protocol

from src.models.crypto_provider import CCXTProvider
from src.models.data_provider import DataProvider, YFinanceProvider
from src.models.ib_client import get_ib_client, is_ibkr_available
from src.models.ib_provider import IBKRProvider


class SupportsDisconnect(Protocol):
    def disconnect(self) -> None: ...


@dataclass
class ProviderContext:
    provider: DataProvider
    client: Optional[SupportsDisconnect] = None


def is_crypto_ticker(ticker: str) -> bool:
    symbol = ticker.upper().strip()
    return "/" in symbol or symbol.endswith("USDT") or symbol.endswith("USD")


def get_provider_context(ticker: str, source: str = "auto") -> ProviderContext:
    source = source.lower().strip()

    if source == "crypto":
        return ProviderContext(provider=CCXTProvider())
    if source == "equity":
        return ProviderContext(provider=YFinanceProvider())
    if source == "ibkr":
        return _get_ibkr_context()
    if source == "auto":
        if is_crypto_ticker(ticker):
            return ProviderContext(provider=CCXTProvider())
        return ProviderContext(provider=YFinanceProvider())

    raise ValueError(f"Unknown data source: {source}")


def _get_ibkr_context() -> ProviderContext:
    if not is_ibkr_available():
        raise ImportError("ib_insync is not installed. Use requirements-ibkr.txt")

    client = get_ib_client()
    if not client:
        raise ConnectionError("IBKR connection failed.")

    return ProviderContext(provider=IBKRProvider(client), client=client)
