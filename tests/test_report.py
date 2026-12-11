"""Tests for reports/generator.py — structure of the generated report.

Checks the already-generated daily report file (reports/output/daily-*.md)
contains all 10 required sections. Run after `python -m app.main report`.
"""
import glob
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

REQUIRED_SECTIONS = [
    "오늘의 시장 요약", "한국 시장 동향", "미국 시장 동향",
    "주요 경제 뉴스 TOP 5", "주요 상승 종목", "주요 하락 종목",
    "거래량 급증 종목", "관심 종목 분석", "주요 위험 요인", "향후 경제 일정",
]


def test_daily_report_sections():
    files = sorted(glob.glob("reports/output/daily-*.md"))
    assert files, "no daily report found — run `python -m app.main report` first"
    text = Path(files[-1]).read_text(encoding="utf-8")
    for section in REQUIRED_SECTIONS:
        assert section in text, f"missing section: {section}"
    assert "투자 참고 정보입니다" in text  # disclaimer present
