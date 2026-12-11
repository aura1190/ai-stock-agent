"""종목 스크리너 페이지.

검색 대상은 전체 시장이 아니라 설정된 한국+미국 종목 목록(총 20종목)이며,
이를 화면에 명시합니다. 조건은 기술적 지표에서 계산합니다.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from analysis.technical import latest_indicators
from app.pages._common import ALL_STOCKS, UNIVERSE_TEXT, get_history
from config.settings import KR_STOCKS, US_STOCKS

CONDITIONS = {
    "거래량 급증": "거래량이 20일 평균의 2배 이상",
    "RSI 과매수": "RSI14 70 이상 (단기 과열 가능)",
    "RSI 과매도": "RSI14 30 이하 (단기 과매도 가능)",
    "이동평균선 돌파": "SMA20이 SMA60 위에 있음 (단기 상승 추세)",
    "최근 상승": "전일 대비 +2% 이상 상승",
    "최근 하락": "전일 대비 -2% 이하 하락",
}


def classify_stock(df: pd.DataFrame) -> dict:
    """Pure helper: one stock's history -> matched conditions + evidence.

    ``df`` is a synthetic or real OHLCV frame; thresholds are the ones
    shown in CONDITIONS above.
    """
    matched: list[str] = []
    evidence: dict[str, str] = {}
    if df is None or len(df) < 2:
        return {"matched": [], "evidence": {}, "reason": "데이터 부족"}
    ind = latest_indicators(df)
    close = df["Close"]
    chg = (float(close.iloc[-1]) / float(close.iloc[-2]) - 1) * 100
    evidence["전일 대비"] = f"{chg:+.2f}%"
    if chg >= 2:
        matched.append("최근 상승")
    if chg <= -2:
        matched.append("최근 하락")
    ratio = ind.get("volume_ratio_vs_ma20")
    if ratio is not None:
        evidence["거래량 비율"] = f"{ratio}배"
        if ratio >= 2:
            matched.append("거래량 급증")
    rsi_v = ind.get("RSI14")
    if rsi_v is not None:
        evidence["RSI14"] = f"{rsi_v:.1f}"
        if rsi_v >= 70:
            matched.append("RSI 과매수")
        elif rsi_v <= 30:
            matched.append("RSI 과매도")
    if ind.get("SMA20") is not None and ind.get("SMA60") is not None:
        evidence["SMA20/SMA60"] = f"{ind['SMA20']:.2f} / {ind['SMA60']:.2f}"
        if ind["SMA20"] > ind["SMA60"]:
            matched.append("이동평균선 돌파")
    return {"matched": matched, "evidence": evidence,
            "as_of": ind.get("as_of"), "close": ind.get("close")}


def screen_stocks(stocks, fetch=None) -> list[dict]:
    """Pure-ish helper: classify every stock in the universe."""
    fetch = fetch or get_history
    out = []
    for code, name, market in stocks:
        res = fetch(code, market)
        if not res.get("success") or res.get("data") is None:
            out.append({"종목": name, "코드": code, "시장": market,
                        "조건": [], "근거": "데이터 부족 (수집 실패)", "기준일": None})
            continue
        result = classify_stock(res["data"])
        out.append({"종목": name, "코드": code, "시장": market,
                    "조건": result["matched"],
                    "근거": "; ".join(f"{k}: {v}" for k, v in result["evidence"].items()),
                    "기준일": result.get("as_of")})
    return out


def render() -> None:
    st.subheader("종목 스크리너")
    st.info("검색 대상: " + UNIVERSE_TEXT + ". "
            "전체 시장을 검색하는 것이 아니라, 설정된 종목 목록 안에서만 조건을 "
            "검사합니다. (config/settings.py의 KR_STOCKS, US_STOCKS)")
    st.write("**조건 정의**")
    for name, desc in CONDITIONS.items():
        st.write(f"- **{name}**: {desc}")
    selected = st.multiselect("적용할 조건", list(CONDITIONS.keys()),
                              default=["거래량 급증", "RSI 과매도"])
    mode = st.radio("매칭 방식", ["하나라도 만족", "모두 만족"], horizontal=True)
    if st.button("스크리닝 실행"):
        with st.spinner("종목별 지표를 계산하는 중..."):
            results = screen_stocks(ALL_STOCKS)
        rows = []
        for r in results:
            matched = set(r["조건"])
            if not selected:
                keep = True
            elif mode == "모두 만족":
                keep = set(selected) <= matched
            else:
                keep = bool(set(selected) & matched)
            if keep:
                rows.append({**r, "조건": ", ".join(r["조건"]) if r["조건"] else "해당 없음"})
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        else:
            st.info("선택한 조건에 맞는 종목이 없습니다. 조건을 바꾸거나 매칭 방식을 "
                    "'하나라도 만족'으로 바꿔보세요.")
        st.caption("스크리닝 결과는 기술적 지표 기반 참고 정보이며 매수·매도를 "
                   "단정하지 않습니다. 단일 지표로 판단하지 마세요.")
    else:
        st.write("조건을 선택하고 '스크리닝 실행'을 누르세요.")
