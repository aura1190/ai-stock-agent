"""Market-level summary: indices, macro indicators and breadth.

Built only from fetched history/quote data. Each section records its source
and the data timestamp so the reader can check freshness.
"""
from __future__ import annotations

from datetime import datetime, timezone

from data.collectors.market import fetch_quote, fetch_us_history


KR_INDEX_FDR = {"^KS11": "KS11", "^KQ11": "KQ11"}


def _fetch_kr_index(fdr_code: str, start: str) -> dict:
    """KOSPI/KOSDAQ via FinanceDataReader (yfinance returns NaN for ^KS11/^KQ11)."""
    import FinanceDataReader as fdr
    from datetime import datetime, timezone

    collected_at = datetime.now(timezone.utc).isoformat()
    try:
        df = fdr.DataReader(fdr_code, start)
        df.columns = [str(c).strip().title() for c in df.columns]
        return {"success": True, "source": "FinanceDataReader", "collected_at": collected_at,
                "data_timestamp": str(df.index[-1]), "currency": "KRW", "status": "close",
                "rows": len(df), "data": df, "error": None}
    except Exception as exc:  # noqa: BLE001
        return {"success": False, "source": "FinanceDataReader", "collected_at": collected_at,
                "data_timestamp": None, "currency": None, "status": "failed",
                "rows": 0, "data": None, "error": str(exc)[:300]}


def index_snapshot(symbol: str, name: str, start: str = "2026-01-01") -> dict:
    """One index: latest close, 1-day / 5-day / 20-day change, source info."""
    if symbol in KR_INDEX_FDR:
        res = _fetch_kr_index(KR_INDEX_FDR[symbol], start)
    else:
        res = fetch_us_history(symbol, start)
    if not res.get("success"):
        return {"symbol": symbol, "name": name, "success": False,
                "source": res.get("source"), "collected_at": res.get("collected_at"),
                "error": res.get("error")}
    df = res["data"]
    close = df["Close"]
    out = {
        "symbol": symbol, "name": name, "success": True,
        "source": res["source"], "collected_at": res["collected_at"],
        "data_timestamp": res["data_timestamp"], "currency": res["currency"],
        "status": res["status"],
        "last_close": round(float(close.iloc[-1]), 2),
        "as_of": str(close.index[-1].date()),
    }
    for label, n in (("change_1d_pct", 1), ("change_5d_pct", 5), ("change_20d_pct", 20)):
        if len(close) > n:
            out[label] = round((float(close.iloc[-1]) / float(close.iloc[-1 - n]) - 1) * 100, 2)
        else:
            out[label] = None
    return out


def market_overview() -> dict:
    """KR + US indices and macro snapshot."""
    from config.settings import KR_INDICES, MACRO_SYMBOLS, US_INDICES

    now = datetime.now(timezone.utc).isoformat()
    overview = {"generated_at": now, "indices": {}, "macro": {}, "notes": []}
    for name, sym in {**KR_INDICES, **US_INDICES}.items():
        # KR indices come from yfinance here; FDR fallback lives in fetch_us_history.
        overview["indices"][name] = index_snapshot(sym, name)
    for sym, name, _kind in MACRO_SYMBOLS:
        q = fetch_quote(sym, "US")
        overview["macro"][name] = {
            "symbol": sym, "success": q.get("success"),
            "value": q.get("current_price"), "source": q.get("source"),
            "collected_at": q.get("collected_at"),
            "error": q.get("error"),
        }
    ok = [v for v in overview["indices"].values() if v.get("success")]
    if len(ok) < len(overview["indices"]):
        overview["notes"].append("일부 지수 데이터를 가져오지 못했습니다. 각 항목의 error를 확인하세요.")
    return overview
