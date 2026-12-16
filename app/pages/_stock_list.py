"""한국/미국 주식 목록 페이지 공통 렌더러.

검색(이름·코드 부분 일치) -> 표(최신 종가, 전일 대비, 거래량, RSI)
-> 종목 선택 시 기술적 지표 + 재무 요약.
"""
from __future__ import annotations

import streamlit as st

from analysis.fundamental import summarise_valuation, valuation_metrics
from analysis.technical import latest_indicators
from app.pages._common import (
    build_stock_rows, filter_stocks, get_fundamentals, get_history, stock_news,
)
from config.settings import DB_PATH
from data.storage.db import connect


def render_stock_list(stocks, market: str, title: str, key_prefix: str) -> None:
    st.subheader(title)
    query = st.text_input("종목 검색 (이름 또는 코드 일부)", "", key=f"{key_prefix}_search")
    filtered = filter_stocks(stocks, query)
    if not filtered:
        st.info("검색 조건에 맞는 종목이 없습니다.")
        return
    with st.spinner("주가 데이터를 불러오는 중..."):
        df_rows = build_stock_rows(filtered, market)
    st.dataframe(df_rows, use_container_width=True)
    st.caption("종가·전일 대비·거래량은 최신 수집 데이터 기준, RSI14는 규칙 기반 계산값입니다.")

    names = [n for _c, n, _m in filtered]
    name = st.selectbox("종목을 선택하세요", names, key=f"{key_prefix}_select")
    code = next(c for c, n, _m in filtered if n == name)
    res = get_history(code, market)
    if not res.get("success") or res.get("data") is None or len(res["data"]) < 2:
        st.error(f"데이터를 가져오지 못했습니다: {res.get('error')}")
        return
    df = res["data"]
    ind = latest_indicators(df)
    st.write(f"기준일: {ind['as_of']} / 출처: {res.get('source')} / "
             f"수집 시각(UTC): {res.get('collected_at')}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("종가", f"{ind['close']:,.2f}")
    c2.metric("전일 대비",
              f"{(float(df['Close'].iloc[-1]) / float(df['Close'].iloc[-2]) - 1) * 100:+.2f}%")
    c3.metric("RSI14", f"{ind['RSI14']:.1f}" if ind["RSI14"] is not None else "—")
    c4.metric("MACD hist", f"{ind['MACD_hist']:.2f}" if ind["MACD_hist"] is not None else "—")
    st.subheader("지표 해석 (규칙 기반)")
    if ind["interpretation"]:
        for k, v in ind["interpretation"].items():
            st.write(f"- **{k}**: {v}")
    else:
        st.write("데이터가 부족해 지표 해석을 제공할 수 없습니다.")
    st.subheader("재무 요약")
    with st.spinner("재무정보 수집 중..."):
        fund = get_fundamentals(code, market, name)
    for col, (label, value) in zip(st.columns(3), valuation_metrics(fund)):
        col.metric(label, value)
    st.write(summarise_valuation(fund))
    st.caption("값이 비어 있으면 수집 출처에서 제공되지 않은 항목입니다. "
               "한국 종목은 DART 키가 설정되면 연간 사업보고서 기준으로 보완됩니다.")
    for n in fund.get("notes", []):
        st.write("- " + n)
    if fund.get("peers"):
        st.subheader("경쟁사 비교")
        st.dataframe(fund["peers"], use_container_width=True)
    st.subheader("최근 관련 뉴스")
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
