"""Dashboard pages shared helpers.

Pure helpers here take explicit inputs so they can be unit-tested without
Streamlit or the network. Collector calls go through st.cache_data wrappers
with a TTL; nothing is fabricated — failures are returned as-is.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd
import streamlit as st

from analysis.fundamental import analyse_stock
from analysis.market import market_overview
from analysis.technical import latest_indicators
from config.settings import DB_PATH, KR_STOCKS, US_STOCKS
from data.collectors.market import fetch_kr_history, fetch_us_history
from data.storage.db import connect

ALL_STOCKS = [(c, n, m) for c, n, m, _f, _y in KR_STOCKS + US_STOCKS]
NAME_TO_CODE = {n: (c, m) for c, n, m in ALL_STOCKS}
# (code, name, market) per market, for search / selection widgets.
KR_LIST = [(c, n, m) for c, n, m, _f, _y in KR_STOCKS]
US_LIST = [(c, n, m) for c, n, m, _f, _y in US_STOCKS]
UNIVERSE_TEXT = (
    f"검색 가능 종목: 설정된 한국 {len(KR_STOCKS)}종목 + 미국 {len(US_STOCKS)}종목, "
    f"총 {len(KR_STOCKS) + len(US_STOCKS)}종목"
)


@st.cache_data(ttl=900)
def get_overview():
    """Market overview (indices + macro), cached 15 minutes."""
    return market_overview()


@st.cache_data(ttl=900)
def get_history(code: str, market: str, start: str = "2025-06-01"):
    """Price history for one stock, cached 15 minutes."""
    if market == "KR":
        return fetch_kr_history(code, start)
    return fetch_us_history(code, start)


@st.cache_data(ttl=900)
def get_fundamentals(code: str, market: str, name: str):
    """Fundamental snapshot for one stock, cached 15 minutes."""
    return analyse_stock(code, market, name)


def filter_stocks(stocks: list[tuple[str, str, str]], query: str):
    """Substring filter on name or code (case-insensitive). Pure function."""
    q = (query or "").strip().lower()
    if not q:
        return list(stocks)
    return [s for s in stocks if q in s[1].lower() or q in s[0].lower()]


def build_stock_rows(stocks, market: str, fetch=None) -> pd.DataFrame:
    """One summary row per stock: latest close, 1-day change %, volume, RSI.

    ``fetch`` defaults to the cached collector wrapper; tests pass a fake
    that returns ``{"success": True, "data": <synthetic OHLCV frame>}``.
    Failed collections are shown as 수집 실패, never invented.
    """
    fetch = fetch or get_history
    rows = []
    for code, name, _m in stocks:
        res = fetch(code, market)
        if not res.get("success") or res.get("data") is None or len(res["data"]) < 2:
            rows.append({"종목": name, "코드": code, "종가": "수집 실패",
                         "전일 대비": "—", "거래량": "—", "RSI14": "—"})
            continue
        df = res["data"]
        close = df["Close"]
        chg = (float(close.iloc[-1]) / float(close.iloc[-2]) - 1) * 100
        ind = latest_indicators(df)
        rows.append({
            "종목": name, "코드": code,
            "종가": f"{float(close.iloc[-1]):,.2f}",
            "전일 대비": f"{chg:+.2f}%",
            "거래량": f"{float(df['Volume'].iloc[-1]):,.0f}",
            "RSI14": f"{ind['RSI14']:.1f}" if ind["RSI14"] is not None else "—",
        })
    return pd.DataFrame(rows)


def stock_news(conn, name: str, code: str, limit: int = 5) -> list[dict]:
    """Recent DB news whose title mentions the stock name or code."""
    cur = conn.execute(
        "SELECT title,published_at,source,url,summary,impact FROM news "
        "ORDER BY published_at DESC LIMIT 100")
    out = []
    for title, published_at, source, url, summary, impact in cur.fetchall():
        if name in (title or "") or code in (title or ""):
            out.append({"title": title, "published_at": published_at,
                        "source": source, "url": url, "summary": summary,
                        "impact": impact})
        if len(out) >= limit:
            break
    return out


def db_connection():
    return connect(DB_PATH)
