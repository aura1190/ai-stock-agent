"""종목 상세 서비스 — 가격 이력 + 기술 지표 + 재무 정보를 묶어 제공한다.

수집 실패 시 캐시된 상세를 그 수집 시각과 함께 반환하고, 캐시도
없으면 실패를 그대로 알린다. 값을 지어내지 않는다.
"""
from __future__ import annotations

from analysis.fundamental import analyse_stock
from analysis.technical import latest_indicators
from data.collectors.market import fetch_kr_history, fetch_us_history
from data.storage.db import connect, load_prices
from services._base import TTLCache

STOCK_DETAIL_TTL_SECONDS = 15 * 60  # 15분


def _fetch_history(code: str, market: str) -> dict:
    if market in ("KR", "KOSPI", "KOSDAQ"):
        return fetch_kr_history(code, "2025-06-01")
    return fetch_us_history(code, "2025-06-01")


class StockService:
    """종목 상세 조회 서비스 (인메모리 캐시 + TTL)."""

    def __init__(self, ttl_seconds: float = STOCK_DETAIL_TTL_SECONDS,
                 history_fn=_fetch_history, fundamental_fn=analyse_stock,
                 db_path=None):
        self.cache = TTLCache(ttl_seconds)
        self._history_fn = history_fn
        self._fundamental_fn = fundamental_fn
        self._db_path = db_path

    @property
    def last_success(self) -> str | None:
        return self.cache.last_success

    def get_stock_detail(self, code: str, market: str, name: str | None = None,
                         force_refresh: bool = False) -> dict:
        """종목 상세를 반환한다.

        반환: {success, symbol, name, market, history(DataFrame|None),
               indicators, fundamentals, source, collected_at, as_of,
               last_close, cached_at, from_cache, error}
        history가 DataFrame이면 indicators는 latest_indicators() 결과이다.
        """
        key = f"{market}:{code}"
        if not force_refresh:
            entry = self.cache.get(key)
            if entry is not None:
                return {**entry.data, "from_cache": True}
        try:
            detail = self._build_detail(code, market, name)
        except Exception as exc:  # noqa: BLE001 - 수집 실패는 캐시로 폴백
            entry = self.cache.get(key, allow_expired=True)
            if entry is not None:
                return {**entry.data, "from_cache": True,
                        "error": f"최신 수집 실패, 캐시 데이터 반환: {exc}"}
            return {"success": False, "symbol": code, "name": name, "market": market,
                    "history": None, "indicators": None, "fundamentals": None,
                    "source": None, "collected_at": None, "as_of": None,
                    "last_close": None, "cached_at": None, "from_cache": False,
                    "error": str(exc)[:300]}
        if not detail.get("success"):
            entry = self.cache.get(key, allow_expired=True)
            if entry is not None:
                return {**entry.data, "from_cache": True,
                        "error": f"최신 수집 실패, 캐시 데이터 반환: {detail.get('error')}"}
            return {**detail, "from_cache": False}
        entry = self.cache.set(key, detail)
        return {**detail, "cached_at": entry.cached_at, "from_cache": False}

    def _build_detail(self, code: str, market: str, name: str | None) -> dict:
        # 저장된 가격을 먼저 쓰고, 부족하면 새로 수집한다.
        df = None
        source = None
        collected_at = None
        if self._db_path is not None:
            conn = connect(self._db_path)
            try:
                df = load_prices(conn, code, limit=250)
            finally:
                conn.close()
        if df is None or len(df) < 130:
            res = self._history_fn(code, market)
            if not res.get("success"):
                return {"success": False, "symbol": code, "name": name, "market": market,
                        "history": None, "indicators": None, "fundamentals": None,
                        "source": res.get("source"), "collected_at": res.get("collected_at"),
                        "as_of": None, "last_close": None, "cached_at": None,
                        "error": res.get("error")}
            df = res["data"]
            source = res.get("source")
            collected_at = res.get("collected_at")
        indicators = latest_indicators(df) if df is not None and len(df) >= 2 else None
        fundamentals = self._fundamental_fn(code, market, name or code)
        return {
            "success": True, "symbol": code, "name": name or code, "market": market,
            "history": df, "indicators": indicators, "fundamentals": fundamentals,
            "source": source or "DB 저장 데이터",
            "collected_at": collected_at or (indicators or {}).get("as_of"),
            "as_of": (indicators or {}).get("as_of"),
            "last_close": (indicators or {}).get("close"),
            "cached_at": None, "error": None,
        }


_default_service = StockService()


def get_stock_detail(code: str, market: str, name: str | None = None,
                     force_refresh: bool = False) -> dict:
    """모듈 기본 StockService로 종목 상세를 조회한다."""
    return _default_service.get_stock_detail(code, market, name, force_refresh)
