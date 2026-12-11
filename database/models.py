"""데이터베이스 행을 표현하는 dataclass 모델.

값은 DB에 저장된 그대로를 옮길 뿐, 새로 만들어내지 않는다. 필드가
비어 있으면 None이며, 호출자는 None을 '데이터 없음'으로 취급한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class StockInfo:
    """종목 기본 정보 (stocks 테이블, 스키마 v2)."""

    symbol: str
    name: str | None = None
    market: str | None = None
    sector: str | None = None
    currency: str | None = None
    updated_at: str | None = None


@dataclass
class PriceBar:
    """일별 OHLCV 한 행 (prices 테이블)."""

    symbol: str
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: float | None = None
    source: str | None = None


@dataclass
class IndicatorRow:
    """일별 기술 지표 한 행 (indicators 테이블)."""

    symbol: str
    date: str
    sma5: float | None = None
    sma20: float | None = None
    sma60: float | None = None
    sma120: float | None = None
    ema12: float | None = None
    ema26: float | None = None
    rsi14: float | None = None
    macd: float | None = None
    macd_signal: float | None = None
    macd_hist: float | None = None
    bb_mid: float | None = None
    bb_upper: float | None = None
    bb_lower: float | None = None
    bb_pctb: float | None = None
    volumema20: float | None = None
    atr14: float | None = None


@dataclass
class FundamentalRecord:
    """수집 시점별 재무 스냅샷 (fundamentals 테이블)."""

    symbol: str
    collected_at: str
    payload: dict = field(default_factory=dict)


@dataclass
class NewsItem:
    """뉴스 한 건 (news 테이블)."""

    url: str
    title: str | None = None
    published_at: str | None = None
    source: str | None = None
    feed: str | None = None
    summary: str | None = None
    impact: str | None = None
    impact_reason: str | None = None
    collected_at: str | None = None


@dataclass
class AnalysisResult:
    """분석 결과 한 건 (analysis_results 테이블)."""

    id: int | None = None
    kind: str = ""
    symbol: str | None = None
    created_at: str = ""
    payload: dict = field(default_factory=dict)


@dataclass
class RunRecord:
    """수집 실행 기록 한 건 (run_history 테이블)."""

    id: int | None = None
    job: str = ""
    started_at: str = ""
    finished_at: str | None = None
    status: str | None = None
    detail: str | None = None


@dataclass
class WatchlistItem:
    """관심 종목 한 건 (watchlist 테이블)."""

    symbol: str
    name: str | None = None
    market: str | None = None
    added_at: str = ""


@dataclass
class Alert:
    """알림 한 건 (alerts 테이블)."""

    id: int | None = None
    symbol: str | None = None
    alert_type: str = ""
    message: str = ""
    created_at: str = ""
    acknowledged: bool = False
