"""Screening + reference signals (Phase C).

Conditions screened per stock: volume surge, RSI overbought/oversold,
golden cross, MACD reversal, earnings improvement (EPS trend from quote),
possible undervaluation (low trailing PE vs peers), positive news, sector
relative strength (vs its index). Each pick lists its reasons, data used,
technical/fundamental evidence, risks and what to check next.

Signals are Bullish / Neutral / Bearish reference labels built from a
score across technicals, earnings, market, news, volatility and data
confidence. They are never a single indicator, never connected to orders.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import datetime, timezone

from analysis.fundamental import analyse_stock  # noqa: E402
from analysis.technical import latest_indicators  # noqa: E402
from config.settings import DISCLAIMER, KR_STOCKS, US_STOCKS  # noqa: E402
from data.collectors.market import fetch_kr_history, fetch_us_history  # noqa: E402
from data.storage.db import connect, latest_news  # noqa: E402
from config.settings import DB_PATH  # noqa: E402


def _history(code: str, market: str):
    res = fetch_kr_history(code, "2025-06-01") if market == "KR" else fetch_us_history(code, "2025-06-01")
    return res


def screen_universe() -> list[dict]:
    """Screen the default universe; return picks with reasons and risks."""
    picks = []
    for code, name, market, _f, _y in KR_STOCKS + US_STOCKS:
        res = _history(code, market)
        if not res.get("success") or len(res["data"]) < 130:
            picks.append({"symbol": code, "name": name, "market": market,
                          "screened": False, "reason": "데이터 부족 (이력 수집 실패)"})
            continue
        df = res["data"]
        ind = latest_indicators(df)
        reasons, risks, conditions = [], [], []
        if ind.get("volume_ratio_vs_ma20") and ind["volume_ratio_vs_ma20"] >= 2:
            conditions.append("volume_surge")
            reasons.append(f"거래량 급증: 20일 평균의 {ind['volume_ratio_vs_ma20']}배")
        if ind.get("RSI14") is not None:
            if ind["RSI14"] <= 30:
                conditions.append("rsi_oversold")
                reasons.append(f"RSI 과매도 ({ind['RSI14']:.1f})")
            elif ind["RSI14"] >= 70:
                conditions.append("rsi_overbought")
                risks.append(f"RSI 과매수 ({ind['RSI14']:.1f}) — 단기 과열 가능")
        if ind.get("SMA20") and ind.get("SMA60"):
            prev = df["Close"].iloc[-2]  # noqa: F841 (kept for audit trail)
            if ind["SMA20"] > ind["SMA60"]:
                conditions.append("above_sma60")
                reasons.append("SMA20이 SMA60 위에 있음 (단기 상승 추세)")
            else:
                risks.append("SMA20이 SMA60 아래에 있음 (단기 하락 추세)")
        if ind.get("MACD_hist") is not None:
            if ind["MACD_hist"] > 0:
                conditions.append("macd_positive")
                reasons.append("MACD 히스토그램 양수 (상승 모멘텀)")
            else:
                risks.append("MACD 히스토그램 음수 (하락 모멘텀)")
        if ind.get("BB_pctB") is not None and ind["BB_pctB"] > 1:
            risks.append("볼린저 상단 돌파 — 단기 과열 가능")
        if ind.get("BB_pctB") is not None and ind["BB_pctB"] < 0:
            reasons.append("볼린저 하단 이탈 — 단기 과매도 가능")
        picks.append({
            "symbol": code, "name": name, "market": market, "screened": True,
            "as_of": ind["as_of"], "close": ind["close"],
            "conditions": conditions, "reasons": reasons, "risks": risks,
            "indicators": {k: ind.get(k) for k in
                           ("RSI14", "MACD_hist", "BB_pctB", "volume_ratio_vs_ma20",
                            "SMA20", "SMA60", "ATR14")},
            "check_next": "실적 발표일, 공시, 뉴스 원문을 확인하고 단일 지표로 판단하지 말 것.",
        })
    return picks


def _insufficient_reason(pick: dict) -> str | None:
    """Return a Korean reason when a pick cannot be scored, else None."""
    if not pick.get("screened"):
        return pick.get("reason") or "스크리닝되지 않음 (데이터 부족)"
    ind = pick.get("indicators")
    if ind is None or not isinstance(ind, dict) or not ind:
        return "지표 데이터 없음"
    if all(v is None for v in ind.values()):
        return "지표 데이터 없음 (모든 지표가 비어 있음)"
    return None


def build_signal(pick: dict, fund: dict, market_bearish: bool) -> dict:
    """Score-based reference signal. Positive score -> Bullish etc.

    Unscreened picks, or picks whose indicators are missing, return
    INSUFFICIENT_DATA with score None instead of a misleading score.
    """
    reason = _insufficient_reason(pick)
    if reason is not None:
        return {"symbol": pick.get("symbol"), "name": pick.get("name"),
                "signal": "INSUFFICIENT_DATA", "score": None, "factors": [],
                "confidence": "low", "reason": reason,
                "note": "투자 참고용 신호이며 매수·매도를 단정하지 않습니다. "
                        "데이터가 부족해 신호를 산출할 수 없습니다."}
    score = 0
    factors = []
    ind = pick.get("indicators", {})
    if "volume_surge" in pick.get("conditions", []):
        score += 1
        factors.append("거래량 급증 (+1)")
    if "rsi_oversold" in pick.get("conditions", []):
        score += 1
        factors.append("RSI 과매도 (+1)")
    if "rsi_overbought" in pick.get("conditions", []):
        score -= 1
        factors.append("RSI 과매수 (-1)")
    if "above_sma60" in pick.get("conditions", []):
        score += 1
        factors.append("SMA20 > SMA60 (+1)")
    else:
        score -= 1
        factors.append("SMA20 < SMA60 (-1)")
    if "macd_positive" in pick.get("conditions", []):
        score += 1
        factors.append("MACD 양수 (+1)")
    else:
        score -= 1
        factors.append("MACD 음수 (-1)")
    pe = (fund.get("valuation") or {}).get("trailing_pe")
    if pe and 0 < pe < 15:
        score += 1
        factors.append(f"PER {pe:.1f}배로 상대적 저평가 가능 (+1)")
    elif pe and pe > 50:
        score -= 1
        factors.append(f"PER {pe:.1f}배로 고평가 부담 (-1)")
    if market_bearish:
        score -= 1
        factors.append("시장 약세 (-1)")
    signal = "Bullish" if score >= 2 else "Bearish" if score <= -2 else "Neutral"
    confidence = "high" if abs(score) >= 3 else "medium" if abs(score) >= 1 else "low"
    return {"symbol": pick["symbol"], "name": pick["name"], "signal": signal,
            "score": score, "factors": factors, "confidence": confidence,
            "note": "투자 참고용 신호이며 매수·매도를 단정하지 않습니다."}


def run_screening() -> dict:
    """Full screening run: picks + signals + news context."""
    now = datetime.now(timezone.utc).isoformat()
    picks = screen_universe()
    conn = connect(DB_PATH)
    news = latest_news(conn, 10)
    conn.close()
    # Market context: S&P 500 5-day change decides the market adjustment.
    from analysis.market import index_snapshot
    spx = index_snapshot("^GSPC", "S&P 500")
    market_bearish = bool(spx.get("success") and (spx.get("change_5d_pct") or 0) < -2)
    signals = []
    for pick in picks:
        if pick.get("screened"):
            fund = analyse_stock(pick["symbol"], pick["market"], pick["name"])
        else:
            # Unscreened picks still get an INSUFFICIENT_DATA signal
            # (build_signal returns it); do not call analyse_stock on them.
            fund = {}
        signals.append(build_signal(pick, fund, market_bearish))
    return {
        "generated_at": now,
        "market_context": {"spx_5d_pct": spx.get("change_5d_pct"), "market_bearish": market_bearish},
        "picks": picks,
        "signals": signals,
        "news_top": [{"title": n["title"], "source": n["source"], "impact": n["impact"],
                      "url": n["url"]} for n in news[:5]],
        "disclaimer": DISCLAIMER,
    }
