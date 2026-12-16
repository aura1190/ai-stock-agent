"""Daily data collection for the Instagram report.

Reuses the existing collectors and analysis modules; nothing here invents
values. Every number carries its data reference date (as_of) and source.
Missing data is recorded as missing (success=False / value None) and the
cards render it as "데이터 없음" — never a made-up number.

Strict market separation — each set contains ONLY its own market:
- KR set ("kr", 한국 주식 세트): ONLY Korean content — KOSPI, KOSDAQ,
  Korean stocks, USD/KRW. No US indices, no US stocks, no US news.
  Basis: the Korean close on the report date (15:30 KST).
- US set ("us", 미국 주식 세트): ONLY US content — S&P 500, NASDAQ,
  Dow Jones, US stocks, VIX, US 10Y Treasury Yield, US news.
  No Korean indices, no Korean stocks, no Korean content.
  Basis: yesterday's US close — the last completed US session before
  the report date (16:00 EST). This set can be generated any time;
  it never waits for today's US close and never uses an intraday bar.

The per-value reference dates are recorded in the run log (data_basis);
they are NOT printed on the cards.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, time as dtime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from analysis.technical import latest_indicators
from config.settings import KR_INDICES, KR_STOCKS, US_INDICES, US_STOCKS
from data.collectors.market import fetch_kr_history, fetch_us_history
from data.collectors.news import fetch_rss_news

logger = logging.getLogger(__name__)

# Set labels shown on the cards (the only set text allowed on cards).
SET_LABELS = {"kr": "한국 기준", "us": "미국 기준"}
BASES = ("kr", "us")

US_CLOSE_ET = dtime(16, 0)  # US regular session close, 16:00 Eastern
ET = ZoneInfo("America/New_York")


class USCloseNotAvailableError(RuntimeError):
    """Kept for compatibility; the current US set uses yesterday's close,
    so collection no longer waits for today's US close."""


def us_close_available(date_str: str, now: datetime | None = None) -> bool:
    """True once the US regular session has closed on ``date_str``.

    Retained as a helper (e.g. for future same-day-close collection);
    the current US set uses the previous session's close and does not
    call this. For any past date the close is always available.
    """
    now = now or datetime.now(ET)
    if now.tzinfo is None:
        now = now.replace(tzinfo=ET)
    today_et = now.astimezone(ET).date().isoformat()
    if date_str < today_et:
        return True
    if date_str > today_et:
        return False
    return now.astimezone(ET).time() >= US_CLOSE_ET


# Watchlist selection rule (documented, deterministic, rule-based):
# rank the set's own-market universe by absolute 1-day change, prefer RSI
# extremes (|RSI-50| large) as a tiebreak signal, take the top 5.
# RSI is used only for the internal ranking — it is never shown on the
# cards (variant B) or shown only with a plain-Korean explanation
# (variant A). No human picking. Each set ranks only its own market's
# stocks.
WATCHLIST_SIZE = 5
KR_UNIVERSE = KR_STOCKS
US_UNIVERSE = US_STOCKS

# Macro symbols per set — strictly separated. USD/KRW (원/달러) belongs to
# the KR set (Korean won exchange rate); VIX and the US 10Y yield belong
# to the US set. No macro item appears in both sets.
KR_MACRO = {"USD/KRW": "KRW=X"}
US_MACRO = {"VIX": "^VIX", "US 10Y Treasury Yield": "^TNX"}

# Basis definitions (strictly one market per set):
# kr: Korean instruments, bars on or before the report date (Korean close).
# us: US instruments, bars strictly before the report date (yesterday's
#     US close — the last completed US session before the report date).
BASIS_RULES = {
    "kr": {"strict_before": False,
           "basis": "한국 종가 기준 — 보고일 한국 장 종가(15:30 KST), 한국 시장만"},
    "us": {"strict_before": True,
           "basis": "어제 미국 종가 기준 — 보고일 이전 마지막 미국 장 종가(16:00 EST), 미국 시장만"},
}


def cutoff_frame(df: pd.DataFrame, date_str: str, strict_before: bool) -> pd.DataFrame:
    """Keep daily bars up to the report date.

    strict_before=True: only bars dated BEFORE the report date — the last
    completed session before the report date (yesterday's close).
    strict_before=False: bars dated on or before the date.
    """
    if df is None or df.empty:
        return df
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    cutoff = pd.Timestamp(date_str)
    mask = idx.normalize() < cutoff if strict_before else idx.normalize() <= cutoff
    return df[mask]


def _index_from_history(symbol: str, name: str, date_str: str,
                        strict_before: bool, kr: bool = False) -> dict:
    """One index from history truncated to the set's cutoff."""
    res = (fetch_kr_history(symbol, "2026-01-01") if kr
           else fetch_us_history(symbol, "2026-01-01"))
    if not res.get("success") or res.get("data") is None:
        return {"symbol": symbol, "name": name, "success": False,
                "source": res.get("source"), "collected_at": res.get("collected_at"),
                "error": res.get("error")}
    df = cutoff_frame(res["data"], date_str, strict_before=strict_before)
    if df.empty or len(df) < 2:
        return {"symbol": symbol, "name": name, "success": False,
                "source": res.get("source"), "collected_at": res.get("collected_at"),
                "error": "no completed session bar for the set cutoff"}
    close = df["Close"]
    out = {"symbol": symbol, "name": name, "success": True,
           "source": res.get("source"), "collected_at": res.get("collected_at"),
           "currency": "KRW" if kr else "USD", "status": "close",
           "last_close": round(float(close.iloc[-1]), 2),
           "as_of": str(close.index[-1].date())}
    for label, n in (("change_1d_pct", 1), ("change_5d_pct", 5), ("change_20d_pct", 20)):
        out[label] = (round((float(close.iloc[-1]) / float(close.iloc[-1 - n]) - 1) * 100, 2)
                      if len(close) > n else None)
    return out


def _macro_from_history(symbols: dict, date_str: str, strict_before: bool) -> dict:
    """Macro values (with 1-day and 5-day changes) from the last completed daily bar."""
    macro: dict = {}
    for name, symbol in symbols.items():
        res = fetch_us_history(symbol, "2026-01-01")
        if not res.get("success") or res.get("data") is None:
            macro[name] = {"symbol": symbol, "success": False, "value": None,
                           "change_1d_pct": None,
                           "source": res.get("source"),
                           "collected_at": res.get("collected_at"),
                           "error": res.get("error")}
            continue
        df = cutoff_frame(res["data"], date_str, strict_before=strict_before)
        if df.empty or len(df) < 2:
            macro[name] = {"symbol": symbol, "success": False, "value": None,
                           "change_1d_pct": None,
                           "source": res.get("source"),
                           "collected_at": res.get("collected_at"),
                           "error": "no completed daily bar for the set cutoff"}
            continue
        close = df["Close"]
        chg5 = None
        if len(close) >= 6:
            chg5 = round((float(close.iloc[-1]) / float(close.iloc[-6]) - 1) * 100, 2)
        macro[name] = {"symbol": symbol, "success": True,
                       "value": round(float(close.iloc[-1]), 2),
                       "change_1d_pct": round(
                           (float(close.iloc[-1]) / float(close.iloc[-2]) - 1) * 100, 2),
                       "change_5d_pct": chg5,
                       "source": res.get("source"),
                       "collected_at": res.get("collected_at"),
                       "as_of": str(close.index[-1].date()), "error": None}
    return macro


def _stock_row(code: str, name: str, market: str, date_str: str,
               strict_before: bool) -> dict | None:
    is_us = market not in ("KOSPI", "KOSDAQ")
    try:
        res = (fetch_kr_history(code, "2026-09-01") if not is_us
               else fetch_us_history(code, "2026-09-01"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("watchlist %s failed: %s", code, exc)
        return None
    if not res.get("success") or res.get("data") is None:
        return {"symbol": code, "name": name, "market": market, "success": False,
                "error": res.get("error") or "insufficient data",
                "source": res.get("source"), "collected_at": res.get("collected_at")}
    df = cutoff_frame(res["data"], date_str, strict_before=strict_before)
    if len(df) < 30:
        return {"symbol": code, "name": name, "market": market, "success": False,
                "error": res.get("error") or "insufficient data",
                "source": res.get("source"), "collected_at": res.get("collected_at")}
    close = df["Close"]
    chg = (float(close.iloc[-1]) / float(close.iloc[-2]) - 1) * 100
    chg5 = (float(close.iloc[-1]) / float(close.iloc[-6]) - 1) * 100 \
        if len(close) >= 6 else None
    chg20 = (float(close.iloc[-1]) / float(close.iloc[-21]) - 1) * 100 \
        if len(close) >= 21 else None
    ind = latest_indicators(df)
    return {
        "symbol": code, "name": name, "market": market, "success": True,
        "source": res.get("source"), "collected_at": res.get("collected_at"),
        "as_of": str(close.index[-1].date()),
        "close": round(float(close.iloc[-1]), 2),
        "change_1d_pct": round(chg, 2),
        "change_5d_pct": round(chg5, 2) if chg5 is not None else None,
        "change_20d_pct": round(chg20, 2) if chg20 is not None else None,
        "rsi14": ind.get("RSI14"),
        "macd_hist": ind.get("MACD_hist"),
        "macd": ind.get("MACD"),
        "bb_pctb": ind.get("BB_pctB"),
        "currency": "KRW" if not is_us else "USD",
        "interpretation": ind.get("interpretation", {}),
    }


def _rank_news(items: list[dict]) -> list[dict]:
    """Top-3 economy news: relevance score, then recency.

    RSS feeds mix market news with anecdotes/clickbait. Score by feed and
    by market/economy keywords; heavily penalise anecdote-style titles
    ("Who Bought ... Here's How ...") and very long titles. Deterministic
    and documented — no hand-picking per day. Used only for the US set's
    risk card; the KR set collects no news.
    """
    feed_score = {"Google News - Economy": 2, "Google News - Markets": 2,
                  "Google News - Korea Market": 1, "Google News - Geopolitics": 1,
                  "Google News - Earnings": 0}
    keywords = ["stock", "market", "economy", "fed", "rate", "nasdaq", "dow",
                "s&p", "kospi", "oil", "inflation", "jobs", "gdp", "tariff",
                "treasury", "yield", "interest", "recession", "central bank"]
    anecdote = ["who bought", "here's how", "just watched", "year-old",
                "how much", "what to know", "you should"]
    scored = []
    for it in items:
        title = (it.get("title") or "").lower()
        score = feed_score.get(it.get("feed") or "", 0)
        score += sum(1 for kw in keywords if kw in title)
        score -= 10 if any(a in title for a in anecdote) else 0
        score -= 2 if len(title) > 120 else 0
        scored.append((score, it.get("published_at") or "", it))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [t[2] for t in scored[:3]]


def collect_daily(date_str: str, basis: str = "kr") -> dict:
    """Collect everything the 3 cards need for one set.

    ``date_str`` is the report date (YYYY-MM-DD); ``basis`` is "kr"
    (한국 주식 세트: KOSPI/KOSDAQ + 한국 종목 + 원/달러, 보고일 한국 종가)
    or "us" (미국 주식 세트: S&P 500/NASDAQ/Dow + 미국 종목 + VIX/미 10년
    금리 + 미국 뉴스, 보고일 이전 마지막 미국 장 종가 = 어제 종가).
    Each set contains ONLY its own market — no cross-market content.
    Per-value reference dates are recorded in ``data_basis`` (run log
    only, never on the cards).
    """
    if basis not in BASES:
        raise ValueError(f"unknown basis {basis!r}; expected one of {BASES}")
    rules = BASIS_RULES[basis]
    strict_before = rules["strict_before"]
    if basis == "us" and us_close_available(date_str):
        # The scheduled US run happens after the close (16:30 ET), so the
        # report date's own close is the basis. Before the close (or for a
        # future report date) the previous session is used, never an
        # intraday bar. Without this, Monday's run re-collects Friday's
        # close that was already posted on Friday evening.
        strict_before = False
    collected_at = datetime.now(timezone.utc).isoformat()
    is_kr = basis == "kr"

    # Indices: only this set's own market, truncated to the set's cutoff.
    indices: dict = {}
    if is_kr:
        for name, symbol in KR_INDICES.items():
            fdr_code = {"^KS11": "KS11", "^KQ11": "KQ11"}.get(symbol, symbol)
            indices[name] = _index_from_history(fdr_code, name, date_str,
                                                strict_before=strict_before, kr=True)
    else:
        for name, symbol in US_INDICES.items():
            indices[name] = _index_from_history(symbol, name, date_str,
                                                strict_before=strict_before)

    # Macro: only this set's own-market macro items.
    macro = _macro_from_history(KR_MACRO if is_kr else US_MACRO,
                                date_str, strict_before=strict_before)

    # News: US set only (US news drives the US risk card). The KR set
    # collects no news — its risk card is derived from numbers only.
    if is_kr:
        news = {"success": True, "count": 0, "failures": [], "top3": []}
    else:
        news = fetch_rss_news(max_per_feed=5)
        top_news = _rank_news(news.get("items") or [])
        news = {"success": news.get("success"), "count": news.get("count", 0),
                "failures": news.get("failures", []), "top3": top_news}

    # Watchlist: only this set's own-market stocks, ranked by the
    # documented rule (|1-day change| + RSI-extremity tiebreak).
    universe = KR_UNIVERSE if is_kr else US_UNIVERSE
    rows: list[dict] = []
    for code, name, market, _fdr, _yahoo in universe:
        row = _stock_row(code, name, market, date_str, strict_before)
        if row is not None:
            rows.append(row)
    ok_rows = [r for r in rows if r.get("success")]

    def _score(r: dict) -> float:
        rsi = r.get("rsi14")
        rsi_term = abs((rsi or 50) - 50) / 50 if rsi is not None else 0.0
        return abs(r.get("change_1d_pct") or 0) + rsi_term * 2

    watchlist = sorted(ok_rows, key=_score, reverse=True)[:WATCHLIST_SIZE]

    data_basis = {
        "basis_set": basis,
        "set_label": SET_LABELS[basis],
        "basis": rules["basis"],
        "indices": {n: (i.get("as_of") if i.get("success") else None)
                    for n, i in indices.items()},
        "macro": {n: (m.get("as_of") if m.get("success") else None)
                  for n, m in macro.items()},
        "watchlist": {r["symbol"]: r.get("as_of") for r in watchlist},
    }

    data = {
        "date": date_str,
        "basis_set": basis,
        "set_label": SET_LABELS[basis],
        "collected_at_utc": collected_at,
        "indices": indices,
        "macro": macro,
        "news": news,
        "watchlist": watchlist,
        "watchlist_all": ok_rows,
        "data_basis": data_basis,
        "sources": {
            "indices_kr": "FinanceDataReader (KRX)",
            "indices_us": "yfinance / FinanceDataReader (Yahoo Finance)",
            "macro": "yfinance (Yahoo Finance)",
            "news": "Google News RSS",
        } if is_kr else {
            "indices_us": "yfinance / FinanceDataReader (Yahoo Finance)",
            "macro": "yfinance (Yahoo Finance)",
            "news": "Google News RSS",
        },
    }
    return data


def collect_set(date_str: str, basis: str) -> dict:
    """Alias for collect_daily with an explicit basis (kr/us)."""
    return collect_daily(date_str, basis=basis)


def save_snapshot(data: dict, out_dir: str | Path) -> Path:
    """Save a JSON snapshot of collected data (numbers only, no DataFrames)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"-{data.get('basis_set', 'kr')}"
    path = out_dir / f"instagram-{data['date']}{suffix}.json"
    clean = json.loads(json.dumps(data, ensure_ascii=False, default=str))
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
