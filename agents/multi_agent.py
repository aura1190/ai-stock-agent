"""Multi-agent architecture (Phase C).

Seven agents, each with one responsibility, whose outputs are integrated by
the Report Agent into a single report. Every agent works only from collected
data; interpretation is labelled as interpretation, facts as facts.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.screening import build_signal, run_screening, screen_universe  # noqa: E402
from analysis.fundamental import analyse_stock  # noqa: E402
from analysis.market import market_overview  # noqa: E402
from analysis.technical import latest_indicators  # noqa: E402
from config.settings import DISCLAIMER, KR_STOCKS, US_STOCKS  # noqa: E402
from data.collectors.market import fetch_kr_history, fetch_us_history  # noqa: E402
from data.storage.db import connect, latest_news  # noqa: E402
from config.settings import DB_PATH  # noqa: E402


class MarketAgent:
    def run(self) -> dict:
        ov = market_overview()
        notes = []
        for name, v in ov["indices"].items():
            if v.get("success"):
                d = v.get("change_5d_pct")
                notes.append(f"{name} 5일 {d}% (기준일 {v['as_of']})")
        vix = ov["macro"].get("VIX", {})
        if vix.get("success") and vix.get("value"):
            notes.append(f"VIX {vix['value']} — "
                         f"{'변동성 확대' if vix['value'] >= 20 else '변동성 안정'}")
        return {"agent": "MarketAgent", "summary": "; ".join(notes), "data": ov}


class TechnicalAgent:
    def run(self, universe) -> dict:
        out = {}
        for code, name, market, _f, _y in universe:
            res = fetch_kr_history(code, "2025-06-01") if market == "KR" else fetch_us_history(code, "2025-06-01")
            if not res.get("success"):
                out[code] = {"name": name, "success": False, "error": res.get("error")}
                continue
            out[code] = {"name": name, "success": True, **latest_indicators(res["data"])}
        return {"agent": "TechnicalAgent", "stocks": out}


class FundamentalAgent:
    def run(self, universe) -> dict:
        out = {}
        for code, name, market, _f, _y in universe:
            out[code] = analyse_stock(code, market, name)
        return {"agent": "FundamentalAgent", "stocks": out}


class NewsAgent:
    def run(self, limit: int = 10) -> dict:
        conn = connect(DB_PATH)
        items = latest_news(conn, limit)
        conn.close()
        pos = sum(1 for n in items if n["impact"] == "positive")
        neg = sum(1 for n in items if n["impact"] == "negative")
        return {"agent": "NewsAgent", "count": len(items),
                "positive": pos, "negative": neg, "neutral": len(items) - pos - neg,
                "top": items[:5],
                "summary": f"최근 뉴스 {len(items)}건 중 긍정 {pos}건, 부정 {neg}건 (규칙 기반 분류)."}


class ScreeningAgent:
    def run(self) -> dict:
        picks = screen_universe()
        interesting = [p for p in picks if p.get("screened") and p.get("conditions")]
        return {"agent": "ScreeningAgent", "picks": picks,
                "highlighted": interesting,
                "summary": f"{len(interesting)}개 종목이 1개 이상의 스크리닝 조건에 해당."}


class RiskAgent:
    def run(self, technical: dict, market: dict) -> dict:
        risks = []
        vix = market["data"]["macro"].get("VIX", {})
        if vix.get("success") and vix.get("value") and vix["value"] >= 25:
            risks.append(f"VIX {vix['value']}로 변동성 높음 — 포지션 규모 축소 검토.")
        overbought = [v["name"] for v in technical["stocks"].values()
                      if v.get("success") and v.get("RSI14") and v["RSI14"] >= 70]
        if overbought:
            risks.append(f"RSI 과매수 종목: {', '.join(overbought)} — 단기 조정 위험.")
        return {"agent": "RiskAgent", "risks": risks or ["특별한 급등 위험 신호 없음 (수집 데이터 기준)."]}


class ReportAgent:
    def run(self) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        market = MarketAgent().run()
        technical = TechnicalAgent().run(KR_STOCKS + US_STOCKS)
        fundamental = FundamentalAgent().run(KR_STOCKS + US_STOCKS)
        news = NewsAgent().run()
        screening = ScreeningAgent().run()
        risk = RiskAgent().run(technical, market)
        spx = market["data"]["indices"].get("S&P 500", {})
        market_bearish = bool(spx.get("success") and (spx.get("change_5d_pct") or 0) < -2)
        signals = []
        for pick in screening["picks"]:
            # build_signal returns INSUFFICIENT_DATA for unscreened picks,
            # so they are included in the signals list instead of skipped.
            fund = fundamental["stocks"].get(pick["symbol"], {})
            signals.append(build_signal(pick, fund, market_bearish))
        report = {
            "generated_at": now,
            "market": market["summary"],
            "news": news["summary"],
            "screening_summary": screening["summary"],
            "risks": risk["risks"],
            "signals": signals,
            "highlighted_picks": screening["highlighted"],
            "news_top": news["top"],
            "disclaimer": DISCLAIMER,
            "agents": ["MarketAgent", "TechnicalAgent", "FundamentalAgent",
                       "NewsAgent", "ScreeningAgent", "RiskAgent", "ReportAgent"],
        }
        return report


def run_multi_agent_report() -> dict:
    return ReportAgent().run()
