"""
src/datalake/fx_service.py — Currency normalization service with 24h TTL cache and static fallback.
"""
from __future__ import annotations

import threading
import time
from typing import Dict

_STATIC_FX_TO_USD: Dict[str, float] = {
    "USD": 1.0,
    "INR": 0.0119,
    "EUR": 1.08,
    "GBP": 1.27,
    "CHF": 1.13,
    "JPY": 0.0066,
    "HKD": 0.128,
    "SGD": 0.745,
    "AUD": 0.655,
    "CAD": 0.725,
    "CNY": 0.138,
    "RMB": 0.138,
    "KRW": 0.00073,
    "BRL": 0.175,
    "SEK": 0.094,
    "DKK": 0.145,
    "AED": 0.2723,
    "SAR": 0.2666,
    "TWD": 0.031,
}

_FX_LOCK = threading.Lock()
_FX_CACHE: Dict[str, float] = dict(_STATIC_FX_TO_USD)
_FX_LAST_REFRESH: float = 0.0


def get_fx_to_usd(currency: str) -> float:
    code = (currency or "USD").strip().upper()
    return _FX_CACHE.get(code, _STATIC_FX_TO_USD.get(code, 1.0))


def convert_to_usd(amount: float, currency: str) -> float:
    return float(amount) * get_fx_to_usd(currency)


def refresh_fx_rates(force: bool = False) -> Dict[str, float]:
    """Optional non-blocking FX refresh via yfinance; falls back cleanly to static table."""
    global _FX_LAST_REFRESH
    now = time.time()
    if not force and (now - _FX_LAST_REFRESH) < 86400 and _FX_LAST_REFRESH > 0:
        return dict(_FX_CACHE)

    with _FX_LOCK:
        try:
            import yfinance as yf  # type: ignore

            pairs = {
                "INR": "INR=X",
                "EUR": "EURUSD=X",
                "GBP": "GBPUSD=X",
                "JPY": "JPY=X",
                "CHF": "CHF=X",
                "CAD": "CAD=X",
                "AUD": "AUD=X",
                "SGD": "SGD=X",
                "HKD": "HKD=X",
            }
            tickers_obj = yf.Tickers(" ".join(pairs.values()))
            for code, sym in pairs.items():
                try:
                    t = tickers_obj.tickers.get(sym)
                    px = float(getattr(t.fast_info, "last_price", 0.0) or 0.0) if t else 0.0
                    if px > 0:
                        if sym.endswith("USD=X"):
                            _FX_CACHE[code] = px
                        else:
                            _FX_CACHE[code] = 1.0 / px
                except Exception:
                    continue
            _FX_LAST_REFRESH = now
        except Exception:
            _FX_LAST_REFRESH = now
    return dict(_FX_CACHE)
