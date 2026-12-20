"""Card rendering with PIL — 3 cards, exactly 1080x1350 JPEG (4:5).

Design: dark navy base (#0A1930), panel #12294D, accent gold #E8B84B,
up green #35C759, down red #FF5A5A, muted #9FB3D1, white text.
Korean font: Noto Sans CJK KR (system font, verified present at
/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc and -Bold.ttc).
No font download was needed; if the font is missing on another machine,
install fonts-noto-cjk and re-run — the renderer raises a clear error.

Style reference (style only — no images, text, or assets copied):
the @apt_lap Instagram account's infographic style, studied via its
public profile and post captions: a big bold headline as the hero
element, ranking-style rows (rank number + name + % change), clear
section headers with small square markers, table-like index rows, and
a brand-colour highlight for the key subject. Our cards adapt that
information architecture to our own dark-navy design and our own
collected data: hero headline (no underline bar under it), ranked
watchlist rows, square section markers drawn as shapes, and a
direction-coloured accent bar on index panels.

Variants (``variant`` parameter of :func:`render_all`):
- ``"a"`` — easy explanation: RSI / MACD histogram content stays, but
  each indicator is followed by one short plain-Korean sentence saying
  what the number means (RSI near 70 = 단기간 많이 오른 상태, near 30 =
  단기간 많이 떨어진 상태; MACD histogram positive/negative = 단기
  흐름이 위쪽/아래쪽). No unexplained jargon remains.
- ``"b"`` — removed: ALL RSI and MACD histogram content is removed and
  the freed space is filled with remaining already-collected data only
  (card 3: each stock's 5-day and 20-day change). No new data is
  invented. No 20-day / 60-day average prices anywhere.


Every rendered card also returns its visible text lines so validate.py can
re-check every number/date against the collected source data.

Cards carry no reference-date line and no source line. Every card does
carry one small account mark, drawn as text at the bottom edge
(added 2026-12-11 at the user's request, replacing the earlier
no-account-footer rule): a small "@stock.sum" watermark at the bottom
left. (An Instagram glyph + "stock.sum" ID was also shown at the
bottom right until 2026-12-11, when the user asked for it to be
removed.) The mark is drawn pixels only and is NOT added to the card's
visible-text lines, so validation (which re-checks the text lines)
does not treat "@stock.sum" as card content.
Strict market separation — each set contains ONLY its own market:
- KR set (한국 주식 세트): KOSPI, KOSDAQ, Korean stocks, USD/KRW only.
  Basis: the Korean close on the report date (15:30 KST).
- US set (미국 주식 세트): S&P 500, NASDAQ, Dow Jones, US stocks,
  VIX, US 10Y Treasury Yield, US news only.
  Basis: yesterday's US close — the last completed US session before
  the report date (16:00 EST).
Reference dates are recorded only in the run log, never on the cards.
No set label is drawn on the cards: the small "한국 기준" / "미국 기준"
header label (top right) was removed at the user's request (2026-12-11).
The set is identified only in the run log and the caption, never on a card.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = (10, 25, 48)
PANEL = (18, 41, 77)
PANEL2 = (24, 52, 96)
ACCENT = (232, 184, 75)
BLUE = (77, 163, 255)
GREEN = (53, 199, 89)
RED = (255, 90, 90)
WHITE = (255, 255, 255)
MUTED = (159, 179, 209)
LIGHT = (214, 226, 244)

FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

MISSING = "데이터 없음"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REG
    try:
        return ImageFont.truetype(path, size, index=0)
    except OSError as exc:
        raise RuntimeError(
            f"한글 폰트를 찾을 수 없습니다: {path}. "
            "fonts-noto-cjk 패키지를 설치하세요 (예: sudo apt install fonts-noto-cjk)."
        ) from exc


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
          max_w: int) -> list[str]:
    """Character-wise wrap (works for Korean, which has no reliable spaces)."""
    lines: list[str] = []
    for para in text.split("\n"):
        buf = ""
        for ch in para:
            if draw.textlength(buf + ch, font=font) <= max_w:
                buf += ch
            else:
                if buf:
                    lines.append(buf)
                buf = ch
        if buf:
            lines.append(buf)
    return lines


class Card:
    def __init__(self, title: str, kicker: str, data: dict):
        self.img = Image.new("RGB", (W, H), BG)
        self.d = ImageDraw.Draw(self.img)
        self.lines: list[str] = []  # visible text, for validation
        self.data = data
        self.y = 0
        self._header(title, kicker)

    def _header(self, title: str, kicker: str):
        d = self.d
        d.rectangle([0, 0, W, 150], fill=(8, 20, 40))
        d.rectangle([0, 150, W, 156], fill=ACCENT)
        d.text((64, 34), kicker, font=_font(28, bold=True), fill=ACCENT)
        d.text((64, 70), title, font=_font(58, bold=True), fill=WHITE)
        # No set label at the top right: the small "한국 기준" /
        # "미국 기준" label was removed at the user's request
        # (2026-12-11). The header carries only the kicker and title.
        self.lines += [kicker, title]
        self.y = 200

    def text(self, s: str, size: int = 32, bold: bool = False, color=WHITE,
             x: int = 64, max_w: int | None = None, gap: int = 12) -> int:
        """Draw wrapped text at current y; returns new y."""
        d, font = self.d, _font(size, bold)
        for ln in _wrap(d, s, font, max_w or (W - 128)):
            d.text((x, self.y), ln, font=font, fill=color)
            self.lines.append(ln)
            self.y += size + 10
        self.y += gap
        return self.y

    def panel(self, height: int) -> tuple[int, int, int, int]:
        box = (64, self.y, W - 64, self.y + height)
        self.d.rounded_rectangle(box, radius=18, fill=PANEL)
        return box

    def spacer(self, n: int = 20):
        self.y += n

    def hero(self, s: str):
        """Big bold headline (hero treatment).

        No underline bar under the headline: the gold bar that used to
        sit under the hero words was removed (both variants).
        """
        self.text(s, size=56, bold=True, color=ACCENT, gap=6)
        self.y += 26

    def bullet(self, s: str, size: int = 30):
        """Wrapped text with a small gold square marker drawn as a shape."""
        y0 = self.y
        self.d.rectangle([64, y0 + 10, 64 + 16, y0 + 26], fill=ACCENT)
        self.text(s, size=size, x=100, max_w=W - 100 - 64)

    def section_title(self, s: str, x: int, y: int, size: int = 30):
        """Section header with a small gold square marker (drawn, not text)."""
        self.d.rectangle([x, y + 8, x + 16, y + 24], fill=ACCENT)
        self.d.text((x + 28, y), s, font=_font(size, bold=True), fill=ACCENT)
        self.lines.append(s)

    def change_bars(self, changes, x: int, y0: int, max_w: int = 560):
        """Horizontal bars for (label, % change) rows, e.g. 1일/5일/20일.

        Each row is (label, value) or (label, value, show_value): when
        show_value is False the bar is drawn without its number (only
        the label is recorded in self.lines, so validation can check
        the number is absent). Bar length is proportional to |change|,
        scaled so the largest shown change (at least 5%) fills max_w.
        Values are appended to self.lines so validation can re-check them.
        """
        vals = [abs(v) for _, v, *_ in changes if v is not None]
        scale = max(5.0, max(vals)) if vals else 5.0
        for i, row in enumerate(changes):
            label, v = row[0], row[1]
            show = row[2] if len(row) > 2 else True
            yy = y0 + i * 38
            self.d.text((x, yy), label, font=_font(24, bold=True), fill=MUTED)
            if v is None:
                self.d.text((x + 80, yy), "데이터 없음", font=_font(24), fill=MUTED)
                self.lines.append(f"{label} 데이터 없음")
                continue
            w = int(abs(v) / scale * max_w)
            self.d.rectangle([x + 80, yy + 4, x + 80 + w, yy + 18],
                             fill=_chg_color(v))
            if show:
                vs = _fmt_pct(v)
                self.d.text((x + 80 + w + 12, yy), vs,
                            font=_font(24, bold=True), fill=_chg_color(v))
                self.lines.append(f"{label} {vs}")
            else:
                self.lines.append(label)

    def watermark(self):
        """Small account mark on the bottom edge of every card.

        - Bottom left: a small, dim "@stock.sum" watermark.
        It is small and subtle, drawn pixels only, and is NOT appended
        to self.lines, so validation (which re-checks the text lines)
        does not treat it as card content. (A bottom-right Instagram
        glyph + "stock.sum" ID was also drawn until 2026-12-11, when
        the user asked for it to be removed.)
        Call this after the card content is built, before saving.
        """
        d = self.d
        y = H - 46  # footer strip: y 1304..~1334
        # Bottom-left watermark.
        d.text((64, y + 2), "@stock.sum", font=_font(22), fill=(110, 130, 160))


def _fmt_pct(v) -> str:
    return f"{v:+.2f}%" if v is not None else MISSING


def _fmt_price(v, currency: str) -> str:
    if v is None:
        return MISSING
    return f"{v:,.0f}원" if currency == "KRW" else f"${v:,.2f}"


def _idx(data: dict, name: str) -> dict:
    return data.get("indices", {}).get(name, {}) or {}


def _chg_color(v) -> tuple:
    if v is None:
        return MUTED
    return GREEN if v > 0 else RED if v < 0 else LIGHT


def _close_str(idx: dict) -> str:
    return f"{idx['last_close']:,.2f}" if idx.get("last_close") is not None else MISSING


def _index_row(c: Card, name: str, idx: dict):
    """One 210px index panel: name, close, 1-day change."""
    box = c.panel(210)
    d = c.d
    val, chg = _close_str(idx), _fmt_pct(idx.get("change_1d_pct"))
    d.text((96, box[1] + 52), name, font=_font(38, bold=True), fill=WHITE)
    d.text((W - 96 - d.textlength(val, font=_font(52, bold=True)), box[1] + 44),
           val, font=_font(52, bold=True), fill=WHITE)
    d.text((W - 96 - d.textlength(chg, font=_font(34, bold=True)), box[1] + 128),
           chg, font=_font(34, bold=True), fill=_chg_color(idx.get("change_1d_pct")))
    c.lines += [name, val, chg]
    c.y = box[3] + 26


def _interpretation_line(chg) -> str:
    """One-line read of the day, from this market's own move only."""
    if chg is None:
        return "오늘 한 줄 해석: 시장 데이터 일부가 누락되어 각 항목을 확인하세요."
    if chg <= -3:
        return "오늘 한 줄 해석: 낙폭이 큰 날 — 변동성 확대에 유의하세요."
    if chg >= 3:
        return "오늘 한 줄 해석: 상승폭이 큰 날 — 단기 과열 가능성에 유의하세요."
    return "오늘 한 줄 해석: 시장 흐름을 지표와 함께 확인하세요."


def _question_headline(changes, prefix: str = "") -> str:
    """Question-form hero headline for card 1, from the day's own index moves.

    Both/all down sharply (each <= -3%) -> '왜 이렇게 크게 빠졌을까?';
    all down -> '왜 동반 하락했을까?'; all up sharply (each >= 3%) ->
    '왜 이렇게 올랐을까?'; all up -> '왜 동반 상승했을까?'; mixed ->
    '왜 엇갈렸을까?'. With a prefix (e.g. '미국 증시, ') the word '크게'
    is dropped so the headline fits at hero size (56pt) without wrapping
    the '?' onto a line of its own.
    """
    vals = [v for v in changes if v is not None]
    if not vals:
        return f"{prefix}시장 데이터 일부 누락 — 각 항목 확인 필요"
    if all(v < 0 for v in vals):
        if all(v <= -3 for v in vals):
            return f"{prefix}오늘 왜 이렇게 {'빠졌을까?' if prefix else '크게 빠졌을까?'}"
        return f"{prefix}오늘 왜 동반 하락했을까?"
    if all(v > 0 for v in vals):
        if all(v >= 3 for v in vals):
            return f"{prefix}오늘 왜 이렇게 {'올랐을까?' if prefix else '크게 올랐을까?'}"
        return f"{prefix}오늘 왜 동반 상승했을까?"
    if all(v == 0 for v in vals):
        return f"{prefix}오늘 왜 보합이었을까?"
    return f"{prefix}오늘 왜 엇갈렸을까?"


def card1_summary(data: dict, variant: str = "a") -> Card:
    # variant is accepted for a uniform builder signature; card 1 has
    # no RSI/MACD content and is identical in both variants (the gold
    # underline bar under the hero headline is gone in both).
    c = Card("오늘의 시장요약", "DAILY MARKET BRIEF", data)
    if data.get("basis_set") == "us":
        # US set only: S&P 500, NASDAQ, Dow Jones, VIX, US 10Y.
        sp, nasdaq = _idx(data, "S&P 500"), _idx(data, "NASDAQ")
        s_chg, n_chg = sp.get("change_1d_pct"), nasdaq.get("change_1d_pct")
        headline = _question_headline([s_chg, n_chg], "미국 증시, ")
        c.hero(headline)
        _index_row(c, "S&P 500", sp)
        _index_row(c, "NASDAQ", nasdaq)
        vix = (data.get("macro", {}).get("VIX") or {}).get("value")
        y10 = (data.get("macro", {}).get("US 10Y Treasury Yield") or {}).get("value")
        c.text(f"VIX(공포지수) {vix if vix is not None else MISSING}  ·  "
               f"미국 10년 금리 {f'{y10:.3f}%' if y10 is not None else MISSING}",
               size=30, bold=True)
        c.text(_interpretation_line(s_chg), size=28, color=LIGHT)
        c.spacer(10)
        box = c.panel(250)
        d = c.d
        c.section_title("그 외 주요 지수", 96, box[1] + 24)
        yy = box[1] + 80
        dow = _idx(data, "Dow Jones")
        line = f"Dow Jones  {_close_str(dow)}  ({_fmt_pct(dow.get('change_1d_pct'))})"
        d.text((96, yy), line, font=_font(32), fill=WHITE)
        c.lines.append(line)
        yy += 56
        sp5 = f"S&P 500 5일 {_fmt_pct(sp.get('change_5d_pct'))} · 20일 {_fmt_pct(sp.get('change_20d_pct'))}"
        d.text((96, yy), sp5, font=_font(32), fill=WHITE)
        c.lines.append(sp5)
        yy += 56
        nq5 = f"NASDAQ 5일 {_fmt_pct(nasdaq.get('change_5d_pct'))} · 20일 {_fmt_pct(nasdaq.get('change_20d_pct'))}"
        d.text((96, yy), nq5, font=_font(32), fill=WHITE)
        c.lines.append(nq5)
        c.y = box[3] + 24
        return c
    # KR set only: KOSPI, KOSDAQ, USD/KRW.
    kospi, kosdaq = _idx(data, "KOSPI"), _idx(data, "KOSDAQ")
    k_chg, q_chg = kospi.get("change_1d_pct"), kosdaq.get("change_1d_pct")
    headline = _question_headline([k_chg, q_chg], "")
    c.hero(headline)
    _index_row(c, "KOSPI", kospi)
    _index_row(c, "KOSDAQ", kosdaq)
    krw = (data.get("macro", {}).get("USD/KRW") or {}).get("value")
    c.text(f"원/달러 {f'{krw:,.1f}원' if krw is not None else MISSING}",
           size=30, bold=True)
    c.text(_interpretation_line(k_chg), size=28, color=LIGHT)
    c.spacer(10)
    box = c.panel(250)
    d = c.d
    c.section_title("코스피·코스닥 5일·20일 흐름", 96, box[1] + 24)
    yy = box[1] + 80
    for name, idx in (("KOSPI", kospi), ("KOSDAQ", kosdaq)):
        line = (f"{name} 5일 {_fmt_pct(idx.get('change_5d_pct'))} · "
                f"20일 {_fmt_pct(idx.get('change_20d_pct'))}")
        d.text((96, yy), line, font=_font(32), fill=WHITE)
        c.lines.append(line)
        yy += 56
    c.y = box[3] + 24
    return c


def card2_indices(data: dict, variant: str = "a") -> Card:
    # variant is accepted for a uniform builder signature; card 2 has
    # no RSI/MACD content and is identical in both variants.
    # Only this set's own market's indices and macro items.
    if data.get("basis_set") == "us":
        c = Card("미국 주요 지수", "US INDICES", data)
        names = ["S&P 500", "NASDAQ", "Dow Jones"]
    else:
        c = Card("한국 주요 지수", "KOREA INDICES", data)
        names = ["KOSPI", "KOSDAQ"]
    # Tall panels with a change bar chart per index, so the card
    # fills the 1080x1350 frame even when a set has only two indices.
    # Both sets (2026-12-11 user request): no 1-day figures at all
    # (no 1-day bar row, no "1일 · 5일" label); the 5-day bar shows
    # its number next to it, just like the 20-day bar.
    ph = 300 if len(names) <= 2 else 240
    for name in names:
        idx = _idx(data, name)
        box = c.panel(ph)
        d = c.d
        # Direction-coloured accent bar on the panel's left edge.
        d.rectangle([64, box[1], 76, box[3]], fill=_chg_color(idx.get("change_1d_pct")))
        close = _close_str(idx)
        d.text((96, box[1] + 18), name, font=_font(36, bold=True), fill=WHITE)
        d.text((W - 96 - d.textlength(close, font=_font(46, bold=True)), box[1] + 16),
               close, font=_font(46, bold=True), fill=WHITE)
        # Both sets: 5-day bar WITH its number + 20-day bar WITH its
        # number; no 1-day bar row and no 1-day figures on card 2.
        c.change_bars([("5일", idx.get("change_5d_pct"), True),
                       ("20일", idx.get("change_20d_pct"), True)],
                      96, box[3] - 2 * 38 - 18)
        c.lines += [name, close]
        c.y = box[3] + 26
    # Macro panel: this set's own macro items only, with 1-day and
    # 5-day changes (validation re-checks both strings, so they must be
    # rendered exactly as formatted here).
    macro = data.get("macro") or {}
    box = c.panel(240)
    d = c.d
    if data.get("basis_set") == "us":
        c.section_title("시장 온도", 96, box[1] + 20)
        yy = box[1] + 80
        for mname, fmt in (("VIX", "{:.2f}"), ("US 10Y Treasury Yield", "{:.2f}%")):
            m = macro.get(mname) or {}
            if m.get("value") is None:
                ln = f"{mname} {MISSING}"
                d.text((96, yy), ln, font=_font(30, bold=True), fill=WHITE)
            else:
                ln = (f"{mname} {fmt.format(m['value'])}  "
                      f"(1일 {_fmt_pct(m.get('change_1d_pct'))} · "
                      f"5일 {_fmt_pct(m.get('change_5d_pct'))})")
                d.text((96, yy), ln, font=_font(30, bold=True), fill=WHITE)
            c.lines.append(ln)
            yy += 56
    else:
        c.section_title("원/달러", 96, box[1] + 20)
        krw = macro.get("USD/KRW") or {}
        if krw.get("value") is None:
            ln = f"원/달러 {MISSING}"
            d.text((96, box[1] + 80), ln, font=_font(30, bold=True), fill=WHITE)
            c.lines.append(ln)
        else:
            val = f"{krw['value']:,.2f}원"
            d.text((96, box[1] + 78), val, font=_font(46, bold=True), fill=WHITE)
            ln = (f"1일 {_fmt_pct(krw.get('change_1d_pct'))} · "
                  f"5일 {_fmt_pct(krw.get('change_5d_pct'))}")
            d.text((96, box[1] + 152), ln, font=_font(30, bold=True),
                   fill=_chg_color(krw.get("change_1d_pct")))
            c.lines += [val, ln]
    c.y = box[3] + 26
    return c


def _rsi_plain(rsi) -> str:
    """One short plain-Korean sentence for an RSI value (variant A).

    RSI is a 0–100 gauge of how strongly a stock has recently moved.
    Near 70 = 단기간 많이 오른 상태 (과열에 가까움); near 30 = 단기간
    많이 떨어진 상태; in between = 어느 한쪽으로 치우치지 않은 보통 수준.
    """
    if rsi is None:
        return "데이터 없음"
    if rsi >= 70:
        return "단기간 많이 오른 상태(과열에 가까움)"
    if rsi <= 30:
        return "단기간 많이 떨어진 상태"
    return "어느 한쪽으로 치우치지 않은 보통 수준"


def _macd_plain(macd_h) -> str:
    """One short plain-Korean sentence for a MACD histogram value.

    Positive = 단기 흐름이 위쪽을 향하고 있음; negative = 단기 흐름이
    아래쪽을 향하고 있음.
    """
    if macd_h is None:
        return "데이터 없음"
    if macd_h > 0:
        return "단기 흐름이 위쪽을 향하고 있음"
    if macd_h < 0:
        return "단기 흐름이 아래쪽을 향하고 있음"
    return "단기 흐름이 위쪽도 아래쪽도 향하지 않음"


def _macd_dir_word(macd_h) -> str:
    if macd_h is None:
        return "데이터 없음"
    if macd_h > 0:
        return "양수"
    if macd_h < 0:
        return "음수"
    return "0"


def card3_watchlist(data: dict, variant: str = "a") -> Card:
    # Ranked rows (rank number + name + price + % change), in the style of
    # a ranking list: the rank is the visual anchor, the change is the
    # second anchor on the right. Five stocks per set; panels are compact
    # (200px) so all five fit the frame and leave a footer strip for the
    # bottom-edge account mark.
    c = Card("관심 종목 5선", "WATCHLIST", data)
    wl = data.get("watchlist") or []
    if not wl:
        c.text("관심 종목 데이터를 수집하지 못했습니다. (데이터 없음)", size=30)
        return c
    # Compact 200px panels so all five rows fit the frame and leave a
    # footer strip for the bottom-edge account mark.
    ph = 200
    for rank, item in enumerate(wl, 1):
        box = c.panel(ph)
        d = c.d
        name, sym = item.get("name", "?"), item.get("symbol", "?")
        price = _fmt_price(item.get("close"), item.get("currency", "USD"))
        chg = _fmt_pct(item.get("change_1d_pct"))
        rank_s = f"{rank:02d}"
        d.text((96, box[1] + 14), rank_s, font=_font(52, bold=True), fill=ACCENT)
        d.text((196, box[1] + 16), f"{name} ({sym})", font=_font(34, bold=True), fill=WHITE)
        d.text((W - 96 - d.textlength(price, font=_font(38, bold=True)), box[1] + 14),
               price, font=_font(38, bold=True), fill=WHITE)
        d.text((W - 96 - d.textlength(chg, font=_font(30, bold=True)), box[1] + 66),
               chg, font=_font(30, bold=True), fill=_chg_color(item.get("change_1d_pct")))
        if variant == "b":
            # No RSI / MACD content at all, and no 20-day / 60-day
            # average prices either. Freed space is filled with
            # remaining already-collected figures: each stock's 5-day
            # and 20-day change (computed from the same price history).
            chg5_s = f"5일 변동 {_fmt_pct(item.get('change_5d_pct'))}"
            chg20_s = f"20일 변동 {_fmt_pct(item.get('change_20d_pct'))}"
            d.text((196, box[1] + 112), chg5_s, font=_font(28, bold=True), fill=LIGHT)
            d.text((196, box[1] + 154), chg20_s, font=_font(28, bold=True), fill=LIGHT)
            c.lines += [rank_s, name, sym, price, chg, chg5_s, chg20_s]
        else:
            # Variant A: keep RSI / MACD, each followed by one short
            # plain-Korean sentence saying what the number means, on
            # the same line as the value (compact panels for 5 rows).
            rsi = item.get("rsi14")
            rsi_s = f"RSI {rsi:.1f}" if rsi is not None else "RSI 데이터 없음"
            macd_h = item.get("macd_hist")
            macd_s = f"MACD 히스토그램 {_macd_dir_word(macd_h)}"
            rsi_line = f"{rsi_s} · {_rsi_plain(rsi)}"
            macd_line = f"{macd_s} · {_macd_plain(macd_h)}"
            d.text((196, box[1] + 108), rsi_line, font=_font(26), fill=LIGHT)
            d.text((196, box[1] + 146), macd_line, font=_font(26), fill=LIGHT)
            c.lines += [rank_s, name, sym, price, chg, rsi_line, macd_line]
        c.y = box[3] + 16
    return c


BUILDERS = [card1_summary, card2_indices, card3_watchlist]


def render_all(data: dict, out_dir: str | Path, variant: str = "a") -> tuple[list[Path], list[list[str]]]:
    """Render the 3 cards. Returns (image paths, per-card visible text lines).

    ``variant``: ``"a"`` (easy explanation — RSI/MACD kept with plain
    Korean explanations) or ``"b"`` (removed — no RSI/MACD content).
    Both variants have no gold underline bar under the card 1 headline,
    and every card carries the small "@stock.sum" watermark at the
    bottom left.
    """
    if variant not in ("a", "b"):
        raise ValueError(f"알 수 없는 변형: {variant!r} (a 또는 b)")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths, all_lines = [], []
    for i, fn in enumerate(BUILDERS, 1):
        card = fn(data, variant=variant)
        # Small bottom-edge account mark on every card (drawn pixels
        # only — not added to the validation text lines).
        card.watermark()
        path = out_dir / f"card{i}-{data['date']}.jpg"
        card.img.save(path, "JPEG", quality=92)
        paths.append(path)
        all_lines.append(card.lines)
    return paths, all_lines
