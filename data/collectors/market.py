"""Market data collection.

Primary sources (both keyless):
- Korean stocks/indices: FinanceDataReader (KRX/Naver data) — primary.
- US stocks/indices/macro: yfinance (Yahoo Finance) — primary.
- Each source falls back to the other when it fails.

Every result records: source, collected_at (UTC), data timestamp, currency,
real-time/delayed/close status, and success. Failures are recorded, never
filled with invented values.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import pandas as pd

from config.settings import (KR_STOCKS, MAX_RETRIES, RETRY_BACKOFF_SECONDS,
                             YF_RATE_LIMIT_DELAY)

logger = logging.getLogger(__name__)

# Verified Yahoo Finance symbols for the Korean universe
# (KOSPI -> .KS, KOSDAQ -> .KQ). Yahoo returns 404 for the wrong suffix,
# so the stock's own market suffix must be tried first.
_KR_YAHOO_MAP = {code: yahoo for code, _name, _market, _fdr, yahoo in KR_STOCKS}
# FDR index codes used by the KR report -> Yahoo Finance index symbols.
_KR_INDEX_YAHOO = {"KS11": "^KS11", "KQ11": "^KQ11"}


def _kr_yahoo_candidates(code: str) -> list[str]:
    """Yahoo Finance symbol candidates for a Korean code, best first.

    - Known KR_STOCKS codes use their verified symbol first (.KQ for
      KOSDAQ, .KS for KOSPI) with the alternate suffix as a fallback.
    - FDR index codes KS11/KQ11 map to Yahoo's ^KS11/^KQ11.
    - Unknown 6-digit codes try .KS then .KQ.
    - Anything else (US/global symbols) is returned unchanged.
    """
    c = str(code).strip().upper()
    if c in _KR_INDEX_YAHOO:
        return [_KR_INDEX_YAHOO[c]]
    if not c.isdigit():
        return [c]
    mapped = _KR_YAHOO_MAP.get(c)
    if mapped:
        alt_suffix = ".KQ" if mapped.endswith(".KS") else ".KS"
        return [mapped, mapped[:-3] + alt_suffix]
    return [f"{c}.KS", f"{c}.KQ"]


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _retry(fn, label: str):
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - record and retry
            last_exc = exc
            logger.warning("%s attempt %d/%d failed: %s", label, attempt, MAX_RETRIES, exc)
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    raise last_exc


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise an OHLCV frame to columns Open/High/Low/Close/Volume."""
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        # yfinance 1.x returns (price field, ticker) MultiIndex columns
        # even for a single-ticker download — keep the price field level.
        df.columns = [str(c[0]) for c in df.columns]
    df.columns = [str(c).strip().title() for c in df.columns]
    rename = {"Adj Close": "Adjclose", "Adj_Close": "Adjclose"}
    df = df.rename(columns=rename)
    keep = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    out = df[keep].copy()
    out.index = pd.to_datetime(out.index)
    out = out.sort_index()
    return out


def fetch_kr_history(code: str, start: str) -> dict:
    """Korean stock history via FinanceDataReader (primary) / yfinance (fallback).

    FDR is tried with the plain code (KRX/Naver default), then with the
    explicit Naver source (``NAVER:<code>``). Only when both return
    nothing does the yfinance fallback run, trying the stock's own market
    suffix first (.KQ for KOSDAQ, .KS for KOSPI) and the other suffix as
    a second chance.
    """
    collected_at = _now_utc()
    try:
        import FinanceDataReader as fdr
    except Exception as exc:  # noqa: BLE001
        fdr = None
        logger.warning("FDR import failed for %s: %s", code, exc)
    if fdr is not None:
        for fdr_symbol in (code, f"NAVER:{code}"):
            try:
                df = _retry(lambda s=fdr_symbol: fdr.DataReader(s, start),
                            f"FDR {fdr_symbol}")
                df = _normalise(df)
                if not df.empty:
                    return _ok(df, "FinanceDataReader", collected_at, "KRW", "close")
                logger.warning("FDR %s returned no rows for %s", fdr_symbol, code)
            except Exception as exc:  # noqa: BLE001
                logger.warning("FDR %s failed: %s", fdr_symbol, exc)
    try:
        import yfinance as yf
    except Exception as exc:  # noqa: BLE001
        logger.warning("yfinance import failed for %s: %s", code, exc)
        return _fail(code, collected_at, "FinanceDataReader+yfinance",
                     error=str(exc)[:300])
    for yahoo_symbol in _kr_yahoo_candidates(code):
        try:
            time.sleep(YF_RATE_LIMIT_DELAY)
            df = _retry(
                lambda s=yahoo_symbol: yf.download(s, start=start, progress=False,
                                                   auto_adjust=False),
                f"yfinance {yahoo_symbol}",
            )
            df = _normalise(df)
            if not df.empty:
                return _ok(df, "yfinance", collected_at, "KRW", "close")
            logger.warning("yfinance %s returned no rows for %s", yahoo_symbol, code)
        except Exception as exc:  # noqa: BLE001
            logger.warning("yfinance %s failed: %s", yahoo_symbol, exc)
    return _fail(code, collected_at, "FinanceDataReader+yfinance")


def fetch_us_history(symbol: str, start: str) -> dict:
    """US stock/index history via yfinance (primary) / FinanceDataReader (fallback)."""
    collected_at = _now_utc()
    try:
        import yfinance as yf

        time.sleep(YF_RATE_LIMIT_DELAY)
        df = _retry(
            lambda: yf.download(symbol, start=start, progress=False, auto_adjust=False),
            f"yfinance {symbol}",
        )
        df = _normalise(df)
        if not df.empty:
            return _ok(df, "yfinance", collected_at, "USD", "close")
    except Exception as exc:  # noqa: BLE001
        logger.warning("yfinance %s failed: %s", symbol, exc)
    try:
        import FinanceDataReader as fdr

        df = _retry(lambda: fdr.DataReader(symbol, start), f"FDR {symbol}")
        df = _normalise(df)
        if not df.empty:
            return _ok(df, "FinanceDataReader", collected_at, "USD", "close")
    except Exception as exc:  # noqa: BLE001
        logger.warning("FDR %s failed: %s", symbol, exc)
    return _fail(symbol, collected_at, "yfinance+FinanceDataReader")


def fetch_quote(symbol: str, market: str) -> dict:
    """Latest quote + fundamentals via yfinance Ticker.info (best effort).

    KR tickers often return no info from Yahoo; those fields stay None and
    are reported as unavailable, never invented. When DART_API_KEY is set,
    missing KR PER/PBR/EPS are filled from DART annual reports instead
    (see data/collectors/dart.py); without a key that step is a no-op.
    """
    collected_at = _now_utc()
    # Korean tickers are 6-digit codes; everything else is a US/global symbol.
    # (Callers pass either "KR"/"US" or an exchange name such as "NASDAQ".)
    # 6-digit KR codes try their own market's Yahoo suffix first (.KQ for
    # KOSDAQ, .KS for KOSPI), with the other suffix only as a fallback.
    candidates = _kr_yahoo_candidates(symbol) if symbol.isdigit() else [symbol]
    try:
        import yfinance as yf

        info = None
        last_exc = None
        for yahoo_symbol in candidates:
            time.sleep(YF_RATE_LIMIT_DELAY)
            try:
                info = _retry(lambda s=yahoo_symbol: yf.Ticker(s).info,
                              f"yfinance info {yahoo_symbol}")
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning("yfinance info %s failed: %s", yahoo_symbol, exc)
                info = None
                continue
            if info:
                break
            logger.warning("yfinance info %s returned no data", yahoo_symbol)
        if not info:
            return _dart_only_quote(symbol, collected_at) or \
                _fail(symbol, collected_at, "yfinance",
                      error=str(last_exc)[:300] if last_exc else "empty result")
        quote = {
            "symbol": symbol,
            "success": True,
            "source": "yfinance",
            "collected_at": collected_at,
            "currency": info.get("currency"),
            "status": "delayed",
            "current_price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "open": info.get("regularMarketOpen"),
            "day_high": info.get("regularMarketDayHigh"),
            "day_low": info.get("regularMarketDayLow"),
            "volume": info.get("regularMarketVolume"),
            "market_cap": info.get("marketCap"),
            "trailing_pe": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "price_to_book": info.get("priceToBook"),
            "trailing_eps": info.get("trailingEps"),
            "forward_eps": info.get("forwardEps"),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
            "dividend_yield": info.get("dividendYield"),
            "beta": info.get("beta"),
            "long_name": info.get("longName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "error": None,
        }
        if symbol.isdigit():
            from data.collectors.dart import enrich_kr_quote
            quote = enrich_kr_quote(quote)
        return quote
    except Exception as exc:  # noqa: BLE001
        logger.warning("quote %s failed: %s", symbol, exc)
        return _dart_only_quote(symbol, collected_at) or \
            _fail(symbol, collected_at, "yfinance", error=str(exc)[:300])


def _dart_only_quote(symbol: str, collected_at: str) -> dict | None:
    """KR fundamentals-only quote from DART when Yahoo has nothing.

    Returns None (caller keeps the original failure) when DART is not
    configured or has no data. Price-derived fields stay None without a
    price; EPS and the underlying financials are still reported.
    """
    if not symbol.isdigit():
        return None
    try:
        from data.collectors.dart import dart_api_key, fetch_dart_fundamentals
        if not dart_api_key():
            return None
        dart = fetch_dart_fundamentals(symbol)
    except Exception:  # noqa: BLE001 - DART must never break quote collection
        logger.exception("DART fallback failed for %s", symbol)
        return None
    if not dart.get("success"):
        return None
    return {
        "symbol": symbol, "success": True, "source": "DART Open API",
        "collected_at": collected_at, "currency": "KRW",
        "status": "annual_report", "current_price": None,
        "market_cap": None,
        "trailing_pe": dart.get("trailing_pe"),
        "forward_pe": None,
        "price_to_book": dart.get("price_to_book"),
        "trailing_eps": dart.get("trailing_eps"),
        "forward_eps": None,
        "fifty_two_week_high": None, "fifty_two_week_low": None,
        "dividend_yield": None, "beta": None,
        "fundamentals_source": "DART Open API (연간 사업보고서)",
        "dart": dart, "error": None,
    }


def fetch_kr_listing() -> dict:
    """Full KRX listing via FinanceDataReader."""
    collected_at = _now_utc()
    try:
        import FinanceDataReader as fdr

        df = _retry(lambda: fdr.StockListing("KRX"), "FDR KRX listing")
        return {
            "success": True,
            "source": "FinanceDataReader",
            "collected_at": collected_at,
            "count": len(df),
            "data": df,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001
        return {"success": False, "source": "FinanceDataReader", "collected_at": collected_at,
                "count": 0, "data": None, "error": str(exc)[:300]}


def _ok(df: pd.DataFrame, source: str, collected_at: str, currency: str, status: str) -> dict:
    last = df.iloc[-1]
    return {
        "success": True,
        "source": source,
        "collected_at": collected_at,
        "data_timestamp": str(df.index[-1]),
        "currency": currency,
        "status": status,
        "rows": len(df),
        "last_close": float(last["Close"]),
        "last_open": float(last["Open"]),
        "last_high": float(last["High"]),
        "last_low": float(last["Low"]),
        "last_volume": float(last["Volume"]),
        "data": df,
        "error": None,
    }


def _fail(symbol: str, collected_at: str, source: str, error: str = "empty result") -> dict:
    return {
        "symbol": symbol,
        "success": False,
        "source": source,
        "collected_at": collected_at,
        "data_timestamp": None,
        "currency": None,
        "status": "failed",
        "rows": 0,
        "data": None,
        "error": error,
    }
