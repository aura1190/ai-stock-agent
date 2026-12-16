"""Fundamental analysis built on collected quote/financial data.

All figures come from the quote payload (yfinance) or from price history.
Nothing is invented: unavailable fields are reported as None with the source
and collection time. Peer comparison uses the same fields for each peer.
"""
from __future__ import annotations

from datetime import datetime, timezone

from data.collectors.market import fetch_quote


def analyse_stock(symbol: str, market: str, name: str, peers: list[str] | None = None) -> dict:
    """Fundamental snapshot for one stock, with peers for comparison."""
    quote = fetch_quote(symbol, market)
    now = datetime.now(timezone.utc).isoformat()
    result = {
        "symbol": symbol,
        "name": name,
        "market": market,
        "analysed_at": now,
        "quote": quote,
        "valuation": {},
        "profitability": {},
        "debt_and_risk": {},
        "trend": {},
        "peers": [],
        "notes": [],
    }
    if not quote.get("success"):
        result["notes"].append(f"재무정보를 가져오지 못했습니다 ({quote.get('error')}). "
                               "출처(yfinance) 접근 실패로, 값이 없는 항목은 공란입니다.")
        return result
    q = quote
    result["valuation"] = {
        "market_cap": q.get("market_cap"),
        "trailing_pe": q.get("trailing_pe"),
        "forward_pe": q.get("forward_pe"),
        "price_to_book": q.get("price_to_book"),
        "trailing_eps": q.get("trailing_eps"),
        "forward_eps": q.get("forward_eps"),
        "dividend_yield": q.get("dividend_yield"),
    }
    result["profitability"] = {
        "eps_trailing": q.get("trailing_eps"),
        "eps_forward": q.get("forward_eps"),
    }
    result["debt_and_risk"] = {
        "beta": q.get("beta"),
    }
    result["trend"] = {
        "current_price": q.get("current_price"),
        "fifty_two_week_high": q.get("fifty_two_week_high"),
        "fifty_two_week_low": q.get("fifty_two_week_low"),
    }
    hi = q.get("fifty_two_week_high")
    lo = q.get("fifty_two_week_low")
    px = q.get("current_price")
    if hi and lo and px:
        pos = (px - lo) / (hi - lo) if hi != lo else None
        result["trend"]["position_in_52w_range"] = round(pos, 3) if pos is not None else None
        result["notes"].append(
            f"현재가는 52주 범위({lo:,.0f}~{hi:,.0f}) 중 {pos * 100:.0f}% 위치입니다."
            if pos is not None else "52주 범위 위치를 계산할 수 없습니다.")
    pe = q.get("trailing_pe")
    if pe:
        result["notes"].append(
            "PER이 30을 초과해 이익 대비 주가가 높은 편입니다. 성장 기대가 반영된 것일 수 있습니다."
            if pe > 30 else
            "PER이 30 이하로, 이익 대비 주가가 과도하게 높지는 않습니다."
            if pe > 0 else "PER이 음수(이익 적자)이므로 PER 해석에 주의가 필요합니다.")
    if peers:
        for peer in peers:
            pq = fetch_quote(peer, market)
            if pq.get("success"):
                result["peers"].append({
                    "symbol": peer,
                    "trailing_pe": pq.get("trailing_pe"),
                    "price_to_book": pq.get("price_to_book"),
                    "market_cap": pq.get("market_cap"),
                    "current_price": pq.get("current_price"),
                })
    result["notes"].append("재무 수치는 yfinance 제공 기준이며, 공식 공시(한국: DART, 미국: SEC EDGAR)와 다를 수 있습니다.")
    return result


EMPTY_VALUE = "비어 있음"


def _fmt_eps(eps) -> str:
    return f"{eps:,.0f}" if float(eps).is_integer() else f"{eps:,.2f}"


def valuation_metrics(analysis: dict) -> list[tuple[str, str]]:
    """PER/PBR/EPS display rows for the 재무 요약 area.

    Always returns all three indicators so the dashboard shows the cells
    even when a value is missing; a missing value reads 비어 있음 instead
    of the cell silently disappearing. Values come from
    ``analysis["valuation"]`` (yfinance, with KR PER/PBR/EPS filled from
    DART annual reports when DART_API_KEY is set — see
    data/collectors/market.py), so a DART key fills these cells without
    any display change.
    """
    v = analysis.get("valuation") or {}
    per = v.get("trailing_pe")
    pbr = v.get("price_to_book")
    eps = v.get("trailing_eps")
    return [
        ("PER", f"{per:.1f}배" if per is not None else EMPTY_VALUE),
        ("PBR", f"{pbr:.2f}배" if pbr is not None else EMPTY_VALUE),
        ("EPS", _fmt_eps(eps) if eps is not None else EMPTY_VALUE),
    ]


def summarise_valuation(analysis: dict) -> str:
    """One-paragraph, evidence-based valuation summary."""
    v = analysis.get("valuation", {})
    parts = [f"{analysis.get('name')}({analysis.get('symbol')}) 재무 요약:"]
    parts += [f"{label} {value}" for label, value in valuation_metrics(analysis)]
    if v.get("market_cap"):
        parts.append(f"시가총액 {v['market_cap']:,}")
    return ", ".join(parts) + "."
