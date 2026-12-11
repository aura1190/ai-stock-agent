"""Daily stock market report generator (Markdown).

Builds the report from collected data in SQLite plus a fresh market
overview. Market holidays and data delays are handled by reporting the
actual data timestamp; if a market was closed, the last close is shown with
its date and labelled as such. No values are invented.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.market import market_overview  # noqa: E402
from analysis.technical import latest_indicators  # noqa: E402
from config.settings import (  # noqa: E402
    DISCLAIMER, KR_STOCKS, REPORTS_DIR, TZ_KR, TZ_US, US_STOCKS,
)
from data.collectors.market import fetch_kr_history, fetch_us_history  # noqa: E402
from data.economic_calendar import format_events_lines, load_events  # noqa: E402
from data.storage.db import connect, latest_news  # noqa: E402
from database.repository import list_watchlist_with_latest  # noqa: E402
from config.settings import DB_PATH  # noqa: E402


def _pct(a: float | None, b: float | None) -> str:
    if a is None or b is None or b == 0:
        return "—"
    return f"{(a / b - 1) * 100:+.2f}%"


def _movers(universe, market: str) -> tuple[list[dict], list[dict], list[dict]]:
    """1-day movers and volume surge from fresh history (best effort)."""
    gainers, losers, vol = [], [], []
    for code, name, _m, _f, _y in universe:
        try:
            res = fetch_kr_history(code, "2026-11-01") if market == "KR" else fetch_us_history(code, "2026-11-01")
            if not res.get("success"):
                continue
            df = res["data"]
            if len(df) < 25:
                continue
            close = df["Close"]
            chg = (float(close.iloc[-1]) / float(close.iloc[-2]) - 1) * 100
            ind = latest_indicators(df)
            row = {"symbol": code, "name": name, "close": float(close.iloc[-1]),
                   "change_pct": round(chg, 2), "as_of": str(close.index[-1].date())}
            (gainers if chg >= 0 else losers).append(row)
            ratio = ind.get("volume_ratio_vs_ma20")
            if ratio and ratio >= 1.5:
                vol.append({**row, "volume_ratio": ratio})
        except Exception:  # noqa: BLE001 - one bad symbol must not kill the report
            continue
    gainers.sort(key=lambda x: -x["change_pct"])
    losers.sort(key=lambda x: x["change_pct"])
    vol.sort(key=lambda x: -x["volume_ratio"])
    return gainers, losers, vol


def _watchlist_lines(conn) -> list[str]:
    """관심 종목 분석 줄 목록 — DB 저장 종가를 우선 사용한다.

    저장된 가격이 없으면 새로 수집해 보고하고, 그래도 없으면
    '저장된 가격 데이터가 없습니다'라고 적는다. 값을 지어내지 않는다.
    """
    items = list_watchlist_with_latest(conn)
    if not items:
        return ["등록된 관심 종목이 없습니다. 대시보드에서 관심 종목을 등록하면 "
                "이 항목에 분석이 표시됩니다."]
    lines: list[str] = []
    for item in items:
        symbol, name, market = item["symbol"], item["name"] or item["symbol"], item["market"]
        close, as_of, chg = item["latest_close"], item["latest_date"], item["change_pct"]
        if close is None:
            # 저장된 가격이 없으면 새로 수집해 본다 (최선의 노력).
            try:
                res = (fetch_kr_history(symbol, "2026-11-01") if market in ("KR", "KOSPI", "KOSDAQ")
                       else fetch_us_history(symbol, "2026-11-01"))
                if res.get("success") and len(res["data"]) >= 2:
                    df = res["data"]
                    close = float(df["Close"].iloc[-1])
                    as_of = str(df.index[-1].date())
                    chg = round((float(df["Close"].iloc[-1]) / float(df["Close"].iloc[-2]) - 1) * 100, 2)
            except Exception:  # noqa: BLE001 - 한 종목 실패가 보고서를 중단하지 않음
                close = None
        if close is None:
            lines.append(f"- {name}({symbol}): 저장된 가격 데이터가 없습니다.")
            continue
        price = f"{close:,.0f}원" if market in ("KR", "KOSPI", "KOSDAQ") else f"${close:,.2f}"
        if chg is not None:
            lines.append(f"- {name}({symbol}): {price} ({chg:+.2f}%, {as_of})")
        else:
            lines.append(f"- {name}({symbol}): {price} ({as_of})")
    return lines


def generate_daily_report(db_path=None, out_dir: Path | None = None,
                          return_both: bool = False) -> Path | tuple[Path, Path]:
    """일일 보고서를 생성한다.

    기본 반환은 Markdown 경로(Path)이다. return_both=True면
    (Markdown 경로, HTML 경로) 튜플을 반환한다.
    """
    now_utc = datetime.now(timezone.utc)
    today = now_utc.strftime("%Y-%m-%d")
    conn = connect(db_path or DB_PATH)
    ov = market_overview()
    news = latest_news(conn, 10)
    kr_g, kr_l, kr_v = _movers(KR_STOCKS, "KR")
    us_g, us_l, us_v = _movers(US_STOCKS, "US")

    from zoneinfo import ZoneInfo
    kst = now_utc.astimezone(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"# Daily Stock Market Report — {today}",
        "",
        f"생성 시각: {now_utc.isoformat()} (UTC) / {kst} (Asia/Seoul). "
        f"데이터는 종가 기준이며 실시간이 아닙니다.",
        "",
        "## 1. 오늘의 시장 요약",
        "",
    ]
    for name, v in ov["indices"].items():
        if v.get("success"):
            lines.append(f"- **{name}**: {v['last_close']:,} (전일 {v.get('change_1d_pct')}%, 5일 {v.get('change_5d_pct')}%, 기준일 {v['as_of']}, 출처 {v['source']})")
        else:
            lines.append(f"- **{name}**: 데이터 수집 실패 ({v.get('error')})")
    for name, v in ov["macro"].items():
        if v.get("success") and v.get("value") is not None:
            lines.append(f"- {name}: {v['value']}")
    lines += ["", "## 2. 한국 시장 동향", ""]
    for row in (kr_g[:5] + kr_l[:3]):
        lines.append(f"- {row['name']}({row['symbol']}): {row['close']:,.0f}원 ({row['change_pct']:+.2f}%, {row['as_of']})")
    if not kr_g and not kr_l:
        lines.append("- 한국 종목 데이터를 가져오지 못했습니다.")
    lines += ["", "## 3. 미국 시장 동향", ""]
    for row in (us_g[:5] + us_l[:3]):
        lines.append(f"- {row['name']}({row['symbol']}): ${row['close']:,.2f} ({row['change_pct']:+.2f}%, {row['as_of']})")
    if not us_g and not us_l:
        lines.append("- 미국 종목 데이터를 가져오지 못했습니다.")
    lines += ["", "## 4. 주요 경제 뉴스 TOP 5", ""]
    for n in news[:5]:
        lines.append(f"- [{n['title']}]({n['url']}) — {n['source']}, {str(n.get('published_at',''))[:10]}, 영향: {n['impact']} ({n['impact_reason']})")
    if not news:
        lines.append("- 수집된 뉴스가 없습니다.")
    lines += ["", "## 5. 주요 상승 종목", ""]
    for row in (kr_g[:3] + us_g[:3]):
        lines.append(f"- {row['name']}({row['symbol']}): {row['change_pct']:+.2f}%")
    lines += ["", "## 6. 주요 하락 종목", ""]
    for row in (kr_l[:3] + us_l[:3]):
        lines.append(f"- {row['name']}({row['symbol']}): {row['change_pct']:+.2f}%")
    lines += ["", "## 7. 거래량 급증 종목 (20일 평균 대비 1.5배 이상)", ""]
    for row in (kr_v + us_v)[:10]:
        lines.append(f"- {row['name']}({row['symbol']}): {row['volume_ratio']}배")
    if not kr_v and not us_v:
        lines.append("- 기준을 넘는 종목이 없습니다.")
    lines += ["", "## 8. 관심 종목 분석", ""]
    lines += _watchlist_lines(conn)
    lines += ["", "## 9. 주요 위험 요인", ""]
    vix = ov["macro"].get("VIX", {})
    if vix.get("success") and vix.get("value"):
        lines.append(f"- VIX {vix['value']}: {'20 이상으로 변동성 확대 구간' if vix['value'] >= 20 else '20 미만으로 변동성 안정 구간'}.")
    tnx = ov["macro"].get("US 10Y Treasury Yield", {})
    if tnx.get("success") and tnx.get("value"):
        lines.append(f"- 미국 10년 국채 금리 {tnx['value']}%: 금리 수준은 성장주 밸류에이션에 부담 요인입니다.")
    lines += ["",
              "## 10. 향후 경제 일정",
              ""]
    lines += format_events_lines(load_events())
    lines += ["",
              "---",
              "",
              DISCLAIMER,
              "",
              f"시간대: 한국 {TZ_KR}, 미국 {TZ_US}, 수집 시각 UTC 기준.",
              ""]
    out = Path(out_dir or REPORTS_DIR)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"daily-{today}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    conn.close()
    if return_both:
        # 순환 임포트를 피하기 위해 HTML 렌더링은 지연 임포트한다.
        from reports.daily_report import render_markdown_to_html

        html_path = render_markdown_to_html(path, out_dir=out)
        return path, html_path
    return path
