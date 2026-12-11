"""서비스 공용 인메모리 캐시.

TTL이 지난 항목은 만료된 것으로 취급한다. 실패 시 호출자는 이 캐시의
만료된 항목이라도(명시적으로) 돌려줄지 결정할 수 있다 — 기본 동작은
만료 여부와 관계없이 '마지막으로 성공한 데이터'를 반환하는 것이다.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CacheEntry:
    data: object
    cached_at: str  # ISO 8601 (UTC), 마지막 성공 시각
    cached_at_monotonic: float = field(default_factory=time.monotonic)


class TTLCache:
    """키별 인메모리 캐시 + TTL."""

    def __init__(self, ttl_seconds: float = 900):
        self.ttl_seconds = ttl_seconds
        self._store: dict[str, CacheEntry] = {}
        self.last_success: str | None = None  # 마지막 성공 시각 (ISO 8601)

    def get(self, key: str, allow_expired: bool = False) -> CacheEntry | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if not allow_expired and self._is_expired(entry):
            return None
        return entry

    def set(self, key: str, data) -> CacheEntry:
        entry = CacheEntry(data=data, cached_at=_now_iso())
        self._store[key] = entry
        self.last_success = entry.cached_at
        return entry

    def _is_expired(self, entry: CacheEntry) -> bool:
        return (time.monotonic() - entry.cached_at_monotonic) > self.ttl_seconds

    def is_fresh(self, key: str) -> bool:
        return self.get(key) is not None

    def clear(self) -> None:
        self._store.clear()
