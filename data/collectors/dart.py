"""DART Open API collector for Korean-stock fundamentals (optional).

Enabled only when DART_API_KEY is set (project .env or environment, e.g.
a GitHub Actions secret). Without a key every entry point is a graceful
no-op that reports ``configured: False`` and makes no network call.

What it fills: EPS (기본주당이익) from the latest annual report
(fnlttSinglAcntAll, reprt_code 11011, consolidated CFS first, then OFS),
plus total equity / net income / revenue / operating income, and derives
PER = price / EPS and PBR = market_cap / total_equity (falling back to
price / BPS using shares outstanding from stockTotqySttus) when a price
or market cap is supplied by the caller. Values that cannot be derived
stay None — nothing is invented. The API key is never logged or returned.
"""
from __future__ import annotations

import io
import json
import logging
import os
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

import requests

from config.settings import CACHE_DIR, REQUEST_TIMEOUT

logger = logging.getLogger(__name__)

DART_BASE = "https://opendart.fss.or.kr/api"
ANNUAL_REPORT = "11011"  # 사업보고서
_CORP_CACHE = CACHE_DIR / "dart_corp_codes.json"
_CORP_CACHE_TTL_SECONDS = 7 * 24 * 3600


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def dart_api_key(env: dict | None = None) -> str | None:
    key = (env if env is not None else os.environ).get("DART_API_KEY", "").strip()
    return key or None


def dart_status(env: dict | None = None) -> dict:
    """Configuration status only — never includes the key value."""
    configured = dart_api_key(env) is not None
    return {
        "source": "DART Open API",
        "configured": configured,
        "missing": [] if configured else ["DART_API_KEY"],
        "note": ("DART 연동 활성화됨" if configured else
                 "DART_API_KEY가 없어 한국 종목 PER/PBR/EPS 보완이 비활성화됨"),
    }


def _to_float(value) -> float | None:
    if value is None:
        return None
    text = str(value).replace(",", "").strip()
    if text in ("", "-", "—"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_corp_code_xml(xml_bytes: bytes) -> dict[str, str]:
    """Map 6-digit stock_code -> 8-digit corp_code from corpCode.xml."""
    mapping: dict[str, str] = {}
    root = ET.fromstring(xml_bytes)
    for item in root.iter("list"):
        stock = (item.findtext("stock_code") or "").strip()
        corp = (item.findtext("corp_code") or "").strip()
        if stock and corp:
            mapping[stock] = corp
    return mapping


def _load_corp_codes(session, key: str, cache_path: Path | None = None) -> dict[str, str]:
    cache_path = Path(cache_path) if cache_path is not None else _CORP_CACHE
    try:
        if cache_path.exists() and \
                time.time() - cache_path.stat().st_mtime < _CORP_CACHE_TTL_SECONDS:
            return json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass  # unreadable cache: refetch below
    resp = session.get(f"{DART_BASE}/corpCode.xml",
                       params={"crtfc_key": key}, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        xml_bytes = zf.read(zf.namelist()[0])
    mapping = parse_corp_code_xml(xml_bytes)
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(mapping), encoding="utf-8")
    except OSError:
        logger.warning("DART corp_code 캐시를 저장하지 못했습니다")
    return mapping


def _find_account(rows: list[dict], *, names: tuple[str, ...] = (),
                  contains: tuple[str, ...] = (),
                  excludes: tuple[str, ...] = ()) -> float | None:
    """thstrm_amount of the first row whose account_nm matches."""
    for row in rows:
        name = (row.get("account_nm") or "").replace(" ", "")
        if any(x in name for x in excludes):
            continue
        if name in names or any(c in name for c in contains):
            value = _to_float(row.get("thstrm_amount"))
            if value is not None:
                return value
    return None


def parse_dart_accounts(rows: list[dict], *, price: float | None = None,
                        market_cap: float | None = None,
                        shares_outstanding: float | None = None) -> dict:
    """Pure parser: fnlttSinglAcntAll rows -> EPS/PER/PBR + underlying figures."""
    eps = _find_account(rows, contains=("기본주당이익", "기본주당순이익"),
                        excludes=("희석",))
    equity = _find_account(rows, names=("자본총계",),
                           contains=("자본총계",), excludes=("지배", "비지배"))
    net_income = _find_account(rows, names=("당기순이익", "당기순이익(손실)"),
                               excludes=("지배", "비지배", "주당", "포괄"))
    revenue = _find_account(rows, names=("매출액", "수익(매출액)", "영업수익"))
    operating_income = _find_account(rows, names=("영업이익", "영업이익(손실)"))

    if price is None and market_cap and shares_outstanding:
        price = market_cap / shares_outstanding
    per = price / eps if price and eps else None
    bps = equity / shares_outstanding if equity and shares_outstanding else None
    if market_cap and equity:
        pbr = market_cap / equity
    elif price and bps:
        pbr = price / bps
    else:
        pbr = None
    return {
        "trailing_eps": eps,
        "trailing_pe": round(per, 4) if per is not None else None,
        "price_to_book": round(pbr, 4) if pbr is not None else None,
        "book_value_per_share": round(bps, 2) if bps is not None else None,
        "total_equity": equity,
        "net_income": net_income,
        "revenue": revenue,
        "operating_income": operating_income,
        "shares_outstanding": shares_outstanding,
    }


def _shares_outstanding(session, key: str, corp_code: str, year: int) -> float | None:
    """Common shares issued (stockTotqySttus); best effort, None on failure."""
    try:
        resp = session.get(f"{DART_BASE}/stockTotqySttus.json", params={
            "crtfc_key": key, "corp_code": corp_code,
            "bsns_year": str(year), "reprt_code": ANNUAL_REPORT,
        }, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        for row in resp.json().get("list", []):
            if "보통주" in (row.get("se") or ""):
                return _to_float(row.get("istc_totqy"))
    except Exception as exc:  # noqa: BLE001 - optional input for BPS only
        logger.warning("DART 주식총수 조회 실패: %s", type(exc).__name__)
    return None


def fetch_dart_fundamentals(stock_code: str, *, price: float | None = None,
                            market_cap: float | None = None,
                            session=None, env: dict | None = None,
                            cache_path: Path | None = None,
                            today: datetime | None = None) -> dict:
    """Latest annual-report fundamentals for one KR stock code.

    Tries the most recent business years (annual reports appear ~March,
    so year-1 may not exist early in the year) and CFS then OFS.
    Returns success=False with a clear error instead of raising.
    """
    collected_at = _now_utc()
    base = {"symbol": stock_code, "source": "DART Open API",
            "collected_at": collected_at, "configured": True}
    key = dart_api_key(env)
    if not key:
        return {**base, "success": False, "configured": False,
                "error": "DART_API_KEY not set"}
    session = session or requests
    try:
        corp_code = _load_corp_codes(session, key, cache_path).get(stock_code)
        if not corp_code:
            return {**base, "success": False,
                    "error": f"DART corp_code not found for {stock_code}"}
        current_year = (today or datetime.now(timezone.utc)).year
        last_error = "no annual report data"
        for year in range(current_year - 1, current_year - 4, -1):
            for fs_div in ("CFS", "OFS"):
                resp = session.get(f"{DART_BASE}/fnlttSinglAcntAll.json", params={
                    "crtfc_key": key, "corp_code": corp_code,
                    "bsns_year": str(year), "reprt_code": ANNUAL_REPORT,
                    "fs_div": fs_div,
                }, timeout=REQUEST_TIMEOUT)
                resp.raise_for_status()
                payload = resp.json()
                # status 000 = ok, 013 = no data for that year/division.
                if payload.get("status") != "000" or not payload.get("list"):
                    last_error = f"DART status {payload.get('status')} " \
                                 f"({year} {fs_div})"
                    continue
                shares = _shares_outstanding(session, key, corp_code, year)
                parsed = parse_dart_accounts(
                    payload["list"], price=price, market_cap=market_cap,
                    shares_outstanding=shares)
                return {**base, "success": True, "corp_code": corp_code,
                        "bsns_year": year, "reprt_code": ANNUAL_REPORT,
                        "fs_div": fs_div, "error": None, **parsed}
        return {**base, "success": False, "corp_code": corp_code,
                "error": last_error}
    except Exception as exc:  # noqa: BLE001 - record, never raise, never log key
        logger.warning("DART 조회 실패 %s: %s", stock_code, type(exc).__name__)
        return {**base, "success": False,
                "error": f"{type(exc).__name__}: {str(exc)[:200]}"}


def enrich_kr_quote(quote: dict, *, session=None, env: dict | None = None) -> dict:
    """Fill missing PER/PBR/EPS on a KR quote dict from DART, in place.

    No-op (quote unchanged apart from a status note) when DART_API_KEY is
    unset or the symbol is not a 6-digit KR code. Existing yfinance values
    are never overwritten.
    """
    symbol = str(quote.get("symbol") or "")
    if not symbol.isdigit():
        return quote
    if not dart_api_key(env):
        quote["dart"] = dart_status(env)
        return quote
    if all(quote.get(f) is not None
           for f in ("trailing_pe", "price_to_book", "trailing_eps")):
        quote["dart"] = {**dart_status(env), "note": "기존 값으로 충분해 DART 조회 생략"}
        return quote
    dart = fetch_dart_fundamentals(
        symbol, price=quote.get("current_price"),
        market_cap=quote.get("market_cap"), session=session, env=env)
    quote["dart"] = dart
    if dart.get("success"):
        for field in ("trailing_pe", "price_to_book", "trailing_eps"):
            if quote.get(field) is None and dart.get(field) is not None:
                quote[field] = dart[field]
        quote["fundamentals_source"] = "DART Open API (연간 사업보고서)"
    return quote
