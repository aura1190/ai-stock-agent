"""뉴스 서비스 — 최신 뉴스 조회와 종목별 필터, 규칙 기반 요약을 제공한다.

요약은 키워드 빈도를 세는 규칙 기반 휴리스틱이며, 결과에
'규칙 기반 요약 (AI 요약이 아님)'이라고 명시한다. AI 요약이라고
부르지 않는다. 수집 실패 시 캐시된 뉴스를 그 수집 시각과 함께
반환하고, 캐시도 없으면 실패를 그대로 알린다.
"""
from __future__ import annotations

from data.collectors.news import classify_impact, fetch_rss_news
from data.storage.db import connect, latest_news, save_news
from services._base import TTLCache

NEWS_TTL_SECONDS = 15 * 60  # 15분
RULE_BASED_LABEL = "규칙 기반 요약 (AI 요약이 아님)"


class NewsService:
    """뉴스 조회 서비스 (인메모리 캐시 + TTL)."""

    def __init__(self, ttl_seconds: float = NEWS_TTL_SECONDS,
                 fetch_fn=fetch_rss_news, db_path=None):
        self.cache = TTLCache(ttl_seconds)
        self._fetch_fn = fetch_fn
        self._db_path = db_path

    @property
    def last_success(self) -> str | None:
        return self.cache.last_success

    def _db_items(self, limit: int) -> list[dict]:
        if self._db_path is None:
            from config.settings import DB_PATH

            db_path = DB_PATH
        else:
            db_path = self._db_path
        conn = connect(db_path)
        try:
            return latest_news(conn, limit)
        finally:
            conn.close()

    def latest_news(self, limit: int = 20, refresh: bool = False) -> dict:
        """최신 뉴스를 반환한다.

        반환: {success, items, cached_at, from_cache, source, error}
        refresh=True면 RSS를 새로 가져오고 DB에 저장한 뒤 반환한다.
        """
        key = f"latest:{limit}"
        if not refresh:
            entry = self.cache.get(key)
            if entry is not None:
                return {**entry.data, "from_cache": True}
        try:
            result = self._fetch_fn()
            if not result.get("success") or not result.get("items"):
                raise RuntimeError(result.get("error") or "뉴스 수집 실패")
            items = result["items"][:limit]
            if self._db_path is not None:
                conn = connect(self._db_path)
                try:
                    save_news(conn, items)
                finally:
                    conn.close()
            data = {"success": True, "items": items,
                    "cached_at": None, "from_cache": False,
                    "source": result.get("source"), "error": None}
            saved = self.cache.set(key, data)
            return {**data, "cached_at": saved.cached_at}
        except Exception as exc:  # noqa: BLE001 - 수집 실패는 캐시/DB로 폴백
            entry = self.cache.get(key, allow_expired=True)
            if entry is not None:
                return {**entry.data, "from_cache": True,
                        "error": f"최신 수집 실패, 캐시 데이터 반환: {exc}"}
            try:
                items = self._db_items(limit)
            except Exception:  # noqa: BLE001 - DB마저 없으면 실패 반환
                items = []
            if items:
                data = {"success": True, "items": items, "cached_at": None,
                        "from_cache": True, "source": "DB 저장 데이터",
                        "error": f"최신 수집 실패, DB 저장 데이터 반환: {exc}"}
                saved = self.cache.set(key, data)
                return {**data, "cached_at": saved.cached_at}
            return {"success": False, "items": [], "cached_at": None,
                    "from_cache": False, "source": None, "error": str(exc)[:300]}

    def news_for_symbol(self, symbol: str, name: str | None = None,
                        limit: int = 20) -> dict:
        """제목/요약에 종목 코드나 이름이 들어간 뉴스만 필터해 반환한다."""
        result = self.latest_news(limit=limit * 3)
        if not result.get("success"):
            return {**result, "items": [], "symbol": symbol}
        keys = [k for k in (symbol, name) if k]
        lowered = [k.lower() for k in keys]
        matched = [n for n in result["items"]
                   if any(k in f"{n.get('title', '')} {n.get('summary', '')}".lower()
                          for k in lowered)]
        return {"success": True, "symbol": symbol, "name": name,
                "items": matched[:limit], "cached_at": result.get("cached_at"),
                "from_cache": result.get("from_cache"),
                "source": result.get("source"), "error": result.get("error")}

    def summarize_news(self, items: list[dict]) -> dict:
        """규칙 기반 뉴스 요약 — 키워드 분류 건수를 센다. AI 요약이 아니다."""
        counts = {"positive": 0, "negative": 0, "neutral": 0}
        for item in items or []:
            impact = item.get("impact")
            if impact not in counts:
                impact, _reason = classify_impact(
                    item.get("title", ""), item.get("summary", ""))
            counts[impact] += 1
        total = sum(counts.values())
        if total == 0:
            summary = "요약할 뉴스가 없습니다."
        else:
            dominant = max(counts, key=lambda k: counts[k])
            label = {"positive": "긍정", "negative": "부정", "neutral": "중립"}[dominant]
            summary = (
                f"뉴스 {total}건 중 긍정 {counts['positive']}건, 부정 {counts['negative']}건, "
                f"중립 {counts['neutral']}건으로 {label} 뉴스가 가장 많습니다."
            )
        return {
            "summary": summary,
            "counts": counts,
            "total": total,
            "method": RULE_BASED_LABEL,
            "note": "이 요약은 키워드 빈도를 세는 규칙 기반 휴리스틱이며 AI 요약이 아닙니다.",
        }


_default_service = NewsService()


def latest_news_list(limit: int = 20, refresh: bool = False) -> dict:
    """모듈 기본 NewsService로 최신 뉴스를 조회한다."""
    return _default_service.latest_news(limit=limit, refresh=refresh)
