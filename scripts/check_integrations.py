"""Safe verification for the optional DART / SMTP integrations.

Default run is offline: it only reports whether DART_API_KEY and the
SMTP variables are configured (names only, never values) and sends
nothing. Explicit flags opt into the real checks:

  .venv/bin/python scripts/check_integrations.py
  .venv/bin/python scripts/check_integrations.py --dart 005930
  .venv/bin/python scripts/check_integrations.py --send-test-email
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from automation.email_alerts import email_status, send_email_alert  # noqa: E402
from data.collectors.dart import dart_status, fetch_dart_fundamentals  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dart", metavar="CODE",
                        help="fetch DART fundamentals for a 6-digit KR code")
    parser.add_argument("--price", type=float, default=None,
                        help="current price, to derive PER/PBR with --dart")
    parser.add_argument("--send-test-email", action="store_true",
                        help="send one test email via the configured SMTP")
    args = parser.parse_args()

    print(json.dumps({"dart": dart_status(), "email": email_status()},
                     ensure_ascii=False, indent=2))
    if args.dart:
        result = fetch_dart_fundamentals(args.dart, price=args.price)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        if not result.get("success"):
            return 1
    if args.send_test_email:
        result = send_email_alert(
            "[AI Stock Agent] SMTP 테스트 메일",
            "SMTP 이메일 알림 설정이 정상 동작합니다.\n"
            "투자 참고 정보이며 실제 매매 주문은 실행하지 않습니다.")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result.get("sent"):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
