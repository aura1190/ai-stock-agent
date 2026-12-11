"""Repository — data.storage.db 위의 얇은 조회/저장 래퍼.

쓰기 함수는 data.storage.db의 것을 그대로 재노출한다(로직 중복 금지).
이 파일이 새로 추가하는 것은 조회 헬퍼뿐이다.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from data.storage.db import (  # noqa: F401  (래퍼로 재노출)
    connect,
    latest_news,
    load_prices,
    log_run,
    save_analysis,
    save_fundamentals,
    save_indicators,
    save_news,
    save_prices,
)
from database.models import Alert, FundamentalRecord, NewsItem, RunRecord, StockInfo, WatchlistItem

__all__ = [
    "connect", "latest_news", "load_prices", "log_run", "save_analysis",
    "save_fundamentals", "save_indicators", "save_news", "save_prices",
    "get_stock_info", "upsert_stock_info", "list_watchlist",
    "list_watchlist_with_latest", "recent_errors", "last_collection",
    "list_alerts", "latest_fundamentals",
]


def _resolve_conn_and_symbol(conn, symbol):
    """get_stock_info(conn, symbol)와 get_stock_info(symbol) 모두 지원."""
    if symbol is None:
        if isinstance(conn, str):
            symbol, conn = conn, None
        else:
            raise TypeError("get_stock_info에는 symbol이 필요합니다")
    if conn is None:
        from config.settings import DB_PATH

        conn = connect(DB_PATH)
        close_after = True
    else:
        close_after = False
    return conn, symbol, close_after


def get_stock_info(conn, symbol: str | None = None) -> StockInfo | None:
    """stocks 테이블에서 종목 기본 정보를 조회한다.

    stocks 테이블이 없으면(마이그레이션 전) None을 반환하고,
    stocks에 없으면 watchlist에 등록된 이름/시장 정보로 채워 반환한다.
    어디에도 없으면 None이다.
    """
    conn, symbol, close_after = _resolve_conn_and_symbol(conn, symbol)
    try:
        has_stocks = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='stocks'"
        ).fetchone()[0] > 0
        if has_stocks:
            row = conn.execute(
                "SELECT symbol, name, market, sector, currency, updated_at"
                " FROM stocks WHERE symbol=?", (symbol,)
            ).fetchone()
            if row:
                return StockInfo(*row)
        row = conn.execute(
            "SELECT symbol, name, market FROM watchlist WHERE symbol=?", (symbol,)
        ).fetchone()
        if row:
            return StockInfo(symbol=row[0], name=row[1], market=row[2])
        return None
    finally:
        if close_after:
            conn.close()


def upsert_stock_info(conn: sqlite3.Connection, info: StockInfo) -> None:
    """stocks 테이블에 종목 정보를 저장한다(중복 시 덮어씀)."""
    from database.manager import migrate

    migrate(conn)
    conn.execute(
        "INSERT OR REPLACE INTO stocks (symbol, name, market, sector, currency, updated_at)"
        " VALUES (?,?,?,?,?,?)",
        (info.symbol, info.name, info.market, info.sector, info.currency, info.updated_at),
    )
    conn.commit()


def list_watchlist(conn: sqlite3.Connection) -> list[WatchlistItem]:
    rows = conn.execute(
        "SELECT symbol, name, market, added_at FROM watchlist ORDER BY added_at"
    ).fetchall()
    return [WatchlistItem(*r) for r in rows]


def list_watchlist_with_latest(conn: sqlite3.Connection) -> list[dict]:
    """관심 종목마다 저장된 최신 종가와 전일 대비 변동률을 붙여 반환한다.

    prices에 행이 없으면 latest_close/latest_date/change_pct는 None이다.
    값은 저장된 데이터에서만 계산하며, 없으면 만들지 않는다.
    반환: {symbol, name, market, added_at, latest_close, latest_date,
           prev_close, change_pct}
    """
    out: list[dict] = []
    for item in list_watchlist(conn):
        rows = conn.execute(
            "SELECT date, close FROM prices WHERE symbol=? ORDER BY date DESC LIMIT 2",
            (item.symbol,),
        ).fetchall()
        latest_close = rows[0][1] if rows else None
        latest_date = rows[0][0] if rows else None
        prev_close = rows[1][1] if len(rows) > 1 else None
        change_pct = None
        if latest_close is not None and prev_close:
            change_pct = round((latest_close / prev_close - 1) * 100, 2)
        out.append({
            "symbol": item.symbol, "name": item.name, "market": item.market,
            "added_at": item.added_at, "latest_close": latest_close,
            "latest_date": latest_date, "prev_close": prev_close,
            "change_pct": change_pct,
        })
    return out


def recent_errors(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    """실패/부분 실패로 기록된 최근 실행 기록을 반환한다.

    run_history의 status가 'completed'/'success'/'ok'가 아닌 행을
    최근 순으로 가져온다. ('failed', 'partial' 등)
    """
    rows = conn.execute(
        "SELECT id, job, started_at, finished_at, status, detail FROM run_history"
        " WHERE status NOT IN ('completed', 'success', 'ok')"
        " ORDER BY id DESC LIMIT ?", (limit,),
    ).fetchall()
    cols = ["id", "job", "started_at", "finished_at", "status", "detail"]
    return [dict(zip(cols, r)) for r in rows]


def last_collection(conn: sqlite3.Connection, job: str) -> dict | None:
    """해당 job의 가장 최근 실행 기록을 반환한다. 없으면 None이다."""
    row = conn.execute(
        "SELECT id, job, started_at, finished_at, status, detail FROM run_history"
        " WHERE job=? ORDER BY id DESC LIMIT 1", (job,),
    ).fetchone()
    if row is None:
        return None
    cols = ["id", "job", "started_at", "finished_at", "status", "detail"]
    return dict(zip(cols, row))


def list_alerts(conn: sqlite3.Connection, limit: int = 20) -> list[Alert]:
    rows = conn.execute(
        "SELECT id, symbol, alert_type, message, created_at, acknowledged"
        " FROM alerts ORDER BY id DESC LIMIT ?", (limit,),
    ).fetchall()
    return [Alert(id=r[0], symbol=r[1], alert_type=r[2], message=r[3],
                  created_at=r[4], acknowledged=bool(r[5])) for r in rows]


def latest_fundamentals(conn: sqlite3.Connection, symbol: str) -> FundamentalRecord | None:
    row = conn.execute(
        "SELECT symbol, collected_at, payload FROM fundamentals"
        " WHERE symbol=? ORDER BY collected_at DESC LIMIT 1", (symbol,),
    ).fetchone()
    if row is None:
        return None
    try:
        payload = json.loads(row[2]) if row[2] else {}
    except (TypeError, ValueError):
        payload = {}
    return FundamentalRecord(symbol=row[0], collected_at=row[1], payload=payload)


def latest_news_items(conn: sqlite3.Connection, limit: int = 20) -> list[NewsItem]:
    return [NewsItem(**n) for n in latest_news(conn, limit)]
