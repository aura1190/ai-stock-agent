"""Technical indicators implemented in pure pandas/numpy.

No third-party indicator library is used: pandas-ta's upstream repository was
deleted, and a from-scratch implementation keeps every formula auditable and
testable against hand-computed values (see tests/test_technical.py).

Conventions
- Input DataFrame must have columns: Open, High, Low, Close, Volume
  (case-insensitive; normalised internally) and a DatetimeIndex.
- All functions return pandas Series aligned to the input index.
- NaN is returned where the lookback window is not yet available.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _close(df: pd.DataFrame) -> pd.Series:
    cols = {c.lower(): c for c in df.columns}
    return df[cols["close"]].astype(float)


def sma(series: pd.Series, window: int) -> pd.Series:
    """Simple moving average."""
    return series.rolling(window=window, min_periods=window).mean()


def ema(series: pd.Series, span: int) -> pd.Series:
    """Exponential moving average (adjust=False, Wilder-style recursion)."""
    return series.ewm(span=span, adjust=False, min_periods=span).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index (Wilder's smoothing, adjust=False recursion).

    Note: the `ta` library seeds its EWM with adjust=True, so its first
    ~30 values differ (up to ~25 points) and converge afterwards. Wilder's
    recursive form is the textbook definition and is used here.
    Range 0-100."""
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    # All-gain windows (avg_loss == 0) are RSI 100; all-loss windows are 0.
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(avg_gain != 0, 0.0)
    return out


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    """MACD line, signal line and histogram."""
    fast_ema = ema(series, fast)
    slow_ema = ema(series, slow)
    line = fast_ema - slow_ema
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    hist = line - sig
    return line, sig, hist


def bollinger(series: pd.Series, window: int = 20, num_std: float = 2.0):
    """Bollinger Bands: middle (SMA), upper, lower, and %B position."""
    mid = sma(series, window)
    # Population std (ddof=0): the standard Bollinger convention used by
    # TradingView and the `ta` reference library.
    std = series.rolling(window=window, min_periods=window).std(ddof=0)
    upper = mid + num_std * std
    lower = mid - num_std * std
    pct_b = (series - lower) / (upper - lower)
    return mid, upper, lower, pct_b


def volume_ma(volume: pd.Series, window: int = 20) -> pd.Series:
    """Volume moving average."""
    return volume.rolling(window=window, min_periods=window).mean()


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range (Wilder's smoothing)."""
    cols = {c.lower(): c for c in df.columns}
    high = df[cols["high"]].astype(float)
    low = df[cols["low"]].astype(float)
    close = df[cols["close"]].astype(float)
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def compute_all(df: pd.DataFrame) -> pd.DataFrame:
    """Attach every indicator to a copy of the OHLCV frame and return it."""
    out = df.copy()
    close = _close(out)
    cols = {c.lower(): c for c in out.columns}
    volume = out[cols["volume"]].astype(float)
    for w in (5, 20, 60, 120):
        out[f"SMA{w}"] = sma(close, w)
    out["EMA12"] = ema(close, 12)
    out["EMA26"] = ema(close, 26)
    out["RSI14"] = rsi(close, 14)
    macd_line, macd_sig, macd_hist = macd(close)
    out["MACD"] = macd_line
    out["MACD_signal"] = macd_sig
    out["MACD_hist"] = macd_hist
    mid, upper, lower, pct_b = bollinger(close)
    out["BB_mid"] = mid
    out["BB_upper"] = upper
    out["BB_lower"] = lower
    out["BB_pctB"] = pct_b
    out["VolumeMA20"] = volume_ma(volume, 20)
    out["ATR14"] = atr(out, 14)
    return out


def latest_indicators(df: pd.DataFrame) -> dict:
    """Latest indicator values plus a plain-language interpretation.

    Interpretation is rule-based and labelled as such; it is not a prediction.
    Returns a dict with values, the calculation date and the lookback used.
    """
    enriched = compute_all(df)
    row = enriched.iloc[-1]
    close = float(row["Close"])
    out = {
        "as_of": str(enriched.index[-1].date()),
        "rows_used": len(enriched),
        "close": close,
        "SMA5": _f(row.get("SMA5")),
        "SMA20": _f(row.get("SMA20")),
        "SMA60": _f(row.get("SMA60")),
        "SMA120": _f(row.get("SMA120")),
        "EMA12": _f(row.get("EMA12")),
        "EMA26": _f(row.get("EMA26")),
        "RSI14": _f(row.get("RSI14")),
        "MACD": _f(row.get("MACD")),
        "MACD_signal": _f(row.get("MACD_signal")),
        "MACD_hist": _f(row.get("MACD_hist")),
        "BB_mid": _f(row.get("BB_mid")),
        "BB_upper": _f(row.get("BB_upper")),
        "BB_lower": _f(row.get("BB_lower")),
        "BB_pctB": _f(row.get("BB_pctB")),
        "VolumeMA20": _f(row.get("VolumeMA20")),
        "ATR14": _f(row.get("ATR14")),
        "volume": _f(row.get("Volume")),
        "interpretation": {},
    }
    interp: dict[str, str] = {}
    if out["RSI14"] is not None:
        rsi_v = out["RSI14"]
        if rsi_v >= 70:
            interp["RSI14"] = f"과매수 구간 (RSI {rsi_v:.1f} ≥ 70). 단기 과열 가능성에 유의."
        elif rsi_v <= 30:
            interp["RSI14"] = f"과매도 구간 (RSI {rsi_v:.1f} ≤ 30). 단기 반등 가능성 있으나 추세 확인 필요."
        else:
            interp["RSI14"] = f"중립 구간 (RSI {rsi_v:.1f})."
    if out["SMA20"] is not None and out["SMA60"] is not None:
        interp["trend"] = (
            "단기 이평선(SMA20)이 중기 이평선(SMA60) 위에 있어 단기 상승 추세."
            if out["SMA20"] > out["SMA60"]
            else "단기 이평선(SMA20)이 중기 이평선(SMA60) 아래에 있어 단기 하락 추세."
        )
    if out["MACD_hist"] is not None:
        interp["MACD"] = (
            "MACD 히스토그램 양수: 상승 모멘텀 우세."
            if out["MACD_hist"] > 0
            else "MACD 히스토그램 음수: 하락 모멘텀 우세."
        )
    if out["BB_pctB"] is not None:
        pb = out["BB_pctB"]
        if pb > 1:
            interp["Bollinger"] = "볼린저 상단 돌파(%B > 1). 단기 과열 가능."
        elif pb < 0:
            interp["Bollinger"] = "볼린저 하단 이탈(%B < 0). 단기 과매도 가능."
        else:
            interp["Bollinger"] = f"볼린저 밴드 내부 (%B {pb:.2f})."
    if out["VolumeMA20"] is not None and out["volume"] is not None:
        ratio = out["volume"] / out["VolumeMA20"] if out["VolumeMA20"] else None
        out["volume_ratio_vs_ma20"] = round(ratio, 2) if ratio else None
        if ratio and ratio >= 2:
            interp["volume"] = f"거래량이 20일 평균의 {ratio:.1f}배로 급증."
        elif ratio and ratio >= 1.5:
            interp["volume"] = f"거래량이 20일 평균의 {ratio:.1f}배로 증가."
    out["interpretation"] = interp
    return out


def _f(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if pd.notna(f) else None
