"""Windows desktop notifications (Phase C).

notify(title, message) tries plyer first, then win10toast, on Windows only.
On non-Windows it logs the notification and returns False with a clear
"not supported on this OS" note. It never raises: any failure is logged
and returns False.
"""
from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)


def notify(title: str, message: str) -> bool:
    """Send a desktop notification. Returns True if one was shown."""
    try:
        if os.name != "nt":
            logger.info(
                "Windows 알림은 이 OS에서 지원되지 않습니다 (not supported on this OS): "
                "[%s] %s", title, message)
            return False
        # Windows: try plyer first.
        try:
            from plyer import notification
            notification.notify(title=title, message=message,
                                app_name="AI Stock Agent", timeout=10)
            return True
        except Exception:  # noqa: BLE001 - fall through to win10toast
            logger.debug("plyer 알림 실패, win10toast로 대체 시도", exc_info=True)
        try:
            from win10toast import ToastNotifier
            ToastNotifier().show_toast(title, message, duration=10, threaded=True)
            return True
        except Exception:  # noqa: BLE001 - no notifier available
            logger.warning("Windows 알림을 보낼 수 없습니다 (plyer/win10toast 없음): "
                           "[%s] %s", title, message)
            return False
    except Exception:  # noqa: BLE001 - notify() must never raise
        logger.exception("알림 전송 중 오류 발생: [%s] %s", title, message)
        return False
