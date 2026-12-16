"""종목 분석 페이지: 개요, 캔들/거래량 차트, 이동평균, RSI, MACD,
볼린저 밴드, 주요 재무, 최근 뉴스, AI 분석 결과.

데이터가 부족하면 차트 대신 부족한 이유를 명확히 보여줍니다.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analysis.fundamental import summarise_valuation, valuation_metrics
from analysis.technical import compute_all, latest_indicators
from app.pages._common import (
    ALL_STOCKS, NAME_TO_CODE, get_fundamentals, get_history, stock_news,
)
from config.settings import DB_PATH
from data.storage.db import connect

PERIOD_DAYS = {"1개월": 40, "3개월": 100, "6개월": 190, "1년": 380}
# 전체 지표(SMA120 포함)를 계산하려면 최소 120행이 필요합니다.
MIN_ROWS_FULL = 120
MIN_ROWS_CHART = 30


def insufficient_data_reason(df: pd.DataFrame | None) -> str | None:
    """차트를 그릴 수 없을 때 그 이유를 반환합니다. 충분하면 None."""
    if df is None or df.empty:
        return "가격 이력이 없습니다. 수집이 실패했거나 저장된 데이터가 없습니다."
    if len(df) < 2:
        return f"가격 이력이 {len(df)}행으로, 종가 변화를 계산할 수 없습니다."
    if len(df) < MIN_ROWS_CHART:
        return (f"가격 이력이 {len(df)}행으로 부족합니다. "
                f"캔들·지표 차트에는 최소 {MIN_ROWS_CHART}행이 필요하며, "
                f"전체 지표(SMA120 등) 계산에는 {MIN_ROWS_FULL}행이 필요합니다.")
    return None


def candle_chart(df: pd.DataFrame, title: str, show_sma: bool = True,
                 show_bollinger: bool = True):
    """캔들 차트 + 이동평균선(SMA) + 볼린저 밴드 (토글 가능)."""
    fig = go.Figure(data=[go.Candlestick(
        x=df.index, open=df["Open"], high=df["High"], low=df["Low"],
        close=df["Close"], name="OHLC")])
    if show_sma:
        for col, color in (("SMA20", "blue"), ("SMA60", "orange")):
            if col in df.columns:
                fig.add_trace(go.Scatter(x=df.index, y=df[col], mode="lines",
                                         name=col, line=dict(color=color, width=1)))
    if show_bollinger:
        for col in ("BB_upper", "BB_lower"):
            if col in df.columns:
                fig.add_trace(go.Scatter(x=df.index, y=df[col], mode="lines",
                                         name=col, line=dict(color="gray", width=1)))
    fig.update_layout(title=title, xaxis_rangeslider_visible=False, height=450)
    return fig


def volume_chart(df: pd.DataFrame, title: str = "거래량"):
    """거래량 막대 차트 + 20일 평균선."""
    fig = go.Figure()
    fig.add_trace(go.Bar(x=df.index, y=df["Volume"], name="거래량"))
    if "VolumeMA20" in df.columns:
        fig.add_trace(go.Scatter(x=df.index, y=df["VolumeMA20"], mode="lines",
                                 name="거래량 MA20", line=dict(color="orange", width=1)))
    fig.update_layout(title=title, height=250)
    return fig


def indicator_chart(df: pd.DataFrame, show_rsi: bool = True, show_macd: bool = True):
    """RSI14 + MACD 히스토그램 차트 (토글 가능)."""
    fig = go.Figure()
    if show_rsi and "RSI14" in df.columns:
        fig.add_trace(go.Scatter(x=df.index, y=df["RSI14"], mode="lines", name="RSI14"))
        fig.add_hline(y=70, line_dash="dash", line_color="red")
        fig.add_hline(y=30, line_dash="dash", line_color="green")
    if show_macd and "MACD_hist" in df.columns:
        fig.add_trace(go.Bar(x=df.index, y=df["MACD_hist"], name="MACD hist"))
    fig.update_layout(title="RSI14 / MACD 히스토그램", height=300)
    return fig


def render() -> None:
    st.subheader("종목 분석")
    name = st.selectbox("종목을 선택하세요", list(NAME_TO_CODE.keys()), key="analysis")
    code, market = NAME_TO_CODE[name]

    period = st.selectbox("기간", list(PERIOD_DAYS.keys()), index=3, key="analysis_period")
    st.caption("기간은 차트 표시 범위이며, 지표 계산에는 그 이전 이력도 함께 사용합니다.")
    show_sma = st.checkbox("이동평균선(SMA) 표시", value=True, key="tgl_sma")
    show_bb = st.checkbox("볼린저 밴드 표시", value=True, key="tgl_bb")
    show_rsi = st.checkbox("RSI 표시", value=True, key="tgl_rsi")
    show_macd = st.checkbox("MACD 표시", value=True, key="tgl_macd")

    start = (date.today() - timedelta(days=PERIOD_DAYS[period] + 160)).isoformat()
    with st.spinner("주가 데이터를 불러오는 중..."):
        res = get_history(code, market, start)
    if not res.get("success") or res.get("data") is None:
        st.error(f"데이터를 가져오지 못했습니다: {res.get('error')}")
        return
    full = compute_all(res["data"])
    df = full.tail(PERIOD_DAYS[period])
    ind = latest_indicators(res["data"])
    st.write(f"기준일: {ind['as_of']} / 출처: {res.get('source')} / "
             f"수집 시각(UTC): {res.get('collected_at')} / 전체 이력: {len(full)}행")

    # 개요
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("종가", f"{ind['close']:,.2f}")
    c2.metric("RSI14", f"{ind['RSI14']:.1f}" if ind["RSI14"] is not None else "—")
    c3.metric("MACD hist", f"{ind['MACD_hist']:.2f}" if ind["MACD_hist"] is not None else "—")
    c4.metric("ATR14", f"{ind['ATR14']:.2f}" if ind["ATR14"] is not None else "—")

    reason = insufficient_data_reason(df)
    if reason:
        st.warning("차트를 표시할 수 없습니다. " + reason)
    else:
        st.plotly_chart(candle_chart(df, f"{name}({code}) 캔들 + SMA/볼린저",
                                     show_sma, show_bb), use_container_width=True)
        st.plotly_chart(volume_chart(df), use_container_width=True)
        if show_rsi or show_macd:
            st.plotly_chart(indicator_chart(df, show_rsi, show_macd),
                            use_container_width=True)
        if len(df) < MIN_ROWS_FULL:
            st.info(f"표시 이력이 {len(df)}행으로, SMA120 등 장기 지표는 "
                    f"데이터 부족으로 표시되지 않을 수 있습니다 (전체 지표에는 "
                    f"{MIN_ROWS_FULL}행 필요).")

    st.subheader("이동평균 / 볼린저 밴드")
    ma_rows = {k: ind.get(k) for k in
               ("SMA5", "SMA20", "SMA60", "SMA120", "BB_mid", "BB_upper",
                "BB_lower", "BB_pctB")}
    st.dataframe(pd.DataFrame([ma_rows]), use_container_width=True)
    st.subheader("지표 해석 (규칙 기반)")
    if ind["interpretation"]:
        for k, v in ind["interpretation"].items():
            st.write(f"- **{k}**: {v}")
    else:
        st.write("데이터가 부족해 지표 해석을 제공할 수 없습니다.")
    st.caption("SMA 5/20/60/120, EMA 12/26, RSI 14, MACD, 볼린저 밴드, 거래량 MA20, ATR14")

    st.subheader("주요 재무")
    with st.spinner("재무정보 수집 중..."):
        fund = get_fundamentals(code, market, name)
    for col, (label, value) in zip(st.columns(3), valuation_metrics(fund)):
        col.metric(label, value)
    st.write(summarise_valuation(fund))
    st.caption("값이 비어 있으면 수집 출처에서 제공되지 않은 항목입니다. "
               "한국 종목은 DART 키가 설정되면 연간 사업보고서 기준으로 보완됩니다.")
    st.json({k: v for k, v in fund.get("valuation", {}).items()})
    for n in fund.get("notes", []):
        st.write("- " + n)
    if fund.get("peers"):
        st.subheader("경쟁사 비교")
        st.dataframe(pd.DataFrame(fund["peers"]), use_container_width=True)

    st.subheader("최근 뉴스")
    conn = connect(DB_PATH)
    try:
        news = stock_news(conn, name, code)
    finally:
        conn.close()
    if news:
        for n in news:
            st.markdown(f"- [{n['title']}]({n['url']}) — {n['source']}, "
                        f"{str(n.get('published_at', ''))[:10]}")
    else:
        st.write("관련 뉴스가 없습니다.")

    st.subheader("AI 분석 결과")
    if st.button("AI 분석 실행", key="analysis_ai"):
        from agents.analyst import Analyst
        with st.spinner("수집된 데이터를 분석 중..."):
            ans = Analyst().answer(f"{name} 최근 주가 흐름 분석해줘")
        st.write(ans["answer"])
        st.caption("데이터 기준 시각: " + str(ans.get("generated_at")))
        st.caption("근거: " + "; ".join(ans.get("evidence", [])[:5]))
