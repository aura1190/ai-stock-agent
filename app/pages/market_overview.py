"""시장 현황 페이지: 주요 지수와 거시지표의 최신값 + 기준 시각."""
from __future__ import annotations

import streamlit as st

from app.pages._common import get_overview

# (표시 이름, overview 딕셔너리 키, 구분)
INDEX_ITEMS = [
    ("KOSPI", "KOSPI", "지수"),
    ("KOSDAQ", "KOSDAQ", "지수"),
    ("S&P 500", "S&P 500", "지수"),
    ("NASDAQ", "NASDAQ", "지수"),
    ("Dow Jones", "Dow Jones", "지수"),
]
MACRO_ITEMS = [
    ("USD/KRW", "USD/KRW"),
    ("VIX", "VIX"),
]


def build_market_rows(overview: dict) -> list[dict]:
    """Pure helper: flatten overview into display rows (for tests)."""
    rows = []
    for name, _key, _kind in INDEX_ITEMS:
        v = overview.get("indices", {}).get(name, {})
        rows.append({
            "항목": name, "구분": "지수",
            "최신값": v.get("last_close") if v.get("success") else None,
            "전일 대비(%)": v.get("change_1d_pct"),
            "기준일": v.get("as_of"),
            "출처": v.get("source"),
            "수집 시각(UTC)": v.get("collected_at"),
            "상태": "정상" if v.get("success") else f"수집 실패: {v.get('error')}",
        })
    for name, _key in MACRO_ITEMS:
        v = overview.get("macro", {}).get(name, {})
        rows.append({
            "항목": name, "구분": "거시지표",
            "최신값": v.get("value") if v.get("success") else None,
            "전일 대비(%)": None,
            "기준일": None,
            "출처": v.get("source"),
            "수집 시각(UTC)": v.get("collected_at"),
            "상태": "정상" if v.get("success") and v.get("value") is not None
                    else f"수집 실패: {v.get('error')}",
        })
    return rows


def render() -> None:
    st.subheader("시장 현황")
    st.caption("지수와 거시지표는 종가 기준이며 실시간이 아닙니다. 각 항목의 기준일을 확인하세요.")
    with st.spinner("시장 데이터를 불러오는 중..."):
        ov = get_overview()
    st.caption(f"조회 시각(UTC): {ov.get('generated_at')}")

    rows = build_market_rows(ov)
    cols = st.columns(len(rows))
    for row, col in zip(rows, cols):
        with col:
            if row["상태"] == "정상":
                delta = (f"{row['전일 대비(%)']:+.2f}% (1일)"
                         if row["전일 대비(%)"] is not None else None)
                value = row["최신값"]
                text = f"{value:,.2f}" if isinstance(value, (int, float)) else str(value)
                st.metric(row["항목"], text, delta)
                if row["기준일"]:
                    st.caption(f"기준일: {row['기준일']}")
            else:
                st.metric(row["항목"], "수집 실패")
                st.caption(row["상태"][:120])
    st.subheader("상세")
    st.dataframe(rows, use_container_width=True)
    for n in ov.get("notes", []):
        st.warning(n)
