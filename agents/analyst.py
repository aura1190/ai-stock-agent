"""AI Q&A agent — rule-based, grounded in collected data only.

The agent answers from the local SQLite store and live collectors. Every
answer lists its evidence (source, data timestamp). When data is missing it
says so instead of inventing an answer. This is reference information, not
investment advice, and it never places orders.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone

import pandas as pd

from analysis.fundamental import analyse_stock, summarise_valuation
from analysis.market import market_overview
from analysis.technical import latest_indicators
from config.settings import DISCLAIMER, KR_STOCKS, US_STOCKS
from data.collectors.market import fetch_kr_history, fetch_us_history
from data.storage.db import connect, latest_news, load_prices


KR_NAME_ALIASES = {
    "엔비디아": ("NVDA", "US"),
    "애플": ("AAPL", "US"),
    "마이크로소프트": ("MSFT", "US"),
    "테슬라": ("TSLA", "US"),
    "아마존": ("AMZN", "US"),
    "메타": ("META", "US"),
    "알파벳": ("GOOGL", "US"),
    "구글": ("GOOGL", "US"),
    "페이스북": ("META", "US"),
}


def _all_symbols() -> dict[str, tuple[str, str]]:
    out = dict(KR_NAME_ALIASES)
    for code, name, market, _fdr, _yh in KR_STOCKS:
        out[name] = (code, "KR")
        out[code] = (code, "KR")
    for sym, name, market, _fdr, _yh in US_STOCKS:
        out[name.lower()] = (sym, "US")
        out[sym.lower()] = (sym, "US")
    return out


def _history(symbol: str, market: str, conn) -> pd.DataFrame:
    df = load_prices(conn, symbol, limit=250)
    if len(df) >= 130:
        return df
    res = fetch_kr_history(symbol, "2025-06-01") if market == "KR" else fetch_us_history(symbol, "2025-06-01")
    if res.get("success"):
        return res["data"]
    return df


class Analyst:
    """Answers Korean questions about markets and stocks from real data."""

    def __init__(self, db_path=None):
        from config.settings import DB_PATH
        self.conn = connect(db_path or DB_PATH)
        self.symbols = _all_symbols()

    def answer(self, question: str) -> dict:
        q = question.strip()
        now = datetime.now(timezone.utc).isoformat()
        evidence: list[str] = []
        if re.search(r"미국\s*증시|미국\s*시장|S&P|나스닥|다우", q):
            return self._us_market(now, evidence)
        if re.search(r"한국\s*증시|한국\s*시장|코스피|코스닥", q):
            return self._kr_market(now, evidence)
        if "비교" in q:
            return self._compare(q, now, evidence)
        m = re.search(r"(삼성전자|SK하이닉스|현대차|NAVER|카카오|애플|엔비디아|마이크로소프트|테슬라|아마존|메타|알파벳|구글|AMD|JPM|005930|000660|NVDA|AAPL|MSFT|TSLA)", q, re.I)
        if m:
            key = m.group(1)
            code, market = self.symbols.get(key, self.symbols.get(key.lower(), (key.upper(), "US")))
            return self._stock(code, market, q, now, evidence)
        if "거래량" in q:
            return self._volume_surge(now, evidence)
        return {
            "question": q, "answer": "질문을 이해하지 못했습니다. 예시: '오늘 미국 증시 상황 분석해줘', "
            "'삼성전자 최근 주가 흐름 분석해줘', '엔비디아의 상승 요인과 위험 요인은?'처럼 물어보세요.",
            "evidence": [], "generated_at": now, "disclaimer": DISCLAIMER,
        }

    def _us_market(self, now, evidence):
        ov = market_overview()
        lines = ["오늘 미국 증시 상황 (수집된 데이터 기준):"]
        for name in ("S&P 500", "NASDAQ", "Dow Jones"):
            v = ov["indices"].get(name, {})
            if v.get("success"):
                lines.append(f"- {name}: {v['last_close']:,} (전일 대비 {v.get('change_1d_pct')}%, 5일 {v.get('change_5d_pct')}%, 기준일 {v['as_of']})")
                evidence.append(f"{name}: {v['source']}, {v['data_timestamp']}")
            else:
                lines.append(f"- {name}: 데이터 수집 실패 ({v.get('error')})")
        vix = ov["macro"].get("VIX", {})
        if vix.get("success") and vix.get("value"):
            lines.append(f"- VIX(공포지수): {vix['value']}. 20 이상이면 변동성 확대 구간으로 해석합니다.")
            evidence.append(f"VIX: {vix['source']}, {vix['collected_at']}")
        tnx = ov["macro"].get("US 10Y Treasury Yield", {})
        if tnx.get("success") and tnx.get("value"):
            lines.append(f"- 미국 10년 국채 금리: {tnx['value']}%. 금리 상승은 성장주에 부담 요인입니다.")
        news = latest_news(self.conn, 5)
        if news:
            lines.append("주요 뉴스:")
            for n in news[:3]:
                lines.append(f"  · {n['title']} ({n['source']}, {n.get('published_at','')[:10]})")
                evidence.append(n["url"])
        return {"question": "오늘 미국 증시 상황 분석해줘", "answer": "\n".join(lines),
                "evidence": evidence, "generated_at": now, "disclaimer": DISCLAIMER}

    def _kr_market(self, now, evidence):
        ov = market_overview()
        lines = ["오늘 한국 증시 상황 (수집된 데이터 기준):"]
        for name in ("KOSPI", "KOSDAQ"):
            v = ov["indices"].get(name, {})
            if v.get("success"):
                lines.append(f"- {name}: {v['last_close']:,} (전일 대비 {v.get('change_1d_pct')}%, 기준일 {v['as_of']})")
                evidence.append(f"{name}: {v['source']}, {v['data_timestamp']}")
            else:
                lines.append(f"- {name}: 데이터 수집 실패 ({v.get('error')}). FinanceDataReader 지수 데이터를 확인하세요.")
        fx = ov["macro"].get("USD/KRW", {})
        if fx.get("success") and fx.get("value"):
            lines.append(f"- USD/KRW: {fx['value']}원. 원화 약세는 수출주에 유리, 수입 물가에는 부담입니다.")
        return {"question": "오늘 한국 증시 상황 분석해줘", "answer": "\n".join(lines),
                "evidence": evidence, "generated_at": now, "disclaimer": DISCLAIMER}

    def _stock(self, code, market, q, now, evidence):
        name = code
        for c, n, _m, _f, _y in KR_STOCKS + US_STOCKS:
            if c == code:
                name = n
        df = _history(code, market, self.conn)
        if df is None or len(df) < 130:
            return {"question": q,
                    "answer": f"{name}({code})의 가격 이력을 충분히 가져오지 못했습니다 (수집 {len(df) if df is not None else 0}행). "
                    "데이터 소스 접근을 확인한 뒤 다시 시도하세요.",
                    "evidence": evidence, "generated_at": now, "disclaimer": DISCLAIMER}
        ind = latest_indicators(df)
        fund = analyse_stock(code, market, name)
        rsi_v = ind['RSI14']
        macd_h = ind['MACD_hist']
        lines = [f"{name}({code}) 분석 — 기준일 {ind['as_of']} (Asia/Seoul 기준 종가 데이터):",
                 f"- 종가: {ind['close']:,.2f}, RSI14: {rsi_v:.1f}" if rsi_v is not None else "- 종가: "
                 f"{ind['close']:,.2f}, RSI14: 데이터 부족",
                 f"- MACD 히스토그램: {macd_h:.2f}" if macd_h is not None else "- MACD 히스토그램: 데이터 부족"]
        for k, v in ind["interpretation"].items():
            lines.append(f"- {k}: {v}")
        lines.append("- 재무: " + summarise_valuation(fund))
        evidence.append(f"가격 이력: {len(df)}행, {df.index[0].date()} ~ {df.index[-1].date()}")
        evidence.append(f"재무 출처: {fund['quote'].get('source')}, {fund['quote'].get('collected_at')}")
        if "위험" in q or "상승 요인" in q:
            lines.append("- 상승 요인: 기술적 해석 항목 중 긍정 신호(상승 추세, MACD 양수, 거래량 증가)를 확인하세요.")
            lines.append("- 하락 위험: RSI 과매수, 볼린저 상단 돌파, 높은 PER, 높은 베타가 해당되면 위험 요인입니다.")
            lines.append("- 위 해석은 지표 기반 참고 정보이며, 단일 지표로 매수·매도를 단정하지 않습니다.")
        return {"question": q, "answer": "\n".join(lines), "evidence": evidence,
                "generated_at": now, "disclaimer": DISCLAIMER}

    def _compare(self, q, now, evidence):
        found = []
        for key, (code, market) in self.symbols.items():
            if key.lower() in q.lower() and code not in [f[0] for f in found]:
                found.append((code, market))
        if len(found) < 2:
            return {"question": q, "answer": "비교할 종목 2개를 찾지 못했습니다. 예: '애플과 마이크로소프트 비교해줘'",
                    "evidence": [], "generated_at": now, "disclaimer": DISCLAIMER}
        lines = ["종목 비교 (재무 지표 기준):"]
        for code, market in found[:2]:
            name = code
            for c, n, _m, _f, _y in KR_STOCKS + US_STOCKS:
                if c == code:
                    name = n
            fund = analyse_stock(code, market, name)
            lines.append(f"- {name}({code}): " + summarise_valuation(fund))
            evidence.append(f"{code}: {fund['quote'].get('source')}")
        return {"question": q, "answer": "\n".join(lines), "evidence": evidence,
                "generated_at": now, "disclaimer": DISCLAIMER}

    def _volume_surge(self, now, evidence):
        lines = ["거래량 급증 종목 (기본 유니버스 기준, 20일 평균 대비):"]
        found = []
        for code, name, market, _f, _y in KR_STOCKS + US_STOCKS:
            df = _history(code, market, self.conn)
            if df is None or len(df) < 30:
                continue
            ind = latest_indicators(df)
            ratio = ind.get("volume_ratio_vs_ma20")
            if ratio and ratio >= 1.5:
                found.append((name, code, ratio, ind["as_of"]))
                evidence.append(f"{code}: 거래량 {ratio}배 ({ind['as_of']})")
        found.sort(key=lambda x: -x[2])
        if not found:
            lines.append("- 기준(1.5배 이상)을 넘는 종목이 없습니다. 데이터가 부족한 종목은 제외했습니다.")
        for name, code, ratio, as_of in found:
            lines.append(f"- {name}({code}): {ratio}배 ({as_of})")
        return {"question": "최근 거래량이 증가한 종목 찾아줘", "answer": "\n".join(lines),
                "evidence": evidence, "generated_at": now, "disclaimer": DISCLAIMER}
