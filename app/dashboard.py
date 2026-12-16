"""Streamlit dashboard for the AI Stock Investment Agent.

Run: streamlit run app/dashboard.py  (then open http://localhost:8501)
Thin router: the sidebar selects one of 10 menus, each implemented in
app/pages/<module>.py with a render() function. All figures come from the
local SQLite store or a fresh collector call. Nothing is invented; missing
data is shown as unavailable.

Navigation MUST go through st.navigation below. The menu modules live in
app/pages/, which is Streamlit's legacy multipage directory: without
st.navigation, Streamlit auto-discovers every file there (including the
_common/_stock_list helpers) and shows them as English sidebar entries
("korea", "us", "common", ...). Those files only define render() and never
call it, so clicking them showed a blank page. Calling st.navigation makes
Streamlit ignore the pages/ directory and show only the Korean menus here.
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
from app.auth import require_login

st.set_page_config(page_title="AI Stock Investment Agent", layout="wide")
st.title("AI Stock Investment Agent")
if not require_login(st):
    st.stop()
st.caption("한국·미국 주식 분석 — 투자 참고 정보이며 수익률을 보장하지 않습니다. 실제 매매 주문은 실행하지 않습니다.")

# (메뉴 이름, URL 경로, 렌더 함수) — url_path는 메뉴마다 달라야 하고,
# app/pages/<모듈>.py 파일명과도 달라야 한다. 같으면(예: "korea") 페이지
# 해시가 레거시 pages/ 파일과 충돌해, 클릭 시 render()를 호출하지 않는
# 그 파일이 실행돼 빈 화면이 된다. 그래서 korea-stocks처럼 쓴다.
MENUS = [
    ("시장 현황", "market-overview", market_overview.render),
    ("한국 주식", "korea-stocks", korea.render),
    ("미국 주식", "us-stocks", us.render),
    ("종목 분석", "stock-analysis", stock_analysis.render),
    ("종목 스크리너", "stock-screener", screener.render),
    ("관심 종목", "watch-list", watchlist.render),
    ("뉴스 분석", "news-analysis", news.render),
    ("AI 인사이트", "ai-insights", ai_insights.render),
    ("일일 보고서", "daily-reports", daily_reports.render),
    ("시스템 상태", "system-status", system_status.render),
]

navigation = st.navigation(
    [
        st.Page(render, title=title, url_path=url_path, default=(index == 0))
        for index, (title, url_path, render) in enumerate(MENUS)
    ],
    position="sidebar",
)
navigation.run()

st.divider()
st.caption(DISCLAIMER)
