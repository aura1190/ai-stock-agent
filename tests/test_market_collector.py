"""Regression tests for the Korean market collector fallbacks.

All data frames here are synthetic (labelled, test-only) and every network
library is replaced with a fake module — no network access, no real market
data. They cover the 2027-01-01 CI failure:
- KOSDAQ codes were requested from Yahoo with the wrong ``.KS`` suffix
  (Yahoo returned 404) instead of their own ``.KQ`` symbol.
- yfinance 1.x returns MultiIndex ``(field, ticker)`` columns even for a
  single-ticker download, which ``_normalise`` used to discard as empty.
- When FDR's default reader returned nothing, ``NAVER:{code}`` was never
  tried before falling back to yfinance.
- An empty watchlist (Korean collection returned 0 stocks) failed with the
  misleading "변형 A 카드에 RSI 쉬운 설명 문구가 없습니다" error instead of
  the watchlist-count error.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import data.collectors.market as market  # noqa: E402


def _ohlcv(n: int = 30, base: float = 100.0) -> pd.DataFrame:
    """Synthetic OHLCV frame (test-only, not real market data)."""
    idx = pd.date_range("2026-11-01", periods=n, freq="B")
    closes = [base + i for i in range(n)]
    return pd.DataFrame({
        "Open": closes, "High": [c + 1 for c in closes],
        "Low": [c - 1 for c in closes], "Close": closes,
        "Volume": [1000] * n,
    }, index=idx)


def _ohlcv_multiindex(n: int = 30, ticker: str = "086520.KQ") -> pd.DataFrame:
    """Synthetic frame shaped like a yfinance 1.x single-ticker download."""
    flat = _ohlcv(n)
    flat.columns = pd.MultiIndex.from_product([list(flat.columns), [ticker]])
    return flat


def _install_fdr(monkeypatch, reader):
    mod = types.ModuleType("FinanceDataReader")
    mod.DataReader = reader
    monkeypatch.setitem(sys.modules, "FinanceDataReader", mod)


def _install_yf(monkeypatch, download=None, ticker_info=None):
    mod = types.ModuleType("yfinance")
    if download is not None:
        mod.download = download
    if ticker_info is not None:
        class _Ticker:
            def __init__(self, symbol):
                self.symbol = symbol

            @property
            def info(self):
                return ticker_info(self.symbol)
        mod.Ticker = _Ticker
    monkeypatch.setitem(sys.modules, "yfinance", mod)


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    """Skip real sleeps (rate-limit delay, retry backoff) in these tests."""
    monkeypatch.setattr(market, "time", SimpleNamespace(sleep=lambda _s: None))


def test_kr_yahoo_candidates_use_market_suffix_first():
    assert market._kr_yahoo_candidates("086520") == ["086520.KQ", "086520.KS"]
    assert market._kr_yahoo_candidates("028300") == ["028300.KQ", "028300.KS"]
    assert market._kr_yahoo_candidates("247540") == ["247540.KQ", "247540.KS"]
    assert market._kr_yahoo_candidates("005930") == ["005930.KS", "005930.KQ"]
    # Unknown 6-digit code: .KS first, .KQ fallback.
    assert market._kr_yahoo_candidates("123456") == ["123456.KS", "123456.KQ"]
    # FDR index codes map to Yahoo index symbols; US symbols stay as-is.
    assert market._kr_yahoo_candidates("KS11") == ["^KS11"]
    assert market._kr_yahoo_candidates("KQ11") == ["^KQ11"]
    assert market._kr_yahoo_candidates("AAPL") == ["AAPL"]


@pytest.mark.parametrize("code, expected_first", [
    ("086520", "086520.KQ"),
    ("028300", "028300.KQ"),
    ("247540", "247540.KQ"),
    ("005930", "005930.KS"),
])
def test_fetch_kr_history_yfinance_tries_correct_suffix_first(
        monkeypatch, code, expected_first):
    fdr_calls: list[str] = []

    def fdr_reader(symbol, start):
        fdr_calls.append(symbol)
        return pd.DataFrame()  # FDR returns nothing -> fall to yfinance

    dl_calls: list[str] = []

    def download(symbol, start=None, progress=False, auto_adjust=False):
        dl_calls.append(symbol)
        if symbol == expected_first:
            return _ohlcv_multiindex(ticker=symbol)
        return pd.DataFrame()

    _install_fdr(monkeypatch, fdr_reader)
    _install_yf(monkeypatch, download=download)
    res = market.fetch_kr_history(code, "2026-09-01")
    assert res["success"] is True
    assert res["source"] == "yfinance"
    assert res["rows"] == 30
    # Plain code first, then the explicit Naver source, before yfinance.
    assert fdr_calls == [code, f"NAVER:{code}"]
    # Correct market suffix is the only download needed.
    assert dl_calls == [expected_first]


def test_fetch_kr_history_yfinance_falls_back_to_alternate_suffix(monkeypatch):
    def fdr_reader(symbol, start):
        return pd.DataFrame()

    dl_calls: list[str] = []

    def download(symbol, start=None, progress=False, auto_adjust=False):
        dl_calls.append(symbol)
        if symbol == "005930.KQ":
            return _ohlcv()
        return pd.DataFrame()

    _install_fdr(monkeypatch, fdr_reader)
    _install_yf(monkeypatch, download=download)
    res = market.fetch_kr_history("005930", "2026-09-01")
    assert res["success"] is True
    assert dl_calls == ["005930.KS", "005930.KQ"]


def test_fetch_kr_history_normalises_yfinance_multiindex_columns(monkeypatch):
    """yfinance 1.x MultiIndex columns must not be discarded as empty."""
    def fdr_reader(symbol, start):
        return pd.DataFrame()

    def download(symbol, start=None, progress=False, auto_adjust=False):
        return _ohlcv_multiindex(ticker=symbol)

    _install_fdr(monkeypatch, fdr_reader)
    _install_yf(monkeypatch, download=download)
    res = market.fetch_kr_history("086520", "2026-09-01")
    assert res["success"] is True
    assert res["source"] == "yfinance"
    assert list(res["data"].columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert res["last_close"] == float(res["data"]["Close"].iloc[-1])


@pytest.mark.parametrize("primary_mode", ["empty", "raises"])
def test_fetch_kr_history_tries_naver_source_before_yfinance(monkeypatch, primary_mode):
    fdr_calls: list[str] = []

    def fdr_reader(symbol, start):
        fdr_calls.append(symbol)
        if symbol == "NAVER:005930":
            return _ohlcv()
        if primary_mode == "raises":
            raise RuntimeError("KRX reader unavailable")
        return pd.DataFrame()

    def download(symbol, start=None, progress=False, auto_adjust=False):
        raise AssertionError("yfinance must not be called when NAVER: succeeds")

    _install_fdr(monkeypatch, fdr_reader)
    _install_yf(monkeypatch, download=download)
    res = market.fetch_kr_history("005930", "2026-09-01")
    assert res["success"] is True
    assert res["source"] == "FinanceDataReader"
    assert fdr_calls[0] == "005930" and fdr_calls[-1] == "NAVER:005930"
    if primary_mode == "empty":
        assert fdr_calls == ["005930", "NAVER:005930"]
    else:  # retries of the failing primary call, then the Naver source
        assert set(fdr_calls[:-1]) == {"005930"}


def test_fetch_quote_kosdaq_tries_kq_first(monkeypatch):
    tried: list[str] = []

    def ticker_info(symbol):
        tried.append(symbol)
        if symbol.endswith(".KQ"):
            return {"currency": "KRW", "currentPrice": 12345.0,
                    "regularMarketPrice": 12345.0}
        return {}

    _install_yf(monkeypatch, ticker_info=ticker_info)
    res = market.fetch_quote("086520", "KR")
    assert res["success"] is True
    assert res["current_price"] == 12345.0
    assert tried == ["086520.KQ"]


def test_fetch_quote_kospi_tries_ks_first_then_alternate(monkeypatch):
    tried: list[str] = []

    def ticker_info(symbol):
        tried.append(symbol)
        if symbol == "005930.KQ":
            return {"currency": "KRW", "currentPrice": 70000.0}
        return {}

    _install_yf(monkeypatch, ticker_info=ticker_info)
    res = market.fetch_quote("005930", "KR")
    assert res["success"] is True
    assert res["current_price"] == 70000.0
    assert tried == ["005930.KS", "005930.KQ"]


def test_fetch_quote_us_symbol_is_not_suffixed(monkeypatch):
    tried: list[str] = []

    def ticker_info(symbol):
        tried.append(symbol)
        return {"currency": "USD", "currentPrice": 123.45}

    _install_yf(monkeypatch, ticker_info=ticker_info)
    res = market.fetch_quote("AAPL", "US")
    assert res["success"] is True
    assert tried == ["AAPL"]


def test_validation_empty_watchlist_reports_watchlist_error_first():
    """0-stock Korean collection fails on the watchlist count, not RSI wording."""
    from instagram_report.validate import ValidationError, validate

    data = {"date": "2026-12-11", "basis_set": "kr", "indices": {}, "watchlist": []}
    with pytest.raises(ValidationError) as exc:
        validate(data, [["오늘의 시장요약"]], "", basis="kr", variant="a")
    msg = str(exc.value)
    assert "관심 종목" in msg and "0개" in msg
    assert "RSI" not in msg
