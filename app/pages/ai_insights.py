"""AI 인사이트 페이지: 자연어 질문을 Analyst에 전달하고, 답변을
검증된 사실 / 계산된 지표 / AI 해석 / 위험 요인으로 구분해 보여줍니다.

Analyst는 수집된 데이터에만 근거하는 규칙 기반 분석이며, 답변이
창작된 내용이 아니라 데이터와 지표에서 도출됨을 명시합니다.
"""
from __future__ import annotations

import streamlit as st

from agents.analyst import Analyst
from config.settings import DISCLAIMER

EXAMPLE_QUESTIONS = [
    "오늘 미국 증시 상황 분석해줘",
    "오늘 한국 증시 상황 분석해줘",
    "삼성전자 최근 주가 흐름 분석해줘",
    "엔비디아의 상승 요인과 위험 요인은?",
    "애플과 마이크로소프트 비교해줘",
    "최근 거래량이 증가한 종목 찾아줘",
]


def classify_answer_lines(answer: str) -> dict[str, list[str]]:
    """Pure helper: split an Analyst answer into labelled sections.

    - 검증된 사실: 지수·종가·기준일 등 출처가 있는 수치 문장
    - 계산된 지표: RSI/MACD/이평선/거래량 등 지표 문장
    - AI 해석: 해석·요인 문장
    - 위험 요인: 위험·과매수·과열·하락 위험 문장
    A line can appear in more than one section when it carries both.
    """
    facts, indicators, interpretation, risks = [], [], [], []
    for raw in (answer or "").splitlines():
        line = raw.strip(" -·")
        if not line:
            continue
        is_risk = any(k in line for k in ("위험", "과매수", "과열", "하락 위험", "부담"))
        is_indicator = any(k in line for k in ("RSI", "MACD", "이평선", "SMA", "거래량", "볼린저"))
        is_fact = any(k in line for k in ("종가", "기준일", "전일 대비", "VIX", "금리", "USD/KRW"))
        if is_risk:
            risks.append(line)
        if is_indicator:
            indicators.append(line)
        if is_fact:
            facts.append(line)
        if not (is_risk or is_indicator or is_fact):
            interpretation.append(line)
        elif "해석" in line or "요인" in line:
            interpretation.append(line)
    return {"verified_facts": facts, "computed_indicators": indicators,
            "ai_interpretation": interpretation, "risks": risks}


def render() -> None:
    st.subheader("AI 인사이트")
    st.caption("질문에 답하는 Analyst는 수집된 가격·재무·뉴스 데이터에만 근거하는 "
               "규칙 기반 분석입니다. 실시간 정보가 아니며, 답변 아래의 근거와 "
               "데이터 기준 시각을 함께 확인하세요.")
    q = st.text_input("질문을 입력하세요", "오늘 미국 증시 상황 분석해줘", key="ai_q")
    st.caption("예시 질문:")
    for ex in EXAMPLE_QUESTIONS:
        if st.button(ex, key=f"ex_{ex[:12]}"):
            q = ex
    if st.button("분석하기"):
        with st.spinner("수집된 데이터를 분석 중..."):
            ans = Analyst().answer(q)
        st.caption(f"데이터 기준 시각(UTC): {ans.get('generated_at')}")
        sections = classify_answer_lines(ans.get("answer", ""))
        st.subheader("검증된 사실 (수집 데이터·출처 기반)")
        if sections["verified_facts"]:
            for line in sections["verified_facts"]:
                st.write(f"- {line}")
        else:
            st.write("검증된 사실 문장을 찾지 못했습니다. 아래 근거를 확인하세요.")
        st.subheader("계산된 지표 (규칙 기반 계산값)")
        if sections["computed_indicators"]:
            for line in sections["computed_indicators"]:
                st.write(f"- {line}")
        else:
            st.write("이 답변에는 계산된 지표가 포함되지 않았습니다.")
        st.subheader("AI 해석 (데이터 기반 해석)")
        if sections["ai_interpretation"]:
            for line in sections["ai_interpretation"]:
                st.write(f"- {line}")
        else:
            st.write(ans.get("answer", ""))
        st.subheader("위험 요인")
        if sections["risks"]:
            for line in sections["risks"]:
                st.write(f"- {line}")
        else:
            st.write("- 단일 지표로 매수·매도를 단정하지 마세요. "
                     "실적 발표일, 공시, 뉴스 원문을 함께 확인하세요.")
        st.subheader("근거 (출처·데이터 범위)")
        if ans.get("evidence"):
            for e in ans["evidence"]:
                st.write(f"- {e}")
        else:
            st.write("근거가 없습니다. 데이터 수집 상태를 시스템 상태 메뉴에서 확인하세요.")
        st.caption(DISCLAIMER)
