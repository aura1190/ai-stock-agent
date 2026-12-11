"""Tests for analysis/backtest.py using clearly-labelled synthetic data.

Synthetic series: flat 100 for 80 days, linear rise to 130 over 30 days
(SMA20 crosses above SMA60 -> BUY), linear fall back to 100 over 30 days
(SMA20 crosses below SMA60 -> SELL). This is TEST DATA, not real prices.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.backtest import backtest_frame  # noqa: E402


def _synthetic():
    # Choppy moves on purpose, with a decline BEFORE the flat stretch: a
    # monotonic rise drives RSI to 100 and the strategy's RSI<70 filter
    # would (correctly) block the buy, and a long flat stretch leaves no
    # losses in the RSI window so the first gain day reads RSI 100. The
    # decline seeds the window with losses, so RSI is moderate at the
    # golden cross and the strategy buys, then sells on the death cross.
    decl = np.linspace(110, 100, 20)
    flat = np.full(10, 100.0)
    up = np.cumsum(np.tile([1.5, -1.0], 20)) + 100.0
    down = np.cumsum(np.tile([-1.5, 1.0], 20)) + up[-1]
    close = np.concatenate([np.full(40, 110.0), decl, flat, up, down])
    idx = pd.date_range("2024-01-01", periods=len(close), freq="B")
    return pd.DataFrame({
        "Open": close, "High": close + 0.5, "Low": close - 0.5,
        "Close": close, "Volume": np.full(len(close), 10000.0),
    }, index=idx)


def test_backtest_finds_cross_trades():
    out = backtest_frame(_synthetic(), split="2024-06-01")
    assert out["success"] is True
    assert out["trade_count"] >= 2  # at least one BUY and one SELL
    assert out["trades"][0]["side"] == "BUY"
    assert out["trades"][1]["side"] == "SELL"
    assert out["metrics"]["round_trips"] >= 1
    assert out["final_capital"] > 0


def test_backtest_metrics_keys():
    out = backtest_frame(_synthetic(), split="2024-06-01")
    m = out["metrics"]
    for key in ("cumulative_return_pct", "annualised_return_pct", "max_drawdown_pct",
                "win_rate_pct", "sharpe_ratio", "benchmark_buy_hold_pct"):
        assert key in m
    assert m["max_drawdown_pct"] <= 0  # drawdown is zero or negative


def test_backtest_flat_series_no_trades():
    idx = pd.date_range("2024-01-01", periods=140, freq="B")
    close = np.full(140, 100.0)
    df = pd.DataFrame({"Open": close, "High": close, "Low": close,
                       "Close": close, "Volume": np.full(140, 1000.0)}, index=idx)
    out = backtest_frame(df, split="2024-06-01")
    assert out["success"] is True
    assert out["trade_count"] == 0
    assert out["final_capital"] == 10_000_000.0
