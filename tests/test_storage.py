"""Tests for data/storage/db.py — dedup and safe-failure behaviour."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.storage.db import connect, load_prices, save_news, save_prices  # noqa: E402


def test_save_prices_dedup(tmp_path):
    conn = connect(tmp_path / "t.db")
    df = pd.DataFrame({
        "Open": [100.0, 101.0], "High": [102.0, 103.0], "Low": [99.0, 100.0],
        "Close": [101.0, 102.0], "Volume": [1000, 1100],
    }, index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    assert save_prices(conn, "005930", df, "test") == 2
    # Re-saving the same dates must not duplicate rows.
    assert save_prices(conn, "005930", df, "test") == 2
    loaded = load_prices(conn, "005930")
    assert len(loaded) == 2
    assert loaded["Close"].iloc[-1] == 102.0


def test_save_news_dedup(tmp_path):
    conn = connect(tmp_path / "t.db")
    items = [{"url": "https://example.com/1", "title": "T", "published_at": "2026-12-11T00:00:00+00:00",
              "source": "S", "feed": "F", "summary": "s", "impact": "neutral",
              "impact_reason": "r", "collected_at": "2026-12-11T00:00:00+00:00"}]
    save_news(conn, items)
    save_news(conn, items)  # duplicate URL must be ignored
    cur = conn.execute("SELECT COUNT(*) FROM news")
    assert cur.fetchone()[0] == 1
