"""Streamlit dashboard for the AI Stock Investment Agent.

Run: streamlit run app/dashboard.py  (then open http://localhost:8501)
Thin router: the sidebar selects one of 10 menus, each implemented in
app/pages/<module>.py with a render() function. All figures come from the
local SQLite store or a fresh collector call. Nothing is invented; missing
data is shown as unavailable.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

from app.pages import (
    ai_insights,
    daily_reports,
    korea,
    market_overview,
    news,
    screener,
    stock_analysis,
    system_status,
    us,
    watchlist,
)
from config.settings import DISCLAIMER

st.set_page_config(page_title="AI Stock Investment Agent", layout="wide")
st.title("AI Stock Investment Agent")
st.caption("한국·미국 주식 분석 — 투자 참고 정보이며 수익률을 보장하지 않습니다. 실제 매매 주문은 실행하지 않습니다.")

PAGES = {
    "시장 현황": market_overview.render,
    "한국 주식": korea.render,
    "미국 주식": us.render,
    "종목 분석": stock_analysis.render,
    "종목 스크리너": screener.render,
    "관심 종목": watchlist.render,
    "뉴스 분석": news.render,
    "AI 인사이트": ai_insights.render,
    "일일 보고서": daily_reports.render,
    "시스템 상태": system_status.render,
}

menu = st.sidebar.radio("메뉴", list(PAGES.keys()))
PAGES[menu]()

st.divider()
st.caption(DISCLAIMER)
