"""Tests for services/ package — cache hit/expiry, failure fallback, errors.

아래 테스트는 외부 API를 호출하지 않는다. fetch 함수를 mock(가짜 함수)으로
주입해 캐시 동작만 검증한다 — mock 테스트임을 명시한다.
"""
import sys
import time
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.storage.db import connect, save_news  # noqa: E402
from services.analysis_service import AnalysisService  # noqa: E402
from services.market_service import MarketService  # noqa: E402
from services.news_service import NewsService  # noqa: E402
from services.stock_service import StockService  # noqa: E402


def _history_df(n=150):
    idx = pd.date_range("2025-06-01", periods=n, freq="D")
    close = [100.0 + i * 0.1 for i in range(n)]
    return pd.DataFrame({
        "Open": close, "High": [c + 1 for c in close], "Low": [c - 1 for c in close],
        "Close": close, "Volume": [1000 + i for i in range(n)],
    }, index=idx)


# --- MarketService (mock) ---

def test_market_service_cache_hit():
    """mock 테스트: 두 번째 호출은 캐시를 쓰고 fetch 함수를 다시 부르지 않는다."""
    calls = {"n": 0}

    def fake_overview():
        calls["n"] += 1
        return {"indices": {"KOSPI": {"success": True}}, "macro": {}}

    svc = MarketService(overview_fn=fake_overview)
    first = svc.get_market_overview()
    second = svc.get_market_overview()
    assert calls["n"] == 1
    assert first["success"] and second["success"]
    assert second["from_cache"] is True
    assert second["cached_at"] == first["cached_at"]
    assert svc.last_success == first["cached_at"]


def test_market_service_cache_expiry():
    """mock 테스트: TTL이 지나면 캐시가 만료되어 다시 수집한다."""
    calls = {"n": 0}

    def fake_overview():
        calls["n"] += 1
        return {"indices": {}}

    svc = MarketService(ttl_seconds=0.05, overview_fn=fake_overview)
    svc.get_market_overview()
    time.sleep(0.1)
    svc.get_market_overview()
    assert calls["n"] == 2


def test_market_service_failure_falls_back_to_cache():
    """mock 테스트: 수집 실패 시 캐시 데이터를 수집 시각과 함께 반환한다."""
    state = {"fail": False}

    def fake_overview():
        if state["fail"]:
            raise RuntimeError("네트워크 오류(mock)")
        return {"indices": {"KOSPI": {"success": True}}}

    svc = MarketService(overview_fn=fake_overview)
    first = svc.get_market_overview()
    state["fail"] = True
    second = svc.get_market_overview(force_refresh=True)
    assert second["success"] is True
    assert second["from_cache"] is True
    assert second["data"] == first["data"]
    assert second["cached_at"] == first["cached_at"]
    assert "캐시" in (second["error"] or "")


def test_market_service_failure_without_cache():
    """mock 테스트: 캐시도 없으면 실패를 그대로 알리고 값을 지어내지 않는다."""
    svc = MarketService(overview_fn=lambda: (_ for _ in ()).throw(RuntimeError("오류(mock)")))
    result = svc.get_market_overview()
    assert result["success"] is False
    assert result["data"] is None
    assert result["cached_at"] is None


# --- StockService (mock) ---

def _mock_history_fn():
    def fn(code, market):
        return {"success": True, "source": "mock", "collected_at": "2026-12-11T00:00:00+00:00",
                "data": _history_df()}
    return fn


def test_stock_service_detail_and_cache():
    """mock 테스트: 이력+지표+재무를 묶어 반환하고 두 번째 호출은 캐시를 쓴다."""
    svc = StockService(history_fn=_mock_history_fn(),
                       fundamental_fn=lambda c, m, n: {"symbol": c, "valuation": {}})
    detail = svc.get_stock_detail("005930", "KR", "삼성전자")
    assert detail["success"] is True
    assert detail["last_close"] == pytest.approx(114.9, abs=0.01)
    assert detail["indicators"] is not None
    assert detail["indicators"]["RSI14"] is not None
    assert detail["fundamentals"]["symbol"] == "005930"
    again = svc.get_stock_detail("005930", "KR", "삼성전자")
    assert again["from_cache"] is True
    assert again["last_close"] == detail["last_close"]


def test_stock_service_failure_falls_back_to_cache():
    """mock 테스트: 수집 실패 시 캐시된 상세를 반환한다."""
    state = {"fail": False}

    def fn(code, market):
        if state["fail"]:
            raise RuntimeError("수집 실패(mock)")
        return {"success": True, "source": "mock",
                "collected_at": "2026-12-11T00:00:00+00:00", "data": _history_df()}

    svc = StockService(history_fn=fn,
                       fundamental_fn=lambda c, m, n: {"symbol": c})
    first = svc.get_stock_detail("AAPL", "US", "Apple")
    assert first["success"] is True
    state["fail"] = True
    second = svc.get_stock_detail("AAPL", "US", "Apple", force_refresh=True)
    assert second["success"] is True and second["from_cache"] is True
    assert second["last_close"] == first["last_close"]


def test_stock_service_failure_without_cache():
    """mock 테스트: 캐시가 없으면 실패를 알리고 history를 None으로 둔다."""
    def fn(code, market):
        return {"success": False, "source": "mock",
                "collected_at": "2026-12-11T00:00:00+00:00", "error": "수집 실패(mock)"}

    svc = StockService(history_fn=fn,
                       fundamental_fn=lambda c, m, n: {"symbol": c})
    detail = svc.get_stock_detail("XXXX", "US", "없음")
    assert detail["success"] is False
    assert detail["history"] is None
    assert detail["indicators"] is None


# --- AnalysisService (mock) ---

def test_analysis_service_technical_summary_cached():
    """mock 테스트: 기술적 요약이 캐시되고, 해석이 함께 반환된다."""
    stock = StockService(history_fn=_mock_history_fn(),
                         fundamental_fn=lambda c, m, n: {"symbol": c})
    svc = AnalysisService(stock_service=stock)
    first = svc.technical_summary("005930", "KR", "삼성전자")
    assert first["success"] is True
    assert first["as_of"] is not None
    assert "RSI14" in first["interpretation"] or first["indicators"]["RSI14"] is not None
    second = svc.technical_summary("005930", "KR", "삼성전자")
    assert second["from_cache"] is True


def test_analysis_service_screening_failure_falls_back_to_cache():
    """mock 테스트: 스크리닝 실패 시 캐시 결과를 반환한다."""
    state = {"fail": False}
    calls = {"n": 0}

    def fake_screening():
        calls["n"] += 1
        if state["fail"]:
            raise RuntimeError("스크리닝 실패(mock)")
        return {"generated_at": "2026-12-11T00:00:00+00:00", "picks": [], "signals": []}

    svc = AnalysisService(screening_fn=fake_screening)
    first = svc.screening()
    assert first["success"] is True and calls["n"] == 1
    state["fail"] = True
    second = svc.screening(force_refresh=True)
    assert second["success"] is True and second["from_cache"] is True
    assert second["data"] == first["data"]


def test_analysis_service_screening_failure_without_cache():
    """mock 테스트: 캐시가 없으면 스크리닝 실패를 그대로 알린다."""
    svc = AnalysisService(screening_fn=lambda: (_ for _ in ()).throw(RuntimeError("실패(mock)")))
    result = svc.screening()
    assert result["success"] is False and result["data"] is None


# --- NewsService (mock) ---

def _news_items():
    return [
        {"url": "https://example.com/1", "title": "삼성전자 호실적 기록",
         "published_at": "2026-12-11T00:00:00+00:00", "source": "테스트",
         "feed": "mock", "summary": "삼성전자 실적이 크게 늘었다", "impact": "positive",
         "impact_reason": "규칙 기반", "collected_at": "2026-12-11T00:00:00+00:00"},
        {"url": "https://example.com/2", "title": "시장 하락 우려 확산",
         "published_at": "2026-12-10T00:00:00+00:00", "source": "테스트",
         "feed": "mock", "summary": "하락 우려가 커졌다", "impact": "negative",
         "impact_reason": "규칙 기반", "collected_at": "2026-12-11T00:00:00+00:00"},
    ]


def test_news_service_latest_and_symbol_filter():
    """mock 테스트: 최신 뉴스를 가져오고 종목명으로 필터한다."""
    svc = NewsService(fetch_fn=lambda: {"success": True, "source": "mock",
                                        "items": _news_items()})
    result = svc.latest_news(limit=10)
    assert result["success"] is True and len(result["items"]) == 2
    filtered = svc.news_for_symbol("005930", name="삼성전자", limit=10)
    assert len(filtered["items"]) == 1
    assert "삼성전자" in filtered["items"][0]["title"]
    assert svc.news_for_symbol("AAPL", name="Apple")["items"] == []


def test_news_service_rule_based_summary_label():
    """mock 테스트: 요약이 '규칙 기반'으로 명시되고 AI 요약이라고 하지 않는다."""
    svc = NewsService(fetch_fn=lambda: {"success": True, "source": "mock",
                                        "items": _news_items()})
    summary = svc.summarize_news(_news_items())
    assert "규칙 기반" in summary["method"]
    assert summary["counts"] == {"positive": 1, "negative": 1, "neutral": 0}
    assert summary["total"] == 2
    assert "AI 요약이 아닙니다" in summary["note"]
    assert svc.summarize_news([])["total"] == 0


def test_news_service_failure_falls_back_to_db(tmp_path):
    """mock 테스트: RSS 수집 실패 시 DB에 저장된 뉴스를 반환한다."""
    db_path = tmp_path / "news.db"
    conn = connect(db_path)
    save_news(conn, _news_items())
    conn.close()

    def failing_fetch():
        raise RuntimeError("RSS 실패(mock)")

    svc = NewsService(fetch_fn=failing_fetch, db_path=db_path)
    result = svc.latest_news(limit=10)
    assert result["success"] is True
    assert result["from_cache"] is True
    assert len(result["items"]) == 2
    assert result["items"][0]["title"] == "삼성전자 호실적 기록"
