"""Phase A data collection run.

Collects KR/US indices, stocks and macro data plus news, stores everything in
SQLite and writes a JSON snapshot with full provenance (source, collection
time, data timestamp, currency, status). Failures are recorded, never
fabricated. Run: .venv/bin/python scripts/collect_phase_a.py
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

from analysis.technical import compute_all, latest_indicators  # noqa: E402
from config.settings import (  # noqa: E402
    DATA_DIR, DB_PATH, KR_STOCKS, MACRO_SYMBOLS, US_STOCKS,
)
from data.collectors.market import (  # noqa: E402
    fetch_kr_history, fetch_kr_listing, fetch_quote, fetch_us_history,
)
from data.collectors.news import fetch_rss_news  # noqa: E402
from data.storage.db import (  # noqa: E402
    connect, log_run, save_fundamentals, save_indicators, save_news,
    save_prices,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("phase_a")

START = "2025-06-01"


def collect_kr_index(code: str, name: str) -> dict:
    """KOSPI/KOSDAQ via FinanceDataReader index codes KS11/KQ11."""
    import FinanceDataReader as fdr

    collected_at = datetime.now(timezone.utc).isoformat()
    try:
        df = fdr.DataReader(code, START)
        df.columns = [str(c).strip().title() for c in df.columns]
        return {"symbol": code, "name": name, "success": True, "source": "FinanceDataReader",
                "collected_at": collected_at, "data_timestamp": str(df.index[-1]),
                "currency": "KRW", "status": "close", "rows": len(df),
                "last_close": float(df["Close"].iloc[-1]), "data": df, "error": None}
    except Exception as exc:  # noqa: BLE001
        return {"symbol": code, "name": name, "success": False, "source": "FinanceDataReader",
                "collected_at": collected_at, "data_timestamp": None, "currency": None,
                "status": "failed", "rows": 0, "data": None, "error": str(exc)[:300]}


def main() -> dict:
    started = datetime.now(timezone.utc).isoformat()
    conn = connect(DB_PATH)
    snapshot: dict = {"phase": "A", "started_at": started, "indices": {}, "stocks": {},
                      "macro": {}, "news": {}, "kr_listing": {}, "failures": []}

    # --- KR indices ---
    for code, name in (("KS11", "KOSPI"), ("KQ11", "KOSDAQ")):
        r = collect_kr_index(code, name)
        snapshot["indices"][name] = {k: v for k, v in r.items() if k != "data"}
        if r["success"]:
            save_prices(conn, code, r["data"], r["source"])
            logger.info("%s last close %s", name, r["last_close"])
        else:
            snapshot["failures"].append({"item": name, "error": r["error"]})

    # --- KR listing ---
    listing = fetch_kr_listing()
    snapshot["kr_listing"] = {k: v for k, v in listing.items() if k != "data"}
    logger.info("KRX listing rows: %s", listing.get("count"))

    # --- KR stocks ---
    for code, name, market, _f, _y in KR_STOCKS:
        r = fetch_kr_history(code, START)
        entry = {k: v for k, v in r.items() if k != "data"}
        entry["name"] = name
        if r["success"]:
            df = compute_all(r["data"])
            save_prices(conn, code, r["data"], r["source"])
            save_indicators(conn, code, df)
            entry["indicators"] = latest_indicators(r["data"])
            q = fetch_quote(code, "KR")
            entry["quote"] = q
            save_fundamentals(conn, code, q.get("collected_at", started), q)
            logger.info("KR %s %s close %s", code, name, r["last_close"])
        else:
            snapshot["failures"].append({"item": f"KR {code}", "error": r["error"]})
        snapshot["stocks"][code] = entry

    # --- US indices ---
    for sym, name in (("^GSPC", "S&P 500"), ("^IXIC", "NASDAQ"), ("^DJI", "Dow Jones")):
        r = fetch_us_history(sym, START)
        entry = {k: v for k, v in r.items() if k != "data"}
        entry["name"] = name
        if r["success"]:
            save_prices(conn, sym, r["data"], r["source"])
            logger.info("%s last close %s", name, r["last_close"])
        else:
            snapshot["failures"].append({"item": name, "error": r["error"]})
        snapshot["indices"][name] = entry

    # --- US stocks ---
    for sym, name, market, _f, _y in US_STOCKS:
        r = fetch_us_history(sym, START)
        entry = {k: v for k, v in r.items() if k != "data"}
        entry["name"] = name
        if r["success"]:
            df = compute_all(r["data"])
            save_prices(conn, sym, r["data"], r["source"])
            save_indicators(conn, sym, df)
            entry["indicators"] = latest_indicators(r["data"])
            q = fetch_quote(sym, "US")
            entry["quote"] = q
            save_fundamentals(conn, sym, q.get("collected_at", started), q)
            logger.info("US %s %s close %s", sym, name, r["last_close"])
        else:
            snapshot["failures"].append({"item": f"US {sym}", "error": r["error"]})
        snapshot["stocks"][sym] = entry

    # --- Macro ---
    for sym, name, _kind in MACRO_SYMBOLS:
        q = fetch_quote(sym, "US")
        snapshot["macro"][name] = q
        if not q.get("success"):
            snapshot["failures"].append({"item": f"macro {name}", "error": q.get("error")})
        else:
            logger.info("macro %s = %s", name, q.get("current_price"))

    # --- News ---
    news = fetch_rss_news(max_per_feed=10)
    snapshot["news"] = {k: v for k, v in news.items() if k != "items"}
    snapshot["news"]["items"] = news.get("items", [])[:20]
    if news.get("items"):
        save_news(conn, news["items"])
    logger.info("news items: %s (failures: %s)", news.get("count"), len(news.get("failures", [])))

    finished = datetime.now(timezone.utc).isoformat()
    snapshot["finished_at"] = finished
    snapshot["failures_count"] = len(snapshot["failures"])
    out_path = DATA_DIR / "phase_a_snapshot.json"
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, default=str),
                        encoding="utf-8")
    log_run(conn, "phase_a_collect", started, finished,
            "completed" if not snapshot["failures"] else "partial",
            f"failures={len(snapshot['failures'])}")
    conn.close()
    logger.info("Phase A collection done. failures=%d snapshot=%s",
                len(snapshot["failures"]), out_path)
    return snapshot


if __name__ == "__main__":
    main()
