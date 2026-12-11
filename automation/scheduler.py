"""Local scheduler: daily collection + report.

Runs the Phase A collection and the daily report once. For a recurring
schedule use cron (see README) or GitHub Actions (.github/workflows/daily.yml).
No background daemon is started by this module.
"""
from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import DB_PATH  # noqa: E402
from data.storage.db import connect, log_run  # noqa: E402
from reports.generator import generate_daily_report  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("scheduler")


def run_daily() -> dict:
    started = datetime.now(timezone.utc).isoformat()
    conn = connect(DB_PATH)
    try:
        from scripts.collect_phase_a import main as collect_main
        snap = collect_main()
        report_path = generate_daily_report()
        finished = datetime.now(timezone.utc).isoformat()
        log_run(conn, "daily_collect_report", started, finished, "completed",
                f"failures={snap['failures_count']} report={report_path}")
        logger.info("daily run done: %s", report_path)
        return {"status": "completed", "report": str(report_path),
                "failures": snap["failures_count"]}
    except Exception as exc:  # noqa: BLE001
        finished = datetime.now(timezone.utc).isoformat()
        log_run(conn, "daily_collect_report", started, finished, "failed", str(exc)[:500])
        logger.exception("daily run failed")
        return {"status": "failed", "error": str(exc)[:500]}
    finally:
        conn.close()


if __name__ == "__main__":
    print(run_daily())
