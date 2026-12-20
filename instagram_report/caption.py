"""Caption generation (Korean, <=2200 chars) — report style.

One caption per set, each mentioning ONLY its own market:
- KR set (한국 주식 세트): "📝 오늘의 국장 요약 | YY.MM.DD (요일)" with
  KOSPI, KOSDAQ, Korean watchlist names and Korean hashtags only.
- US set (미국 주식 세트): "📝 오늘의 미장 요약 | YY.MM.DD (요일)" with
  S&P 500, 나스닥, 다우, US watchlist names and US hashtags only.

Report-style caption approved 2026-12-11 and actually posted: a
headline line with the basis date, one line of index closes with
direction icons, a one-line market summary, "⭐ 관심 종목 5선" with one
line per stock, a "다음 체크" line, a comment-prompt question and a
save prompt. No disclaimer line (the user asked to remove it) and no
set label ("한국 기준" / "미국 기준").

See also: validate.py::_check_caption (the shared caption rules).
"""
from __future__ import annotations

from datetime import date

from instagram_report import KR_HASHTAGS, US_HASHTAGS

_WEEKDAYS = "월화수목금토일"

# Display names used in the caption's index line (own market only).
_KR_INDICES = [("KOSPI", "코스피"), ("KOSDAQ", "코스닥")]
_US_INDICES = [("S&P 500", "S&P 500"), ("NASDAQ", "나스닥"),
               ("Dow Jones", "다우")]


def _fmt_pct(v) -> str:
    return f"{v:+.2f}%" if v is not None else "데이터 없음"


def _fmt_close(v) -> str:
    return f"{v:,.2f}" if v is not None else "데이터 없음"


def _direction_icon(v) -> str:
    if v is None:
        return "➖"
    if v > 0:
        return "📈"
    if v < 0:
        return "📉"
    return "➖"


def format_basis_date(data: dict) -> str:
    """Basis date shown in the caption title, e.g. '26.12.11 (금)'.

    Uses the latest index basis date in ``data_basis`` (KR: the report
    date's Korean close; US: the last completed US session's close) and
    falls back to the report date when no index basis is recorded.
    """
    dates = [d for d in ((data.get("data_basis") or {}).get("indices") or {}).values() if d]
    basis_date = max(dates) if dates else data.get("date")
    d = date.fromisoformat(basis_date)
    return f"{d:%y.%m.%d} ({_WEEKDAYS[d.weekday()]})"


def _summary_line(changes: list, basis: str) -> str:
    """One-line read of the day from this market's own index moves."""
    word = "3대 지수" if basis == "us" else "양 지수"
    vals = [v for v in changes if v is not None]
    if not vals:
        return f"➖ {word} 데이터 없음"
    if all(v > 0 for v in vals):
        if all(v >= 3 for v in vals):
            return f"🔺 {word} 큰 폭 상승"
        return f"🔺 {word} 일제히 상승"
    if all(v < 0 for v in vals):
        if all(v <= -3 for v in vals):
            return f"🔻 {word} 큰 폭 하락"
        return f"🔻 {word} 일제히 하락"
    if all(v == 0 for v in vals):
        return f"➖ {word} 보합"
    return f"🔻🔺 {word} 혼조"


def _wl_lines(data: dict) -> list[str]:
    out = []
    for item in data.get("watchlist") or []:
        price = (f"{item['close']:,.0f}원" if item.get("currency") == "KRW"
                 else f"${item['close']:,.2f}") if item.get("close") is not None else "데이터 없음"
        icon = _direction_icon(item.get("change_1d_pct"))
        out.append(f"{icon} {item['name']} {price}({_fmt_pct(item.get('change_1d_pct'))})")
    return out


def build_caption(data: dict) -> str:
    basis = "us" if data.get("basis_set") == "us" else "kr"
    indices = data.get("indices") or {}
    title = "오늘의 미장 요약" if basis == "us" else "오늘의 국장 요약"
    spec = _US_INDICES if basis == "us" else _KR_INDICES
    parts_idx: list[str] = []
    changes: list = []
    for key, label in spec:
        idx = indices.get(key) or {}
        chg = idx.get("change_1d_pct")
        changes.append(chg)
        parts_idx.append(
            f"{_direction_icon(chg)} {label} {_fmt_close(idx.get('last_close'))}"
            f"({_fmt_pct(chg)})")
    hashtags = US_HASHTAGS if basis == "us" else KR_HASHTAGS
    parts = [
        f"📝 {title} | {format_basis_date(data)}",
        ", ".join(parts_idx),
        _summary_line(changes, basis),
        "⭐ 관심 종목 5선",
        *_wl_lines(data),
        "📌 다음 체크: 다음 거래일 개장 전 오늘 흐름 복습",
        "💬 오늘 가장 눈에 띈 종목은 무엇인가요?",
        "🔖 저장해 두면 내일 장 전에 다시 볼 수 있어요",
        "",
        " ".join(hashtags),
    ]
    caption = "\n".join(parts)
    assert len(caption) <= 2200, f"caption too long: {len(caption)}"
    return caption
