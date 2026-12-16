"""Own pandas backtester (no backtesting.py — AGPL-3.0).

Strategy under test: SMA20 golden/death cross on SMA60 with an RSI filter.
- Buy when SMA20 crosses above SMA60 and RSI14 < 70.
- Sell when SMA20 crosses below SMA60.
- One position at a time, full capital, long only.
- Fees and slippage applied on every trade.
- Train/test split: the caller chooses the split date; metrics are reported
  separately for the test window. No look-ahead: signals use only data
  available at the close of day t, executed at day t+1 open.

Results are past performance only and never a guarantee of future returns.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from analysis.technical import compute_all  # noqa: E402
from data.collectors.market import fetch_kr_history, fetch_us_history  # noqa: E402

DEFAULT_FEE_PCT = 0.0015   # 0.15% per trade (KR online broker typical range)
DEFAULT_SLIPPAGE_PCT = 0.0005


def backtest_frame(df: pd.DataFrame, split: str = "2025-01-01",
                   fee_pct: float = DEFAULT_FEE_PCT,
                   slippage_pct: float = DEFAULT_SLIPPAGE_PCT,
                   initial_capital: float = 10_000_000.0) -> dict:
    """Core backtest on an OHLCV frame (testable with synthetic data)."""
    df = compute_all(df)
    df = df.dropna(subset=["SMA20", "SMA60", "RSI14"])
    if len(df) < 50:
        return {"success": False, "error": "not enough data after indicators",
                "rows": len(df)}
    df = df.copy()
    df["cross_up"] = (df["SMA20"] > df["SMA60"]) & (df["SMA20"].shift(1) <= df["SMA60"].shift(1))
    df["cross_down"] = (df["SMA20"] < df["SMA60"]) & (df["SMA20"].shift(1) >= df["SMA60"].shift(1))

    cash = initial_capital
    shares = 0.0
    trades: list[dict] = []
    equity_curve: list[tuple[str, float]] = []
    in_position = False

    for i in range(1, len(df)):
        date = df.index[i]
        prev = df.iloc[i - 1]
        open_px = float(df["Open"].iloc[i])
        if not in_position and bool(prev["cross_up"]) and prev["RSI14"] < 70:
            buy_px = open_px * (1 + slippage_pct)
            shares = cash / (buy_px * (1 + fee_pct))
            cash = 0.0
            in_position = True
            trades.append({"date": str(date.date()), "side": "BUY", "price": round(buy_px, 2),
                           "shares": round(shares, 4)})
        elif in_position and bool(prev["cross_down"]):
            sell_px = open_px * (1 - slippage_pct)
            cash = shares * sell_px * (1 - fee_pct)
            trades.append({"date": str(date.date()), "side": "SELL", "price": round(sell_px, 2),
                           "shares": round(shares, 4)})
            shares = 0.0
            in_position = False
        equity = cash + shares * float(df["Close"].iloc[i]) if in_position else cash
        equity_curve.append((str(date.date()), round(equity, 2)))

    if in_position:
        cash = shares * float(df["Close"].iloc[-1]) * (1 - fee_pct)
        trades.append({"date": str(df.index[-1].date()), "side": "SELL (close-out)",
                       "price": round(float(df["Close"].iloc[-1]), 2),
                       "shares": round(shares, 4)})
        shares = 0.0

    eq = pd.Series([e for _d, e in equity_curve],
                   index=pd.to_datetime([d for d, _e in equity_curve]))
    bench = df["Close"].reindex(eq.index).ffill()
    bench_ret = float(bench.iloc[-1] / bench.iloc[0] - 1) if len(bench) > 1 else 0.0
    metrics = _metrics(eq, initial_capital, trades, bench_ret)
    # Test-window metrics (no look-ahead: split is a plain date cut).
    split_dt = pd.Timestamp(split)
    test_eq = eq[eq.index >= split_dt]
    if len(test_eq) > 1:
        test_bench = df["Close"].reindex(test_eq.index).ffill()
        test_bench_ret = float(test_bench.iloc[-1] / test_bench.iloc[0] - 1)
        test_metrics = _metrics(test_eq, float(eq[eq.index < split_dt].iloc[-1])
                                if (eq.index < split_dt).any() else initial_capital,
                                [t for t in trades if t["date"] >= split], test_bench_ret)
    else:
        test_metrics = {}
    return {
        "success": True,
        "strategy": "SMA20/SMA60 cross + RSI<70 filter, long only, next-open execution",
        "data_range": f"{df.index[0].date()} ~ {df.index[-1].date()}",
        "fee_pct": fee_pct, "slippage_pct": slippage_pct,
        "initial_capital": initial_capital, "final_capital": round(cash, 2),
        "metrics": metrics, "test_window_from": split, "test_metrics": test_metrics,
        "trades": trades, "trade_count": len(trades),
        "note": "과거 성과이며 미래 수익을 보장하지 않습니다. 생존자 편향: 현재 상장 종목만 대상으로 합니다.",
    }


def run_backtest(symbol: str, market: str | None = None, start: str = "2024-01-01",
                 split: str = "2025-01-01", fee_pct: float = DEFAULT_FEE_PCT,
                 slippage_pct: float = DEFAULT_SLIPPAGE_PCT,
                 initial_capital: float = 10_000_000.0) -> dict:
    """Fetch data and run the SMA-cross backtest. Market inferred from symbol shape."""
    if market is None:
        market = "KR" if symbol.isdigit() else "US"
    res = fetch_kr_history(symbol, start) if market == "KR" else fetch_us_history(symbol, start)
    if not res.get("success"):
        return {"symbol": symbol, "success": False, "error": res.get("error"),
                "source": res.get("source")}
    out = backtest_frame(res["data"], split=split, fee_pct=fee_pct,
                         slippage_pct=slippage_pct, initial_capital=initial_capital)
    out["symbol"] = symbol
    out["market"] = market
    out["source"] = res["source"]
    return out


def _metrics(eq: pd.Series, initial: float, trades: list[dict], bench_ret: float) -> dict:
    if eq is None or len(eq) < 2:
        return {}
    total_ret = float(eq.iloc[-1] / initial - 1)
    days = max((eq.index[-1] - eq.index[0]).days, 1)
    ann_ret = float((1 + total_ret) ** (365 / days) - 1)
    daily = eq.pct_change().dropna()
    sharpe = float(daily.mean() / daily.std() * np.sqrt(252)) if daily.std() > 0 else 0.0
    running_max = eq.cummax()
    max_dd = float(((eq - running_max) / running_max).min())
    # Win rate on round trips (BUY->SELL pairs).
    wins = losses = 0
    for i in range(0, len(trades) - 1, 2):
        if trades[i]["side"].startswith("BUY") and i + 1 < len(trades):
            ret = trades[i + 1]["price"] / trades[i]["price"] - 1
            if ret > 0:
                wins += 1
            else:
                losses += 1
    total_round = wins + losses
    return {
        "cumulative_return_pct": round(total_ret * 100, 2),
        "annualised_return_pct": round(ann_ret * 100, 2),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "win_rate_pct": round(wins / total_round * 100, 1) if total_round else None,
        "sharpe_ratio": round(sharpe, 2),
        "round_trips": total_round,
        "benchmark_buy_hold_pct": round(bench_ret * 100, 2),
        "days": days,
    }


def signal_forward_returns(df, horizons=(1,5,20)):
    """Forward return after SMA cross-up signals (evaluation only)."""
    d=compute_all(df).dropna(subset=["SMA20","SMA60"])
    sig=(d["SMA20"]>d["SMA60"])&(d["SMA20"].shift(1)<=d["SMA60"].shift(1))
    out={}
    for h in horizons:
        r=(d["Close"].shift(-h)/d["Close"]-1)[sig].dropna()
        out[f"{h}d"]={"count":int(len(r)),"mean_pct":round(float(r.mean()*100),3) if len(r) else None,"win_rate_pct":round(float((r>0).mean()*100),1) if len(r) else None}
    return out

def walk_forward(df, folds=3, **kw):
    """Split chronologically into folds; run backtest per fold (no shuffling)."""
    if len(df)<200: return {"success":False,"error":"need >=200 rows"}
    size=len(df)//folds; results=[]
    for i in range(folds):
        part=df.iloc[max(0,i*size-80):(i+1)*size]  # warm-up overlap for indicators
        r=backtest_frame(part,split=str(part.index[min(80,len(part)-1)].date()),**kw)
        results.append({"fold":i+1,"success":r.get("success"),"metrics":r.get("metrics",{}),"trades":r.get("trade_count",0)})
    return {"success":True,"folds":results,"forward":signal_forward_returns(df)}
