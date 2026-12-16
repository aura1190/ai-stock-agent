"""SMTP email alerts (optional, Phase C).

Enabled only when SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and
ALERT_EMAIL_TO are all set (project .env or environment). When any is
missing, sending is gracefully disabled: no connection is attempted and
the result reports which variable names are missing (never values).
Dashboard alerts remain the primary channel either way.

Port 465 uses implicit SSL; other ports use STARTTLS unless
SMTP_USE_TLS=0 is set (e.g. a local relay). ALERT_EMAIL_TO may hold
comma-separated recipients. Sending never raises and never logs the
password.
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

logger = logging.getLogger(__name__)

REQUIRED_VARS = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD",
                 "ALERT_EMAIL_TO")


def _env(env: dict | None) -> dict:
    return os.environ if env is None else env


def email_status(env: dict | None = None) -> dict:
    """Configuration status only — variable names, never values."""
    source = _env(env)
    missing = [name for name in REQUIRED_VARS
               if not str(source.get(name, "")).strip()]
    return {
        "channel": "SMTP email",
        "configured": not missing,
        "missing": missing,
        "note": ("이메일 알림 활성화됨" if not missing else
                 "SMTP 설정이 없어 이메일 알림 비활성화됨 "
                 f"(누락: {', '.join(missing)})"),
    }


def send_email_alert(subject: str, body: str, *, env: dict | None = None,
                     smtp_factory=None) -> dict:
    """Send one plain-text alert email. Returns a status dict, never raises.

    ``smtp_factory(host, port, timeout=...)`` is injectable for tests; it
    must return an smtplib.SMTP-like object usable as a context manager.
    """
    status = email_status(env)
    if not status["configured"]:
        logger.info("이메일 알림 비활성화: %s", status["note"])
        return {"sent": False, **status, "error": None}
    source = _env(env)
    try:
        port = int(str(source["SMTP_PORT"]).strip())
    except ValueError:
        return {"sent": False, **status, "error": "SMTP_PORT is not a number"}
    host = str(source["SMTP_HOST"]).strip()
    user = str(source["SMTP_USER"]).strip()
    recipients = [r.strip() for r in str(source["ALERT_EMAIL_TO"]).split(",")
                  if r.strip()]
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = user
    message["To"] = ", ".join(recipients)
    message.set_content(body)
    use_tls = str(source.get("SMTP_USE_TLS", "")).strip().lower() \
        not in ("0", "false", "no")
    try:
        if smtp_factory is not None:
            server_cm = smtp_factory(host, port, timeout=20)
        elif port == 465:
            server_cm = smtplib.SMTP_SSL(
                host, port, timeout=20, context=ssl.create_default_context())
        else:
            server_cm = smtplib.SMTP(host, port, timeout=20)
        with server_cm as server:
            if port != 465 and use_tls:
                server.starttls(context=ssl.create_default_context())
            server.login(user, str(source["SMTP_PASSWORD"]))
            server.send_message(message, to_addrs=recipients)
    except Exception as exc:  # noqa: BLE001 - alerts must never break callers
        logger.warning("이메일 알림 발송 실패: %s", type(exc).__name__)
        return {"sent": False, **status,
                "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
    logger.info("이메일 알림 발송 완료: %s (수신자 %d명)", subject, len(recipients))
    return {"sent": True, **status, "recipients": len(recipients),
            "error": None}


def send_alerts_email(alerts: list[dict], *, env: dict | None = None,
                      smtp_factory=None) -> dict:
    """One summary email for a batch of new monitoring alerts."""
    if not alerts:
        return {"sent": False, **email_status(env), "error": None,
                "note": "새 알림이 없어 발송하지 않음"}
    lines = [f"- [{a.get('created_at', '')}] {a.get('message', '')}"
             for a in alerts]
    body = ("AI Stock Agent 모니터링 알림입니다.\n\n"
            + "\n".join(lines)
            + "\n\n투자 참고 정보이며 실제 매매 주문은 실행하지 않습니다.")
    return send_email_alert(f"[AI Stock Agent] 주가 알림 {len(alerts)}건",
                            body, env=env, smtp_factory=smtp_factory)
