"""Tests for instagram_report.

Mock data in these tests is clearly labelled as MOCK and is used only to
test rendering/validation/caption/dedup logic — never reported as real
market data.

Strict market separation (the core rule under test):
- MOCK_DATA (KR set, 한국 주식 세트): ONLY Korean content — KOSPI,
  KOSDAQ, Korean stocks, USD/KRW. Basis: Korean close 2026-12-11.
- MOCK_US_DATA (US set, 미국 주식 세트): ONLY US content — S&P 500,
  NASDAQ, Dow Jones, US stocks, VIX, US 10Y. Basis: yesterday's US
  close 2026-12-10.
"""
from __future__ import annotations

import copy
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from PIL import Image

from instagram_report.caption import build_caption
from instagram_report.cards import render_all
from instagram_report.collect import us_close_available
from instagram_report.dedup import (already_posted, already_posted_basis,
                                    content_hash, record_post)
from instagram_report.validate import ValidationError, validate
from instagram_report import DISCLAIMER

# --- MOCK data (labelled; test-only) ---------------------------------------
# KR set: Korean market only. No US indices, no US stocks, no US macro,
# no news (the KR risk card is derived from numbers only).
MOCK_DATA = {
    "date": "2026-12-11",
    "basis_set": "kr",
    "set_label": "한국 기준",
    "collected_at_utc": "2026-12-11T17:00:00+00:00",
    "data_basis": {
        "basis_set": "kr",
        "set_label": "한국 기준",
        "basis": "한국 종가 기준 — 보고일 한국 장 종가(15:30 KST), 한국 시장만",
        "indices": {"KOSPI": "2026-12-11", "KOSDAQ": "2026-12-11"},
        "macro": {"USD/KRW": "2026-12-10"},
        "watchlist": {"000660": "2026-12-11", "005930": "2026-12-11",
                      "005380": "2026-12-11", "373220": "2026-12-11",
                      "035420": "2026-12-11"},
    },
    "indices": {
        "KOSPI": {"last_close": 5064.32, "change_1d_pct": -5.36, "change_5d_pct": -3.38,
                  "change_20d_pct": 12.40, "as_of": "2026-12-11", "success": True},
        "KOSDAQ": {"last_close": 707.88, "change_1d_pct": -3.53, "change_5d_pct": -0.49,
                   "change_20d_pct": -1.20, "as_of": "2026-12-11", "success": True},
    },
    "macro": {"USD/KRW": {"value": 1325.2, "change_1d_pct": 0.42}},
    "news": {"success": True, "count": 0, "failures": [], "top3": []},
    "watchlist": [
        {"symbol": "000660", "name": "SK하이닉스", "market": "KOSPI", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-11", "close": 1194000.0,
         "change_1d_pct": -4.71, "change_5d_pct": -3.10, "change_20d_pct": 5.20,
         "rsi14": 46.0, "macd_hist": 16024.9, "currency": "KRW",
         "interpretation": {"RSI14": "중립 구간 (RSI 46.0)."}},
        {"symbol": "005930", "name": "삼성전자", "market": "KOSPI", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-11", "close": 179500.0,
         "change_1d_pct": -3.86, "change_5d_pct": -2.50, "change_20d_pct": -1.80,
         "rsi14": 40.9, "macd_hist": 1272.9, "currency": "KRW",
         "interpretation": {"RSI14": "중립 구간 (RSI 40.9)."}},
        {"symbol": "005380", "name": "현대차", "market": "KOSPI", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-11", "close": 285000.0,
         "change_1d_pct": -2.10, "change_5d_pct": -1.40, "change_20d_pct": 0.90,
         "rsi14": 44.0, "macd_hist": 850.0, "currency": "KRW",
         "interpretation": {"RSI14": "중립 구간 (RSI 44.0)."}},
        {"symbol": "373220", "name": "LG에너지솔루션", "market": "KOSPI", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-11", "close": 450000.0,
         "change_1d_pct": -1.50, "change_5d_pct": -2.00, "change_20d_pct": 3.00,
         "rsi14": 48.0, "macd_hist": 500.0, "currency": "KRW",
         "interpretation": {"RSI14": "중립 구간 (RSI 48.0)."}},
        {"symbol": "035420", "name": "NAVER", "market": "KOSPI", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-11", "close": 210000.0,
         "change_1d_pct": -1.20, "change_5d_pct": -1.00, "change_20d_pct": -2.00,
         "rsi14": 45.0, "macd_hist": 300.0, "currency": "KRW",
         "interpretation": {"RSI14": "중립 구간 (RSI 45.0)."}},
    ],
}

# MOCK US set (labelled; test-only): US market only. Basis is yesterday's
# US close (2026-12-10) — every US value is dated 2026-12-10.
MOCK_US_DATA = {
    "date": "2026-12-11",
    "basis_set": "us",
    "set_label": "미국 기준",
    "collected_at_utc": "2026-12-11T17:00:00+00:00",
    "data_basis": {
        "basis_set": "us",
        "set_label": "미국 기준",
        "basis": "어제 미국 종가 기준 — 보고일 이전 마지막 미국 장 종가(16:00 EST), 미국 시장만",
        "indices": {"S&P 500": "2026-12-10", "NASDAQ": "2026-12-10",
                    "Dow Jones": "2026-12-10"},
        "macro": {"VIX": "2026-12-10", "US 10Y Treasury Yield": "2026-12-10"},
        "watchlist": {"NVDA": "2026-12-10", "META": "2026-12-10",
                      "AAPL": "2026-12-10", "TSLA": "2026-12-10",
                      "AMZN": "2026-12-10"},
    },
    "indices": {
        "S&P 500": {"last_close": 7100.15, "change_1d_pct": 0.76, "change_5d_pct": -2.70,
                    "change_20d_pct": 1.10, "as_of": "2026-12-10", "success": True},
        "NASDAQ": {"last_close": 23606.80, "change_1d_pct": 1.17, "change_5d_pct": -2.40,
                   "change_20d_pct": 0.80, "as_of": "2026-12-10", "success": True},
        "Dow Jones": {"last_close": 49380.79, "change_1d_pct": 0.47, "change_5d_pct": -2.72,
                      "change_20d_pct": 0.50, "as_of": "2026-12-10", "success": True},
    },
    "macro": {"VIX": {"value": 23.91, "change_1d_pct": 1.10},
              "US 10Y Treasury Yield": {"value": 4.871, "change_1d_pct": -0.50}},
    "news": {"success": True, "count": 3, "failures": [], "top3": [
        {"title": "Nasdaq rallies 1% after sell-off", "source": "CNBC",
         "published_at": "2026-12-11T16:31:42+00:00", "impact": "neutral"},
        {"title": "Oil prices fall as AI jitters weigh", "source": "Yahoo Finance",
         "published_at": "2026-12-11T14:33:12+00:00", "impact": "neutral"},
        {"title": "Trump blames Fed for stock sell-off", "source": "Yahoo Finance",
         "published_at": "2026-12-11T11:57:32+00:00", "impact": "neutral"},
    ]},
    "watchlist": [
        {"symbol": "NVDA", "name": "NVIDIA", "market": "NASDAQ", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-10", "close": 126.21,
         "change_1d_pct": 0.51, "change_5d_pct": -1.50, "change_20d_pct": 2.30,
         "rsi14": 31.9, "macd_hist": -0.40, "currency": "USD",
         "interpretation": {"RSI14": "중립 구간 (RSI 31.9)."}},
        {"symbol": "META", "name": "Meta", "market": "NASDAQ", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-10", "close": 684.75,
         "change_1d_pct": 5.45, "change_5d_pct": 3.20, "change_20d_pct": 4.10,
         "rsi14": 62.3, "macd_hist": 1.20, "currency": "USD",
         "interpretation": {"RSI14": "중립 구간 (RSI 62.3)."}},
        {"symbol": "AAPL", "name": "Apple", "market": "NASDAQ", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-10", "close": 270.10,
         "change_1d_pct": 1.20, "change_5d_pct": 0.90, "change_20d_pct": 1.50,
         "rsi14": 55.0, "macd_hist": 0.80, "currency": "USD",
         "interpretation": {"RSI14": "중립 구간 (RSI 55.0)."}},
        {"symbol": "TSLA", "name": "Tesla", "market": "NASDAQ", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-10", "close": 320.50,
         "change_1d_pct": -2.30, "change_5d_pct": -4.10, "change_20d_pct": -6.20,
         "rsi14": 52.0, "macd_hist": 0.90, "currency": "USD",
         "interpretation": {"RSI14": "중립 구간 (RSI 52.0)."}},
        {"symbol": "AMZN", "name": "Amazon", "market": "NASDAQ", "success": True,
         "source": "FinanceDataReader", "as_of": "2026-12-10", "close": 235.40,
         "change_1d_pct": 0.80, "change_5d_pct": 1.20, "change_20d_pct": 3.40,
         "rsi14": 58.0, "macd_hist": 1.50, "currency": "USD",
         "interpretation": {"RSI14": "중립 구간 (RSI 58.0)."}},
    ],
}

REMOVED_WORDING = ["기준일", "장중", "선정", "추천", "출처",
                   "AI 관심", "AI WATCHLIST", "경제 뉴스 TOP", "기술적 분석과 시장 신호",
                   "다가오는 경제 일정", "(2026-12-11)의 시장 요약"]
# Note: "stock.sum" was in this list until 2026-12-11, when the user
# asked for a small "@stock.sum" watermark (bottom left) on every card.
# An Instagram glyph + "stock.sum" ID was also shown at the bottom
# right until 2026-12-11, when the user asked for it to be removed.
# The watermark is drawn pixels, not text lines — see
# test_cards_carry_watermark_bottom_left_only.

# Cross-market strings: must never appear in the other market's set.
KR_SET_FORBIDDEN = ["NASDAQ", "S&P", "Dow Jones", "다우", "나스닥", "VIX",
                    "국채", "미국"]
US_SET_FORBIDDEN = ["KOSPI", "KOSDAQ", "코스피", "코스닥", "한국", "원/달러",
                    "삼성전자", "SK하이닉스", "현대차", "NAVER", "카카오",
                    "에코프로", "HLB"]


def _joined(lines) -> str:
    return "\n".join("\n".join(ls) for ls in lines)


def test_cards_render_1080x1350_and_korean(tmp_path):
    paths, lines = render_all(MOCK_DATA, tmp_path)
    assert len(paths) == 3
    for p in paths:
        img = Image.open(p)
        assert img.size == (1080, 1350), f"{p} size {img.size}"
        assert img.mode == "RGB"
        # Card is not blank: more than one distinct colour present.
        assert len(set(img.resize((54, 68)).get_flattened_data())) > 10
    # Card 1 title is "오늘의 시장요약" (no dated title); no set label
    # on the cards (removed 2026-12-11 at the user's request).
    joined = _joined(lines)
    assert "오늘의 시장요약" in joined
    assert "한국 기준" not in joined
    assert "미국 기준" not in joined
    assert "(2026-12-11)" not in joined  # no dates on the cards
    assert "오늘의 시장요약" in lines[0]
    # Removed wording must be gone from every card.
    for banned in REMOVED_WORDING:
        assert banned not in joined, f"removed wording still present: {banned}"
    # KR set: only Korean content.
    for banned in KR_SET_FORBIDDEN:
        assert banned not in joined, f"US content in KR set: {banned}"
    assert "5,064.32" in joined
    assert "1,194,000원" in joined


def test_us_set_cards_carry_us_label_and_yesterday_close(tmp_path):
    paths, lines = render_all(MOCK_US_DATA, tmp_path)
    assert len(paths) == 3
    joined = _joined(lines)
    assert "오늘의 시장요약" in joined
    assert "미국 기준" not in joined
    assert "한국 기준" not in joined
    assert "(2026-12-11)" not in joined
    # US set uses yesterday's close (2026-12-10 values).
    assert "7,100.15" in joined
    assert "23,606.80" in joined
    assert "$684.75" in joined
    for banned in REMOVED_WORDING:
        assert banned not in joined, f"removed wording still present: {banned}"
    # US set: only US content.
    for banned in US_SET_FORBIDDEN:
        assert banned not in joined, f"KR content in US set: {banned}"


def test_sets_contain_only_own_market(tmp_path):
    """Core rule: each set's cards AND caption mention only its own market."""
    _, kr_lines = render_all(MOCK_DATA, tmp_path / "kr")
    _, us_lines = render_all(MOCK_US_DATA, tmp_path / "us")
    kr_joined, us_joined = _joined(kr_lines), _joined(us_lines)
    kr_caption, us_caption = build_caption(MOCK_DATA), build_caption(MOCK_US_DATA)
    for banned in KR_SET_FORBIDDEN:
        assert banned not in kr_joined, f"US content in KR cards: {banned}"
        assert banned not in kr_caption, f"US content in KR caption: {banned}"
    for banned in US_SET_FORBIDDEN:
        assert banned not in us_joined, f"KR content in US cards: {banned}"
        assert banned not in us_caption, f"KR content in US caption: {banned}"
    # And each set does contain its own market's names.
    assert "KOSPI" in kr_joined and "KOSDAQ" in kr_joined
    assert "S&P 500" in us_joined and "NASDAQ" in us_joined and "Dow Jones" in us_joined


def test_card2_renders_change_bars_and_macro_panel(tmp_path):
    """Card 2 shows change bars and a macro panel (own market only).

    Both sets: no 1-day figures next to the indices (no 1-day bar
    row); the 5-day bar shows its number next to it, just like the
    20-day bar (the macro panel's own 1일/5일 figures for VIX / US 10Y
    / USD-KRW are a separate section and stay).
    """
    _, kr_lines = render_all(MOCK_DATA, tmp_path / "kr")
    _, us_lines = render_all(MOCK_US_DATA, tmp_path / "us")
    kr2, us2 = _joined([kr_lines[1]]), _joined([us_lines[1]])
    assert "5일 -3.38%" in kr2  # KOSPI 5-day bar value
    assert "5일 -0.49%" in kr2  # KOSDAQ 5-day bar value
    assert "20일 +12.40%" in kr2  # KOSPI 20-day bar value
    assert "20일 -1.20%" in kr2  # KOSDAQ 20-day bar value
    assert "1일 -5.36%" not in kr2  # no 1-day bar row on KR card 2
    assert "1일 -3.53%" not in kr2  # KOSDAQ 1-day bar row also gone
    assert "원/달러" in kr2 and "1,325.20원" in kr2
    assert "시장 온도" in us2
    assert "VIX 23.91" in us2
    assert "US 10Y Treasury Yield 4.87%" in us2
    # US card 2: 5-day bar WITH its number, 20-day bar WITH its number.
    assert "5일 -2.70%" in us2  # S&P 500
    assert "5일 -2.40%" in us2  # NASDAQ
    assert "5일 -2.72%" in us2  # Dow Jones
    assert "20일 +1.10%" in us2  # S&P 500
    assert "20일 +0.80%" in us2  # NASDAQ
    assert "20일 +0.50%" in us2  # Dow Jones
    # ... and no 1-day figures next to the indices in either set.
    assert "1일 +0.76%" not in us2  # S&P 500
    assert "1일 +1.17%" not in us2  # NASDAQ
    assert "1일 +0.47%" not in us2  # Dow Jones


def test_card3_renders_rank_numbers(tmp_path):
    """Watchlist rows are ranked 01/02/03/04/05 (ranking-list style)."""
    _, kr_lines = render_all(MOCK_DATA, tmp_path / "kr")
    _, us_lines = render_all(MOCK_US_DATA, tmp_path / "us")
    for lines in (kr_lines, us_lines):
        joined3 = _joined([lines[2]])
        assert "01" in joined3 and "02" in joined3 and "03" in joined3
        assert "04" in joined3 and "05" in joined3
        assert "관심 종목 5선" in joined3


def test_render_all_produces_three_cards(tmp_path):
    """Card 4 was deleted entirely 2026-12-11: each set now has
    exactly 3 cards (card 1 오늘의 시장요약, card 2 주요 지수,
    card 3 관심 종목 5선) and no card4 file is written."""
    for variant in ("a", "b"):
        for data in (MOCK_DATA, MOCK_US_DATA):
            paths, lines = render_all(data, tmp_path / variant / data["basis_set"],
                                      variant=variant)
            assert len(paths) == 3 and len(lines) == 3
            assert all("card4" not in p.name for p in paths)
            assert all(p.exists() for p in paths)
            assert "주요 리스크 요인" not in _joined(lines)


def test_macro_collects_5d_change(monkeypatch):
    """_macro_from_history returns change_5d_pct (used by card 2/4)."""
    import pandas as pd
    from instagram_report.collect import _macro_from_history

    dates = pd.date_range("2026-12-04", periods=8, freq="D")
    df = pd.DataFrame({"Close": [100.0, 101.0, 102.0, 103.0, 104.0,
                                 105.0, 106.0, 107.0]}, index=dates)
    monkeypatch.setattr(
        "instagram_report.collect.fetch_us_history",
        lambda symbol, start: {"success": True, "data": df,
                               "source": "stub", "collected_at": "2026-12-11T00:00:00Z"})
    macro = _macro_from_history({"USD/KRW": "KRW=X"}, "2026-12-11",
                                strict_before=False)
    m = macro["USD/KRW"]
    assert m["success"] is True
    assert m["value"] == 107.0
    assert m["change_1d_pct"] == pytest.approx(0.94, abs=0.01)
    assert m["change_5d_pct"] == pytest.approx(4.90, abs=0.01)


def test_cutoff_frame_keeps_only_bars_before_report_date():
    import pandas as pd
    from instagram_report.collect import cutoff_frame
    idx = pd.to_datetime(["2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12"])
    df = pd.DataFrame({"Close": [100.0, 101.0, 102.0, 103.0]}, index=idx)
    # US set (yesterday's close): only bars strictly before the report date.
    us = cutoff_frame(df, "2026-12-11", strict_before=True)
    assert list(us["Close"]) == [100.0, 101.0]
    # KR set (Korean close): the report-date bar is included.
    kr = cutoff_frame(df, "2026-12-11", strict_before=False)
    assert list(kr["Close"]) == [100.0, 101.0, 102.0]


def test_us_close_available_guard():
    et = ZoneInfo("America/New_York")
    # US session still open at 12:31 EST on the report date.
    assert not us_close_available("2026-12-11",
                                 datetime(2026, 12, 11, 12, 31, tzinfo=et))
    # After the 16:00 EST close the same day is available.
    assert us_close_available("2026-12-11",
                             datetime(2026, 12, 11, 17, 0, tzinfo=et))
    # Any past date is available; any future date is not.
    assert us_close_available("2026-12-10",
                             datetime(2026, 12, 11, 12, 31, tzinfo=et))
    assert not us_close_available("2026-12-12",
                                 datetime(2026, 12, 11, 12, 31, tzinfo=et))


def test_validation_passes_on_mock():
    import copy
    data = copy.deepcopy(MOCK_DATA)
    paths_lines = render_all(data, Path("/tmp/ig-test-cards"))
    _, lines = paths_lines
    checks = validate(data, lines, build_caption(data))
    assert any("수치 대조 통과" in c for c in checks)
    assert any("시장 분리 확인" in c for c in checks)


def test_validation_passes_on_us_mock():
    import copy
    data = copy.deepcopy(MOCK_US_DATA)
    _, lines = render_all(data, Path("/tmp/ig-test-cards-us"))
    checks = validate(data, lines, build_caption(data))
    assert any("수치 대조 통과" in c for c in checks)
    assert any("미국 시장 내용만 포함" in c for c in checks)
    assert any("어제 미국 종가" in c for c in checks)


def test_validation_fails_when_us_set_uses_kr_basis_numbers():
    # KR-basis data (Korean market only) must NOT validate as a US set.
    data = copy.deepcopy(MOCK_DATA)
    _, lines = render_all(data, Path("/tmp/ig-test-cards"))
    with pytest.raises(ValidationError):
        validate(data, lines, build_caption(data), basis="us")


def test_validation_fails_when_kr_set_uses_us_basis_numbers():
    # US-basis data (US market only) must NOT validate as a KR set.
    data = copy.deepcopy(MOCK_US_DATA)
    _, lines = render_all(data, Path("/tmp/ig-test-cards-us"))
    with pytest.raises(ValidationError):
        validate(data, lines, build_caption(data), basis="kr")


def test_validation_fails_when_set_label_on_cards():
    # The "한국 기준" / "미국 기준" header label was removed from the
    # cards (2026-12-11): a label smuggled into the card lines fails.
    import copy
    data = copy.deepcopy(MOCK_DATA)
    _, lines = render_all(data, Path("/tmp/ig-test-cards"))
    lines[0] = lines[0] + ["한국 기준"]
    with pytest.raises(ValidationError):
        validate(data, lines, build_caption(data))


def test_validation_fails_on_cross_market_content():
    # A US index line smuggled into KR cards must fail validation.
    data = copy.deepcopy(MOCK_DATA)
    _, lines = render_all(data, Path("/tmp/ig-test-cards"))
    lines[1] = lines[1] + ["NASDAQ 23,606.80 (+1.17%)"]
    with pytest.raises(ValidationError):
        validate(data, lines, build_caption(data))


def test_validation_fails_on_tampered_number():
    import copy
    data = copy.deepcopy(MOCK_DATA)
    _, lines = render_all(data, Path("/tmp/ig-test-cards"))
    data["indices"]["KOSPI"]["last_close"] = 9999.99  # tamper after render
    with pytest.raises(ValidationError):
        validate(data, lines, build_caption(data))


def test_validation_rejects_banned_phrase():
    import copy
    data = copy.deepcopy(MOCK_DATA)
    _, lines = render_all(data, Path("/tmp/ig-test-cards"))
    caption = build_caption(data) + "\n매수하세요"
    with pytest.raises(ValidationError):
        validate(data, lines, caption)


def test_caption_report_style_no_disclaimer():
    """Report-style caption approved 2026-12-11 (and actually posted):
    '📝 오늘의 국장 요약 | YY.MM.DD (요일)', direction icons per
    item, summary line, '⭐ 관심 종목 5선', per-set hashtags. No
    disclaimer line (the user asked to remove it) and no set label."""
    caption = build_caption(MOCK_DATA)
    assert DISCLAIMER not in caption
    assert len(caption) <= 2200
    assert "매수" not in caption and "수익 보장" not in caption
    assert "📝 오늘의 국장 요약 | 26.12.11 (금)" in caption
    assert "📉 코스피 5,064.32(-5.36%)" in caption
    assert "코스닥 707.88(-3.53%)" in caption
    assert "🔻 양 지수 큰 폭 하락" in caption
    assert "⭐ 관심 종목 5선" in caption
    assert "📉 SK하이닉스 1,194,000원(-4.71%)" in caption
    for tag in ("#오늘의국장", "#국장", "#코스피", "#코스닥", "#주식"):
        assert tag in caption
    assert "한국 기준" not in caption
    assert "오늘의 시장요약" not in caption
    assert "(2026-12-11)의 시장 요약" not in caption
    for banned in ["장중", "AI 관심", "AI ", "선정", "추천", "경제 뉴스 TOP"]:
        assert banned not in caption, f"removed wording still in caption: {banned}"
    for banned in KR_SET_FORBIDDEN:
        assert banned not in caption, f"US content in KR caption: {banned}"


def test_us_caption_report_style():
    caption = build_caption(MOCK_US_DATA)
    assert DISCLAIMER not in caption
    assert len(caption) <= 2200
    assert "📝 오늘의 미장 요약 | 26.12.10 (목)" in caption
    assert "📈 S&P 500 7,100.15(+0.76%)" in caption
    assert "나스닥 23,606.80(+1.17%)" in caption
    assert "다우 49,380.79(+0.47%)" in caption
    assert "🔺 3대 지수 일제히 상승" in caption
    assert "⭐ 관심 종목 5선" in caption
    assert "📈 Meta $684.75(+5.45%)" in caption
    for tag in ("#오늘의미장", "#미장", "#나스닥", "#주식"):
        assert tag in caption
    assert "미국 기준" not in caption
    assert "7,100.15" in caption
    for banned in US_SET_FORBIDDEN:
        assert banned not in caption, f"KR content in US caption: {banned}"
    assert "#코스피" not in caption


def test_captions_differ_per_set():
    kr_caption = build_caption(MOCK_DATA)
    us_caption = build_caption(MOCK_US_DATA)
    assert "국장" in kr_caption
    assert "미장" in us_caption
    assert "미장" not in kr_caption
    assert "국장" not in us_caption
    assert kr_caption != us_caption
    assert "7,100.15" in us_caption
    assert "7,100.15" not in kr_caption
    assert "5,064.32" in kr_caption
    assert "5,064.32" not in us_caption


def test_caption_has_next_check_comment_and_save_lines():
    """Caption additions 2026-12-11: a '다음 체크' line, a comment-prompt
    question, a save prompt, and the four market-summary hashtags."""
    for data in (MOCK_DATA, MOCK_US_DATA):
        caption = build_caption(data)
        assert "📌 다음 체크: 다음 거래일 개장 전 오늘 흐름 복습" in caption
        assert "💬 오늘 가장 눈에 띈 종목은 무엇인가요?" in caption
        assert "🔖 저장해 두면 내일 장 전에 다시 볼 수 있어요" in caption
        for tag in ("#주식시황", "#장마감시황", "#주도주", "#특징주"):
            assert tag in caption


def test_card1_headline_is_a_question_about_the_biggest_move():
    """Card 1 hero headline is question-form since 2026-12-11: derived
    from the day's biggest index move (both indices down sharply ->
    '왜 이렇게 크게 빠졌을까?'; mixed -> '왜 엇갈렸을까?')."""
    from instagram_report.cards import _question_headline, card1_summary

    assert _question_headline([-5.36, -3.53], "") == "오늘 왜 이렇게 크게 빠졌을까?"
    assert _question_headline([-5.36, -3.53], "미국 증시, ") == "미국 증시, 오늘 왜 이렇게 빠졌을까?"
    assert _question_headline([-1.0, 2.0], "") == "오늘 왜 엇갈렸을까?"
    assert _question_headline([1.5, 2.0], "") == "오늘 왜 동반 상승했을까?"
    assert _question_headline([4.0, 5.0], "미국 증시, ") == "미국 증시, 오늘 왜 이렇게 올랐을까?"

    # Rendered card 1 (mock data): KR big fall, US joint rise.
    kr_card = card1_summary(copy.deepcopy(MOCK_DATA), variant="b")
    assert "오늘 왜 이렇게 크게 빠졌을까?" in "\n".join(kr_card.lines)
    us_card = card1_summary(copy.deepcopy(MOCK_US_DATA), variant="b")
    assert "미국 증시, 오늘 왜 동반 상승했을까?" in "\n".join(us_card.lines)
    # No orphaned "?" on its own wrapped line at hero size (56pt):
    # the US big-rise headline drops "크게" for exactly this reason.
    for card in (kr_card, us_card):
        assert "?" not in [ln.strip() for ln in card.lines]


def test_news_ranking_prefers_market_news_over_anecdote():
    from instagram_report.collect import _rank_news
    items = [
        {"title": "A 65-Year-Old Who Bought 1,000 Shares Just Watched It Climb 7%. Here's How Much His Gain Has Grown",
         "feed": "Google News - Markets", "published_at": "2026-12-11T17:02:16+00:00"},
        {"title": "Nasdaq rallies 1%, but stocks still head for losing week after brutal sell-off",
         "feed": "Google News - Markets", "published_at": "2026-12-11T16:31:42+00:00"},
        {"title": "Stock market today: Dow, S&P 500 rise as falling oil prices offset AI jitters",
         "feed": "Google News - Economy", "published_at": "2026-12-11T14:33:12+00:00"},
    ]
    top = _rank_news(items)
    assert len(top) == 3
    assert "65-Year-Old" not in top[0]["title"]
    assert "Nasdaq rallies" in top[0]["title"] or "Stock market today" in top[0]["title"]


def test_dedup_prevents_double_post(tmp_path):
    log = tmp_path / "posted_log.json"
    caption = build_caption(MOCK_DATA)
    digest = content_hash(caption, [])
    assert not already_posted("2026-12-11", digest, log)
    record_post("2026-12-11", digest, caption, "https://example.invalid/p/1", [], log)
    assert already_posted("2026-12-11", digest, log)
    assert not already_posted("2026-12-11", "otherhash", log)
    # Same content under a later report date is still a duplicate
    # (Monday run re-collecting Friday's close).
    assert already_posted("2026-12-14", digest, log)
    # Basis-date check: the mock caption carries the 2026-12-11 basis.
    assert already_posted_basis("2026-12-11", log, set_name="kr", kind="carousel")
    assert not already_posted_basis("2026-12-14", log, set_name="kr", kind="carousel")
    assert not already_posted_basis("2026-12-11", log, set_name="us", kind="carousel")


def test_dedup_is_scoped_per_set(tmp_path):
    log = tmp_path / "posted_log.json"
    caption = build_caption(MOCK_DATA)
    digest = content_hash(caption, [])
    record_post("2026-12-11", digest, caption, "https://example.invalid/p/1",
                [], log, set_name="kr")
    assert already_posted("2026-12-11", digest, log, set_name="kr")
    # Same date+hash as the KR set does not block the US set.
    assert not already_posted("2026-12-11", digest, log, set_name="us")


# --- Variants A (easy explanation) / B (RSI/MACD removed) -------------------
CARD_BG = (10, 25, 48)


def test_card1_has_no_gold_underline_bar_in_both_variants(tmp_path):
    """Both variants: no gold bar under the card 1 hero headline.

    The old bar sat at y 274-282, x 64-224 (single-line hero starting
    at y=200); that band must be plain background in both variants.
    """
    for variant in ("a", "b"):
        for data in (MOCK_DATA, MOCK_US_DATA):
            paths, _ = render_all(data, tmp_path / variant / data["basis_set"],
                                  variant=variant)
            img = Image.open(paths[0])
            band = img.crop((64, 274, 224, 282))
            assert all(px == CARD_BG for px in band.get_flattened_data()), (
                f"gold underline bar still present in variant {variant} "
                f"{data['basis_set']} card 1")


def test_variant_a_plain_language(tmp_path):
    """Variant A: RSI/MACD kept, each with a short plain-Korean sentence."""
    _, kr_lines = render_all(MOCK_DATA, tmp_path / "a" / "kr", variant="a")
    _, us_lines = render_all(MOCK_US_DATA, tmp_path / "a" / "us", variant="a")
    kr, us = _joined(kr_lines), _joined(us_lines)
    for banned in ("모멘텀", "중립 구간"):
        assert banned not in kr, f"unexplained jargon in KR variant A: {banned}"
        assert banned not in us, f"unexplained jargon in US variant A: {banned}"
    # RSI values are kept, with the plain sentence (card 3).
    assert "RSI 46.0" in kr and "RSI 31.9" in us
    assert "어느 한쪽으로 치우치지 않은 보통 수준" in kr
    # MACD plain sentences: KR watchlist is all positive, US is mixed.
    assert "단기 흐름이 위쪽을 향하고 있음" in kr
    assert "단기 흐름이 위쪽을 향하고 있음" in us
    assert "단기 흐름이 아래쪽을 향하고 있음" in us
    validate(MOCK_DATA, kr_lines, build_caption(MOCK_DATA), variant="a")
    validate(MOCK_US_DATA, us_lines, build_caption(MOCK_US_DATA), variant="a")


def test_variant_b_removes_rsi_macd_and_averages(tmp_path):
    """Variant B: no RSI/MACD content and no 20-day / 60-day average
    prices anywhere; freed space is filled with each stock's 5-day and
    20-day change (already-collected data only)."""
    _, kr_lines = render_all(MOCK_DATA, tmp_path / "b" / "kr", variant="b")
    _, us_lines = render_all(MOCK_US_DATA, tmp_path / "b" / "us", variant="b")
    kr, us = _joined(kr_lines), _joined(us_lines)
    for banned in ("RSI", "MACD", "히스토그램", "모멘텀", "중립 구간",
                   "최근 20일 평균", "최근 60일 평균", "20일 평균", "60일 평균"):
        assert banned not in kr, f"RSI/MACD/average content in KR variant B: {banned}"
        assert banned not in us, f"RSI/MACD/average content in US variant B: {banned}"
    # Card 3: each stock's 5-day / 20-day change fills the freed space.
    kr3, us3 = _joined([kr_lines[2]]), _joined([us_lines[2]])
    assert "5일 변동 -3.10%" in kr3 and "20일 변동 +5.20%" in kr3
    assert "5일 변동 -1.50%" in us3 and "20일 변동 +2.30%" in us3
    assert "관심 종목 5선" in kr3 and "관심 종목 5선" in us3
    # The watchlist close price and 1-day change still appear on card 3.
    assert "1,194,000원" in kr3 and "-4.71%" in kr3
    validate(MOCK_DATA, kr_lines, build_caption(MOCK_DATA), variant="b")
    validate(MOCK_US_DATA, us_lines, build_caption(MOCK_US_DATA), variant="b")
    # Cross-variant validation must fail both ways.
    with pytest.raises(ValidationError):
        validate(MOCK_DATA, kr_lines, build_caption(MOCK_DATA), variant="a")
    _, a_lines = render_all(MOCK_DATA, tmp_path / "a" / "kr", variant="a")
    with pytest.raises(ValidationError):
        validate(MOCK_DATA, a_lines, build_caption(MOCK_DATA), variant="b")


def test_validation_rejects_watchlist_not_five(tmp_path):
    """The watchlist must be exactly 5 stocks per set."""
    import copy
    data = copy.deepcopy(MOCK_DATA)
    _, lines = render_all(data, tmp_path / "kr", variant="b")
    data["watchlist"] = data["watchlist"][:3]
    with pytest.raises(ValidationError):
        validate(data, lines, build_caption(data), variant="b")


def test_cards_carry_watermark_bottom_left_only(tmp_path):
    """Every card carries a small "@stock.sum" watermark at the bottom
    left only (both sets, both variants). The bottom-right Instagram
    glyph + "stock.sum" ID was removed 2026-12-11 at the user's request.

    The watermark is drawn pixels, not text lines — the validation text
    lines deliberately do not contain "stock.sum".
    """
    for variant in ("a", "b"):
        for data in (MOCK_DATA, MOCK_US_DATA):
            paths, lines = render_all(data, tmp_path / variant / data["basis_set"],
                                      variant=variant)
            assert "stock.sum" not in _joined(lines)
            for p in paths:
                img = Image.open(p)
                assert img.size == (1080, 1350)
                # Bottom-left watermark region: must contain non-background pixels.
                left = img.crop((64, 1300, 320, 1336))
                assert any(px != CARD_BG for px in left.get_flattened_data()), (
                    f"no bottom-left watermark in {p}")
                # Bottom-right region: must be plain background (no
                # Instagram mark anymore).
                right = img.crop((760, 1300, 1016, 1336))
                assert all(px == CARD_BG for px in right.get_flattened_data()), (
                    f"bottom-right Instagram mark still present in {p}")


def test_caption_lists_five_watchlist_stocks():
    caption = build_caption(MOCK_DATA)
    assert "관심 종목 5선" in caption
    for name in ("SK하이닉스", "삼성전자", "현대차", "LG에너지솔루션", "NAVER"):
        assert name in caption
    us_caption = build_caption(MOCK_US_DATA)
    assert "관심 종목 5선" in us_caption
    for name in ("NVIDIA", "Meta", "Apple", "Tesla", "Amazon"):
        assert name in us_caption


def test_render_all_rejects_unknown_variant(tmp_path):
    with pytest.raises(ValueError):
        render_all(MOCK_DATA, tmp_path, variant="c")


# --- Reels (vertical 1080x1920 video, same data as the cards) ----------
# instagram_report/reels.py was never committed to this repository (only the
# reels/ output directory is tracked). The reel tests run only when that
# module is present; otherwise they are skipped with a clear reason instead
# of breaking the whole test run at collection time.
try:
    from instagram_report.reels import (  # noqa: E402
        INDEX_SECS, TITLE_SECS, TOTAL_SECS, build_slides, probe_video,
        render_reel)
    _HAS_REELS = True
except ImportError:
    _HAS_REELS = False
    INDEX_SECS = TITLE_SECS = TOTAL_SECS = None
    build_slides = probe_video = render_reel = None
from instagram_report.validate import validate_reel  # noqa: E402

requires_reels = pytest.mark.skipif(
    not _HAS_REELS,
    reason="instagram_report/reels.py is not in this repository — reel rendering unavailable")


@requires_reels
def test_reel_renders_slides_1080x1920_and_validates(tmp_path):
    """KR reel: 5 slides (title + 2 indices + watchlist + closing),
    10s total. US reel: 6 slides (title + 3 indices + watchlist +
    closing), 10s total. Every slide is 1080x1920, the video is
    1080x1920 at 30fps and 10 seconds, has an audio stream (BGM),
    the cover is a 1080x1920 JPEG, and validate_reel passes on the
    mock data. The closing slide shows the one-line market summary
    and the comment question on screen."""
    for data, n_slides in ((MOCK_DATA, 5), (MOCK_US_DATA, 6)):
        total = TOTAL_SECS
        out_dir = tmp_path / "reel" / data["basis_set"]
        video, cover, lines, meta = render_reel(data, out_dir)
        assert len(lines) == n_slides
        assert meta["slides"] == n_slides
        assert meta["width"] == 1080 and meta["height"] == 1920
        assert abs(meta["duration"] - total) <= 1.0
        assert meta["duration"] <= 11
        assert abs(meta["fps"] - 30) < 1
        assert meta["has_audio"] is True
        assert meta["audio_codec"] == "aac"
        assert video.exists() and video.suffix == ".mp4"
        assert cover.exists() and cover.suffix == ".jpg"
        cover_img = Image.open(cover)
        assert cover_img.size == (1080, 1920)
        for i, slide_path in enumerate(sorted((out_dir / "slides").glob("slide*.jpg")), 1):
            assert Image.open(slide_path).size == (1080, 1920)
        title = "오늘의 미장 요약" if data["basis_set"] == "us" else "오늘의 국장 요약"
        assert title in _joined(lines)
        basis_date = "26.12.10 (목)" if data["basis_set"] == "us" else "26.12.11 (금)"
        assert basis_date in _joined(lines)
        # Closing slide: one-line summary + comment question on screen.
        summary = ("3대 지수 일제히 상승" if data["basis_set"] == "us"
                   else "양 지수 큰 폭 하락")
        assert summary in _joined(lines)
        assert "오늘 가장 눈에 띈 종목은 무엇인가요?" in _joined(lines)
        # Slide durations add up to 10s.
        assert sum(secs for _, secs in build_slides(data)) == total
        # Reel validation passes (numbers re-checked against the data).
        checks = validate_reel(data, lines, build_caption(data))
        assert any("릴스 수치 대조 통과" in c for c in checks)


@requires_reels
def test_reel_contains_only_own_market_and_no_rsi(tmp_path):
    """Reel slides contain only their own market and no RSI/MACD
    content (variant B rules)."""
    for data, forbidden in ((MOCK_DATA, KR_SET_FORBIDDEN),
                            (MOCK_US_DATA, US_SET_FORBIDDEN)):
        slides = build_slides(data)
        joined = _joined([s.lines for s, _ in slides])
        for banned in forbidden:
            assert banned not in joined, f"cross-market content in reel: {banned}"
        for banned in ("RSI", "MACD", "히스토그램", "모멘텀",
                       "최근 20일 평균", "최근 60일 평균"):
            assert banned not in joined, f"RSI/MACD content in reel: {banned}"


@requires_reels
def test_reel_validation_rejects_tampered_number(tmp_path):
    """A tampered number on a reel slide fails validation."""
    slides = build_slides(MOCK_DATA)
    lines = [list(ls) for s, _ in slides for ls in [s.lines]]
    validate_reel(MOCK_DATA, lines, build_caption(MOCK_DATA))
    tampered = copy.deepcopy(lines)
    tampered[1] = [ln.replace("5,064.32", "9,999.99") for ln in tampered[1]]
    with pytest.raises(ValidationError):
        validate_reel(MOCK_DATA, tampered, build_caption(MOCK_DATA))


def test_reel_dedup_scoped_by_kind(tmp_path):
    """A posted carousel does not block its reel; a posted reel does
    block the same reel again."""
    log = tmp_path / "posted_log.json"
    caption = build_caption(MOCK_DATA)
    digest = content_hash(caption, [])
    record_post("2026-12-11", digest, caption, "https://example.invalid/p/1",
                [], log, set_name="kr", kind="carousel")
    assert already_posted("2026-12-11", digest, log, set_name="kr", kind="carousel")
    assert not already_posted("2026-12-11", digest, log, set_name="kr", kind="reel")
    record_post("2026-12-11", digest, caption, "https://example.invalid/p/2",
                [], log, set_name="kr", kind="reel")
    assert already_posted("2026-12-11", digest, log, set_name="kr", kind="reel")
    # The reel record does not block the carousel either.
    assert already_posted("2026-12-11", digest, log, set_name="kr", kind="carousel")
