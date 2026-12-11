"""경제 일정 — 사용자가 직접 관리하는 일정 목록.

데이터 원본은 data/economic_calendar.json이며, 사용자가 직접 편집하는
목록이다. 전용 캘린더 API는 연동되어 있지 않으므로, 이 파일에 없는
일정은 지어내지 않는다.

JSON 스키마 (파일은 빈 리스트 `[]`로 시작한다):
    [
      {"date": "2026-12-16", "event": "FOMC 회의", "market": "US", "source": "연준 홈페이지"},
      ...
    ]
- date: YYYY-MM-DD 형식의 날짜 문자열
- event: 일정 이름
- market: "KR" / "US" / "Global" 등 시장 구분 (선택)
- source: 일정 출처 (선택)

참고: JSON은 주석을 지원하지 않으므로, 스키마 설명은 이 모듈 docstring에
두었다. 파일에 주석을 넣으면 json.load가 실패한다.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_PATH = Path(__file__).resolve().parent / "economic_calendar.json"

# 경제 일정이 없음을 보고서에 알릴 때 쓰는 정직한 문구.
NO_API_NOTE = (
    "경제 일정(FOMC, 고용지표, CPI 발표일 등)은 전용 캘린더 API가 연동되지 않아 "
    "이 보고서에 자동 포함되지 않습니다. 연동 시 FRED 또는 Investing.com 캘린더 API 키가 필요합니다."
)


def load_events(path: str | Path | None = None) -> list[dict]:
    """economic_calendar.json에서 일정 목록을 읽는다.

    파일이 없거나 내용이 비어 있으면 빈 리스트를 반환한다.
    형식이 잘못된 항목(date/event 누락)은 건너뛰고, 파일 자체가
    깨졌으면 경고를 남기고 빈 리스트를 반환한다. 일정을 지어내지 않는다.
    """
    path = Path(path) if path is not None else DEFAULT_PATH
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        logger.warning("경제 일정 파일 읽기 실패 (%s): %s", path, exc)
        return []
    if isinstance(data, dict):
        # {"events": [...]} 형태도 허용한다.
        data = data.get("events", [])
    if not isinstance(data, list):
        logger.warning("경제 일정 파일 형식이 리스트가 아닙니다: %s", path)
        return []
    events: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        if not item.get("date") or not item.get("event"):
            continue
        events.append({
            "date": str(item["date"]),
            "event": str(item["event"]),
            "market": str(item.get("market", "")) if item.get("market") else "",
            "source": str(item.get("source", "")) if item.get("source") else "",
        })
    events.sort(key=lambda e: e["date"])
    return events


def upcoming_events(path: str | Path | None = None, from_date: str | None = None) -> list[dict]:
    """from_date(YYYY-MM-DD, 기본값: 오늘) 이후의 일정만 반환한다."""
    from datetime import date as _date

    ref = from_date or _date.today().isoformat()
    return [e for e in load_events(path) if e["date"] >= ref]


def format_events_lines(events: list[dict]) -> list[str]:
    """보고서용 일정 줄 목록. 일정이 없으면 정직한 안내 문구를 반환한다."""
    if not events:
        return [NO_API_NOTE,
                "사용자가 data/economic_calendar.json에 직접 일정을 추가하면 이 항목에 표시됩니다."]
    lines = []
    for e in events:
        market = f" ({e['market']})" if e.get("market") else ""
        source = f" — 출처: {e['source']}" if e.get("source") else ""
        lines.append(f"- {e['date']}: {e['event']}{market}{source}")
    return lines
