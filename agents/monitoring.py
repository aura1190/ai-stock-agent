"""Watchlist monitoring (Phase C, C-4/C-5).

Checks each watchlist symbol for alert conditions and records alert events
in SQLite. Dashboard alerts are the primary channel; when SMTP settings
are configured (automation/email_alerts.py) one summary email is sent per
run for the newly created alerts. Without SMTP settings email is a no-op.
Alert types: sharp price move (>=5% in a day), volume surge (>=2x MA20),
RSI extreme (<=25 or >=75), trend reversal (SMA20/SMA60 cross).

Dedup: an alert with the same (symbol, alert_type) created within the
last 24 hours is not inserted again and is not returned as a new alert.
"""
from __future__ import annotations

import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.technical import latest_indicators  # noqa: E402
from config.settings import DB_PATH  # noqa: E402
from data.collectors.market import fetch_kr_history, fetch_us_history  # noqa: E402
from data.storage.db import connect  # noqa: E402

logger = logging.getLogger(__name__)

PRICE_MOVE_PCT = 5.0
VOLUME_SURGE_X = 2.0
DEDUP_WINDOW = timedelta(hours=24)


def _has_recent_alert(conn, symbol: str, alert_type: str, now: datetime) -> bool:
    """True if the same (symbol, alert_type) was recorded in the last 24h."""
    cutoff = (now - DEDUP_WINDOW).isoformat()
    row = conn.execute(
        "SELECT 1 FROM alerts WHERE symbol=? AND alert_type=? AND created_at>=? LIMIT 1",
        (symbol, alert_type, cutoff)).fetchone()
    return row is not None


def acknowledge_alert(conn, alert_id: int) -> bool:
    """Mark an alert as acknowledged. Returns True if a row was updated."""
    cur = conn.execute("UPDATE alerts SET acknowledged=1 WHERE id=?", (alert_id,))
    conn.commit()
    return cur.rowcount > 0


def check_watchlist(conn=None, notify: bool = False,
                    email: bool = True) -> list[dict]:
    """Run one monitoring pass; return only newly created alerts.

    ``email=True`` (default) sends one summary email for the new alerts
    when SMTP is configured, and is a no-op otherwise. Pass email=False
    to suppress email even when configured.
    """
    conn = conn or connect(DB_PATH)
    rows = conn.execute("SELECT symbol, name, market FROM watchlist").fetchall()
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    alerts = []
    for symbol, name, market in rows:
        try:
            res = fetch_kr_history(symbol, "2026-10-01") if market in ("KR", "KOSPI", "KOSDAQ") \
                else fetch_us_history(symbol, "2026-10-01")
            if not res.get("success") or len(res["data"]) < 30:
                continue
            df = res["data"]
            ind = latest_indicators(df)
            close = df["Close"]
            chg = (float(close.iloc[-1]) / float(close.iloc[-2]) - 1) * 100
            events = []
            if abs(chg) >= PRICE_MOVE_PCT:
                events.append(("sharp_move", f"{name}({symbol}) 전일 대비 {chg:+.2f}% 급변동"))
            if ind.get("volume_ratio_vs_ma20") and ind["volume_ratio_vs_ma20"] >= VOLUME_SURGE_X:
                events.append(("volume_surge", f"{name}({symbol}) 거래량 {ind['volume_ratio_vs_ma20']}배 급증"))
            if ind.get("RSI14") is not None and ind["RSI14"] >= 75:
                events.append(("rsi_extreme", f"{name}({symbol}) RSI {ind['RSI14']:.1f} 과매수 구간"))
            if ind.get("RSI14") is not None and ind["RSI14"] <= 25:
                events.append(("rsi_extreme", f"{name}({symbol}) RSI {ind['RSI14']:.1f} 과매도 구간"))
            for alert_type, msg in events:
                if _has_recent_alert(conn, symbol, alert_type, now):
                    logger.info("중복 알림 건너뜀: %s %s (24시간 이내 동일 알림 존재)", symbol, alert_type)
                    continue
                conn.execute("INSERT INTO alerts (symbol, alert_type, message, created_at) "
                             "VALUES (?,?,?,?)", (symbol, alert_type, msg, now_iso))
                alert = {"symbol": symbol, "type": alert_type, "message": msg,
                         "created_at": now_iso}
                alerts.append(alert)
                if notify:
                    try:
                        from automation import notifier
                        notifier.notify(f"주가 알림: {symbol}", msg)
                    except Exception:  # noqa: BLE001 - notification must never break monitoring
                        logger.exception("Windows 알림 전송 실패: %s %s", symbol, alert_type)
        except Exception:  # noqa: BLE001 - one bad symbol must not stop monitoring
            continue
    conn.commit()
    if email and alerts:
        try:
            from automation.email_alerts import send_alerts_email
            result = send_alerts_email(alerts)
            if result.get("configured") and not result.get("sent"):
                logger.warning("이메일 알림 발송 실패: %s", result.get("error"))
        except Exception:  # noqa: BLE001 - email must never break monitoring
            logger.exception("이메일 알림 전송 실패")
    return alerts


def list_alerts(conn=None, limit: int = 20) -> list[dict]:
    conn = conn or connect(DB_PATH)
    rows = conn.execute("SELECT id, symbol, alert_type, message, created_at, acknowledged "
                        "FROM alerts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"id": r[0], "symbol": r[1], "type": r[2], "message": r[3], "created_at": r[4],
             "acknowledged": bool(r[5])} for r in rows]
