"""분석 서비스 — 기술적 요약과 스크리닝을 캐시와 함께 제공한다.

스크리닝 로직은 agents.screening을 재사용한다(중복 구현 금지).
수집 실패 시 캐시된 결과를 그 수집 시각과 함께 반환하고, 캐시도
없으면 실패를 그대로 알린다. 값을 지어내지 않는다.
"""
from __future__ import annotations

from agents.screening import run_screening, screen_universe
from services._base import TTLCache
from services.stock_service import StockService

ANALYSIS_TTL_SECONDS = 30 * 60  # 30분
SCREENING_TTL_SECONDS = 30 * 60  # 30분


class AnalysisService:
    """기술적 요약 + 스크리닝 서비스 (인메모리 캐시 + TTL)."""

    def __init__(self, ttl_seconds: float = ANALYSIS_TTL_SECONDS,
                 stock_service: StockService | None = None,
                 screening_fn=run_screening, universe_fn=screen_universe):
        self.cache = TTLCache(ttl_seconds)
        self.screening_cache = TTLCache(SCREENING_TTL_SECONDS)
        self._stock_service = stock_service or StockService()
        self._screening_fn = screening_fn
        self._universe_fn = universe_fn

    @property
    def last_success(self) -> str | None:
        return self.cache.last_success

    def technical_summary(self, code: str, market: str,
                          name: str | None = None) -> dict:
        """한 종목의 기술적 지표 요약을 반환한다.

        반환: {success, symbol, name, market, indicators, interpretation,
               as_of, last_close, cached_at, from_cache, error}
        """
        key = f"tech:{market}:{code}"
        entry = self.cache.get(key)
        if entry is not None:
            return {**entry.data, "from_cache": True}
        try:
            detail = self._stock_service.get_stock_detail(code, market, name)
        except Exception as exc:  # noqa: BLE001
            return self._fallback(key, str(exc)[:300], code, market, name)
        if not detail.get("success") or not detail.get("indicators"):
            return self._fallback(key, detail.get("error") or "기술 지표 계산 불가",
                                  code, market, name)
        ind = detail["indicators"]
        result = {
            "success": True, "symbol": code, "name": name or code, "market": market,
            "indicators": ind, "interpretation": ind.get("interpretation", {}),
            "as_of": ind.get("as_of"), "last_close": ind.get("close"),
            "cached_at": None, "from_cache": False, "error": None,
        }
        saved = self.cache.set(key, result)
        return {**result, "cached_at": saved.cached_at}

    def _fallback(self, key: str, error: str, code: str, market: str,
                  name: str | None) -> dict:
        entry = self.cache.get(key, allow_expired=True)
        if entry is not None:
            return {**entry.data, "from_cache": True,
                    "error": f"최신 수집 실패, 캐시 데이터 반환: {error}"}
        return {"success": False, "symbol": code, "name": name or code, "market": market,
                "indicators": None, "interpretation": {}, "as_of": None,
                "last_close": None, "cached_at": None, "from_cache": False, "error": error}

    def screening(self, force_refresh: bool = False) -> dict:
        """전체 유니버스 스크리닝(run_screening) 결과를 반환한다.

        반환: {success, data, cached_at, from_cache, error}
        """
        if not force_refresh:
            entry = self.screening_cache.get("screening")
            if entry is not None:
                return {"success": True, "data": entry.data,
                        "cached_at": entry.cached_at, "from_cache": True, "error": None}
        try:
            data = self._screening_fn()
        except Exception as exc:  # noqa: BLE001
            entry = self.screening_cache.get("screening", allow_expired=True)
            if entry is not None:
                return {"success": True, "data": entry.data,
                        "cached_at": entry.cached_at, "from_cache": True,
                        "error": f"최신 스크리닝 실패, 캐시 데이터 반환: {exc}"}
            return {"success": False, "data": None, "cached_at": None,
                    "from_cache": False, "error": str(exc)[:300]}
        saved = self.screening_cache.set("screening", data)
        return {"success": True, "data": data, "cached_at": saved.cached_at,
                "from_cache": False, "error": None}

    def screen_universe(self, force_refresh: bool = False) -> dict:
        """종목별 스크리닝 pick 목록(screen_universe) 결과를 반환한다."""
        if not force_refresh:
            entry = self.screening_cache.get("universe")
            if entry is not None:
                return {"success": True, "data": entry.data,
                        "cached_at": entry.cached_at, "from_cache": True, "error": None}
        try:
            data = self._universe_fn()
        except Exception as exc:  # noqa: BLE001
            entry = self.screening_cache.get("universe", allow_expired=True)
            if entry is not None:
                return {"success": True, "data": entry.data,
                        "cached_at": entry.cached_at, "from_cache": True,
                        "error": f"최신 스크리닝 실패, 캐시 데이터 반환: {exc}"}
            return {"success": False, "data": None, "cached_at": None,
                    "from_cache": False, "error": str(exc)[:300]}
        saved = self.screening_cache.set("universe", data)
        return {"success": True, "data": data, "cached_at": saved.cached_at,
                "from_cache": False, "error": None}


_default_service = AnalysisService()


def technical_summary(code: str, market: str, name: str | None = None) -> dict:
    """모듈 기본 AnalysisService로 기술적 요약을 조회한다."""
    return _default_service.technical_summary(code, market, name)


def screening(force_refresh: bool = False) -> dict:
    """모듈 기본 AnalysisService로 스크리닝을 조회한다."""
    return _default_service.screening(force_refresh=force_refresh)
