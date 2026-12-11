"""SQLite storage with dedup (INSERT OR REPLACE / unique keys) and safe failure
handling: a failed collection never deletes or overwrites existing rows.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,
    open REAL, high REAL, low REAL, close REAL, volume REAL,
    source TEXT,
    PRIMARY KEY (symbol, date)
);
CREATE TABLE IF NOT EXISTS indicators (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,
    sma5 REAL, sma20 REAL, sma60 REAL, sma120 REAL,
    ema12 REAL, ema26 REAL, rsi14 REAL,
    macd REAL, macd_signal REAL, macd_hist REAL,
    bb_mid REAL, bb_upper REAL, bb_lower REAL, bb_pctb REAL,
    volumema20 REAL, atr14 REAL,
    PRIMARY KEY (symbol, date)
);
CREATE TABLE IF NOT EXISTS fundamentals (
    symbol TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (symbol, collected_at)
);
CREATE TABLE IF NOT EXISTS news (
    url TEXT PRIMARY KEY,
    title TEXT, published_at TEXT, source TEXT, feed TEXT,
    summary TEXT, impact TEXT, impact_reason TEXT, collected_at TEXT
);
CREATE TABLE IF NOT EXISTS analysis_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    symbol TEXT,
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS watchlist (
    symbol TEXT PRIMARY KEY,
    name TEXT,
    market TEXT,
    added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT,
    alert_type TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    acknowledged INTEGER DEFAULT 0
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def save_prices(conn: sqlite3.Connection, symbol: str, df: pd.DataFrame, source: str) -> int:
    """Insert/replace OHLCV rows. Returns number of rows written."""
    if df is None or df.empty:
        return 0
    rows = []
    for idx, r in df.iterrows():
        rows.append((
            symbol, str(pd.to_datetime(idx).date()),
            _num(r.get("Open")), _num(r.get("High")), _num(r.get("Low")),
            _num(r.get("Close")), _num(r.get("Volume")), source,
        ))
    conn.executemany(
        "INSERT OR REPLACE INTO prices (symbol,date,open,high,low,close,volume,source)"
        " VALUES (?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    return len(rows)


def save_indicators(conn: sqlite3.Connection, symbol: str, df: pd.DataFrame) -> int:
    if df is None or df.empty:
        return 0
    rows = []
    for idx, r in df.iterrows():
        rows.append((
            symbol, str(pd.to_datetime(idx).date()),
            _num(r.get("SMA5")), _num(r.get("SMA20")), _num(r.get("SMA60")), _num(r.get("SMA120")),
            _num(r.get("EMA12")), _num(r.get("EMA26")), _num(r.get("RSI14")),
            _num(r.get("MACD")), _num(r.get("MACD_signal")), _num(r.get("MACD_hist")),
            _num(r.get("BB_mid")), _num(r.get("BB_upper")), _num(r.get("BB_lower")),
            _num(r.get("BB_pctB")), _num(r.get("VolumeMA20")), _num(r.get("ATR14")),
        ))
    conn.executemany(
        "INSERT OR REPLACE INTO indicators (symbol,date,sma5,sma20,sma60,sma120,"
        "ema12,ema26,rsi14,macd,macd_signal,macd_hist,bb_mid,bb_upper,bb_lower,"
        "bb_pctb,volumema20,atr14) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    return len(rows)


def save_fundamentals(conn: sqlite3.Connection, symbol: str, collected_at: str, payload: dict) -> None:
    conn.execute("INSERT OR REPLACE INTO fundamentals (symbol,collected_at,payload) VALUES (?,?,?)",
                 (symbol, collected_at, json.dumps(payload, ensure_ascii=False, default=str)))
    conn.commit()


def save_news(conn: sqlite3.Connection, items: list[dict]) -> int:
    rows = [(i.get("url"), i.get("title"), i.get("published_at"), i.get("source"),
             i.get("feed"), i.get("summary"), i.get("impact"), i.get("impact_reason"),
             i.get("collected_at")) for i in items if i.get("url")]
    conn.executemany(
        "INSERT OR IGNORE INTO news (url,title,published_at,source,feed,summary,"
        "impact,impact_reason,collected_at) VALUES (?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    return conn.total_changes


def save_analysis(conn: sqlite3.Connection, kind: str, symbol: str | None,
                  created_at: str, payload: dict) -> None:
    conn.execute("INSERT INTO analysis_results (kind,symbol,created_at,payload) VALUES (?,?,?,?)",
                 (kind, symbol, created_at, json.dumps(payload, ensure_ascii=False, default=str)))
    conn.commit()


def log_run(conn: sqlite3.Connection, job: str, started_at: str,
            finished_at: str | None, status: str, detail: str = "") -> None:
    conn.execute("INSERT INTO run_history (job,started_at,finished_at,status,detail)"
                 " VALUES (?,?,?,?,?)", (job, started_at, finished_at, status, detail))
    conn.commit()


def load_prices(conn: sqlite3.Connection, symbol: str, limit: int = 250) -> pd.DataFrame:
    df = pd.read_sql_query(
        "SELECT date, open AS Open, high AS High, low AS Low, close AS Close,"
        " volume AS Volume FROM prices WHERE symbol=? ORDER BY date DESC LIMIT ?",
        conn, params=(symbol, limit))
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date").sort_index()


def latest_news(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    cur = conn.execute("SELECT title,published_at,source,url,summary,impact,impact_reason"
                       " FROM news ORDER BY published_at DESC LIMIT ?", (limit,))
    cols = ["title", "published_at", "source", "url", "summary", "impact", "impact_reason"]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if pd.notna(f) else None
