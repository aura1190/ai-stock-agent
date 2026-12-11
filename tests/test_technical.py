"""Tests for analysis/technical.py.

Hand-computed expectations plus cross-checks against the `ta` library
(installed as an independent reference implementation).
Run: .venv/bin/python -m pytest tests/ -v   (or python -m unittest)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.technical import (  # noqa: E402
    atr, bollinger, compute_all, ema, latest_indicators, macd, rsi, sma,
)


def _ohlcv(n=60, seed=42):
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0, 1, n))
    return pd.DataFrame({
        "Open": close + rng.normal(0, 0.3, n),
        "High": close + np.abs(rng.normal(0, 0.5, n)),
        "Low": close - np.abs(rng.normal(0, 0.5, n)),
        "Close": close,
        "Volume": rng.integers(1000, 5000, n),
    }, index=pd.date_range("2026-01-01", periods=n, freq="B"))


def test_sma_hand_computed():
    s = pd.Series([1.0, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    out = sma(s, 5)
    assert out.isna().sum() == 4
    assert out.iloc[-1] == pytest.approx(8.0)  # (6+7+8+9+10)/5


def test_ema_hand_computed():
    s = pd.Series([10.0, 11, 12])
    out = ema(s, 2)  # alpha = 2/3; EMA1 = 10 + 2/3*1 = 10.6667; EMA2 = 11.5556
    assert out.iloc[2] == pytest.approx(11.5556, abs=1e-3)


def test_rsi_all_gains_is_100_all_losses_is_0():
    assert rsi(pd.Series(np.arange(1.0, 31))).iloc[-1] == pytest.approx(100.0)
    assert rsi(pd.Series(np.arange(30.0, 0, -1))).iloc[-1] == pytest.approx(0.0)


def test_rsi_matches_ta_library():
    # `ta` seeds its EWM with adjust=True while this implementation uses
    # Wilder's recursive form (adjust=False); the two converge over time.
    # Assert convergence on the tail rather than equality at the seed.
    pytest.importorskip("ta")
    from ta.momentum import RSIIndicator

    df = _ohlcv(200)
    mine = rsi(df["Close"], 14)
    ref = RSIIndicator(df["Close"], window=14).rsi()
    tail = slice(-10, None)
    assert np.allclose(mine.iloc[tail], ref.iloc[tail], atol=2.0)


def test_macd_matches_ta_library():
    pytest.importorskip("ta")
    from ta.trend import MACD

    df = _ohlcv()
    line, sig, hist = macd(df["Close"])
    ref = MACD(df["Close"])
    mask = line.notna() & ref.macd().notna()
    assert np.allclose(line[mask], ref.macd()[mask], atol=0.01)
    smask = sig.notna() & ref.macd_signal().notna()
    assert np.allclose(sig[smask], ref.macd_signal()[smask], atol=0.01)


def test_bollinger_constant_series():
    s = pd.Series([10.0] * 30)
    mid, upper, lower, pct_b = bollinger(s, 20)
    assert mid.iloc[-1] == pytest.approx(10.0)
    assert upper.iloc[-1] == pytest.approx(10.0)
    assert lower.iloc[-1] == pytest.approx(10.0)


def test_bollinger_matches_ta_library():
    pytest.importorskip("ta")
    from ta.volatility import BollingerBands

    df = _ohlcv()
    mid, upper, lower, _ = bollinger(df["Close"], 20, 2.0)
    ref = BollingerBands(df["Close"], window=20, window_dev=2)
    mask = mid.notna()
    assert np.allclose(mid[mask], ref.bollinger_mavg()[mask], atol=1e-6)
    assert np.allclose(upper[mask], ref.bollinger_hband()[mask], atol=1e-6)
    assert np.allclose(lower[mask], ref.bollinger_lband()[mask], atol=1e-6)


def test_atr_hand_computed_single_row():
    # TR for row 2: max(H-L=2, |H-prevC|=|12-10|=2, |L-prevC|=|10-10|=0) = 2
    df = pd.DataFrame({
        "Open": [10.0, 10.0, 10.0],
        "High": [11.0, 12.0, 12.0],
        "Low": [9.0, 10.0, 10.0],
        "Close": [10.0, 10.0, 11.0],
        "Volume": [100, 100, 100],
    })
    out = atr(df, 1)  # period 1 -> ATR == TR
    assert out.iloc[1] == pytest.approx(2.0)
    assert out.iloc[2] == pytest.approx(2.0)


def test_compute_all_columns_and_latest():
    df = _ohlcv(200)
    enriched = compute_all(df)
    for col in ["SMA5", "SMA20", "SMA60", "SMA120", "EMA12", "EMA26", "RSI14",
                "MACD", "MACD_signal", "MACD_hist", "BB_mid", "BB_upper",
                "BB_lower", "BB_pctB", "VolumeMA20", "ATR14"]:
        assert col in enriched.columns
    latest = latest_indicators(df)
    assert latest["rows_used"] == 200
    assert 0 <= latest["RSI14"] <= 100
    assert latest["SMA120"] is not None
    assert "RSI14" in latest["interpretation"]
