"""Tests for the Streamlit dashboard (app/dashboard.py + app/pages/).

Chart-builder and classification tests use small synthetic OHLCV frames
(labelled synthetic below) — no network, no real market data.
Run: .venv/bin/python -m pytest tests/test_dashboard.py -v
"""
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _synthetic_ohlcv(n=150, seed=42, drift=0.0):
    """Synthetic OHLCV frame for tests only (not real market data)."""
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(drift, 1.0, n))
    return pd.DataFrame({
        "Open": close + rng.normal(0, 0.3, n),
        "High": close + np.abs(rng.normal(0, 0.5, n)),
        "Low": close - np.abs(rng.normal(0, 0.5, n)),
        "Close": close,
        "Volume": rng.integers(1000, 5000, n),
    }, index=pd.date_range("2026-01-01", periods=n, freq="B"))


def _fake_fetch(code, market):
    """Fake collector returning synthetic data (labelled synthetic)."""
    return {"success": True, "data": _synthetic_ohlcv(), "source": "synthetic-test",
            "collected_at": "2026-01-01T00:00:00+00:00"}


# --- imports: every page module must import and expose render() ---

PAGE_MODULES = [
    "market_overview", "korea", "us", "stock_analysis", "screener",
    "watchlist", "news", "ai_insights", "daily_reports", "system_status",
]


@pytest.mark.parametrize("module", PAGE_MODULES)
def test_page_module_imports_and_has_render(module):
    import importlib
    mod = importlib.import_module(f"app.pages.{module}")
    assert callable(getattr(mod, "render", None))


def test_dashboard_router_has_ten_menus():
    text = (PROJECT_ROOT / "app" / "dashboard.py").read_text(encoding="utf-8")
    for menu in ["시장 현황", "한국 주식", "미국 주식", "종목 분석", "종목 스크리너",
                 "관심 종목", "뉴스 분석", "AI 인사이트", "일일 보고서", "시스템 상태"]:
        assert menu in text


# --- chart builders (synthetic data) ---

def test_candle_chart_synthetic():
    from app.pages.stock_analysis import candle_chart
    from analysis.technical import compute_all
    df = compute_all(_synthetic_ohlcv())
    fig = candle_chart(df.tail(60), "합성 테스트", show_sma=True, show_bollinger=True)
    kinds = [t.type for t in fig.data]
    assert "candlestick" in kinds
    assert any(t.name in ("SMA20", "SMA60", "BB_upper") for t in fig.data)


def test_candle_chart_toggles_off():
    from app.pages.stock_analysis import candle_chart
    from analysis.technical import compute_all
    df = compute_all(_synthetic_ohlcv())
    fig = candle_chart(df.tail(60), "합성 테스트", show_sma=False, show_bollinger=False)
    assert [t.type for t in fig.data] == ["candlestick"]


def test_volume_and_indicator_charts_synthetic():
    from app.pages.stock_analysis import indicator_chart, volume_chart
    from analysis.technical import compute_all
    df = compute_all(_synthetic_ohlcv())
    vfig = volume_chart(df.tail(60))
    assert any(t.type == "bar" for t in vfig.data)
    ifig = indicator_chart(df.tail(60), show_rsi=True, show_macd=True)
    assert len(ifig.data) >= 2  # RSI line + MACD hist bars
    ifig_off = indicator_chart(df.tail(60), show_rsi=False, show_macd=False)
    assert len(ifig_off.data) == 0


def test_insufficient_data_reason():
    from app.pages.stock_analysis import insufficient_data_reason
    assert insufficient_data_reason(None) is not None
    assert insufficient_data_reason(pd.DataFrame()) is not None
    assert insufficient_data_reason(_synthetic_ohlcv(n=5)) is not None
    assert "5행" in insufficient_data_reason(_synthetic_ohlcv(n=5))
    assert insufficient_data_reason(_synthetic_ohlcv(n=150)) is None


# --- stock list / screener helpers (synthetic data) ---

def test_build_stock_rows_synthetic():
    from app.pages._common import build_stock_rows
    rows = build_stock_rows([("000001", "합성종목", "KR")], "KR", fetch=_fake_fetch)
    assert len(rows) == 1
    assert rows.iloc[0]["종목"] == "합성종목"
    assert rows.iloc[0]["RSI14"] != "—"


def test_build_stock_rows_failure_shown_not_invented():
    from app.pages._common import build_stock_rows
    rows = build_stock_rows(
        [("000001", "합성종목", "KR")], "KR",
        fetch=lambda code, market: {"success": False, "error": "boom", "data": None})
    assert rows.iloc[0]["종가"] == "수집 실패"


def test_filter_stocks():
    from app.pages._common import filter_stocks
    stocks = [("005930", "삼성전자", "KOSPI"), ("AAPL", "Apple", "NASDAQ")]
    assert len(filter_stocks(stocks, "삼성")) == 1
    assert len(filter_stocks(stocks, "aapl")) == 1
    assert len(filter_stocks(stocks, "")) == 2
    assert filter_stocks(stocks, "없는종목") == []


def test_classify_stock_synthetic():
    from app.pages.screener import classify_stock
    # Strong upward drift -> recent rise + SMA20 above SMA60 expected.
    result = classify_stock(_synthetic_ohlcv(drift=0.8))
    assert "최근 상승" in result["matched"] or "이동평균선 돌파" in result["matched"]
    # Deterministic falling series (synthetic): last close drops >2%.
    n = 150
    close = np.linspace(200.0, 100.0, n)
    close[-1] = close[-2] * 0.96  # -4% on the last day
    falling = pd.DataFrame({
        "Open": close, "High": close * 1.01, "Low": close * 0.99,
        "Close": close, "Volume": np.full(n, 3000),
    }, index=pd.date_range("2026-01-01", periods=n, freq="B"))
    result_down = classify_stock(falling)
    assert "최근 하락" in result_down["matched"]


def test_screen_stocks_synthetic():
    from app.pages.screener import screen_stocks
    out = screen_stocks([("000001", "합성종목", "KR")], fetch=_fake_fetch)
    assert len(out) == 1
    assert out[0]["종목"] == "합성종목"
    assert isinstance(out[0]["조건"], list)


# --- news / AI classification helpers ---

def test_classify_news():
    from app.pages.news import classify_news
    items = [{"title": "삼성전자 실적 발표", "source": "테스트"},
             {"title": "글로벌 경제 성장률 전망", "source": "테스트"}]
    economy, company = classify_news(items)
    assert len(company) == 1 and len(economy) == 1


def test_classify_answer_lines():
    from app.pages.ai_insights import classify_answer_lines
    answer = ("삼성전자(005930) 분석 — 기준일 2026-01-01\n"
              "- 종가: 100.00, RSI14: 75.0\n"
              "- RSI 과매수 구간으로 단기 과열 가능성에 유의.\n"
              "- 상승 요인은 기술적 신호를 확인하세요.")
    sections = classify_answer_lines(answer)
    assert sections["verified_facts"]
    assert sections["computed_indicators"]
    assert sections["risks"]


# --- market overview rows (no network: hand-built overview dict) ---

def test_build_market_rows():
    from app.pages.market_overview import build_market_rows
    ov = {"indices": {name: {"success": True, "last_close": 1000.0,
                             "change_1d_pct": 1.0, "as_of": "2026-01-01",
                             "source": "test", "collected_at": "2026-01-01T00:00:00+00:00"}
                      for name in ["KOSPI", "KOSDAQ", "S&P 500", "NASDAQ", "Dow Jones"]},
          "macro": {"USD/KRW": {"success": True, "value": 1400.0, "source": "test",
                                "collected_at": "2026-01-01T00:00:00+00:00", "error": None},
                    "VIX": {"success": False, "value": None, "source": "test",
                            "collected_at": "2026-01-01T00:00:00+00:00", "error": "boom"}},
          "notes": []}
    rows = build_market_rows(ov)
    assert [r["항목"] for r in rows] == ["KOSPI", "KOSDAQ", "S&P 500", "NASDAQ",
                                         "Dow Jones", "USD/KRW", "VIX"]
    assert rows[0]["최신값"] == 1000.0
    assert "수집 실패" in rows[-1]["상태"]


# --- watchlist add/remove on a temp DB ---

def test_watchlist_add_remove(tmp_path):
    from app.pages.watchlist import add_watchlist, list_watchlist, remove_watchlist
    from data.storage.db import connect
    conn = connect(tmp_path / "test.db")
    assert list_watchlist(conn) == []
    add_watchlist(conn, "005930", "삼성전자", "KR")
    assert len(list_watchlist(conn)) == 1
    remove_watchlist(conn, "005930")
    assert list_watchlist(conn) == []
    conn.close()


# --- daily reports + workflow parsing (tmp files) ---

def test_list_and_read_reports(tmp_path):
    from app.pages.daily_reports import list_reports, read_report
    (tmp_path / "daily-2026-01-02.md").write_text("# 보고서 2", encoding="utf-8")
    (tmp_path / "daily-2026-01-01.md").write_text("# 보고서 1", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("무시됨", encoding="utf-8")
    files = list_reports(tmp_path)
    assert [p.name for p in files] == ["daily-2026-01-02.md", "daily-2026-01-01.md"]
    assert read_report(files[0]) == "# 보고서 2"


def test_parse_workflow_schedules(tmp_path):
    from app.pages.system_status import parse_workflow_schedules
    (tmp_path / "daily.yml").write_text(
        "name: Daily collection & report\n\non:\n  schedule:\n"
        "    # Every day at 07:00 UTC (16:00 KST)\n"
        '    - cron: "0 7 * * *"\n', encoding="utf-8")
    out = parse_workflow_schedules(tmp_path)
    assert len(out) == 1
    assert out[0]["schedules"][0]["cron"] == "0 7 * * *"
    assert "07:00 UTC" in out[0]["schedules"][0]["description"]


def test_system_status_helpers_on_temp_db(tmp_path):
    from app.pages.system_status import last_run_per_job, recent_errors
    from data.storage.db import connect, log_run
    conn = connect(tmp_path / "test.db")
    log_run(conn, "collect", "2026-01-01T00:00:00+00:00", "2026-01-01T00:01:00+00:00",
            "success", "ok")
    log_run(conn, "collect", "2026-01-02T00:00:00+00:00", "2026-01-02T00:01:00+00:00",
            "failed", "boom")
    per_job = last_run_per_job(conn)
    assert len(per_job) == 1 and per_job[0]["상태"] == "failed"
    assert len(recent_errors(conn)) == 1
    conn.close()


# --- AppTest: app loads without exception ---

def test_app_loads_with_apptest():
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "dashboard.py"))
    at.run(timeout=240)
    assert not at.exception
    # 메뉴는 st.navigation으로 등록된 한국어 10개만 있어야 한다.
    # app/pages/ 자동 탐색이 살아나면 common/stock list 같은 영어 항목이
    # 섞이고, 그 파일들은 render()를 호출하지 않아 빈 화면이 된다.
    registered = getattr(at, "_registered_pages", None)
    if registered:
        names = [p["page_name"] for p in registered.values()]
        assert names == ["시장 현황", "한국 주식", "미국 주식", "종목 분석",
                         "종목 스크리너", "관심 종목", "뉴스 분석", "AI 인사이트",
                         "일일 보고서", "시스템 상태"]


def test_dashboard_uses_st_navigation_not_pages_autodiscovery():
    text = (PROJECT_ROOT / "app" / "dashboard.py").read_text(encoding="utf-8")
    assert "st.navigation(" in text
    assert "st.Page(" in text


def test_menu_url_paths_do_not_collide_with_page_filenames():
    """url_path가 app/pages/<모듈>.py 파일명과 같으면 페이지 해시가 충돌해
    클릭 시 render()를 호출하지 않는 그 파일이 실행돼 빈 화면이 된다.
    (korea/us/screener/watchlist/news 메뉴가 실제로 그랬다.)"""
    import re
    text = (PROJECT_ROOT / "app" / "dashboard.py").read_text(encoding="utf-8")
    url_paths = re.findall(r'\("[^"]+", "([^"]+)", \w+\.render\)', text)
    assert len(url_paths) == 10
    assert len(set(url_paths)) == 10
    page_stems = {p.stem for p in (PROJECT_ROOT / "app" / "pages").glob("*.py")}
    assert not (set(url_paths) & page_stems), set(url_paths) & page_stems


# --- headless smoke test: streamlit serves HTTP 200 ---

def test_streamlit_serves_http_200():
    import subprocess
    port = 8502
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app/dashboard.py",
         "--server.headless", "true", "--server.port", str(port)],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 90
        last_error = None
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://localhost:{port}/", timeout=5) as resp:
                    assert resp.status == 200
                    return
            except Exception as exc:  # server not up yet
                last_error = exc
                time.sleep(2)
        raise AssertionError(f"streamlit did not serve HTTP 200 on port {port}: {last_error}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except Exception:
            proc.kill()


# --- 재무 요약 PER/PBR/EPS cells (synthetic values) ---

def test_valuation_metrics_always_shows_three_cells():
    from analysis.fundamental import summarise_valuation, valuation_metrics
    # 값이 전부 없는 경우에도 칸이 사라지지 않고 비어 있다고 표시된다.
    empty = {"name": "합성종목", "symbol": "000001", "valuation": {}}
    assert valuation_metrics(empty) == [
        ("PER", "비어 있음"), ("PBR", "비어 있음"), ("EPS", "비어 있음")]
    summary = summarise_valuation(empty)
    assert "PER 비어 있음" in summary
    assert "PBR 비어 있음" in summary
    assert "EPS 비어 있음" in summary


def test_valuation_metrics_formats_values():
    from analysis.fundamental import valuation_metrics
    # 합성 수치: DART 보완 등으로 값이 채워지면 그대로 표시된다.
    filled = {"valuation": {"trailing_pe": 12.34, "price_to_book": 1.234,
                             "trailing_eps": 5000}}
    assert valuation_metrics(filled) == [
        ("PER", "12.3배"), ("PBR", "1.23배"), ("EPS", "5,000")]
    partial = {"valuation": {"trailing_pe": None, "price_to_book": 0.85,
                              "trailing_eps": None}}
    assert valuation_metrics(partial) == [
        ("PER", "비어 있음"), ("PBR", "0.85배"), ("EPS", "비어 있음")]
