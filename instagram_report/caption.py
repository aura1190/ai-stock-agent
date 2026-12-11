"""Caption generation (Korean, <=2200 chars, disclaimer included).

One caption per set, each mentioning ONLY its own market:
- KR set (한국 주식 세트): KOSPI, KOSDAQ, USD/KRW, Korean watchlist,
  Korean hashtags only.
- US set (미국 주식 세트): S&P 500, NASDAQ, Dow Jones, VIX, US 10Y,
  US watchlist, US hashtags only.
The heading is "오늘의 시장요약" and the set label
("한국 기준" / "미국 기준") is the only basis text in the caption.
No reference dates, no sources, no selection-criteria wording.

Caption architecture follows the @apt_lap style observed in that
account's public captions (style only — no text copied): an emoji
section header, 🔵 bullets for headline figures, a 📌 section header
for the watchlist with ▪️ bullets, and hashtags at the end.
"""
from __future__ import annotations

from instagram_report import DISCLAIMER, KR_HASHTAGS, US_HASHTAGS


def _fmt_pct(v) -> str:
    return f"{v:+.2f}%" if v is not None else "데이터 없음"


def _set_label(data: dict) -> str:
    if data.get("set_label"):
        return data["set_label"]
    return "미국 기준" if data.get("basis_set") == "us" else "한국 기준"


def _wl_lines(data: dict) -> list[str]:
    out = []
    for item in data.get("watchlist") or []:
        price = (f"{item['close']:,.0f}원" if item.get("currency") == "KRW"
                 else f"${item['close']:,.2f}") if item.get("close") is not None else "데이터 없음"
        out.append(f"▪️ {item['name']}({item['symbol']}) {price} ({_fmt_pct(item.get('change_1d_pct'))})")
    return out


def build_caption(data: dict) -> str:
    indices = data.get("indices") or {}
    macro = data.get("macro") or {}
    if data.get("basis_set") == "us":
        sp = indices.get("S&P 500") or {}
        nasdaq = indices.get("NASDAQ") or {}
        dow = indices.get("Dow Jones") or {}
        vix = (macro.get("VIX") or {}).get("value")
        y10 = (macro.get("US 10Y Treasury Yield") or {}).get("value")
        body = [
            f"🔵 S&P 500 {sp.get('last_close', '데이터 없음')} ({_fmt_pct(sp.get('change_1d_pct'))})",
            f"🔵 NASDAQ {nasdaq.get('last_close', '데이터 없음')} ({_fmt_pct(nasdaq.get('change_1d_pct'))})",
            f"🔵 Dow Jones {dow.get('last_close', '데이터 없음')} ({_fmt_pct(dow.get('change_1d_pct'))})",
            f"🔵 VIX {vix if vix is not None else '데이터 없음'} · "
            f"미국 10년 금리 {f'{y10:.3f}%' if y10 is not None else '데이터 없음'}",
        ]
        hashtags = US_HASHTAGS
    else:
        kospi = indices.get("KOSPI") or {}
        kosdaq = indices.get("KOSDAQ") or {}
        krw = (macro.get("USD/KRW") or {}).get("value")
        body = [
            f"🔵 KOSPI {kospi.get('last_close', '데이터 없음')} ({_fmt_pct(kospi.get('change_1d_pct'))})",
            f"🔵 KOSDAQ {kosdaq.get('last_close', '데이터 없음')} ({_fmt_pct(kosdaq.get('change_1d_pct'))})",
            f"🔵 원/달러 {f'{krw:,.1f}원' if krw is not None else '데이터 없음'}",
        ]
        hashtags = KR_HASHTAGS
    parts = [
        "📊 오늘의 시장요약",
        _set_label(data),
        "",
        *body,
        "",
        "📌 관심 종목 5선",
        *_wl_lines(data),
        "",
        "자세한 지표와 해석은 카드 뉴스를 확인하세요.",
        "",
        DISCLAIMER,
        "",
        " ".join(hashtags),
    ]
    caption = "\n".join(parts)
    assert len(caption) <= 2200, f"caption too long: {len(caption)}"
    return caption
