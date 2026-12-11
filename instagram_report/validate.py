"""Content validation: re-check every number/date on the cards against the
collected source data, enforce strict market separation, and enforce the
no-recommendation / no-guarantee rules. Any failure aborts the post
(ValidationError).

Market separation (hard check): a set must contain ONLY its own market.
- KR set (한국 주식 세트): KOSPI, KOSDAQ, Korean stocks, USD/KRW only.
  Any US name (NASDAQ, S&P, Dow, VIX, "미국", ...) fails validation.
- US set (미국 주식 세트): S&P 500, NASDAQ, Dow, US stocks, VIX, US 10Y
  only. Any Korean name (KOSPI, KOSDAQ, "한국", Korean stock names, ...)
  fails validation.

Per-set freshness rules (indices are hard-checked — a set built on the
other set's basis must fail, never silently pass):
- KR set (한국 기준): KR indices dated the report date (Korean close).
- US set (미국 기준): US indices dated BEFORE the report date
  (yesterday's US close — the last completed US session) and within
  5 calendar days.
Watchlist/macro freshness mismatches are reported as notes, not failures.
Reference dates (as_of) are recorded in the run log only and are NOT
printed on the cards, so they are not part of the expected strings.
Card rules added 2026-12-11: card 2 (both sets) shows no 1-day
figures next to the indices (no 1-day bar row); the 5-day bar shows
its number next to it, just like the 20-day bar. Card 4 was deleted
entirely 2026-12-11 — each set now has 3 cards.
Every card carries a small "@stock.sum" watermark at the bottom left
as drawn pixels — it is not part of the validated text lines.
(The bottom-right Instagram glyph + "stock.sum" ID was removed
2026-12-11 at the user's request.)
"""
from __future__ import annotations

from instagram_report import BANNED_PHRASES, DISCLAIMER


class ValidationError(Exception):
    pass


# Cross-market strings: if any of these appears in a set's cards or
# caption, that set is contaminated with the other market's content.
CROSS_MARKET_STRINGS = {
    # KR set must not mention the US market at all.
    "kr": ["NASDAQ", "S&P", "Dow Jones", "다우", "나스닥", "VIX",
           "국채", "미국"],
    # US set must not mention the Korean market at all.
    "us": ["KOSPI", "KOSDAQ", "코스피", "코스닥", "한국", "원/달러",
           "삼성전자", "SK하이닉스", "현대차", "LG에너지솔루션", "LG화학",
           "NAVER", "카카오", "에코프로", "HLB"],
}


def _fmt_pct(v) -> str:
    return f"{v:+.2f}%" if v is not None else "데이터 없음"


def expected_strings(data: dict, variant: str = "a", basis: str | None = None) -> set[str]:
    """Every formatted number the cards must show, derived from data.

    Reference dates (as_of) and the report date are recorded in the run
    log only and are NOT printed on the cards, so they are not part of
    the expected strings. Variant ``"b"`` removes all RSI/MACD content
    from the cards, so RSI values are not expected there. The US set's
    card 2 shows no 1-day / 5-day figures next to the indices (no
    1-day bar row; the 5-day bar has no number; the 20-day bar keeps
    its number), so for the US basis the indices' 5-day change is not
    expected on the cards either (Dow's 5-day change appears nowhere
    else; S&P 500 / NASDAQ 5-day changes still appear on card 1).
    """
    basis = basis or data.get("basis_set") or "kr"
    out: set[str] = set()
    for idx in (data.get("indices") or {}).values():
        if idx.get("last_close") is not None:
            out.add(f"{idx['last_close']:,.2f}")
        if idx.get("change_1d_pct") is not None:
            out.add(_fmt_pct(idx["change_1d_pct"]))
        if idx.get("change_5d_pct") is not None:
            out.add(_fmt_pct(idx["change_5d_pct"]))
    for item in data.get("watchlist") or []:
        if item.get("close") is not None:
            out.add(f"{item['close']:,.0f}원" if item.get("currency") == "KRW"
                    else f"${item['close']:,.2f}")
        if item.get("change_1d_pct") is not None:
            out.add(_fmt_pct(item["change_1d_pct"]))
        if variant == "a" and item.get("rsi14") is not None:
            out.add(f"RSI {item['rsi14']:.1f}")
        if variant == "b":
            # Variant B shows each stock's 5-day / 20-day change on
            # card 3 (no RSI/MACD, no 20-day / 60-day average prices).
            if item.get("change_5d_pct") is not None:
                out.add(_fmt_pct(item["change_5d_pct"]))
            if item.get("change_20d_pct") is not None:
                out.add(_fmt_pct(item["change_20d_pct"]))
    for mname, unit in [("USD/KRW", "원"), ("VIX", ""), ("US 10Y Treasury Yield", "%")]:
        m = (data.get("macro", {}) or {}).get(mname) or {}
        if m.get("value") is not None:
            out.add(f"{m['value']:,.2f}{unit}")
        if m.get("change_1d_pct") is not None:
            out.add(_fmt_pct(m["change_1d_pct"]))
    return out


def validate(data: dict, rendered_lines: list[list[str]], caption: str,
             basis: str | None = None, variant: str = "a") -> list[str]:
    """Returns a list of check descriptions that passed; raises on failure.

    ``variant``: ``"a"`` (RSI/MACD kept, with plain-Korean explanations)
    or ``"b"`` (no RSI/MACD content anywhere on the cards).
    """
    basis = basis or data.get("basis_set") or "kr"
    if basis not in ("kr", "us"):
        raise ValidationError(f"알 수 없는 기준: {basis!r}")
    if variant not in ("a", "b"):
        raise ValidationError(f"알 수 없는 변형: {variant!r} (a 또는 b)")
    set_label = "한국 기준" if basis == "kr" else "미국 기준"
    checks: list[str] = []
    joined = "\n".join("\n".join(lines) for lines in rendered_lines)

    # 0. Card 1 title is "오늘의 시장요약" (no dated title) and no set
    # label ("한국 기준" / "미국 기준") is on the cards — the header
    # label was removed at the user's request (2026-12-11). The label
    # still belongs in the caption (checked in section 3 below).
    if "오늘의 시장요약" not in joined:
        raise ValidationError("카드 1 제목이 '오늘의 시장요약'이 아닙니다")
    if set_label in joined:
        raise ValidationError(f"카드에 세트 라벨 '{set_label}'이 남아 있습니다")
    if "의 시장 요약" in joined:
        raise ValidationError("날짜가 들어간 구 제목이 카드에 남아 있습니다")
    checks.append("카드 1 제목 '오늘의 시장요약', 세트 라벨 없음 확인")

    # 0b. Strict market separation: no cross-market strings in the cards
    # or the caption.
    other = "us" if basis == "kr" else "kr"
    for s in CROSS_MARKET_STRINGS[basis]:
        if s in joined:
            raise ValidationError(
                f"시장 분리 위반: '{s}'이(가) {'한국' if basis == 'kr' else '미국'} 세트 카드에 있음")
        if s in caption:
            raise ValidationError(
                f"시장 분리 위반: '{s}'이(가) {'한국' if basis == 'kr' else '미국'} 세트 캡션에 있음")
    checks.append(f"시장 분리 확인 ({'한국' if basis == 'kr' else '미국'} 시장 내용만 포함, "
                  f"타 시장 언급 없음)")

    # 0c. Variant rules for RSI / MACD content.
    if variant == "b":
        for s in ("RSI", "MACD", "히스토그램", "모멘텀",
                  "최근 20일 평균", "최근 60일 평균", "20일 평균", "60일 평균"):
            if s in joined:
                raise ValidationError(f"변형 B 카드에 RSI/MACD/평균선 내용 잔존: {s}")
        checks.append("변형 B: RSI/MACD/평균선 내용 없음 확인")
    else:
        # Variant A: a plain-Korean explanation must accompany the
        # indicators (RSI plain phrase + MACD plain phrase).
        rsi_plain = ("보통 수준", "많이 오른 상태", "많이 떨어진 상태")
        if not any(p in joined for p in rsi_plain):
            raise ValidationError("변형 A 카드에 RSI 쉬운 설명 문구가 없습니다")
        if "단기 흐름" not in joined:
            raise ValidationError("변형 A 카드에 MACD 쉬운 설명 문구가 없습니다")
        checks.append("변형 A: RSI/MACD 쉬운 설명 문구 확인")

    # 0e. The watchlist is exactly 5 stocks per set (rule-based top 5).
    if len(data.get("watchlist") or []) != 5:
        raise ValidationError(
            f"관심 종목이 {len(data.get('watchlist') or [])}개 — 5개여야 합니다")
    checks.append("관심 종목 5선 확인")

    # 0g. Card 2 (both sets) shows no 1-day figures next to the
    # indices: no 1-day bar row, and the 5-day bar carries its number
    # next to it, just like the 20-day bar. (The macro panel's own
    # "(1일 ... · 5일 ...)" figures for VIX / US 10Y / USD-KRW are a
    # separate section and stay — so compare whole lines, not
    # substrings.)
    if len(rendered_lines) > 1:
        card2_lines = rendered_lines[1]
        for name, idx in (data.get("indices") or {}).items():
            if idx.get("change_1d_pct") is not None:
                row = f"1일 {_fmt_pct(idx['change_1d_pct'])}"
                if row in card2_lines:
                    raise ValidationError(f"카드 2에 지수 1일 바 행 잔존: {name} {row}")
            for key, label in (("change_5d_pct", "5일"), ("change_20d_pct", "20일")):
                if idx.get(key) is not None:
                    row = f"{label} {_fmt_pct(idx[key])}"
                    if row not in card2_lines:
                        raise ValidationError(f"카드 2에 {label} 바 수치 없음: {name}")
        checks.append("카드 2: 지수 옆 1일 수치 없음 "
                      "(5일 바·20일 바 모두 숫자 있음)")

    # 1. Every expected number appears on the cards.
    missing = [s for s in expected_strings(data, variant=variant, basis=basis) if s not in joined]
    if missing:
        raise ValidationError(f"카드에 표시되지 않은 수집 데이터 값: {missing[:10]}")
    checks.append(f"수치 대조 통과 ({len(expected_strings(data, variant=variant, basis=basis))}개 값)")

    # 2. No banned recommendation/guarantee phrases anywhere.
    # Negated disclaimers ("추천이 아닙니다", "수익 보장 없음", "수익을 보장하지 않음")
    # are legitimate and must not trip the check — strip them first.
    _negations = ["매수·매도 추천이 아닙니다", "추천 아님", "추천이 아닙니다",
                  "수익 보장 없음", "수익을 보장하지 않고", "수익을 보장하지 않으며"]
    joined_clean = joined
    caption_clean = caption
    for neg in _negations:
        joined_clean = joined_clean.replace(neg, "")
        caption_clean = caption_clean.replace(neg, "")
    for phrase in BANNED_PHRASES:
        if phrase in joined_clean or phrase in caption_clean:
            raise ValidationError(f"금지 문구 포함: {phrase}")
    checks.append("매수·매도 추천 / 수익 보장 문구 없음")

    # 3. Caption rules.
    if len(caption) > 2200:
        raise ValidationError(f"캡션 {len(caption)}자 — 2200자 초과")
    if DISCLAIMER not in caption:
        raise ValidationError("캡션에 면책 문구 없음")
    if "오늘의 시장요약" not in caption:
        raise ValidationError("캡션 제목이 '오늘의 시장요약'이 아닙니다")
    if set_label not in caption:
        raise ValidationError(f"캡션에 세트 라벨 '{set_label}'이 없습니다")
    checks.append(f"캡션 {len(caption)}자, 면책 문구 포함, 세트 라벨 '{set_label}'")

    # 4. Index freshness against the set's basis (hard check: a set built
    # on the wrong basis fails instead of passing silently).
    from datetime import date as _date
    report = _date.fromisoformat(data["date"])
    for name, idx in (data.get("indices") or {}).items():
        if not idx.get("success") or not idx.get("as_of"):
            continue
        as_of = _date.fromisoformat(idx["as_of"])
        if basis == "kr":
            # Korean close on the report date.
            if as_of != report:
                raise ValidationError(
                    f"{name} 기준일 {idx.get('as_of')} — 보고일 {data['date']} 한국 종가 기준이 아님")
        else:
            # Yesterday's US close: before the report date, within 5 days.
            if as_of >= report or (report - as_of).days > 5:
                raise ValidationError(
                    f"{name} 기준일 {idx.get('as_of')} — 보고일 이전 마지막 미국 장 종가(어제 종가) 기준이 아님")
    checks.append(f"지수 기준일 대조 통과 ({'한국 종가' if basis == 'kr' else '어제 미국 종가'})")

    # 5. Watchlist/macro freshness: notes only, never silent.
    for item in data.get("watchlist") or []:
        if not item.get("success") or not item.get("as_of"):
            continue
        as_of = _date.fromisoformat(item["as_of"])
        if basis == "kr":
            if as_of != report:
                checks.append(f"주의: {item['symbol']} 기준일 {item.get('as_of')} (보고일 한국 종가 기준 아님)")
        else:
            if as_of >= report or (report - as_of).days > 5:
                checks.append(f"주의: {item['symbol']} 기준일 {item.get('as_of')} (어제 미국 종가 기준 아님)")
    for mname, m in (data.get("macro") or {}).items():
        if not m.get("success") or not m.get("as_of"):
            continue
        as_of = _date.fromisoformat(m["as_of"])
        if basis == "kr":
            # KR macro (USD/KRW) uses the latest daily bar on/before the
            # report date; only a future-dated bar is worth flagging.
            if as_of > report:
                checks.append(f"주의: {mname} 기준일 {m.get('as_of')} (보고일 이후 날짜)")
        else:
            if as_of >= report or (report - as_of).days > 5:
                checks.append(f"주의: {mname} 기준일 {m.get('as_of')} (어제 미국 종가 기준 아님)")
    checks.append("검증 완료")
    return checks
