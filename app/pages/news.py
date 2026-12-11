"""뉴스 분석 페이지: 경제 뉴스와 종목별 뉴스를 구분해 보여줍니다.

요약·영향 라벨은 규칙 기반 휴리스틱이며 AI 판단이 아님을 명시합니다.
"""
from __future__ import annotations

import streamlit as st

from app.pages._common import ALL_STOCKS
from config.settings import DB_PATH
from data.storage.db import connect


def classify_news(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """Pure helper: title mentions a configured stock -> per-company news,
    otherwise economy/general news."""
    names = [(name, code) for code, name, _m in ALL_STOCKS]
    company, economy = [], []
    for item in items:
        title = item.get("title") or ""
        if any(name in title or code in title for name, code in names):
            company.append(item)
        else:
            economy.append(item)
    return economy, company


def load_all_news(conn, limit: int = 100) -> list[dict]:
    cur = conn.execute(
        "SELECT title,published_at,source,feed,url,summary,impact,impact_reason "
        "FROM news ORDER BY published_at DESC LIMIT ?", (limit,))
    cols = ["title", "published_at", "source", "feed", "url", "summary",
            "impact", "impact_reason"]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _show_news(items: list[dict], empty_msg: str) -> None:
    if not items:
        st.write(empty_msg)
        return
    for n in items:
        st.markdown(f"- [{n['title']}]({n['url']}) — {n['source']}, "
                    f"{str(n.get('published_at', ''))[:10]}, 영향: **{n['impact']}**")
        if n.get("summary"):
            st.caption(n["summary"][:200])
        if n.get("impact_reason"):
            st.caption(f"영향 근거(규칙 기반): {n['impact_reason']}")


def render() -> None:
    st.subheader("뉴스 분석")
    st.caption("요약과 영향 라벨은 규칙 기반 휴리스틱이며 AI 판단이 아닙니다. "
               "투자 결정 전 원문 기사를 직접 확인하세요.")
    conn = connect(DB_PATH)
    try:
        items = load_all_news(conn, 100)
    finally:
        conn.close()
    economy, company = classify_news(items)
    st.caption(f"수집된 뉴스 {len(items)}건 — 경제/일반 {len(economy)}건, 종목별 {len(company)}건")
    st.subheader("경제 뉴스")
    _show_news(economy[:20], "경제 뉴스가 없습니다.")
    st.subheader("종목별 뉴스")
    _show_news(company[:20], "종목별 뉴스가 없습니다.")
