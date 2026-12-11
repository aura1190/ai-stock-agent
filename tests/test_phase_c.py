"""Phase C tests: INSUFFICIENT_DATA signals, alert dedup, notifier fallback.

Alert-dedup tests use clearly-labelled SYNTHETIC data (flat 100 for 39 days,
then 110 on the last day with 3x volume): this is TEST DATA, not real prices.
It triggers sharp_move (+10%), volume_surge (2.73x) and rsi_extreme (RSI 100).
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import monitoring  # noqa: E402
from agents.monitoring import acknowledge_alert, check_watchlist, list_alerts  # noqa: E402
from agents.screening import build_signal  # noqa: E402
from automation import notifier  # noqa: E402
from data.storage.db import connect  # noqa: E402


# --- 1. INSUFFICIENT_DATA signal ---

def _screened_pick():
    return {"symbol": "TEST01", "name": "테스트종목", "screened": True,
            "conditions": ["volume_surge", "rsi_oversold", "above_sma60", "macd_positive"],
            "indicators": {"RSI14": 25.0, "MACD_hist": 0.5, "SMA20": 110.0, "SMA60": 100.0}}


def test_unscreened_pick_is_insufficient_data():
    pick = {"symbol": "TEST01", "name": "테스트종목", "screened": False,
            "reason": "데이터 부족 (이력 수집 실패)"}
    out = build_signal(pick, {}, False)
    assert out["signal"] == "INSUFFICIENT_DATA"
    assert out["score"] is None
    assert out["reason"]  # a reason must be present
    assert out["symbol"] == "TEST01"


def test_screened_pick_with_missing_indicators_is_insufficient_data():
    for indicators in (None, {}, {"RSI14": None, "MACD_hist": None, "SMA20": None, "SMA60": None}):
        pick = {"symbol": "TEST01", "name": "테스트종목", "screened": True,
                "indicators": indicators, "conditions": []}
        out = build_signal(pick, {}, False)
        assert out["signal"] == "INSUFFICIENT_DATA"
        assert out["score"] is None
        assert out["reason"]


def test_screened_pick_still_scores_as_before():
    # volume +1, RSI oversold +1, SMA20>SMA60 +1, MACD +1, PER 10 (+1) = 5 -> Bullish
    out = build_signal(_screened_pick(), {"valuation": {"trailing_pe": 10.0}}, False)
    assert out["signal"] == "Bullish"
    assert out["score"] == 5
    assert out["confidence"] == "high"


def test_screened_pick_bearish_scoring_unchanged():
    pick = {"symbol": "TEST01", "name": "테스트종목", "screened": True,
            "conditions": ["rsi_overbought"],
            "indicators": {"RSI14": 80.0, "MACD_hist": -0.5, "SMA20": 90.0, "SMA60": 100.0}}
    # RSI overbought -1, SMA20<SMA60 -1, MACD -1, market bearish -1 = -4 -> Bearish
    out = build_signal(pick, {"valuation": {"trailing_pe": 60.0}}, True)
    assert out["signal"] == "Bearish"
    assert out["score"] == -5  # -4 above plus PER > 50 (-1)


# --- 2. Alert dedup (synthetic data) ---

def _synthetic_df():
    # SYNTHETIC test data, not real prices: flat 100 for 39 days, then 110
    # with 3x volume on the last day.
    close = np.concatenate([np.full(39, 100.0), [110.0]])
    vol = np.concatenate([np.full(39, 10000.0), [30000.0]])
    idx = pd.date_range("2026-10-01", periods=len(close), freq="B")
    return pd.DataFrame({"Open": close, "High": close + 0.5, "Low": close - 0.5,
                         "Close": close, "Volume": vol}, index=idx)


def _synthetic_fetch(symbol, start):
    # SYNTHETIC fetch stub returning fixed synthetic data.
    return {"success": True, "data": _synthetic_df()}


@pytest.fixture
def watchlist_conn(tmp_path, monkeypatch):
    monkeypatch.setattr(monitoring, "fetch_kr_history", _synthetic_fetch)
    monkeypatch.setattr(monitoring, "fetch_us_history", _synthetic_fetch)
    conn = connect(tmp_path / "test_alerts.db")
    conn.execute("INSERT INTO watchlist (symbol, name, market, added_at) "
                 "VALUES (?,?,?,?)", ("TEST01", "테스트종목", "KR", "2026-12-11"))
    conn.commit()
    yield conn
    conn.close()


def test_alert_dedup_second_run_produces_one_row_set(watchlist_conn):
    first = check_watchlist(watchlist_conn)
    assert len(first) >= 1
    assert {a["type"] for a in first} == {"sharp_move", "volume_surge", "rsi_extreme"}
    rows_after_first = watchlist_conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    assert rows_after_first == len(first)

    second = check_watchlist(watchlist_conn)
    assert second == []  # duplicates within 24h are skipped, not returned
    rows_after_second = watchlist_conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    assert rows_after_second == rows_after_first


def test_acknowledge_alert_sets_flag(watchlist_conn):
    check_watchlist(watchlist_conn)
    row = watchlist_conn.execute("SELECT id, acknowledged FROM alerts LIMIT 1").fetchone()
    assert row is not None and row[1] == 0
    assert acknowledge_alert(watchlist_conn, row[0]) is True
    after = watchlist_conn.execute(
        "SELECT acknowledged FROM alerts WHERE id=?", (row[0],)).fetchone()[0]
    assert after == 1
    assert list_alerts(watchlist_conn)[-1]["acknowledged"] is True or \
        any(a["acknowledged"] for a in list_alerts(watchlist_conn))
    assert acknowledge_alert(watchlist_conn, 999999) is False


def test_notify_called_once_per_new_alert(watchlist_conn, monkeypatch):
    calls = []
    monkeypatch.setattr(notifier, "notify",
                        lambda title, message: calls.append((title, message)) or True)
    first = check_watchlist(watchlist_conn, notify=True)
    assert len(calls) == len(first) >= 1
    second = check_watchlist(watchlist_conn, notify=True)
    assert second == []
    assert len(calls) == len(first)  # no notification for deduped alerts


# --- 3. Notifier fallback ---

@pytest.mark.skipif(os.name == "nt", reason="Windows에서는 실제 알림 경로를 사용")
def test_notifier_returns_false_without_raising_on_linux():
    assert notifier.notify("테스트 제목", "테스트 메시지") is False
    assert notifier.notify("", "") is False
