"""Tests for reports/generator.py + reports/daily_report.py.

시장 수집 함수는 monkeypatch로 mock(가짜 함수)으로 교체한다 — mock 테스트임을
명시한다. 실제 네트워크를 호출하지 않는다.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.storage.db import connect, save_news, save_prices  # noqa: E402
from reports.daily_report import generate_daily_report_html, render_markdown_to_html  # noqa: E402
from reports.generator import generate_daily_report  # noqa: E402

REQUIRED_SECTIONS = [
    "오늘의 시장 요약", "한국 시장 동향", "미국 시장 동향",
    "주요 경제 뉴스 TOP 5", "주요 상승 종목", "주요 하락 종목",
    "거래량 급증 종목", "관심 종목 분석", "주요 위험 요인", "향후 경제 일정",
]


def _mock_overview():
    return {
        "indices": {
            "KOSPI": {"success": True, "last_close": 5000, "change_1d_pct": 1.0,
                      "change_5d_pct": 2.0, "as_of": "2026-12-11", "source": "mock"},
            "KOSDAQ": {"success": False, "error": "실패(mock)"},
            "S&P 500": {"success": True, "last_close": 6000, "change_1d_pct": 0.5,
                        "change_5d_pct": 1.0, "as_of": "2026-12-10", "source": "mock"},
            "NASDAQ": {"success": False, "error": "실패(mock)"},
            "Dow Jones": {"success": False, "error": "실패(mock)"},
        },
        "macro": {
            "VIX": {"success": True, "value": 15, "source": "mock",
                    "collected_at": "2026-12-11T00:00:00+00:00"},
            "US 10Y Treasury Yield": {"success": True, "value": 4.0, "source": "mock",
                                      "collected_at": "2026-12-11T00:00:00+00:00"},
        },
    }


def _mock_fetch_fail(code, start):
    return {"success": False, "source": "mock", "error": "실패(mock)"}


@pytest.fixture
def mocked_generator(monkeypatch):
    """mock 설정: 시장 개요는 성공, 종목 이력 수집은 실패로 고정한다."""
    import reports.generator as gen

    monkeypatch.setattr(gen, "market_overview", _mock_overview)
    monkeypatch.setattr(gen, "fetch_kr_history", _mock_fetch_fail)
    monkeypatch.setattr(gen, "fetch_us_history", _mock_fetch_fail)
    monkeypatch.setattr(gen, "load_events", lambda: [])
    return gen


def _seed_db(tmp_path):
    db_path = tmp_path / "t.db"
    conn = connect(db_path)
    conn.execute("INSERT INTO watchlist (symbol, name, market, added_at) VALUES (?,?,?,?)",
                 ("005930", "삼성전자", "KR", "2026-12-11T00:00:00+00:00"))
    conn.commit()
    df = pd.DataFrame({
        "Open": [100.0, 101.0], "High": [102.0, 103.0], "Low": [99.0, 100.0],
        "Close": [101.0, 102.0], "Volume": [1000, 1100],
    }, index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    save_prices(conn, "005930", df, "test")
    save_news(conn, [{"url": "https://example.com/1", "title": "테스트 뉴스",
                      "published_at": "2026-12-11T00:00:00+00:00", "source": "테스트",
                      "feed": "mock", "summary": "요약", "impact": "neutral",
                      "impact_reason": "규칙 기반",
                      "collected_at": "2026-12-11T00:00:00+00:00"}])
    conn.close()
    return db_path


def test_daily_report_md_sections_and_watchlist(tmp_path, mocked_generator):
    db_path = _seed_db(tmp_path)
    md_path = generate_daily_report(db_path=db_path, out_dir=tmp_path / "out")
    assert md_path.exists()
    text = md_path.read_text(encoding="utf-8")
    for section in REQUIRED_SECTIONS:
        assert section in text, f"missing section: {section}"
    assert "투자 참고 정보입니다" in text
    # 관심 종목 분석: DB 저장 종가와 변동률이 실제 값으로 표시된다.
    assert "삼성전자(005930)" in text
    assert "102" in text
    # 경제 일정 API가 없으면 정직한 안내 문구가 유지된다.
    assert "전용 캘린더 API가 연동되지 않아" in text


def test_daily_report_empty_watchlist(tmp_path, mocked_generator):
    db_path = tmp_path / "empty.db"
    connect(db_path).close()
    md_path = generate_daily_report(db_path=db_path, out_dir=tmp_path / "out")
    text = md_path.read_text(encoding="utf-8")
    assert "등록된 관심 종목이 없습니다" in text
    assert "수집된 뉴스가 없습니다" in text
    for section in REQUIRED_SECTIONS:
        assert section in text


def test_daily_report_watchlist_without_prices(tmp_path, mocked_generator):
    db_path = tmp_path / "t.db"
    conn = connect(db_path)
    conn.execute("INSERT INTO watchlist (symbol, name, market, added_at) VALUES (?,?,?,?)",
                 ("000660", "SK하이닉스", "KR", "2026-12-11T00:00:00+00:00"))
    conn.commit()
    conn.close()
    md_path = generate_daily_report(db_path=db_path, out_dir=tmp_path / "out")
    text = md_path.read_text(encoding="utf-8")
    assert "SK하이닉스(000660): 저장된 가격 데이터가 없습니다" in text


def test_daily_report_calendar_events_listed(tmp_path, mocked_generator, monkeypatch):
    import reports.generator as gen

    monkeypatch.setattr(gen, "load_events", lambda: [
        {"date": "2026-12-20", "event": "테스트 일정", "market": "US", "source": "테스트 출처"},
    ])
    db_path = tmp_path / "t.db"
    connect(db_path).close()
    md_path = generate_daily_report(db_path=db_path, out_dir=tmp_path / "out")
    text = md_path.read_text(encoding="utf-8")
    assert "2026-12-20: 테스트 일정 (US) — 출처: 테스트 출처" in text


def test_daily_report_html_from_markdown(tmp_path):
    md_path = tmp_path / "daily-2026-12-11.md"
    md_path.write_text(
        "# Daily Stock Market Report — 2026-12-11\n\n"
        "생성 시각: 2026-12-11T00:00:00+00:00 (UTC) / 2026-12-11 09:00:00 (Asia/Seoul).\n\n"
        "## 8. 관심 종목 분석\n\n- **삼성전자**(005930): 102,000원 (+0.98%, 2026-12-11)\n\n"
        "## 10. 향후 경제 일정\n\n- [테스트 일정](https://example.com)\n",
        encoding="utf-8")
    html_path = render_markdown_to_html(md_path, out_dir=tmp_path / "out")
    assert html_path.exists()
    assert html_path.name == "daily-2026-12-11.html"
    html_text = html_path.read_text(encoding="utf-8")
    assert "<h1>" in html_text and "Daily Stock Market Report" in html_text
    assert "<h2>8. 관심 종목 분석</h2>" in html_text
    assert "<strong>삼성전자</strong>" in html_text
    assert '<a href="https://example.com">테스트 일정</a>' in html_text
    assert "투자 참고 정보입니다" in html_text  # 면책 문구 포함


def test_generate_daily_report_html_from_existing_md(tmp_path):
    md_path = tmp_path / "daily-2026-12-11.md"
    md_path.write_text("# Daily Stock Market Report — 2026-12-11\n\n## 1. 오늘의 시장 요약\n\n- KOSPI: 5,000\n",
                       encoding="utf-8")
    html_path = generate_daily_report_html(md_path=md_path, out_dir=tmp_path / "out")
    assert html_path.exists()
    assert "오늘의 시장 요약" in html_path.read_text(encoding="utf-8")


def test_generate_daily_report_return_both(tmp_path, mocked_generator):
    db_path = _seed_db(tmp_path)
    result = generate_daily_report(db_path=db_path, out_dir=tmp_path / "out",
                                   return_both=True)
    assert isinstance(result, tuple) and len(result) == 2
    md_path, html_path = result
    assert md_path.exists() and md_path.suffix == ".md"
    assert html_path.exists() and html_path.suffix == ".html"
    assert html_path.stem == md_path.stem
    assert "삼성전자" in html_path.read_text(encoding="utf-8")
