"""시장 개요 서비스 — market_overview() 결과를 15분간 캐시한다.

API(수집) 실패 시 캐시된 개요를 그 수집 시각과 함께 반환하고,
캐시도 없으면 실패를 그대로 알린다. 값을 지어내지 않는다.
"""
from __future__ import annotations

from analysis.market import market_overview
from services._base import TTLCache

MARKET_OVERVIEW_TTL_SECONDS = 15 * 60  # 15분


class MarketService:
    """시장 개요 조회 서비스 (인메모리 캐시 + TTL)."""

    def __init__(self, ttl_seconds: float = MARKET_OVERVIEW_TTL_SECONDS,
                 overview_fn=market_overview):
        self.cache = TTLCache(ttl_seconds)
        self._overview_fn = overview_fn

    @property
    def last_success(self) -> str | None:
        return self.cache.last_success

    def get_market_overview(self, force_refresh: bool = False) -> dict:
        """시장 개요를 반환한다.

        반환: {success, data, cached_at, from_cache, error}
        - success: 이번 호출 또는 캐시에서 유효한 데이터를 얻었는지
        - data: market_overview() 결과 dict (없으면 None)
        - cached_at: 데이터 수집 시각 (ISO 8601)
        - from_cache: 캐시에서 반환했는지
        """
        if not force_refresh:
            entry = self.cache.get("overview")
            if entry is not None:
                return {"success": True, "data": entry.data,
                        "cached_at": entry.cached_at, "from_cache": True, "error": None}
        try:
            data = self._overview_fn()
        except Exception as exc:  # noqa: BLE001 - 수집 실패는 캐시로 폴백
            entry = self.cache.get("overview", allow_expired=True)
            if entry is not None:
                return {"success": True, "data": entry.data,
                        "cached_at": entry.cached_at, "from_cache": True,
                        "error": f"최신 수집 실패, 캐시 데이터 반환: {exc}"}
            return {"success": False, "data": None, "cached_at": None,
                    "from_cache": False, "error": str(exc)[:300]}
        entry = self.cache.set("overview", data)
        return {"success": True, "data": data, "cached_at": entry.cached_at,
                "from_cache": False, "error": None}


_default_service = MarketService()


def get_market_overview(force_refresh: bool = False) -> dict:
    """모듈 기본 MarketService로 시장 개요를 조회한다."""
    return _default_service.get_market_overview(force_refresh=force_refresh)
